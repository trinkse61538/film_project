import argparse, os, uuid, time, re
from datetime import datetime, timezone, date
from zoneinfo import ZoneInfo
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup
from store import spreadsheet, init_sheet, read_rows, upsert
from film_identity import resolve_tmdb, tmdb_id
from enrich import metadata, enrich_tmdb, process_imports, wikidata, feeds

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def enabled(name): return os.getenv(name,'false').lower()=='true'

def tmdb(path, **params):
    token=os.environ['TMDB_TOKEN']
    for attempt in range(4):
        r=requests.get('https://api.themoviedb.org/3/'+path,params=params,headers={'Authorization':'Bearer '+token},timeout=30)
        if r.status_code in (429,500,502,503,504):
            time.sleep(min(30,2**attempt)); continue
        r.raise_for_status(); time.sleep(.25); return r.json()
    raise RuntimeError('TMDB temporary error')

def film_record(d):
    mid=str(d['id']); release=d.get('release_date') or ''
    dates=[x.get('release_date','')[:10] for region in d.get('release_dates',{}).get('results',[]) if region.get('iso_3166_1')=='VN' for x in region.get('release_dates',[]) if x.get('type') in (2,3) and x.get('release_date')]
    vn=min(dates,default=''); credits=d.get('credits',{}); director=[x['name'] for x in credits.get('crew',[]) if x.get('job')=='Director']
    return dict(film_id='tmdb:'+mid,tmdb_id=mid,title=d.get('title') or d.get('original_title',''),original_title=d.get('original_title',''),release_date_world=release,release_date_vn=vn,release_year=(vn or release)[:4],country='; '.join(x['iso_3166_1'] for x in d.get('production_countries',[])),genres='; '.join(x['name'] for x in d.get('genres',[])),director='; '.join(director),cast='; '.join(x['name'] for x in credits.get('cast',[])[:10]),production_companies='; '.join(x['name'] for x in d.get('production_companies',[])),status=d.get('status',''),source_url='https://www.themoviedb.org/movie/'+mid,updated_at=now())

def crawl_tmdb(book, start, end, max_pages, refresh_days):
    old={r['film_id']:r for r in read_rows(book,'FILMS')}; by_mid={tmdb_id(r):r for r in old.values() if tmdb_id(r)}; films=[]; people={}; credits=[]; companies={}; meta=[]; seen=set(); truncated=False
    for year in range(start,end+1):
        for page in range(1,max_pages+1):
            data=tmdb('discover/movie',with_origin_country='VN',primary_release_year=year,language='vi-VN',sort_by='primary_release_date.desc',page=page,include_adult='false')
            for m in data.get('results',[]):
                mid=str(m['id']); fid='tmdb:'+mid
                if mid in seen: continue
                seen.add(mid); prior=by_mid.get(mid)
                if prior:
                    try:
                        if (datetime.now(timezone.utc)-datetime.fromisoformat(prior['updated_at'])).days < refresh_days: continue
                    except (ValueError, KeyError): pass
                d=tmdb('movie/'+mid,language='vi-VN',append_to_response='credits,release_dates,videos')
                r=film_record(d)
                if 'VN' not in r['country'].split('; '): continue # uncertain country not silently classified
                fid=resolve_tmdb(r,old)
                if not fid:continue # ambiguous local ID; no duplicate
                r['film_id']=fid
                if fid.startswith('filmos:'):
                    prior=old[fid]
                    for k in ('title','original_title','release_date_vn','release_year','source_url','country'):
                        if prior.get(k):r[k]=prior[k]
                old[fid]=r;by_mid[mid]=r
                films.append(r); meta.append({**metadata(d),'film_id':fid})
                entries=[(x,'Diễn viên') for x in d.get('credits',{}).get('cast',[])[:10]]+[(x,x['job']) for x in d.get('credits',{}).get('crew',[]) if x.get('job') in ('Director','Producer','Writer','Screenplay')]
                for x,role in entries:
                    pid='tmdb-person:'+str(x['id']); url='https://www.themoviedb.org/person/'+str(x['id'])
                    people[pid]=dict(talent_id=pid,name=x['name'],source_url=url,updated_at=now())
                    credits.append(dict(credit_id=f'{fid}:{pid}:{role}',film_id=fid,talent_id=pid,person_name=x['name'],role=role,source_url=r['source_url'],updated_at=now()))
                for c in d.get('production_companies',[]):
                    cid='tmdb-company:'+str(c['id']); companies[cid]=dict(company_id=cid,name=c['name'],role='Production company',source_url='https://www.themoviedb.org/company/'+str(c['id']),updated_at=now())
                if len(films)>=40:
                    upsert(book,'FILM_METADATA',meta); upsert(book,'FILMS',films); upsert(book,'TALENTS',list(people.values())); upsert(book,'FILM_CREDITS',credits); upsert(book,'COMPANIES',list(companies.values())); films=[]; people={}; credits=[]; companies={}; meta=[]
            if page>=data.get('total_pages',0): break
            if page==max_pages: truncated=True
    upsert(book,'FILM_METADATA',meta); upsert(book,'FILMS',films); upsert(book,'TALENTS',list(people.values())); upsert(book,'FILM_CREDITS',credits); upsert(book,'COMPANIES',list(companies.values()))
    return len(seen), 'Page limit reached; increase --max-pages' if truncated else 'Discovered IDs (includes existing/skipped); no guarantee of completeness'

BOV='https://v1.boxofficevietnam.com/'
def parse_bov(html,url):
    soup=BeautifulSoup(html,'html.parser'); h=soup.select_one('h1')
    if not h: return None
    title=h.get_text(' ',strip=True)
    if not title or len(title)>200: return None
    def label(key):
        for li in soup.select('li'):
            txt=li.get_text(' ',strip=True)
            if txt.lower().startswith(key.lower()+':'): return txt.split(':',1)[1].strip()
        return ''
    raw=label('Release date'); dt=''
    for fmt in ('%d/%m/%Y','%Y-%m-%d','%d-%m-%Y'):
        try: dt=datetime.strptime(raw,fmt).date().isoformat(); break
        except ValueError: pass
    if not dt and not label('Director'): return None
    slug=urlparse(url).path.strip('/').split('/')[-1]
    return dict(review_id='bov:'+slug,source='BOV',source_record_id=slug,title=title,release_date_vn=dt,director=label('Director'),source_url=url,captured_at=now(),status='pending',notes='Candidate only; verify country, release date and match existing film. No paywalled fields.')

def crawl_bov(book):
    # Disabled by default; permission + robots rules both required.
    agent='FilmMarketResearchBot/0.1'; robots=RobotFileParser(urljoin(BOV,'robots.txt'))
    rr=requests.get(robots.url,headers={'User-Agent':agent},timeout=20); rr.raise_for_status(); robots.parse(rr.text.splitlines())
    def fetch(url):
        if not robots.can_fetch(agent,url): raise PermissionError('robots.txt disallows URL')
        time.sleep(max(2,robots.crawl_delay(agent) or 0)); r=requests.get(url,headers={'User-Agent':agent},timeout=30); r.raise_for_status(); return r.text
    url=urljoin(BOV,'movie_category/phim-viet-nam/'); items={}; existing={r['review_id']:r for r in read_rows(book,'REVIEW_QUEUE')}
    for _ in range(int(os.getenv('BOV_MAX_PAGES','2'))):
        soup=BeautifulSoup(fetch(url),'html.parser')
        links={urljoin(url,a['href']) for a in soup.select('a[href]') if '/movie/' in urljoin(url,a['href']) and urlparse(urljoin(url,a['href'])).netloc==urlparse(BOV).netloc}
        for link in sorted(links):
            rec=parse_bov(fetch(link),link)
            if rec and rec['review_id'] not in existing: items[rec['review_id']]=rec
        nextlink=soup.select_one('a.next, a[rel=next]')
        if not nextlink: break
        url=urljoin(url,nextlink['href'])
        if urlparse(url).netloc!=urlparse(BOV).netloc: break
    return upsert(book,'REVIEW_QUEUE',list(items.values())), 'Metadata candidates only; parser must be validated against live HTML'

def main():
    y=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).year
    p=argparse.ArgumentParser(); p.add_argument('--start',type=int,default=y-1); p.add_argument('--end',type=int,default=y+1); p.add_argument('--max-pages',type=int,default=10); p.add_argument('--refresh-days',type=int,default=1); p.add_argument('--init-only',action='store_true'); p.add_argument('--enrich-only',action='store_true'); p.add_argument('--import-only',action='store_true'); a=p.parse_args()
    b=spreadsheet(); init_sheet(b)
    existing_sources={r['source_id'] for r in read_rows(b,'SOURCES')}
    sources=[dict(source_id='tmdb',name='TMDB',url='https://developer.themoviedb.org/',access_method='API',status='requires_permission',notes='Commercial license/attribution may be required'),dict(source_id='bov',name='Box Office Vietnam',url='https://boxofficevietnam.com/',access_method='Candidate crawler / licensed export',status='requires_permission',notes='No paywall bypass; verify matches'),dict(source_id='beta',name='Beta Cinemas',url='https://www.betacinemas.vn/',access_method='Manual / licensed export',status='planned'),dict(source_id='press',name='Báo chí',url='',access_method='Manual',status='planned')]
    sources += [dict(source_id='wikidata',name='Wikidata',url='https://www.wikidata.org/',access_method='SPARQL',status='optional',notes='Exact TMDB ID; distributor candidates only'),dict(source_id='rss',name='Approved RSS/Atom',url='',access_method='FEED_CONFIG',status='optional',notes='Titles and links; pending review'),dict(source_id='imports',name='Approved source imports',url='',access_method='SOURCE_IMPORT',status='manual',notes='Explicit source and approval required')]
    upsert(b,'SOURCES',[r for r in sources if r['source_id'] not in existing_sources])
    if a.init_only:return
    failed=False; ran=False
    jobs=[]
    if not a.enrich_only and not a.import_only: jobs += [('TMDB','TMDB_ALLOWED',lambda:crawl_tmdb(b,a.start,a.end,a.max_pages,a.refresh_days)),('BOV','BOV_ALLOWED',lambda:crawl_bov(b))]
    if not a.import_only: jobs += [('TMDB_METADATA','TMDB_ALLOWED',lambda:enrich_tmdb(b,tmdb,limit=120)),('WIKIDATA','WIKIDATA_ALLOWED',lambda:wikidata(b)),('RSS','RSS_ALLOWED',lambda:feeds(b))]
    jobs += [('SOURCE_IMPORT',None,lambda:process_imports(b))]
    for source,flag,func in jobs:
        if flag and not enabled(flag):continue
        ran=True; start=now(); n=''; status='success'; msg=''
        try:
            result=func();n,msg=result[:2]
            if len(result)==3:status=result[2]
        except requests.RequestException as e:
            status='failed';msg=type(e).__name__
            if source not in ('WIKIDATA','RSS'):failed=True
        except Exception as e:
            status='failed';msg=type(e).__name__;failed=True # unexpected/storage errors remain fatal
        print(f'{source}: {status}; {msg}; processed={n}',flush=True)
        if status in ('partial','failed'):
            if source in ('WIKIDATA','RSS') and not failed:print(f'::warning::{source} incomplete; see CRAWL_LOG',flush=True)
            elif source not in ('WIKIDATA','RSS'):failed=True
        upsert(b,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=start,finished_at=now(),source=source,status=status,rows_written='' if source=='TMDB' else n,message=f'{msg}; processed={n}')])
    if not ran: print('No authorized source enabled; schema initialized only.')
    if failed: raise SystemExit(1)
if __name__=='__main__': main()
