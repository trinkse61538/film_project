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
from coverage import BOV, match_bov, review, insert_reviews, titles, parts
from enrich import key, norm

TZ=ZoneInfo('Asia/Ho_Chi_Minh')
AGENT='FilmOS/1.3.3 (https://film.khaitringuyen.com; film metadata research)'
ARCHIVE=urljoin(BOV,'movie_category/phim-viet-nam/')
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
        v=h.get_text(' ',strip=True);v=re.sub(r'^Doanh số phòng vé phim\s+','',v,flags=re.I);n=norm(v)
        if not v or re.match(r'^\d',v) or n in ('details','storyline','doanh so','tong doanh so','tong doanh thu','suat chieu','so ve ban ra','ty le lap day','dang nhap','dang ky') or 'cao cap' in n or n.startswith('box office'):continue
        title=v;break
    def label(keys):
        for i,x in enumerate(lines):
            a,sep,b=x.partition(':')
            if sep and norm(a) in keys:return b.strip() or (lines[i+1] if i+1<len(lines) and ':' not in lines[i+1] else '')
        return ''
    def parse_date(v):
        for fmt in ('%d/%m/%Y','%Y-%m-%d','%d-%m-%Y','%d-%b-%Y'):
            try:return datetime.strptime(v.strip(),fmt).date().isoformat()
            except ValueError:pass
        return ''
    # Explicit Vietnam release date is strongest; do not use unrelated foreign dates.
    vn_dates={parse_date(m[1]) for s in lines if (m:=re.fullmatch(r'([\d/-]+)\s*\((?:Việt Nam|Vietnam)\)',s,re.I))};vn_dates.discard('')
    dt=next(iter(vn_dates)) if len(vn_dates)==1 else ''
    if not vn_dates:dt=parse_date(label({'release date','ngay khoi chieu','ngay phat hanh'}))
    director=label({'director','dao dien'});country=label({'country','quoc gia'})
    if not title or len(title)>250:return None
    return dict(title=title,release_date_vn=dt,director=director,country=country,amount=amounts[0] if len(set(amounts))==1 else None,url=url)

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

def select_jobs(queue,mapping,films,hot_links,t,limit,existing,year_range=None):
    # A snapshot is immutable for a film/source/slot; errors use next_due backoff.
    groups={k:[] for k in ('HOT','WARM','MISSING','COLD')}
    for u,q in queue.items():
        m=mapping.get(u,{});fid=m.get('film_id');f=films.get(fid,{})
        if q.get('status')=='disabled' or m.get('status')=='disabled' or not due(q,t):continue
        if fid and snap_id(fid,u,t) in existing:continue
        if year_range and m.get('status') in ('verified','manual_approved') and fid in films:
            y=release_year(f,m.get('release_date_vn',''))
            if y is not None and not year_range[0]<=y<=year_range[1]:continue
        g=cadence(f,t)[0] if fid else 'MISSING'
        if u in hot_links:g='HOT'
        groups[g].append((q.get('last_attempt',''),u))
    for g in groups:groups[g].sort()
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
        p=urlparse(url)
        if p.scheme!='https' or p.netloc!=urlparse(BOV).netloc or not self.robot.can_fetch(AGENT,url):raise Blocked('robots disallows URL')
        for attempt in range(2):
            if self.count>=100:raise Blocked('request budget reached')
            time.sleep(max(0,self.delay-(time.monotonic()-self.last)));self.count+=1;self.last=time.monotonic()
            try:r=self.s.get(url,timeout=25,allow_redirects=False)
            except requests.RequestException:
                if attempt==0:continue
                raise
            if r.status_code in (401,403,429,451) or 300<=r.status_code<400:raise Blocked('HTTP '+str(r.status_code)+'; stopped, no bypass')
            if r.status_code>=500 and attempt==0:time.sleep(5);continue
            if r.status_code!=200:raise SourceError('HTTP '+str(r.status_code))
            if 'html' not in r.headers.get('Content-Type','').lower():raise SourceError('not HTML')
            return r.text
        raise SourceError('fetch failed')

def latest_rows(rows):
    latest={}
    for r in rows:
        try:n=int(r.get('revenue_vnd',''))
        except (ValueError,TypeError):continue
        if n<0 or r.get('scope')!='VN' or r.get('revenue_period')!='total' or not r.get('as_of') or not r.get('source_url','').startswith(('https://','http://')):continue
        fid=r.get('film_id');old=latest.get(fid)
        if fid and (not old or (r['as_of'],r.get('captured_at',''))>(old['as_of'],old.get('captured_at',''))):latest[fid]=r
    return list(latest.values())

def run(book,historical=False,fetch=None,t=None,year_range=None):
    if year_range is not None and (not historical or not valid_range(*year_range)):
        raise ValueError('Invalid historical release year range')
    outside=0; unknown_year=0
    fixed=t is not None;t=t or datetime.now(timezone.utc);stamp=iso(t);day,which=slot(t)
    fetch=fetch or PublicFetcher();films={f['film_id']:f for f in read_rows(book,'FILMS')};old=read_rows(book,'BOX_OFFICE');ids={r['snapshot_id'] for r in old};queue={r['source_url']:r for r in read_rows(book,'BOX_OFFICE_QUEUE') if movie_url(BOV,r['source_url'])==r['source_url']};mapping={r['source_url']:r for r in read_rows(book,'BOX_OFFICE_MAPPING') if movie_url(BOV,r['source_url'])==r['source_url']};state={r['state_id']:r for r in read_rows(book,'BOX_OFFICE_STATE')};changes={};pending=[];out=[];maps=[];hot=set();errors=0;status='success';pages=0
    def add(u):
        if u and u not in queue:queue[u]=changes[u]=dict(queue_id='bov:'+key(u),source_url=u,discovered_at=stamp,status='pending',attempts='0',priority='MISSING')
    for u in mapping:add(u)
    # Preserve old URLs as candidates, but require validation before mapping.
    for r in old:add(movie_url(BOV,r.get('source_url','')))
    add(urljoin(BOV,'movie/sieu-lua-gap-sieu-lay/'))
    try:
        try: page=max(1,min(1000,int(state.get('bov_archive',{}).get('next_page',1))))
        except ValueError:page=1
        # Homepage links prioritize recent films; amounts on homepage are NOT total gross.
        home=fetch(BOV);hot=set(links(home,BOV));
        for u in hot:add(u)
        # Always discover first archive page; persist separate progress across runs.
        first=fetch(ARCHIVE);first_links=links(first,ARCHIVE)
        if not first_links:raise SourceError('archive no movie links')
        for u in first_links:add(u)
        for _ in range(4 if historical else 2):
            url=ARCHIVE+(f'page/{page}/' if page>1 else '')
            html=first if page==1 else fetch(url);found=links(html,url)
            if not found:raise SourceError('archive parser no movie links')
            for u in found:add(u)
            nextpage=archive_next(html,url);pages+=1
            upsert(book,'BOX_OFFICE_QUEUE',list(changes.values()));changes.clear()
            upsert(book,'BOX_OFFICE_STATE',[dict(state_id='bov_archive',next_page=str(nextpage),updated_at=stamp)])
            page=nextpage
            if page==1:break
        jobs=select_jobs(queue,mapping,films,hot,t,70 if historical else 48,ids,year_range)
        for u in jobs:
            q=queue[u].copy();q['last_attempt']=stamp;q['attempts']=str(int(q.get('attempts') or '0')+1)
            try:
                r=parse_page(fetch(u),u)
                if not r:raise RuntimeError('film parser mismatch')
                m=mapping.get(u,{});f=match_bov(r,list(films.values()))
                # Explicitly approved manual mapping may resolve aliases; never ignore conflicting date/director.
                if m.get('status')=='manual_approved' and m.get('film_id') in films:
                    candidate=films[m['film_id']];dt=r['release_date_vn'];d=norm(r['director']);cd={norm(x) for x in parts(candidate.get('director'))}
                    if 'VN' in parts(candidate.get('country')) and not (dt and candidate.get('release_date_vn') and dt!=candidate['release_date_vn']) and not (dt and candidate.get('release_year') and dt[:4]!=candidate['release_year']) and not (d and cd and d not in cd):f=candidate
                if m.get('film_id') and (not f or m['film_id']!=f['film_id']):f=None
                if not f:
                    pending.append(review('BOV131',r['title'],u,'Missing public total or uncertain film identity; verify before accepting',director=r['director'],dt=r['release_date_vn']));q.update(status='review',priority='MISSING',next_due=iso(t+timedelta(days=7)),last_error='unmatched_or_no_public_total');continue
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
                if r['amount'] is None:
                    pending.append(review('BOV131',r['title'],u,'Missing public total; verify before accepting',director=r['director'],dt=r['release_date_vn']))
                    q.update(status='review',priority='MISSING',next_due=iso(t+timedelta(days=7)),last_error='no_public_total');continue
                sid=snap_id(fid,u,t)
                if sid not in ids:out.append(dict(snapshot_id=sid,film_id=fid,as_of=day,revenue_period='total',revenue_vnd=str(r['amount']),scope='VN',source_url=u,captured_at=iso(t if fixed else datetime.now(timezone.utc))));ids.add(sid)
                group,seconds=cadence(f,t)
                if u in hot:group,seconds='HOT',0
                # HOT is eligible next slot, including unchanged revenue; slot ID deduplicates retries.
                q.update(status='ok',priority=group,next_due=iso(t+timedelta(seconds=seconds)),last_error='none')
            except Blocked as e:
                q.update(status='retry',next_due=iso(t+timedelta(hours=12)),last_error=str(e));status='partial';errors+=1;break
            except Exception as e:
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
    return len(out),status,f'range={scope}; outside={outside}; unknown_year={unknown_year}; coverage={len(matched&eligible)}/{len(eligible)}; VN_date_coverage={len(matched&theatrical)}/{len(theatrical)}; slot={day} {which}; archive_pages={pages}; snapshots={len(out)}; mapped={len(mapping)}; queue={len(queue)}; review={len(pending)}; errors={errors}; latest={len(latest)}; as_of=observation date, not source timestamp'

def main():
    p=argparse.ArgumentParser();p.add_argument('--historical',action='store_true');p.add_argument('--start',type=int);p.add_argument('--end',type=int);a=p.parse_args()
    yr=None
    if a.start is not None or a.end is not None:
        if not a.historical or not valid_range(a.start,a.end):p.error('--start and --end require --historical and an ordered range 1800–2100')
        yr=(a.start,a.end)
    b=spreadsheet();init_sheet(b);start=iso(datetime.now(timezone.utc));n=0
    if os.getenv('BOV_ALLOWED','').lower()!='true':status='skipped';msg='BOV_ALLOWED not true; no public-page crawl'
    else:
        try:n,status,msg=run(b,a.historical,year_range=yr)
        except (Blocked,requests.RequestException) as e:status='failed';msg=type(e).__name__+'; check robots/network'
    upsert(b,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=start,finished_at=iso(datetime.now(timezone.utc)),source='BOV_REVENUE_133',status=status,rows_written=str(n),message=msg)])
    print(status,n,msg)
    if status in ('failed','partial'):print('::warning::Revenue source incomplete; see CRAWL_LOG')
if __name__=='__main__':main()
