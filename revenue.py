"""Free public-page revenue collector, opt-in after source permission is confirmed.
No login, hidden data, paywall, worldwide revenue, or ticket-price inference.
"""
import argparse, os, re, time, uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup
from store import spreadsheet, init_sheet, read_rows, upsert
from coverage import BOV, review, insert_reviews, titles, parts, tmdb, film_record, country_vn, save_movies
from enrich import key, norm

TZ=ZoneInfo('Asia/Ho_Chi_Minh')
AGENT='FilmOS/1.3.5 (https://film.khaitringuyen.com; film metadata research)'
ARCHIVE=urljoin(BOV,'movie_category/phim-viet-nam/')
PUBLIC_SEEDS=('dia-dao-mat-troi-trong-bong-toi','chuyen-ma-gan-nha','doi-mat-duong','bau-vat-troi-cho','tai','me-min-giao-keo-voi-quy','quy-cau','hai-phuong','thien-than-ho-menh','chi-tro-ly-cua-anh','de-men-cuoc-phieu-luu-toi-xom-lay-loi','mua-lua-anh-trai-vuot-ngan-chong-gai-movie','nhan-duyen-nguoi-yeu-tien-kiep-2','lat-mat-8-vong-tay-nang','phi-phong-quy-mau-rung-thieng','pha-dam-sinh-nhat-me','thien-duong-mau')
class Blocked(RuntimeError): pass
class SourceError(RuntimeError): pass

def iso(t): return t.astimezone(timezone.utc).isoformat(timespec='seconds')
def slot(t):
    local=t.astimezone(TZ)
    return local.date().isoformat(), 'AM' if local.hour<19 else 'PM'
def movie_url(base,href):
    p=urlparse(urljoin(base,href));
    if p.scheme=='https' and p.netloc==urlparse(BOV).netloc and re.fullmatch(r'/movie/[\w%-]+/?',p.path):
        return BOV.rstrip('/')+p.path.rstrip('/')+'/'
    return ''
def links(html,base):
    soup=BeautifulSoup(html,'html.parser');return sorted({u for a in soup.select('a[href]') if (u:=movie_url(base,a['href']))})
def archive_links(html,base):
    # Movie cards in the Vietnamese category use heading links. Ignore homepage/nav widgets.
    soup=BeautifulSoup(html,'html.parser')
    found={u for a in soup.select('h1 a[href],h2 a[href],h3 a[href],h4 a[href],h5 a[href],h6 a[href]') if (u:=movie_url(base,a['href']))}
    return sorted(found) if found else links(html,base)

def slug(v):return norm(v).replace(' ','-')
def slug_index(films):
    from revenue_recovery import ALIASES
    out={}
    for f in films:
        if 'VN' not in parts(f.get('country')):continue
        y=release_year(f);ts=titles(f)
        variants=ts|{a for (ay,a),target in ALIASES.items() if ay==y and (target in ts or a in ts)}|{target for (ay,a),target in ALIASES.items() if ay==y and a in ts}
        for t in variants:
            k=slug(t)
            if k:
                out.setdefault(k,set()).add(f['film_id'])
                if y:out.setdefault(k+'-'+str(y),set()).add(f['film_id'])
    return out

def candidate_ids(u,index):return index.get(slug(urlparse(u).path.rstrip('/').rsplit('/',1)[-1]),set())

def match_verified(r,films):
    # Same catalogue, not a fuzzy-title-only match. Multi-director sets allowed.
    dt=r.get('release_date_vn',''); yr=dt[:4] if dt else r.get('source_year',''); directors={norm(x) for x in re.split(r'[;,/]',r.get('director','')) if norm(x)}
    title=norm(r.get('title','')); candidates=[]
    if not title:return None
    for f in films:
        if 'VN' not in parts(f.get('country')):continue
        ts=titles(f); fd=f.get('release_date_vn',''); fy=str(f.get('release_year','')); ds={norm(x) for x in parts(f.get('director'))}
        same_date=bool(dt and fd and dt==fd); same_dir=bool(directors and ds and directors&ds); same_year=bool(yr and fy and yr==fy)
        if dt and fd and not same_date:
            try: near=abs((datetime.fromisoformat(dt)-datetime.fromisoformat(fd)).days)<=1
            except ValueError:near=False
            if not (near and same_dir and same_year and title in ts and (r.get('archive_member') or norm(r.get('country',''))=='viet nam')):continue
        if yr and fy and not same_year and not same_date:continue
        if directors and ds and not same_dir:continue
        exact=title in ts
        # Subtitle variations only when exact VN date AND a matching director agree.
        alias=any(len(min(title,x,key=len))>=8 and (title.startswith(x+' ') or x.startswith(title+' ')) for x in ts)
        if exact and (same_date or same_dir or (same_year and r.get('archive_member') and len(title)>=8)) or alias and same_date and same_dir:candidates.append(f)
    return candidates[0] if len(candidates)==1 else None

def discover_tmdb(r,fetch=tmdb):
    dt=r.get('release_date_vn','');yr=dt[:4] or r.get('source_year','')
    if not r.get('archive_member') or not r.get('amount') or not re.fullmatch(r'(?:19|20)\d{2}',yr) or not r.get('title'):return None
    rows=fetch('search/movie',query=r['title'],year=int(yr),language='vi-VN',include_adult='false').get('results',[])
    hits=[x for x in rows if x.get('id') and norm(r['title']) in titles(x) and not x.get('adult')]
    if not 1<=len(hits)<=3:return None
    matches=[]
    for x in hits:
        d=fetch('movie/'+str(x['id']),language='vi-VN',append_to_response='credits,release_dates,videos')
        if not country_vn(d):continue
        f=film_record(d)
        # For adding a new film, insist on VN date or director, not title/year alone.
        if match_verified({**r,'archive_member':False},[f]):matches.append(d)
    return matches[0] if len(matches)==1 else None

def archive_next(html,base):
    soup=BeautifulSoup(html,'html.parser')
    for a in soup.select('a[href]'):
        label=norm(a.get_text(' ',strip=True));rel=a.get('rel',[]);cls=a.get('class',[])
        if label not in ('next','tiep theo') and 'next' not in rel and 'next' not in cls:continue
        p=urlparse(urljoin(base,a['href']))
        m=re.fullmatch(r'/movie_category/phim-viet-nam/page/([1-9]\d*)/?',p.path)
        if p.scheme=='https' and p.netloc==urlparse(BOV).netloc and m and int(m[1])<=1000:return int(m[1])
    return 1

def parse_amount(v):
    m=re.fullmatch(r'([0-9]{1,3}(?:[,.][0-9]{3})+|[0-9]+)\s*(?:₫|đ|VND)',v.strip(),re.I)
    if not m:return None
    n=int(re.sub(r'\D','',m[1]));return n if 0<n<10**13 and n not in (888888,999999,888888888,999999999) else None

def parse_page(html,url):
    soup=BeautifulSoup(html,'html.parser')
    for el in soup.select('script,style,noscript,template,[hidden],[aria-hidden="true"],input'):el.decompose()
    for el in soup.select('[style],.d-none,.hidden,.sr-only'):
        if el.attrs is None:continue
        if any(x in el.get('class',[]) for x in ('d-none','hidden','sr-only')) or re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)',el.get('style',''),re.I):el.decompose()
    lines=[' '.join(x.split()) for x in soup.stripped_strings]; amounts=[]
    for i,s in enumerate(lines):
        # Do not match daily/weekend revenue or arbitrary amounts in articles.
        label,sep,value=s.partition(':')
        if norm(label) in ('doanh so','tong doanh so','tong doanh thu'):
            v=value.strip() if sep and value.strip() else (lines[i+1] if i+1<len(lines) else '')
            n=parse_amount(v)
            if n is None and i+2<len(lines) and re.fullmatch(r'[\d,.]+',v) and lines[i+2] in ('₫','đ','VND'):n=parse_amount(v+' '+lines[i+2])
            if n is not None:amounts.append(n)
    title='';dt='';director='';country=''
    for h in soup.select('h1,h2,h3'):
        v=h.get_text(' ',strip=True);explicit=bool(re.match(r'^Doanh số phòng vé phim\s+',v,re.I));v=re.sub(r'^Doanh số phòng vé phim\s+','',v,flags=re.I);n=norm(v)
        if not v or (not explicit and re.fullmatch(r'[\d,.\s₫đ]+',v)) or n in ('details','storyline','doanh so','tong doanh so','tong doanh thu','suat chieu','so ve ban ra','ty le lap day','dang nhap','dang ky') or 'cao cap' in n or n.startswith('box office'):continue
        title=v;break
    def label(keys):
        for i,x in enumerate(lines):
            a,sep,b=x.partition(':')
            if sep and norm(a) in keys:return b.strip() or (lines[i+1] if i+1<len(lines) and ':' not in lines[i+1] else '')
        return ''
    def parse_date(v):
        for fmt in ('%d/%m/%Y','%Y-%m-%d','%d-%m-%Y','%d-%b-%Y'):
            try:return datetime.strptime(re.sub(r'\s*([/-])\s*',r'\1',v.strip()),fmt).date().isoformat()
            except ValueError:pass
        return ''
    # Explicit Vietnam release date is strongest; do not use unrelated foreign dates.
    vn_dates={parse_date(m[1]) for s in lines if (m:=re.fullmatch(r'([\d/-]+)\s*\((?:Việt Nam|Vietnam)\)',s,re.I))};vn_dates.discard('')
    dt=next(iter(vn_dates)) if len(vn_dates)==1 else ''
    if not vn_dates:dt=parse_date(label({'release date','ngay khoi chieu','ngay phat hanh'}))
    director=label({'director','dao dien'});country=label({'country','quoc gia'}); raw_year=label({'release date','ngay khoi chieu','ngay phat hanh','release year','nam phat hanh'}); source_year=raw_year if re.fullmatch(r'(?:19|20)\d{2}',raw_year) else ''
    if not title or len(title)>250:return None
    return dict(title=title,release_date_vn=dt,director=director,country=country,source_year=source_year,amount=amounts[0] if len(set(amounts))==1 else None,url=url)

def age_days(f,now):
    try:return (now.astimezone(TZ).date()-datetime.fromisoformat(f.get('release_date_vn','')).date()).days
    except ValueError:return None

def cadence(f,now):
    age=age_days(f,now)
    if age is None:return 'COLD',30*86400
    if -7<=age<=60:return 'HOT',0
    if 60<age<=90:return 'WARM',86400
    return 'COLD',30*86400

def due(q,t):
    try:return datetime.fromisoformat(q.get('next_due',''))<=t
    except (ValueError,TypeError):return True

def snap_id(fid,url,t):
    d,s=slot(t);return 'bov131:'+key(fid,url,d,s)

def release_year(f, source_date=''):
    # Prefer a valid VN release date; fall back to catalogue release year.
    for v in (source_date, f.get('release_date_vn',''), f.get('release_year','')):
        v=str(v or '')
        if re.fullmatch(r'\d{4}',v) and 1800<=int(v)<=2100:return int(v)
        try:
            y=datetime.fromisoformat(v).year
            if 1800<=y<=2100:return y
        except ValueError:pass
    return None

def valid_range(start,end):
    return start is not None and end is not None and 1800<=start<=end<=2100

def select_jobs(queue,mapping,films,hot_links,t,limit,existing,year_range=None,preferred=None,priority_missing=None):
    # A snapshot is immutable for a film/source/slot; errors use next_due backoff.
    groups={k:[] for k in ('HOT','WARM','MISSING','COLD')}
    for u,q in queue.items():
        m=mapping.get(u,{});fid=m.get('film_id');f=films.get(fid,{})
        if q.get('status') in ('disabled','foreign','alias') or m.get('status')=='disabled' or (not due(q,t) and not ((q.get('status')=='review' and q.get('last_error')=='unmatched_or_no_public_total') or (q.get('status')=='retry' and q.get('last_error') in ('HTTP 301; stopped, no bypass','HTTP 302; stopped, no bypass','HTTP 307; stopped, no bypass','HTTP 308; stopped, no bypass')))):continue
        if fid and snap_id(fid,u,t) in existing:continue
        if year_range and m.get('status') in ('verified','manual_approved') and fid in films:
            y=release_year(f,m.get('release_date_vn',''))
            if y is not None and not year_range[0]<=y<=year_range[1]:continue
        g=cadence(f,t)[0] if fid else 'MISSING'
        if u in hot_links:g='HOT'
        groups[g].append((q.get('last_attempt',''),u))
    for g in groups:groups[g].sort(key=lambda x:(x[1] not in (priority_missing or set()),x[1] not in (preferred or set()),x[0],x[1]))
    # Reserve capacity for history even on busy days; unused capacity redistributed.
    quotas={'HOT':max(1,limit//2),'WARM':limit//8,'MISSING':limit//4,'COLD':limit//8}
    out=[]
    for g in groups:out.extend(u for _,u in groups[g][:quotas[g]])
    for g in groups:
        for _,u in groups[g][quotas[g]:]:
            if len(out)>=limit:break
            out.append(u)
    return out[:limit]

class PublicFetcher:
    def __init__(self):
        self.s=requests.Session();self.s.headers.update({'User-Agent':AGENT});self.count=0;self.last=0
        robot=RobotFileParser(urljoin(BOV,'robots.txt'));r=self.s.get(robot.url,timeout=20,allow_redirects=False)
        if r.status_code!=200 or 'html' in r.headers.get('Content-Type','').lower() or r.text.lstrip().startswith('<'):raise Blocked('robots unavailable; no crawl')
        robot.parse(r.text.splitlines());self.robot=robot;self.delay=max(3,robot.crawl_delay(AGENT) or 0)
        rr=robot.request_rate(AGENT)
        if rr and rr.requests:self.delay=max(self.delay,rr.seconds/rr.requests)
    def __call__(self,url):
        self.last_url=url; self.redirects=0
        origin=urlparse(BOV).netloc
        current=url; seen={url}; attempt=0
        original_path=urlparse(url).path
        def permitted_redirect(target):
            p=urlparse(target)
            if p.scheme!='https' or p.netloc!=origin or p.params or p.query or p.fragment:return False
            if movie_url(BOV,url):return movie_url(BOV,target)==target or movie_url(BOV,target)==target+'/'
            if original_path.startswith('/movie_category/phim-viet-nam/'):
                return bool(re.fullmatch(r'/movie_category/phim-viet-nam/(?:page/[1-9]\d*/?)?',p.path))
            return p.path in ('','/')
        while True:
            p=urlparse(current)
            if p.scheme!='https' or p.netloc!=origin:raise SourceError('non_public_redirect')
            if not self.robot.can_fetch(AGENT,current):raise SourceError('robots disallows URL')
            if self.count>=100:raise Blocked('request budget reached')
            time.sleep(max(0,self.delay-(time.monotonic()-self.last)));self.count+=1;self.last=time.monotonic()
            try:r=self.s.get(current,timeout=25,allow_redirects=False)
            except requests.RequestException:
                if attempt==0:attempt+=1;continue
                raise
            if r.status_code in (401,403,429,451):raise Blocked('HTTP '+str(r.status_code)+'; stopped, no bypass')
            if r.status_code in (301,302,303,307,308):
                location=r.headers.get('Location','');target=urljoin(current,location)
                if not location or self.redirects>=3 or target in seen or not permitted_redirect(target):raise SourceError('redirect_unresolved')
                if not self.robot.can_fetch(AGENT,target):raise SourceError('robots disallows redirect')
                self.redirects+=1;seen.add(target);current=target;attempt=0;continue
            if r.status_code>=500 and attempt==0:attempt+=1;time.sleep(5);continue
            if r.status_code!=200:raise SourceError('HTTP '+str(r.status_code))
            if 'html' not in r.headers.get('Content-Type','').lower():raise SourceError('not HTML')
            self.last_url=current
            if isinstance(r.content,bytes):
                try:return r.content.decode('utf-8-sig')
                except UnicodeDecodeError:raise SourceError('invalid UTF-8 HTML')
            return r.text

def latest_rows(rows):
    latest={}
    for r in rows:
        try:n=int(r.get('revenue_vnd',''))
        except (ValueError,TypeError):continue
        if n<0 or r.get('scope')!='VN' or r.get('revenue_period')!='total' or not r.get('as_of') or not r.get('source_url','').startswith(('https://','http://')):continue
        fid=r.get('film_id');old=latest.get(fid)
        if fid and (not old or (r['as_of'],r.get('captured_at',''))>(old['as_of'],old.get('captured_at',''))):latest[fid]=r
    return list(latest.values())

def run(book,historical=False,fetch=None,t=None,year_range=None,strict_total=False,smart=False,live_fallback=False):
    if year_range is not None and (not historical or not valid_range(*year_range)):
        raise ValueError('Invalid historical release year range')
    outside=0; unknown_year=0
    fixed=t is not None;t=t or datetime.now(timezone.utc);stamp=iso(t);day,which=slot(t)
    fetch=fetch or PublicFetcher();films={f['film_id']:f for f in read_rows(book,'FILMS')};old=read_rows(book,'BOX_OFFICE');ids={r['snapshot_id'] for r in old};queue={r['source_url']:r for r in read_rows(book,'BOX_OFFICE_QUEUE') if movie_url(BOV,r['source_url'])==r['source_url']};mapping={r['source_url']:r for r in read_rows(book,'BOX_OFFICE_MAPPING') if movie_url(BOV,r['source_url'])==r['source_url']};state={r['state_id']:r for r in read_rows(book,'BOX_OFFICE_STATE')};changes={};pending=[];out=[];maps=[];hot=set();errors=0;status='success';pages=0
    if smart:
        from revenue_lifecycle import historical_eligible, latest_by_id, control_index, live_due, SHEET
        lifecycle_latest=latest_by_id(old); controls=control_index(read_rows(book,SHEET))
        def lifecycle_due(f):
            fid=f['film_id'];c=controls.get(fid,{})
            return historical_eligible(f,lifecycle_latest.get(fid),c,t) or (live_fallback and live_due(f,old,c,t))
    def add(u):
        if u and u not in queue:queue[u]=changes[u]=dict(queue_id='bov:'+key(u),source_url=u,discovered_at=stamp,status='pending',attempts='0',priority='MISSING')
    index=slug_index(films.values()); archive_members=set(); discovered=0; foreign=0; no_total=0; unmatched=0; repeats=0; reverse_attempts=0; reverse_added=0; attempted=0; redirects=0; aliases=0
    for u in mapping:add(u)
    # Preserve old URLs as candidates, but require validation before mapping.
    for r in old:add(movie_url(BOV,r.get('source_url','')))
    add(urljoin(BOV,'movie/sieu-lua-gap-sieu-lay/'))
    seed_urls={urljoin(BOV,'movie/'+seed+'/') for seed in PUBLIC_SEEDS}
    for u in sorted(seed_urls):add(u)
    # Direct title-slug candidates are discovery only, verified after fetch. Rotate by absence in queue.
    known_ids={r.get('film_id') for r in latest_rows(old)}
    missing=[f for f in films.values() if f.get('film_id') not in known_ids and f.get('release_date_vn') and 'VN' in parts(f.get('country')) and (not year_range or (release_year(f) is not None and year_range[0]<=release_year(f)<=year_range[1]))]
    missing.sort(key=lambda f:(str(f.get('release_year','')),str(f.get('film_id',''))),reverse=True)
    for f in missing:
        k=slug(f.get('title',''));u=movie_url(BOV,'/movie/'+k+'/') if k else ''
        if not u or u in queue or len(candidate_ids(u,index))!=1:continue
        add(u);discovered+=1
        if discovered>= (20 if historical else 8):break
    try:
        try: page=max(1,min(1000,int(state.get('bov_archive',{}).get('next_page',1))))
        except ValueError:page=1
        # Homepage links prioritize recent films; amounts on homepage are NOT total gross.
        home=fetch(BOV);hot={u for u in links(home,BOV) if u in mapping or candidate_ids(u,index)};
        for u in hot:add(u)
        # Always discover first archive page; persist separate progress across runs.
        first=fetch(ARCHIVE);first_links=archive_links(first,ARCHIVE)
        if not first_links:raise SourceError('archive no movie links')
        for u in first_links:add(u)
        archive_members.update(first_links); fingerprints=set()
        for _ in range(4 if historical else 2):
            url=ARCHIVE+(f'page/{page}/' if page>1 else '')
            html=first if page==1 else fetch(url);found=archive_links(html,url)
            if not found:raise SourceError('archive parser no movie links')
            signature=tuple(found)
            if signature in fingerprints:
                repeats+=1
                nxt=archive_next(html,url)
                if nxt==page:nxt=1
                upsert(book,'BOX_OFFICE_STATE',[dict(state_id='bov_archive',next_page=str(nxt),updated_at=stamp)])
                break
            fingerprints.add(signature);archive_members.update(found)
            for u in found:add(u)
            nextpage=archive_next(html,url);pages+=1
            if nextpage==page:nextpage=1;repeats+=1
            upsert(book,'BOX_OFFICE_QUEUE',list(changes.values()));changes.clear()
            upsert(book,'BOX_OFFICE_STATE',[dict(state_id='bov_archive',next_page=str(nextpage),updated_at=stamp)])
            page=nextpage
            if page==1:break
        preferred={u for u in queue if candidate_ids(u,index) or u in archive_members or u in seed_urls}
        priority_missing={u for u in queue if any(fid not in known_ids and (release_year(films.get(fid,{})) or 0)>=t.astimezone(TZ).year-2 for fid in candidate_ids(u,index))}
        eligible_queue=queue
        if smart:
            def eligible_url(u):
                m=mapping.get(u,{})
                if m.get('status') in ('verified','manual_approved') and m.get('film_id') in films:
                    fid=m['film_id']
                else:
                    matches=candidate_ids(u,index)
                    if len(matches)!=1:return True # unknown pages remain discovery candidates
                    fid=next(iter(matches))
                    if fid not in films:return True
                return lifecycle_due(films[fid])
            eligible_queue={u:q for u,q in queue.items() if due(q,t) and eligible_url(u)}
            print(f'LIFECYCLE_BACKFILL_150 eligible={len(eligible_queue)}; deferred={len(queue)-len(eligible_queue)}')
        jobs=select_jobs(eligible_queue,mapping,films,hot if not smart else set(),t,70 if historical else 48,ids,year_range,preferred,priority_missing)
        for u in jobs:
            if queue[u].get('status')=='alias' or (mapping.get(u,{}).get('film_id') and snap_id(mapping[u]['film_id'],u,t) in ids):continue
            attempted+=1
            q=queue[u].copy();q['last_attempt']=stamp;q['attempts']=str(int(q.get('attempts') or '0')+1)
            try:
                body=fetch(u)
                if isinstance(fetch,PublicFetcher):
                    redirects+=fetch.redirects
                    canonical=movie_url(BOV,fetch.last_url)
                    if canonical and canonical!=u and u not in mapping:
                        add(canonical)
                        alias_q={**q,'status':'alias','priority':'COLD','next_due':iso(t+timedelta(days=90)),'last_error':'canonical_redirect'}
                        queue[u]=changes[u]=alias_q;aliases+=1
                        if u in archive_members:archive_members.add(canonical)
                        if u in hot:hot.add(canonical)
                        u=canonical;q=queue[u].copy();q['last_attempt']=stamp;q['attempts']=str(int(q.get('attempts') or '0')+1)
                        if q.get('status') in ('disabled','foreign','alias') or mapping.get(u,{}).get('status')=='disabled' or (mapping.get(u,{}).get('film_id') and snap_id(mapping[u]['film_id'],u,t) in ids):continue
                r=parse_page(body,u)
                if not r:raise RuntimeError('film parser mismatch')
                m=mapping.get(u,{});r['archive_member']=u in archive_members;f=match_verified(r,list(films.values()))
                # Explicitly approved manual mapping may resolve aliases; never ignore conflicting date/director.
                if m.get('status')=='manual_approved' and m.get('film_id') in films:
                    candidate=films[m['film_id']];dt=r['release_date_vn'];d=norm(r['director']);cd={norm(x) for x in parts(candidate.get('director'))}
                    if 'VN' in parts(candidate.get('country')) and not (dt and candidate.get('release_date_vn') and dt!=candidate['release_date_vn']) and not (dt and candidate.get('release_year') and dt[:4]!=candidate['release_year']) and not (d and cd and d not in cd):f=candidate
                if not f and not m.get('film_id') and u in archive_members and reverse_attempts<5 and os.getenv('TMDB_ALLOWED','').lower()=='true' and os.getenv('TMDB_TOKEN') and r.get('amount') and (not year_range or (r.get('release_date_vn','')[:4] or r.get('source_year','')).isdigit() and year_range[0]<=int(r.get('release_date_vn','')[:4] or r.get('source_year',''))<=year_range[1]):
                    reverse_attempts+=1
                    d=discover_tmdb(r)
                    if d and 'tmdb:'+str(d['id']) not in films:
                        save_movies(book,[(d,None)],films);reverse_added+=1
                        index=slug_index(films.values());f=match_verified(r,list(films.values()))
                if m.get('film_id') and (not f or m['film_id']!=f['film_id']):f=None
                if not f:
                    country=norm(r.get('country',''))
                    # Only explicit known foreign country AND no VN title candidate: never infer from an unknown title.
                    if country in {'usa','united states','my','han quoc','south korea','japan','nhat ban','china','trung quoc','thailand','thai lan','india','an do','united kingdom','anh','france','phap'} and not candidate_ids(u,index) and not any(norm(r['title']) in titles(x) for x in films.values()):
                        foreign+=1;q.update(status='foreign',priority='COLD',next_due=iso(t+timedelta(days=90)),last_error='explicit_non_vn_country');continue
                    unmatched+=1
                    pending.append(review('BOV131',r['title'],u,'Uncertain film identity; verify title/date/director or approve mapping',director=r['director'],dt=r['release_date_vn']));q.update(status='review',priority='MISSING',next_due=iso(t+timedelta(days=2)),last_error='identity_unmatched');continue
                fid=f['film_id'];mid='bov:'+key(u)
                # prevent two different BOV pages silently being assigned to the same film
                if any(x!=u and a.get('film_id')==fid and a.get('status') in ('verified','manual_approved') for x,a in mapping.items()):
                    pending.append(review('BOV131',r['title'],u,'Multiple BOV URLs for same film; review rerelease/duplicate',director=r['director'],dt=r['release_date_vn']));q.update(status='review',priority='MISSING',next_due=iso(t+timedelta(days=7)),last_error='duplicate_mapping');continue
                record=dict(mapping_id=mid,film_id=fid,source_url=u,status='manual_approved' if m.get('status')=='manual_approved' else 'verified',title=r['title'],release_date_vn=r['release_date_vn'],director=r['director'],checked_at=stamp);maps.append(record);mapping[u]=record
                if year_range:
                    y=release_year(f,r['release_date_vn'])
                    if y is None:
                        unknown_year+=1
                        q.update(status='review',priority='MISSING',next_due=iso(t+timedelta(days=7)),last_error='unknown_release_year')
                        pending.append(review('BOV131',r['title'],u,'Unknown release year; no snapshot for filtered backfill',director=r['director'],dt=r['release_date_vn']))
                        continue
                    if not year_range[0]<=y<=year_range[1]:
                        outside+=1
                        # Retain mapping for a different range or unfiltered scheduled sync.
                        # Do not mark the URL as successfully collected or delay its next_due.
                        continue
                if smart and not lifecycle_due(f):
                    q.update(status='ok',priority='COLD',next_due=iso(t+timedelta(days=30)),last_error='lifecycle_deferred');continue
                if strict_total:
                    from bov_live import explicit_total, trusted_new
                    r['amount']=explicit_total(body)
                    # Never supersede a confirmed new-BOV lifetime observation with a legacy one.
                    if any(x.get('film_id')==fid and trusted_new(x) for x in old):
                        q.update(status='ok',priority='COLD',next_due=iso(t+timedelta(days=30)),last_error='new_bov_preferred');continue
                if r['amount'] is None:
                    no_total+=1
                    pending.append(review('BOV131',r['title'],u,'Missing public total; verify before accepting',director=r['director'],dt=r['release_date_vn']))
                    q.update(status='review',priority='MISSING',next_due=iso(t+timedelta(days=7)),last_error='no_public_total');continue
                sid=snap_id(fid,u,t)
                if strict_total:
                    prior=[x for x in old if x.get('film_id')==fid and x.get('source_url')==u and str(x.get('snapshot_id','')).startswith(('bov149hist:','bov149v1:')) and str(x.get('revenue_vnd','')).isdigit() and x.get('scope')=='VN' and x.get('revenue_period')=='total']
                    prev=max(prior,key=lambda x:(x.get('as_of',''),x.get('captured_at','')),default=None)
                    if prev and r['amount']<int(prev['revenue_vnd']):
                        pending.append(review('BOV149',r['title'],u,'Lifetime decrease; manual review required',director=r['director'],dt=r['release_date_vn']))
                        q.update(status='review',priority='WARM',next_due=iso(t+timedelta(days=2)),last_error='lifetime_decrease');continue
                    sid='bov149hist:'+key(fid,u,day,which,r['amount'])
                if sid not in ids:out.append(dict(snapshot_id=sid,film_id=fid,as_of=day,revenue_period='total',revenue_vnd=str(r['amount']),scope='VN',source_url=u,captured_at=iso(t if fixed else datetime.now(timezone.utc))));ids.add(sid)
                group,seconds=cadence(f,t)
                if u in hot:group,seconds='HOT',0
                # HOT is eligible next slot, including unchanged revenue; slot ID deduplicates retries.
                q.update(status='ok',priority=group,next_due=iso(t+timedelta(seconds=seconds)),last_error='none')
            except Blocked as e:
                q.update(status='retry',next_due=iso(t+timedelta(hours=12)),last_error=str(e));status='partial';errors+=1;break
            except SourceError as e:
                if str(e) in ('redirect_unresolved','robots disallows redirect','robots disallows URL','non_public_redirect'):
                    q.update(status='review',next_due=iso(t+timedelta(days=7)),last_error=str(e));errors+=1;continue
                if str(e)=='HTTP 404':q.update(status='review',next_due=iso(t+timedelta(days=30)),last_error='public_page_not_found');continue
                q.update(status='retry',next_due=iso(t+timedelta(hours=12)),last_error=str(e));errors+=1
            except Exception as e:
                if type(e).__module__.startswith('gspread'):raise
                q.update(status='retry',next_due=iso(t+timedelta(hours=min(72,2**min(6,int(q['attempts']))))),last_error=type(e).__name__);errors+=1
            finally:queue[u]=changes[u]=q
    except Blocked as e:status='partial';errors+=1;print('BOV stopped:',str(e))
    except (SourceError,requests.RequestException) as e:status='partial';errors+=1;print('BOV discovery failed:',type(e).__name__)
    # Commit immutable observations before marking queue complete; next run can safely retry.
    upsert(book,'BOX_OFFICE_MAPPING',maps);upsert(book,'BOX_OFFICE',out);upsert(book,'BOX_OFFICE_QUEUE',list(changes.values()));insert_reviews(book,pending)
    latest=latest_rows(old+out);upsert(book,'BOX_OFFICE_LATEST',latest)
    if errors:status='partial' if out or pages else 'failed'
    matched={r['film_id'] for r in latest if r['film_id'] in films}
    eligible={fid for fid,f in films.items() if not year_range or (release_year(f) is not None and year_range[0]<=release_year(f)<=year_range[1])}
    theatrical={fid for fid in eligible if films[fid].get('release_date_vn')}
    scope=f'{year_range[0]}-{year_range[1]}' if year_range else 'all'
    return len(out),status,f'range={scope}; outside={outside}; unknown_year={unknown_year}; coverage={len(matched&eligible)}/{len(eligible)}; VN_date_coverage={len(matched&theatrical)}/{len(theatrical)}; slot={day} {which}; archive_pages={pages}; snapshots={len(out)}; slug_candidates={discovered}; reverse_added={reverse_added}; foreign={foreign}; unmatched={unmatched}; no_total={no_total}; repeated_pages={repeats}; attempted={attempted}; redirects={redirects}; aliases={aliases}; mapped={len(mapping)}; queue={len(queue)}; review={len(pending)}; errors={errors}; latest={len(latest)}; as_of=observation date, not source timestamp'

def main():
    p=argparse.ArgumentParser();p.add_argument('--historical',action='store_true');p.add_argument('--smart',action='store_true');p.add_argument('--live-fallback',action='store_true');p.add_argument('--start',type=int);p.add_argument('--end',type=int);a=p.parse_args()
    if a.live_fallback and not a.smart:p.error('--live-fallback requires --smart')
    yr=None
    if a.start is not None or a.end is not None:
        if not a.historical or not valid_range(a.start,a.end):p.error('--start and --end require --historical and an ordered range 1800–2100')
        yr=(a.start,a.end)
    b=spreadsheet();init_sheet(b);start=iso(datetime.now(timezone.utc));n=0
    if os.getenv('BOV_ALLOWED','').lower()!='true':status='skipped';msg='BOV_ALLOWED not true; no public-page crawl'
    else:
        try:n,status,msg=run(b,a.historical,year_range=yr,strict_total=True,smart=a.smart,live_fallback=a.live_fallback)
        except (Blocked,requests.RequestException) as e:status='failed';msg=type(e).__name__+'; check robots/network'
    upsert(b,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=start,finished_at=iso(datetime.now(timezone.utc)),source='BOV_REVENUE_144',status=status,rows_written=str(n),message=msg)])
    print(status,n,msg)
    if status in ('failed','partial'):print('::warning::Revenue source incomplete; see CRAWL_LOG')
if __name__=='__main__':main()
