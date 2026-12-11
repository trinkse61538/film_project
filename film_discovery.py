"""Opt-in public film discovery. No hidden APIs, no revenue inference, no fuzzy merge."""
import argparse, os, re, uuid
import requests
from datetime import date, datetime, timezone, timedelta
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo
from store import spreadsheet, init_sheet, read_rows, upsert
from enrich import key
from film_identity import norm, names, tmdb_id
from crawl import tmdb, film_record
from coverage import save_movies
import upcoming_intelligence as upcoming
import calendar_expansion as calendar
from multi_revenue import Fetcher, SourceStop, PageError, soup_of, HOSTS

MOVE='https://moveek.com'; CINE='https://cinematone.info'; GAL='https://www.galaxycine.vn'
# Public detail URL independently located; no embedded film facts or guessed URLs.
GALAXY_SEEDS=[GAL+'/dat-ve/bong-ma-nha-hat/']
FLAGS={'MOVEEK':'MOVEEK_ALLOWED','CINEMATONE':'CINEMATONE_ALLOWED','GALAXY':'GALAXY_DISCOVERY_ALLOWED'}

def stamp():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def enabled(s):return os.getenv(FLAGS[s],'').lower()=='true'
def parse_date(text):
    s=text.strip();m=re.fullmatch(r'(\d{1,2})\s+tháng\s+(\d{1,2}),?\s+(\d{4})',s,re.I)
    if m:s=f'{m[1]}/{m[2]}/{m[3]}'
    for fmt in ('%d/%m/%Y','%d.%m.%Y','%d-%m-%Y','%Y-%m-%d'):
        try:return datetime.strptime(s,fmt).date().isoformat()
        except ValueError:pass
    return ''
def detail_url(source,u):
    p=urlparse(u)
    if p.scheme!='https' or p.netloc not in {'MOVEEK':{'moveek.com','www.moveek.com'},'CINEMATONE':{'cinematone.info','www.cinematone.info'},'GALAXY':{'galaxycine.vn','www.galaxycine.vn'}}[source] or p.query or p.fragment:return False
    return bool(re.fullmatch({'MOVEEK':r'/phim/[a-z0-9-]+/?','CINEMATONE':r'/movies/[\w%-]+\.htm','GALAXY':r'/dat-ve/[a-z0-9-]+/?'}[source],p.path))
def list_links(source,html,url,year):
    s=soup_of(html);out={}
    if source=='MOVEEK':
        out=upcoming.annual_links(s,url,year,detail_url)
        if not out:raise PageError('VN annual list no supported movie links')
        return out
    headers=[norm(x.get_text(' ',strip=True)) for x in s.select('h1')]
    if not any('phim' in h and 'viet nam' in h and str(year) in h for h in headers):raise PageError('VN annual list heading absent')
    anchors=s.select('h3 a[href],h2 a[href],h4 a[href],a[href] h3') if source=='MOVEEK' else s.select('a[href]')
    cine_labels={urljoin(url,a['href']) for a in s.select('a[href]') if norm(a.get_text(' ',strip=True)).startswith('phim viet') or any(norm(i.get('alt','')).startswith('phim viet') for i in a.select('img[alt]'))}
    for a in anchors:
        if a.name!='a':a=a.find_parent('a')
        if not a or not a.get('href'):continue
        u=urljoin(url,a['href']);t=a.get_text(' ',strip=True);n=norm(t)
        if not detail_url(source,u) or len(n)<2 or len(t)>180 or n.startswith('phim viet') or not re.search('[a-z]',n):continue
        if source=='CINEMATONE' and u not in cine_labels:continue
        out[u]=t
    # Alternate public calendar markup uses ordinary links beside dd/mm labels.
    # Only on a confirmed Vietnamese annual list; no generic sidebar discovery.
    if not out and source=='MOVEEK':
        for a in s.select('a[href]'):
            u=urljoin(url,a['href']);t=a.get_text(' ',strip=True)
            if not detail_url(source,u) or not 2<=len(t)<=180 or not re.search('[a-z]',norm(t)):continue
            parent=a.parent.get_text(' ',strip=True) if a.parent else ''
            grand=a.parent.parent.get_text(' ',strip=True) if a.parent and a.parent.parent else ''
            if not any(len(v)<350 and re.search(r'(?<!\d)\d{1,2}/\d{1,2}(?!\d)',v) for v in (parent,grand)):continue
            t=re.sub(r'^\s*\d{1,2}/\d{1,2}\s*','',t).strip()
            if t and not norm(t).startswith('phim viet'):out[u]=t
    if not out:raise PageError('VN list no supported movie links')
    return out

def parse_detail(source,html,url,listed_title='',annual_vn=True):
    if source=='MOVEEK':return upcoming.moveek_detail(soup_of(html),url,listed_title,annual_vn)
    if not detail_url(source,url):return None
    s=soup_of(html);h=s.select_one('h1')
    if not h:return None
    t=re.sub(r'\s*\((?:19|20)\d{2}\)\s*$','',h.get_text(' ',strip=True)).strip()
    if not t or len(t)>180 or (listed_title and norm(t)!=norm(listed_title)):return None
    lines=list(s.stripped_strings);dates=set();director='';genres='';runtime='';country=False
    for i,v in enumerate(lines):
        n=norm(v);nxt=lines[i+1] if i+1<len(lines) else ''
        if n in ('phat hanh tai viet nam','ngay khoi chieu','ngay phat hanh'):
            d=parse_date(nxt)
            if d:dates.add(d)
        if n.startswith('quoc gia') and (n=='quoc gia viet nam' or n=='quoc gia' and norm(nxt)=='viet nam'):country=True
        if n=='dao dien' and nxt and len(nxt)<100:director=nxt
        if re.fullmatch(r'\d{2,3}\s*phút',v,re.I):runtime=re.search(r'\d+',v)[0]
    if source=='CINEMATONE':
        country=any(norm(a.get_text(' ',strip=True))=='viet nam' and '/nations/vietnam' in urlparse(urljoin(url,a.get('href',''))).path for a in s.select('a[href]'))
    if source in ('MOVEEK','GALAXY') and not dates:
        # Detail pages expose a full calendar date; reject ambiguous pages, not pick first date.
        dates={parse_date(v) for v in lines if parse_date(v)}
    if len(dates)!=1 or source=='GALAXY' and not country:return None
    # Vietnamese annual-list membership plus exact detail title establishes a source claim.
    if source=='CINEMATONE' and not country:return None
    if source=='MOVEEK' and not listed_title:return None
    d=dates.pop()
    return dict(title=t,release_date_vn=d,director=director,genres=genres,runtime_minutes=runtime,country='VN')

def existing_match(r,films):
    same=[f for f in films.values() if norm(r['title']) in names(f)]
    exact=[f for f in same if f.get('release_date_vn')==r['release_date_vn']]
    if len(exact)==1 and 'VN' in str(exact[0].get('country','')).split('; '):return exact[0],False
    # Avoid duplicate remakes/aliases, do not silently override conflicting dates.
    return None,bool(same)

def targeted_tmdb(r,fetch=tmdb):
    results=fetch('search/movie',query=r['title'],language='vi-VN',include_adult='false').get('results',[])
    matches=[]
    for x in results[:20]:
        if not x.get('id') or norm(r['title']) not in names(x):continue
        d=fetch('movie/'+str(x['id']),language='vi-VN',append_to_response='credits,release_dates,videos');f=film_record(d)
        if 'VN' in f.get('country','').split('; ') and f.get('release_date_vn')==r['release_date_vn'] and norm(r['title']) in names(f):matches.append(d)
        if len(matches)>1:return None
    return matches[0] if len(matches)==1 else None

def run(book,start,end,fetchers=None,tmdb_fetch=None,clock=None,priority=False):
    now=clock or datetime.now(timezone.utc);ts=now.isoformat(timespec='seconds');today=now.astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).date().isoformat()
    films={r['film_id']:r for r in read_rows(book,'FILMS')};old={r['discovery_id']:r for r in read_rows(book,'FILM_DISCOVERY')};queue=dict(old);logs=[];details=0;added=0;added_tmdb=0;linked=0;errors=0;tmdb_calls=0
    def log(source,status,msg,n=0):logs.append(dict(run_id=str(uuid.uuid4()),started_at=ts,finished_at=stamp(),source=source+'_143',status=status,rows_written=str(n),message=msg))
    # Reuse guarded public Fetcher with per-host robots checks, budgets and stops.
    HOSTS.update({'MOVEEK':{'moveek.com','www.moveek.com'},'GALAXY':{'galaxycine.vn','www.galaxycine.vn'}})
    def get(source):return fetchers[source] if fetchers is not None else Fetcher(source,limit=24)
    now_paths=set();listing_updates={};fresh_moveek=[];calendar_claims=[]
    for source in FLAGS:
        if not enabled(source):log(source,'skipped','source not enabled; permission required');continue
        count=0;fail=0;found={};status='success'
        try:
            fetch=get(source);priority_paths=set();calendar_links={}
            if priority and source=='MOVEEK':
                from release_watch import priority_links
                for path,heading in [('/dang-chieu/','phim dang chieu'),('/sap-chieu/','phim sap chieu')]:
                    try:
                        html=fetch(MOVE+path);links=priority_links(html,MOVE+path,heading,now);priority_paths.update(links)
                        calendar_links.update(upcoming.general_links(soup_of(html),MOVE+path))
                        if path=='/dang-chieu/':now_paths.update(links)
                    except PageError as e:fail+=1;log(source+'_PRIORITY_LIST','partial',str(e))
            if source=='GALAXY':found={u:'' for u in GALAXY_SEEDS}
            else:
                # Current/next year each scheduled run; manual range is at most three years.
                years=list(range(max(start,2011 if source=='MOVEEK' else 2018),end+1));years=years[-3:]
                for year in years:
                    u=MOVE+f'/phim-viet-nam-{year}/' if source=='MOVEEK' else CINE+f'/movies/nations/vietnam/{year}.htm'
                    try:
                        html=fetch(u);claims=[]
                        if source=='MOVEEK':
                            claims=calendar.moveek_annual(soup_of(html),u,year);calendar_claims.extend(claims)
                        try:found.update(list_links(source,html,u,year))
                        except PageError:
                            if not claims:raise
                        for claim in claims:found[claim['source_url']]=claim['title']
                    except PageError as e:fail+=1;log(source+'_LIST','partial',str(e))
            annual_urls=set(found) if source=='MOVEEK' else set()
            # Annual VN listing has stronger country proof than mixed-country calendar.
            if source=='MOVEEK':
                for u,t in calendar_links.items():found.setdefault(u,t)
            jobs=[]
            for u,t in found.items():
                did='discovery:'+key(source,u);p=queue.get(did,{});r={**p,'discovery_id':did,'source':source,'source_url':u,'title':p.get('title') or t,'first_seen':p.get('first_seen') or ts,'status':p.get('status') or 'pending'};queue[did]=r
                if r.get('status')=='rejected':continue
                if r.get('next_due','')>ts:continue
                # Prioritize missing titles, with the known regression URL first.
                known=any(norm(t) in names(f) for f in films.values()) if t else False
                if priority:
                    from release_watch import priority_job
                    k=priority_job(u,t,films,priority_paths,now,r.get('last_checked',''))
                    jobs.append(((source=='MOVEEK' and u not in annual_urls,*k),False,'',u,t,did))
                else:jobs.append((not ('bong-ma-nha-hat' in u),known,r.get('last_checked',''),u,t,did))
            for _,__,___,u,t,did in sorted(jobs)[:12]:
                r=queue[did];count+=1;details+=1
                try:
                    d=parse_detail(source,fetch(u),u,t,annual_vn=u in annual_urls)
                    if not d:raise PageError('detail title/date/country not verified')
                    if not start<=int(d['release_date_vn'][:4])<=end:
                        r.update(last_checked=ts,next_due=(now+timedelta(days=1)).isoformat(timespec='seconds'),reason='outside requested release year');continue
                    r.update(d,last_checked=ts,next_due=(now+timedelta(days=1 if d['release_date_vn']>=today else 7)).isoformat(timespec='seconds'),reason='source title and VN date observed')
                    if source=='MOVEEK':fresh_moveek.append(r)
                except PageError as e:
                    fail+=1;r.update(last_checked=ts,next_due=(now+timedelta(days=1)).isoformat(timespec='seconds'),reason=str(e))
        except (SourceStop,PageError) as e:fail+=1;status='partial';log(source+'_STOP','partial',str(e))
        errors+=fail;log(source,'partial' if fail else status,f'links={len(found)}; details={count}; errors={fail}',count)
    groups={}
    for r in queue.values():
        if r.get('status')=='rejected' or r.get('source') not in FLAGS or not enabled(r['source']) or r.get('country')!='VN' or not r.get('release_date_vn') or not r.get('title') or not start<=int(r['release_date_vn'][:4])<=end:continue
        if priority:
            from upcoming_intelligence import long_windows as windows
            dt=parse_date(r['release_date_vn'])
            if not dt or not any(lo.isoformat()<=dt<=hi.isoformat() for lo,hi in windows(now)):continue
        previous=films.get(r.get('film_id',''))
        if previous and (norm(r['title']) not in names(previous) or previous.get('release_date_vn')!=r['release_date_vn']):
            r.update(status='review',reason='previously linked source changed title/date; manual review');continue
        groups.setdefault((norm(r['title']),r['release_date_vn']),[]).append(r)
    new=[]
    # Resolve persisted observations in priority order. One source can match existing, two can create local ID.
    for (_,dt),rs in sorted(groups.items(),key=lambda x:(not any('bong-ma-nha-hat' in r['source_url'] for r in x[1]),min(r.get('tmdb_checked_at','') for r in x[1]),x[0])):
        r=rs[0];f,conflict=existing_match(r,films);created=False
        lookup_due=not any(x.get('tmdb_checked_at','')>(now-timedelta(days=1)).isoformat(timespec='seconds') for x in rs)
        if (not f or not tmdb_id(f)) and not conflict and lookup_due and tmdb_calls<10 and os.getenv('TMDB_ALLOWED','').lower()=='true' and (tmdb_fetch or os.getenv('TMDB_TOKEN')):
            tmdb_calls+=1
            for x in rs:x['tmdb_checked_at']=ts
            try:
                d=targeted_tmdb(r,tmdb_fetch or tmdb)
            except (requests.RequestException,RuntimeError,ValueError,KeyError) as e:
                d=None;log('DISCOVERY_TMDB','partial',type(e).__name__);errors+=1
            if d:
                before=len(films);save_movies(book,[(d,None)],films);delta=len(films)-before;added_tmdb+=delta;created=delta>0;f,conflict=existing_match(r,films)
        if not f and not conflict and len({x['source'] for x in rs})>=2:
            # Different dates for the same title are a conflict even if two agree.
            if len({d for (n,d) in groups if n==norm(r['title'])})>1:conflict=True
            else:
                fid='filmos:'+key(norm(r['title']),dt);directors={x['director'] for x in rs if x.get('director')};f=dict(film_id=fid,title=r['title'],release_year=dt[:4],release_date_vn=dt,country='VN',director=next(iter(directors)) if len(directors)==1 else '',status='Announced' if dt>today else 'Release date listed',source_url=r['source_url'],updated_at=ts);new.append(f);films[fid]=f;added+=1;created=True
        if f:
            for x in rs:
                was=x.get('film_id');x.update(status='linked',film_id=f['film_id'],reason='matched stable film ID',linked_at=x.get('linked_at') or ts);linked+=int(not was)
                if created:x['created_at']=ts
        else:
            for x in rs:x.update(status='review',reason='identity/date conflict' if conflict else 'awaiting independent source or TMDB match')
    if priority and now_paths:
        from release_watch import listing_signal
        for r in queue.values():
            if r.get('source')!='MOVEEK' or r.get('status')=='rejected' or urlparse(r.get('source_url','')).path.rstrip('/') not in now_paths:continue
            signal=listing_signal(r,films,now)
            if signal:listing_updates[signal['state_id']]=signal
        if listing_updates:upsert(book,'REVENUE_DISCOVERY_STATE',list(listing_updates.values()))
    upsert(book,'FILMS',new)
    changes=[r for k,r in queue.items() if r!=old.get(k)];upsert(book,'FILM_DISCOVERY',changes)
    calendar_claims.extend(dict(source='MOVEEK',source_url=r['source_url'],title=r['title'],date=r['release_date_vn'],country=r.get('country')=='VN',director=r.get('director',''),kind='detail') for r in fresh_moveek if r.get('status')!='rejected')
    rejected_urls={calendar.canonical('MOVEEK',r['source_url']) for r in queue.values() if r.get('source')=='MOVEEK' and r.get('status')=='rejected' and calendar.url_ok('MOVEEK',r.get('source_url',''))}
    if calendar_claims:calendar.stage(book,[o for o in calendar_claims if calendar.canonical('MOVEEK',o['source_url']) not in rejected_urls],read_rows,upsert,now)
    log('FILM_DISCOVERY','partial' if errors else 'success',f'range={start}-{end}; details={details}; new_local={added}; new_tmdb={added_tmdb}; linked_observations={linked}; tmdb_searches={tmdb_calls}; errors={errors}',added+added_tmdb)
    upsert(book,'CRAWL_LOG',logs)
    for r in logs:print(r['source'],r['status'],r['message'])
    return added+added_tmdb

def main():
    y=date.today().year;p=argparse.ArgumentParser();p.add_argument('--start',type=int,default=y-1);p.add_argument('--end',type=int,default=y+1);a=p.parse_args()
    if not 2011<=a.start<=a.end<=y+2 or a.end-a.start>2:p.error('choose a range of 1–3 years, 2011 to current year+2')
    b=spreadsheet();init_sheet(b);run(b,a.start,a.end)
if __name__=='__main__':main()
