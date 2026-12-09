"""Recover missing revenue using stored evidence, dated public detail pages and TMDB.
No fuzzy automatic merge, no fabricated dates, no overwrite of existing revenue.
"""
import argparse, os, re, uuid, json
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse
import requests
from store import spreadsheet, init_sheet, read_rows, upsert
from film_identity import norm, names, tmdb_id, resolve_tmdb
from coverage import parts, save_movies
from crawl import tmdb, film_record
from enrich import key
from revenue import latest_rows, release_year, movie_url, BOV
import multi_revenue as m
import film_discovery as discovery

# Specific aliases observed in the existing evidence and catalogue. Never use
# arbitrary substring matching (e.g. Làm Giàu Với Ma vs its sequel).
ALIASES = {
 (2023, 'chuyen xom tui con nhot mot chong'): 'con nhot mot chong',
 (2023, 'live phat truc tiep'): 'live phat truc tiep',
 (2025, 'tim xac ma khong dau'): 'ma khong dau',
 (2025, 'mua lua anh trai vuot ngan chong gai movie'): 'mua lua',
 (2025, 'doi hanh xac'): 'doi hanh xac ta thuyet den tro lai',
 (2025, 'lat mat vong tay nang'): 'lat mat 8 vong tay nang',
 (2025, 'den am hon nguoi con gai nam xuong'): 'den am hon',
 (2026, 'miss phantom'): 'bong ma nha hat',
 (2026, 'heo 5 mong'): 'heo nam mong',
 (2026, 'me min giao keo voi quy'): 'me min',
 (2026, 'bay tien cu lua tien ty'): 'bay tien',
}
# Titles and URLs only, no hardcoded monetary values. Explicit public regression case.
MOVEEK_SEEDS={'Bóng Ma Nhà Hát':'https://moveek.com/phim/bong-ma-nha-hat/'}
DTP_SEEDS={'Bố Già':'https://doanhthuphim.vn/phim/bo-gia','Án Mạng Karaoke':'https://doanhthuphim.vn/phim/an-mang-karaoke','Mẹ Mìn: Giao Kèo Với Quỷ':'https://doanhthuphim.vn/phim/me-min'}
DTP_SEED_HINTS={'Bố Già':{'title':'Bố Già','release_year':'2021','director':'Trấn Thành'}}

def year(r):
    return release_year(r) or 0

def canonical(t,y):
    n=norm(t);return ALIASES.get((y,n),n)

def nset(r,y):return {canonical(v,y) for v in (r.get('title'),r.get('original_title')) if norm(v)}
def dirs(v):return {norm(x) for x in re.split(r'[;,/]',str(v or '')) if norm(x)}
def near(a,b,days=14):
    try:return abs((date.fromisoformat(a)-date.fromisoformat(b)).days)<=days
    except (ValueError,TypeError):return False

def dtp_links(html,base=m.DTP):
    """Use public detail hrefs, not guessed slugs; card text is a discovery hint."""
    soup=m.soup_of(html);out={}
    for a in soup.select('a[href]'):
        u=urljoin(base,a['href']);p=urlparse(u)
        if not m.valid_url('DOANHTHUPHIM',u) or not re.fullmatch(r'/phim/[a-zA-Z0-9-]+/?',p.path):continue
        u=u.rstrip('/')
        for node in [a,*list(a.parents)[:6]]:
            text=node.get_text(' ',strip=True)
            if len(text)>650:break
            row=parse_rank(text)
            if row:
                out[u]={**row,'source_url':u};break
        if u not in out:out[u]={'source_url':u,'title':a.get_text(' ',strip=True) if norm(a.get_text(' ',strip=True)) not in ('chi tiet','') else ''}
    return out

def parse_rank(s):
    # Word boundaries and optional whitespace around ĐD and rank number.
    s=' '.join(s.split());pat=r'(?:^|#\s*\d+\s*)(19\d{2}|20\d{2})\s*(.+?)\s*Đ\s*D\s*:\s*(.+?)\s*(?:(hơn|gần|khoảng)\s+)?(\d+(?:[,.]\d+)?)\s*(tỷ|triệu)\s*đồng'
    hit=re.search(pat,s,re.I)
    if not hit:return None
    y,t,d,q,n,unit=hit.groups();amount=m.vn_amount(n+' '+unit)
    if not amount or len(t)>180 or len(d)>120:return None
    return dict(title=t.strip(),release_year=y,director=d.strip(),original_value=' '.join(x for x in (q,n,unit) if x),revenue_vnd=str(amount))

def parse_rankings(html,url=m.DTP):
    out={}
    for row in dtp_links(html,url).values():
        if row.get('revenue_vnd'):out[(norm(row['title']),row['release_year'])]=row
    flat=' '.join(m.soup_of(html).stripped_strings)
    for card in re.split(r'(?=#\s*\d+)',flat):
        row=parse_rank(card)
        if row:out.setdefault((norm(row['title']),row['release_year']),{**row,'source_url':url})
    return [{**r,'as_of':'','source':'DOANHTHUPHIM','currency':'VND','method':'undated ranking; review only'} for r in out.values()]

def dtp_detail(html,url,hint):
    """Only explicit dated Vietnam cumulative milestones, not worldwide or annual gross.
    Real public text pattern: Theo số liệu công bố gần nhất (Kết thúc chiếu tại VN,
    10/04/2021), Bố Già đạt 427 tỷ đồng, theo Thanh Niên.
    """
    if not m.valid_url('DOANHTHUPHIM',url):return []
    s=m.soup_of(html);h=s.select_one('h1')
    if not h:return []
    t=hint.get('title','');y=hint.get('release_year','');director=hint.get('director','')
    if not t or not re.fullmatch(r'(?:19|20)\d{2}',str(y)):return []
    htext=norm(h.get_text(' ',strip=True));nt=norm(t)
    if htext not in (nt,'doanh thu phim '+nt,'doanh thu '+nt,nt+' '+str(y)) and not htext.startswith('doanh thu phim '+nt+' '):return []
    flat=' '.join(s.stripped_strings);out=[]
    # A date labelled Khởi chiếu on the film profile can independently support identity.
    rd=re.search(r'Khởi chiếu\s*:\s*(\d{1,2}/\d{1,2}/\d{4})',flat,re.I)
    release_date=m.parse_date(rd[1]) if rd else ''
    pat=r'Theo số liệu công bố gần nhất\s*\(((?:[^()]|\([^()]*\))*)\)\s*,\s*([^()]{1,180}?)\s+đạt\s+(?:(khoảng|hơn|gần)\s+)?(\d+(?:[,.]\d+)?)\s*(tỷ|triệu)\s*đồng\s*,\s*theo\s+([^.;]{2,100})'
    for x in re.finditer(pat,flat,re.I):
        context,title,qual,n,unit,publisher=x.groups();ctx=norm(context)
        if any(z in ctx for z in ('toan cau','quoc te','the gioi','nuoc ngoai','trong nam')):continue
        explicit_vn=bool(re.search(r'\b(?:tai|o) (?:vn|viet nam)\b',ctx))
        # BOV attribution + explicit end-of-run milestone is Vietnam box office, not world gross.
        domestic_bov='box office vietnam' in norm(publisher) and any(v in ctx for v in ('roi rap','ket thuc chieu'))
        if not (explicit_vn or domestic_bov):continue
        if qual in ('hơn','gần'):continue # lower bound / approximation needs review
        dates=re.findall(r'\b\d{1,2}/\d{1,2}/\d{4}\b',context)
        if len(dates)!=1 or norm(title)!=nt:continue
        dt=m.parse_date(dates[0]);amount=m.vn_amount(n+' '+unit)
        if not dt or dt>date.today().isoformat() or dt[:4]<str(y) or (release_date and dt<release_date) or not amount:continue
        out.append(dict(title=t,release_year=str(y),release_date_vn=release_date,director=director,as_of=dt,revenue_vnd=str(amount),original_value=' '.join(x for x in (qual,n,unit) if x),currency='VND',source_url=url,source='DOANHTHUPHIM',method='dated domestic cumulative report; publisher='+publisher.strip()[:70]))
    return sorted(out,key=lambda r:r['as_of'])[-1:]

def mojo_annual_url(y):return f'https://www.boxofficemojo.com/year/{y}/?area=VN'

def parse_mojo(html,url,y,films,stamp):
    """Annual market gross in USD is NOT lifetime VND gross. Review evidence only."""
    if url!=mojo_annual_url(y):return []
    soup=m.soup_of(html);heading=' '.join(norm(h.get_text(' ',strip=True)) for h in soup.select('h1,h2'))
    if f'vietnamese box office for {y}' not in heading:return []
    out={}
    for table in soup.select('table'):
        rows=table.select('tr')
        for i,tr in enumerate(rows):
            heads=[norm(c.get_text(' ',strip=True)) for c in tr.find_all(['td','th'],recursive=False)]
            if 'release' not in heads or 'gross' not in heads:continue
            title_idx=heads.index('release');gross_idx=heads.index('gross')
            for tr2 in rows[i+1:]:
                cells=tr2.find_all(['td','th'],recursive=False)
                if len(cells)<=max(title_idx,gross_idx):continue
                t=cells[title_idx].get_text(' ',strip=True);v=cells[gross_idx].get_text(' ',strip=True)
                if not t or not re.fullmatch(r'\$[0-9]{1,3}(?:,[0-9]{3})*|\$[0-9]+',v):continue
                # Restrict to an existing unique Vietnamese film; the chart includes international releases.
                matches=[f for f in films if year(f)==y and 'VN' in parts(f.get('country')) and norm(t) in names(f)]
                if len(matches)!=1:continue
                f=matches[0];fid=f['film_id'];eid='mojo:'+key(y,fid,url,v)
                out[eid]=dict(evidence_id=eid,film_id=fid,title=t,release_year=str(y),source='MOJO',source_url=url,as_of='',revenue_vnd='',original_value=v,currency='USD',scope='VN',revenue_period='calendar_year',status='review',reason='annual USD market gross, not lifetime VN VND revenue',method='Box Office Mojo annual chart; not published to BOX_OFFICE',captured_at=stamp)
            break
    return list(out.values())

def matching(r,films,proofs=()):
    """Unique VN title/curated alias + year + date or independent director evidence.
    Dates differing by <=14 days require an independent same-title director match;
    missing dates also require independent confirmation. No release-date overwrites.
    """
    y=year(r);t=canonical(r.get('title'),y);d=r.get('release_date_vn','');src=r.get('source','')
    if not t or not y:return None,''
    # A source may use the production year rather than theatrical year.
    possible=[f for f in films if t in nset(f,y) and 'VN' in parts(f.get('country')) and (year(f)==y or (d and d==f.get('release_date_vn') and abs(year(f)-y)<=1))]
    if len(possible)!=1:return None,'ambiguous' if possible else 'missing film'
    f=possible[0];fd=f.get('release_date_vn','');fdirector=dirs(f.get('director'));rdirector=dirs(r.get('director'))
    if rdirector and fdirector and not rdirector&fdirector:return None,'director conflict'
    independent=[p for p in proofs if p.get('source')!=src and year(p)==y and canonical(p.get('title'),y)==t and dirs(p.get('director'))&fdirector]
    if d and fd and d==fd:return f,'unique title/alias and exact VN date'
    if src=='DOANHTHUPHIM' and rdirector&fdirector and fd and (not d or near(d,fd)):return f,'dated VN report and unique title/year/director'
    if src in ('PRESS','DANTRI','TIENPHONG') and fd and not d and (norm(r.get('title')) in names(f) or independent):return f,'dated VN article; exact title or independently confirmed alias'
    if d and fd and near(d,fd) and independent:return f,'independent title/year/director; VN dates differ within 14 days'
    if d and not fd and independent:return f,'independent title/year/director; source VN date available'
    return None,'unconfirmed release date or director'

def reverse_lookup(r,films,proofs,fetch):
    y=year(r);t=canonical(r.get('title'),y)
    if not y or not t:return None
    # Query canonical variants and the original title; do not search with a broad fuzzy filter.
    query=r['title'];queries=list(dict.fromkeys([query,t])) if t!=norm(query) else [query]
    seen={}; details=[]
    for q in queries:
        result=fetch('search/movie',query=q,language='vi-VN',include_adult='false')
        for x in result.get('results',[])[:20]:
            if x.get('id') and not x.get('adult') and t in nset(x,y):seen[str(x['id'])]=x
    if not 1<=len(seen)<=4:return None
    for mid in seen:
        d=fetch('movie/'+mid,language='vi-VN',append_to_response='credits,release_dates,videos')
        f=film_record(d)
        if 'VN' not in parts(f.get('country')):continue
        # Explicit year/date or director from a permitted source; no title-only insert.
        match,_=matching(r,[f],proofs)
        if match and (r.get('release_date_vn') or dirs(r.get('director'))&dirs(f.get('director')) or any(p.get('release_date_vn')==f.get('release_date_vn') and canonical(p.get('title'),y)==t for p in proofs)):
            # Avoid creating an ID when a different existing record already has this title/year.
            fid=resolve_tmdb(f,films)
            if fid and not any(k!=fid and t in nset(x,y) and year(x)==y for k,x in films.items()):details.append(d)
    return details[0] if len(details)==1 else None

def enabled_evidence(r):return m.enabled(r.get('source','')) and m.valid_url(r.get('source',''),r.get('source_url',''))

def eligible(r,start,end):return start<=year(r)<=end

def recovery_evidence(r,f,reason,stamp):
    # Existing evidence IDs preserved; previously approved/rejected rows are never changed.
    return {**r,'evidence_id':r.get('evidence_id') or 'multi:'+key(r['source'],r['source_url'],m.norm(r['title']),r.get('as_of',''),r.get('revenue_vnd','')),'film_id':f['film_id'] if f else r.get('film_id',''),'status':'verified' if f and r.get('as_of') else 'review','reason':reason,'scope':'VN','revenue_period':'total','captured_at':stamp}

def conflict_counts(evidence,latest):
    """Diagnostic only: same-date disagreement vs differing observation dates.
    Never select the largest figure or change previously recorded revenue.
    """
    from collections import Counter
    byid={r['film_id']:r for r in latest};groups=set();out=Counter()
    for r in evidence:
        f=byid.get(r.get('film_id'));d=m.parse_date(r.get('as_of',''));n=str(r.get('revenue_vnd',''))
        if not f or r.get('status') not in ('verified','approved','review') or not enabled_evidence(r):continue
        if r.get('scope')!='VN' or r.get('revenue_period')!='total' or not d or d>date.today().isoformat() or not n.isdigit() or not 0<int(n)<10**13:continue
        if r.get('source_url')==f.get('source_url') or int(n)==int(f['revenue_vnd']):continue
        kind='same_date_disagreement' if d==f.get('as_of') else 'different_date_difference'
        groups.add((r['film_id'],kind))
    for fid,kind in groups:out[kind]+=1
    return out

def run(book,start,end,fetchers=None,tmdb_fetch=None,limit=20,clock=None):
    stamp=(clock or datetime.now(timezone.utc)).isoformat(timespec='seconds'); now=datetime.fromisoformat(stamp);today=now.date().isoformat()
    films={r['film_id']:r for r in read_rows(book,'FILMS')};old=read_rows(book,'BOX_OFFICE');known={r['film_id'] for r in latest_rows(old)}
    prior={r['evidence_id']:r for r in read_rows(book,'REVENUE_EVIDENCE')};state={r['state_id']:r for r in read_rows(book,'REVENUE_DISCOVERY_STATE')};logs=[];updates=[];changed={};errors=0;new_films=0;lookups=0;dtp_count=0;dtp_dated=0;queue_reopened=0;local_added=0
    def log(source,status,msg,n=0):logs.append(dict(run_id=str(uuid.uuid4()),started_at=stamp,finished_at=m.now(),source=source+'_148',status=status,rows_written=str(n),message=msg))
    def get(s):return fetchers[s] if fetchers is not None else m.Fetcher(s,limit=32)
    def defer(k,u,result,days=2):updates.append(dict(state_id=k,url=u,updated_at=stamp,next_due=(now+timedelta(days=days)).isoformat(timespec='seconds'),result=result))
    discovery_rows=read_rows(book,'FILM_DISCOVERY');discovery_ids={r['discovery_id'] for r in discovery_rows};rejected_urls={r.get('source_url') for r in discovery_rows if r.get('status')=='rejected'}
    proofs=[r for r in discovery_rows if r.get('status')!='rejected' and r.get('country')=='VN' and r.get('release_date_vn') and r.get('source') in discovery.FLAGS and discovery.enabled(r['source'])]
    # Detail-first: a missing year/director in the directory cannot prevent a detail fetch.
    if m.enabled('DOANHTHUPHIM'):
        import revenue_gap as gap
        from collections import Counter
        dtp_stats=Counter();links={};attempted=0;parsed=0;stop='';stop_key='gap-dtp:source-cooldown'
        try:
            if state.get(stop_key,{}).get('next_due','')>stamp:
                stop='source cooldown'
            else:
                fetch=get('DOANHTHUPHIM');body=fetch(m.DTP);links,ranking=gap.directory(body)
                # Preserve the known regression seed if the directory has no metadata for it.
                for title,u in DTP_SEEDS.items():
                    if u in links and not links[u].get('release_year') and title in DTP_SEED_HINTS:
                        # Seed hints are for scheduling only. Profile metadata is still required.
                        links[u]['seed_title']=title
                dtp_count=len(ranking)
                jobs,dtp_stats=gap.select(links,list(films.values()),known,state,start,end,stamp,min(limit,25))
                for _,__,___,u,h,k in jobs:
                    attempted+=1
                    try:
                        body=fetch(u);rows,reason=gap.detail(body,u,h);parsed+=bool(rows)
                        if not rows:
                            print('DTP_HTML_148',urlparse(u).path,reason,json.dumps(gap.diagnostics(body,u),ensure_ascii=False),flush=True)
                        if rows:
                            r=rows[0];dtp_dated+=1
                            if not eligible(r,start,end):reason='outside_requested_year'
                            else:
                                # Only independent metadata observed in this source, not a local DB guess.
                                if r.get('director') and r.get('release_date_vn'):
                                    proofs.append({**r,'source':'DOANHTHUPHIM'})
                                f,match_reason=matching(r,films.values(),proofs)
                                eid='multi:'+key(r['source'],r['source_url'],m.norm(r['title']),r['as_of'],r['revenue_vnd'])
                                ev={**r,'evidence_id':eid,'film_id':f['film_id'] if f else '', 'captured_at':stamp}
                                if r['status']=='eligible':
                                    ev.update(status='verified' if f else 'review',reason=match_reason if f else 'identity_unmatched: '+match_reason)
                                    reason='matched' if f else 'identity_unmatched'
                                else:ev['status']='review'
                                if prior.get(eid,{}).get('status') not in ('approved','rejected','verified'):
                                    changed[eid]=ev
                                else:reason='existing_evidence_preserved'
                        dtp_stats[reason]+=1
                        defer(k,u,reason,0 if reason=='outside_requested_year' else (30 if reason in ('matched','existing_evidence_preserved') else 7))
                        if rows:updates[-1]['offset']=str(year(rows[0]) or '')
                        print('DTP_DETAIL_148 page',urlparse(u).path,reason,flush=True)
                    except m.PageError as e:
                        errors+=1;reason=str(e);dtp_stats['page_error']+=1;defer(k,u,reason,7);print('DTP_DETAIL_148 page',urlparse(u).path,reason,flush=True)
        except (m.SourceStop,m.PageError,requests.RequestException) as e:
            errors+=1;stop=str(e);defer(stop_key,m.DTP,stop,1);log('DTP_STOP','partial',stop)
        log('DTP_DETAIL','partial' if stop or not parsed else 'success',f'links={len(links)}; rankings={dtp_count}; attempted={attempted}; dated={dtp_dated}; '+ '; '.join(f'{k}={v}' for k,v in sorted(dtp_stats.items()))+(f'; stop={stop}' if stop else ''),dtp_dated)
    # Public regression links: independent metadata proofs, not monetary facts.
    # Persist valid observations so a later recovery can use them without refetch.
    if start<=2026<=end and not any(norm('Bóng Ma Nhà Hát') in names(f) for f in films.values()):
        m.HOSTS.update({'MOVEEK':{'moveek.com','www.moveek.com'},'GALAXY':{'galaxycine.vn','www.galaxycine.vn'}})
        seed_jobs=[('MOVEEK','Bóng Ma Nhà Hát',MOVEEK_SEEDS['Bóng Ma Nhà Hát']),('GALAXY','',discovery.GALAXY_SEEDS[0]),('CINEMATONE','Bóng Ma Nhà Hát',discovery.CINE+'/movies/Miss-Phantom.htm')]
        observations=[]
        for source,title,u in seed_jobs:
            if not discovery.enabled(source) or u in rejected_urls:continue
            k='recovery-proof:'+key(u)
            if state.get(k,{}).get('next_due','')>stamp:continue
            try:
                d=discovery.parse_detail(source,get(source)(u),u,title)
                if d:
                    proof={**d,'source':source,'source_url':u}
                    proofs.append(proof)
                    # Do not replace an existing review decision or linked observation.
                    did='discovery:'+key(source,u)
                    if did not in discovery_ids:observations.append({**proof,'discovery_id':did,'first_seen':stamp,'last_checked':stamp,'next_due':(now+timedelta(days=7)).isoformat(timespec='seconds'),'status':'pending','reason':'recovery source detail verified'})
                defer(k,u,'checked' if d else 'parser_no_match',1)
            except (m.SourceStop,m.PageError,requests.RequestException) as e:errors+=1;log('RECOVERY_'+source,'partial',str(e));defer(k,u,'error',1)
        upsert(book,'FILM_DISCOVERY',observations)
    if os.getenv('MOJO_ALLOWED','').lower()=='true':
        # Bounded rotation, permitted annual public pages; never convert USD by guessing FX.
        years=list(range(max(2018,start),end+1));years.reverse();cursor='recovery-mojo:'+str(start)+':'+str(end)
        if years:
            try:
                fetch=get('MOJO');pos=int(state.get(cursor,{}).get('offset','0') or 0)%len(years);n=0;attempts=0
                for _ in range(min(2,len(years))):
                    y=years[pos];u=mojo_annual_url(y);k='recovery-mojo-url:'+key(u);pos=(pos+1)%len(years)
                    if state.get(k,{}).get('next_due','')>stamp:continue
                    try:
                        rows=parse_mojo(fetch(u),u,y,films.values(),stamp);attempts+=1;n+=len(rows)
                        for row in rows:
                            if prior.get(row['evidence_id'],{}).get('status') not in ('approved','rejected'):changed[row['evidence_id']]=row
                        defer(k,u,'observed' if rows else 'no_matching_annual_rows',14)
                    except m.PageError as e:errors+=1;defer(k,u,str(e),7)
                updates.append(dict(state_id=cursor,offset=str(pos),updated_at=stamp,result='annual_review'))
                log('MOJO_ANNUAL','success' if n else 'partial',f'attempted={attempts}; review_only={n}',n)
            except (m.SourceStop,m.PageError,requests.RequestException,ValueError) as e:errors+=1;log('MOJO_ANNUAL','partial',str(e))
    # No need to refetch monetary observations: resolve stored dated evidence first.
    candidates=[r for r in {**prior,**changed}.values() if r.get('status')=='review' and enabled_evidence(r) and eligible(r,start,end) and m.parse_date(r.get('as_of','')) and r.get('scope')=='VN' and r.get('revenue_period')=='total']
    # Known films are cheap to check; remote lookups rotate with persistent cooldown.
    candidates.sort(key=lambda r:(-year(r),state.get('recovery-id:'+key(r['evidence_id']),{}).get('updated_at',''),r['evidence_id']))
    for r in candidates:
        y=year(r);t=canonical(r.get('title'),y);dt=r.get('release_date_vn','');k='recovery-id:'+key(r['evidence_id'])
        f,reason=matching(r,films.values(),proofs)
        if f and f['film_id'] in known:continue
        if not f and lookups<limit and state.get(k,{}).get('next_due','')<=stamp and (tmdb_fetch is not None or (os.getenv('TMDB_ALLOWED','').lower()=='true' and os.getenv('TMDB_TOKEN'))):
            lookups+=1
            try:
                detail=reverse_lookup(r,films,proofs,tmdb_fetch or tmdb)
                if detail:
                    before=len(films);save_movies(book,[(detail,None)],films);new_films+=len(films)-before;f,reason=matching(r,films.values(),proofs)
                defer(k,r['source_url'],'matched' if f else 'identity_review',2)
            except (requests.RequestException,RuntimeError,ValueError,KeyError) as e:errors+=1;defer(k,r['source_url'],type(e).__name__,1);log('RECOVERY_TMDB','partial',type(e).__name__)
        if not f and dt and not any(t in nset(x,y) and year(x)==y for x in films.values()):
            # Two independent explicit VN film observations are needed, not just two revenue articles.
            pp=[p for p in proofs if p.get('source') in discovery.FLAGS and p.get('country')=='VN' and canonical(p.get('title'),y)==t and p.get('release_date_vn')==dt and p.get('source_url')]
            if len({p['source'] for p in pp})>=2 and len({norm(p.get('director')) for p in pp if p.get('director')})<=1:
                fid='filmos:'+key(t,dt);p=pp[0];f=dict(film_id=fid,title=p['title'],release_year=dt[:4],release_date_vn=dt,country='VN',director=next((p['director'] for p in pp if p.get('director')),''),status='Release date listed',source_url=p['source_url'],updated_at=stamp)
                upsert(book,'FILMS',[f]);films[fid]=f;local_added+=1;f,reason=matching(r,films.values(),proofs)
        if f:changed[r['evidence_id']]=recovery_evidence(r,f,reason,stamp)
    # Re-evaluate only recovered rows: preserve rejected decisions and existing history.
    merged={**prior,**changed};pool=[f for f in films.values() if eligible(f,start,end)]
    snapshots=m.publish_candidates(list(merged.values()),pool,old)
    upsert(book,'REVENUE_EVIDENCE',list(changed.values()));upsert(book,'BOX_OFFICE',snapshots);latest=latest_rows(old+snapshots);upsert(book,'BOX_OFFICE_LATEST',latest)
    # Reopen BOV identity failures only if a matching missing-film title slug is now known,
    # once per URL per 7 days. Never reopen HTTP 403/429/robots/404 or foreign/disabled URLs.
    if os.getenv('BOV_ALLOWED','').lower()=='true':
        from revenue import slug_index,candidate_ids
        index=slug_index(films.values());latest_ids={r['film_id'] for r in latest};reopen=[]
        for q in read_rows(book,'BOX_OFFICE_QUEUE'):
            if q.get('status')!='review' or q.get('last_error')!='identity_unmatched':continue
            u=q.get('source_url','');k='recovery-bov:'+key(u)
            if movie_url(BOV,u)!=u or state.get(k,{}).get('next_due','')>stamp:continue
            ids=candidate_ids(u,index)
            if len(ids)!=1:continue
            fid=next(iter(ids))
            if fid in latest_ids or not eligible(films[fid],start,end):continue
            reopen.append({**q,'next_due':stamp,'priority':'MISSING'});defer(k,u,'identity_reopened',7)
            if len(reopen)>=30:break
        upsert(book,'BOX_OFFICE_QUEUE',reopen);queue_reopened=len(reopen)
    upsert(book,'REVENUE_DISCOVERY_STATE',updates)
    discrepancies=conflict_counts(merged.values(),latest)
    log('REVENUE_CONFLICT','success',f"same_date_disagreement={discrepancies['same_date_disagreement']}; different_date_difference={discrepancies['different_date_difference']}; diagnostic only")
    log('REVENUE_RECOVERY','partial' if errors or (m.enabled('DOANHTHUPHIM') and not dtp_dated) else 'success',f'range={start}-{end}; reviewed={len(candidates)}; recovered={sum(r.get('status')=='verified' for r in changed.values())}; evidence_written={len(changed)}; new_tmdb={new_films}; new_local={local_added}; tmdb_lookups={lookups}; dtp_rankings={dtp_count}; dtp_dated={dtp_dated}; bov_reopened={queue_reopened}; new_films={len(snapshots)}; latest={len(latest)}; errors={errors}',len(snapshots))
    upsert(book,'CRAWL_LOG',logs)
    for r in logs:print(r['source'],r['status'],r['message'])
    return len(snapshots)

def main():
    y=date.today().year;p=argparse.ArgumentParser();p.add_argument('--start',type=int,default=y-2);p.add_argument('--end',type=int,default=y);p.add_argument('--limit',type=int,default=20);a=p.parse_args()
    if not 1900<=a.start<=a.end<=y+1 or not 1<=a.limit<=30:p.error('invalid range or request limit')
    b=spreadsheet();init_sheet(b);run(b,a.start,a.end,limit=a.limit)
if __name__=='__main__':main()
