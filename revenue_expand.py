"""FilmOS v1.5.3: bounded missing-revenue expansion.
Publicly sourced candidates only; SOURCE_IMPORT is the approval boundary.
No search-result scraping, no paywall/login, no overwrites of revenue.
"""
import argparse, csv, os, re, uuid
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib.parse import urlparse, urljoin, urlencode
from zoneinfo import ZoneInfo
import multi_revenue as m
import press_expansion as p
from film_identity import norm
from enrich import key
from revenue import latest_rows
from store import spreadsheet, init_sheet, read_rows, upsert

SEED=Path(__file__).with_name('historical_press_153.tsv')
TARGETS=Path(__file__).with_name('cine_targets_153.tsv')
EXTRA_HOSTS={'thegioidienanh.vn','znews.vn','docnhanh.vn','cuoi.tuoitre.vn'}

def source_ok(url):
    if p.trusted(url): return True
    try:
        u=urlparse(url)
        return u.scheme=='https' and u.netloc in EXTRA_HOSTS and bool(u.path.strip('/')) and not u.query and not u.fragment
    except (ValueError,TypeError): return False

def load_tsv(path):
    with Path(path).open(encoding='utf-8',newline='') as f: return list(csv.DictReader(f,delimiter='\t'))

def seed_rows(films,known,start,end,today,seed=SEED):
    by={f['film_id']:f for f in films}; out=[]
    for r in load_tsv(seed):
        f=by.get(r['film_id']); day=r['as_of']; amount=r['value']
        if not f or not p.eligible(f,start,end,known) or str(f['release_year'])!=r['release_year']:continue
        if norm(r['title']) not in {norm(f.get('title')),norm(f.get('original_title'))}:continue
        rd=f.get('release_date_vn') or ''
        if not p.iso(day) or day>today or (rd and (not p.iso(rd) or day<rd)):continue
        if not source_ok(r['source_url']) or not re.fullmatch(r'[0-9]{1,13}',amount) or not 0<int(amount)<10**13:continue
        row=p.make(f,amount,day,r['source_url'],r['note']);row['import_id']='press153:'+key(f['film_id'],r['source_url'],day);out.append(row)
    return out

def select_pending(candidates,imports,known):
    ids={r.get('import_id') for r in imports}; keys={(r.get('film_id'),r.get('source_url'),r.get('as_of')) for r in imports}
    waiting={r.get('film_id') for r in imports if r.get('kind')=='revenue' and r.get('approval') in ('pending','approved')}
    out=[]
    for r in candidates:
        fid=r['film_id']; k=(fid,r['source_url'],r['as_of'])
        if fid in known or fid in waiting or r['import_id'] in ids or k in keys:continue
        out.append(r); waiting.add(fid); ids.add(r['import_id']); keys.add(k)
    return out

def legacy_cine(html,url,today):
    """Old public template observed on Live: Phat Truc Tiep. Explicit VN/USD/all releases required.
    Never interpret global, weekly or daily gross as total. Retains source FX and date.
    """
    s=m.soup_of(html); full=norm(s.get_text(' ',strip=True))
    if 'don vi tien te usd' not in full or 'doanh thu bao gom tat ca cac lan phat hanh' not in full:return []
    title=year=rd=''; hits=set()
    for a in s.select('a[href]'):
        h=re.fullmatch(r'(.+)\s*\(((?:19|20)\d{2})\)',a.get_text(' ',strip=True))
        if h and urlparse(url).path.rsplit('/',1)[-1]==urlparse(urljoin(url,a['href'])).path.rsplit('/',1)[-1]:hits.add((h[1].strip(),h[2]))
    if len(hits)!=1:return []
    title,year=next(iter(hits)); lines=list(s.stripped_strings)
    dates={m.parse_date(lines[i+1]) for i,v in enumerate(lines[:-1]) if norm(v)=='ngay khoi chieu tai viet nam'}-{''}
    if len(dates)!=1:return []
    rd=next(iter(dates)); out=[]
    for table in s.select('table'):
        rows=[[c.get_text(' ',strip=True) for c in tr.find_all(['th','td'],recursive=False)] for tr in table.select('tr')]
        for i,h in enumerate(rows):
            if [norm(x) for x in h]!=['cap nhat','noi dia','viet nam','tong','tuan','ty gia']:continue
            for r in rows[i+1:]:
                if len(r)!=6:continue
                day=m.parse_date(r[0]); amount=re.fullmatch(r'(.+?)(?:\s+-?\s*\d+(?:[.,]\d+)?\s*%)?',r[2]);usd=m.usd_amount(amount[1]) if amount else None;fx=m.fx_amount(r[5])
                if not day or not rd<=day<=today or not usd or not fx:continue
                n=int((usd*fx).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
                if 0<n<10**13:out.append(dict(title=title,release_year=year,release_date_vn=rd,as_of=day,revenue_vnd=str(n),original_value=amount[1],currency='USD',fx=str(fx),source_url=url,source='CINEMATONE',method='legacy dated VN cumulative; rounded USD × source FX'))
    if not out:return []
    last=max(r['as_of'] for r in out); latest=[r for r in out if r['as_of']==last]
    return latest[:1] if len({r['revenue_vnd'] for r in latest})==1 else []

def cine_candidate(html,url,film,films,today):
    # New-template parser first; old-template fallback. Explicit same VN theatrical date and unique identity.
    got=m.parse_cine(html,url) or legacy_cine(html,url,today)
    if len(got)!=1:return None
    r=got[0]; matched=m.match(r,films); rd=film.get('release_date_vn','')
    # Compact matching only with exact year, VN theatrical date and unique identity.
    # Handles hashtags/spacing such as Live - #pháttrựctiếp vs Live: Phát Trực Tiếp.
    if not matched:
        compact=lambda v:norm(v).replace(' ','')
        name=compact(r['title'])
        same=[f for f in films if name and name in {compact(f.get('title')),compact(f.get('original_title'))} and p.eligible(f,1900,2100,set()) and str(f.get('release_year'))==str(r['release_year']) and f.get('release_date_vn')==r['release_date_vn']]
        matched=same[0] if len(same)==1 else None
    if not matched or matched['film_id']!=film['film_id'] or not p.iso(rd) or rd!=r['release_date_vn'] or not rd<=r['as_of']<=today:return None
    row=p.make(film,r['revenue_vnd'],r['as_of'],url,'Cinematone dated VN cumulative estimate; USD '+r['original_value']+' × FX '+r['fx']+'; confirm before approval; NOT final')
    row['import_id']='cine153:'+key(film['film_id'],url,r['as_of']);return row

def missing_queue(films,metadata,known,imports,start,end,today):
    meta={r['film_id']:r for r in metadata}; waiting={r.get('film_id') for r in imports if r.get('kind')=='revenue' and r.get('approval') in ('pending','approved')}
    out=[]
    for f in films:
        fid=f.get('film_id'); rd=f.get('release_date_vn',''); y=f.get('release_year','')
        if not p.eligible(f,start,end,known) or fid in waiting or not p.iso(rd) or rd>today:continue
        x=meta.get(fid,{}); rt=str(x.get('runtime_minutes','')); kind=str(x.get('vn_release_type','')); hint=norm(x.get('format_hint',''))
        # Use release metadata as a priority signal, not proof of theatrical release.
        if rt.isdigit() and int(rt)<60:continue
        if any(t in hint for t in ('short','phim ngan','tv series')):continue
        priority=0 if rt.isdigit() and int(rt)>=60 and kind in ('2','3','theatrical','Theatrical','Theatrical (limited)') else 1
        out.append(dict(film_id=fid,title=f['title'],year=int(y),release_date_vn=rd,priority=priority,search_url='https://www.google.com/search?'+urlencode({'q':f'"{f["title"]}" {y} doanh thu phòng vé Việt Nam'})))
    return sorted(out,key=lambda x:(x['priority'],-x['year'],x['title'],x['film_id']))

def url_key(url):
    p=urlparse(url)
    return p.netloc.lower().removeprefix('www.')+p.path

def recent_source_stop(logs,t):
    # Respect earlier source-wide stop from the existing crawler, too.
    for row in logs:
        if not row.get('source','').startswith('CINEMATONE_STOP'):continue
        try: when=datetime.fromisoformat(row.get('finished_at',''))
        except (ValueError,TypeError):continue
        if when.tzinfo is not None and timedelta(0)<=t-when<timedelta(days=1):return True
    return False

def run(book,start,end,limit=8,fetch=None,clock=None,seed=SEED,targets=TARGETS):
    t=clock or datetime.now(timezone.utc); stamp=t.isoformat(timespec='seconds'); today=t.astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).date().isoformat()
    films=read_rows(book,'FILMS'); old=read_rows(book,'BOX_OFFICE'); known={r['film_id'] for r in latest_rows(old)}; imports=read_rows(book,'SOURCE_IMPORT')
    by={f['film_id']:f for f in films}; stats=Counter(); states=read_rows(book,'REVENUE_DISCOVERY_STATE'); by_url={}
    for r in states:
        if r.get('url') and r.get('next_due','')>by_url.get(url_key(r['url']),{}).get('next_due',''):by_url[url_key(r['url'])]=r
    seeds=seed_rows(films,known,start,end,today,seed); stats['seed_candidates']=len(seeds)
    # Prioritize source-dated rows where possible; no retry before cooldown.
    pending=select_pending(seeds,imports,known);stats['press_pending']=len(pending)
    waiting={r.get('film_id') for r in imports+pending if r.get('kind')=='revenue' and r.get('approval') in ('pending','approved')}
    updates=[]; enabled=fetch is not None or m.enabled('CINEMATONE'); status='success'
    if enabled and limit:
        get=fetch or m.Fetcher('CINEMATONE',limit=2*limit+4)
        targets_list=load_tsv(targets); targets_list.sort(key=lambda r:(by_url.get(url_key(r['url']),{}).get('updated_at',''),r['film_id']))
        host_state=next((r for r in states if r.get('state_id')=='cine-expand153:stop'),{})
        if host_state.get('next_due','')>stamp or recent_source_stop(read_rows(book,'CRAWL_LOG'),t):stats['source_cooldown']+=1;targets_list=[];status='partial'
        for r in targets_list:
            fid=r['film_id']; u=r['url'];f=by.get(fid)
            if not f or not p.eligible(f,start,end,known) or fid in waiting:stats['skip_covered_or_pending']+=1;continue
            if not m.valid_url('CINEMATONE',u) or not re.fullmatch(r'/movies/profit/[\w%-]+\.htm',urlparse(u).path):continue
            if by_url.get(url_key(u),{}).get('next_due','')>stamp:stats['cooldown']+=1;continue
            if stats['attempted']>=limit:stats['budget_remaining']+=1;continue
            stats['attempted']+=1
            try:
                candidate=cine_candidate(get(u),u,f,films,today); result='pending' if candidate else 'no_vn_table_or_identity'
                if candidate:
                    new=select_pending([candidate],imports+pending,known);pending.extend(new);stats['cine_pending']+=len(new)
                    if new:waiting.add(fid)
            except m.SourceStop as e:
                status='partial';stats['blocked']+=1;result=str(e)
                updates.append(dict(state_id='cine-expand153:stop',url='',updated_at=stamp,next_due=(t+timedelta(days=7)).isoformat(timespec='seconds'),result=result));
                updates.append(dict(state_id='cine-url:'+key(u),url=u,updated_at=stamp,next_due=(t+timedelta(days=7)).isoformat(timespec='seconds'),result=result));break
            except m.PageError as e:stats['errors']+=1;status='partial';result=str(e)
            updates.append(dict(state_id='cine-url:'+key(u),url=u,updated_at=stamp,next_due=(t+timedelta(days=7)).isoformat(timespec='seconds'),result=result))
    else:stats['cine_disabled' if not enabled else 'cine_deferred']+=1
    if pending:upsert(book,'SOURCE_IMPORT',pending)
    if updates:upsert(book,'REVENUE_DISCOVERY_STATE',updates)
    queue=missing_queue(films,read_rows(book,'FILM_METADATA'),known,imports+pending,start,end,today)
    stats['missing_research_queue']=len(queue);stats['latest']=len(known);stats['target_remaining']=max(0,300-len(known));stats['pending']=len(pending)
    msg='; '.join(f'{k}={v}' for k,v in sorted(stats.items()))+'; pending only; no automatic revenue writes'
    upsert(book,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=stamp,finished_at=m.now(),source='REVENUE_EXPAND_153',status=status,rows_written=str(len(pending)),message=msg)])
    print('REVENUE_EXPAND_153',status,msg,flush=True)
    if path:=os.getenv('GITHUB_STEP_SUMMARY'):
        with open(path,'a',encoding='utf-8') as fp:
            fp.write('\n### FilmOS: Revenue expansion (review only)\n\n'+msg+'\n\n| Film | Year | Search manually |\n|---|---:|---|\n')
            for r in queue[:100]:
                title=re.sub(r'[\r\n|<>\[\]`\\]',' ',r['title'])[:150]
                fp.write(f'| {title} | {r["year"]} | [Search]({r["search_url"]}) |\n')
    return pending,stats

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--start',type=int,default=2013);parser.add_argument('--end',type=int,default=date.today().year);parser.add_argument('--limit',type=int,default=8);a=parser.parse_args()
    if not 1900<=a.start<=a.end<=date.today().year+1 or not 0<=a.limit<=12:parser.error('invalid range or limit (0–12)')
    b=spreadsheet();init_sheet(b);run(b,a.start,a.end,a.limit)
