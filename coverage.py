"""Additive coverage repair. Sources opt-in; no worldwide gross or ticket-price inference."""
import os, re, uuid, time, json, hashlib
from datetime import datetime, timezone, date
from zoneinfo import ZoneInfo
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
from collections import Counter
import requests
from bs4 import BeautifulSoup
from store import spreadsheet, init_sheet, read_rows, upsert
from crawl import tmdb, film_record
from film_identity import resolve_tmdb
from enrich import metadata, norm, key, process_imports

DANAFF='https://danaff.vn/nguoi/vo-thanh-hoa'
BOV='https://v1.boxofficevietnam.com/'
TICKET='https://mcp.ticketbox.vn/mcp'
AGENT='FilmOS/1.3 (https://film.khaitringuyen.com; film metadata research)'
SEEDS=[('Bệnh Viện Ma',2016),('Hoán Đổi',2018),('Ông Ngoại Tuổi 30',2018),('Chị Mười Ba: 3 Ngày Sinh Tử',2020),('Chìa Khóa Trăm Tỷ',2022),('Nghề Siêu Dễ',2022),('Siêu Lừa Gặp Siêu Lầy',2023)]
def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def vn_day():return datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date().isoformat()
def on(flag):return os.getenv(flag,'false').lower()=='true'
def parts(s):return [x.strip() for x in str(s or '').split(';') if x.strip()]
def country_vn(d):return any(c.get('iso_3166_1')=='VN' for c in d.get('production_countries',[]))
def titles(d):return {norm(d.get('title','')),norm(d.get('original_title',''))}-{''}
def person_is_director(d,pid):return any(str(x.get('id'))==str(pid) and x.get('job')=='Director' for x in d.get('credits',{}).get('crew',[]))
def append_names(old,new):return '; '.join(dict((norm(x),x) for x in parts(old)+parts(new)).values())
def collect(d, prior=None, source=None, stable_id=None):
    # Keep verified old values. Add credit names; TMDB blanks never erase prior data.
    r=film_record(d);fid=stable_id or r['film_id'];r['film_id']=fid;r['cast']='; '.join(dict.fromkeys(x['name'] for x in d.get('credits',{}).get('cast',[]) if x.get('name')))
    if prior:
        for k in ('title','original_title','production_year','release_year','release_date_vn','release_date_world','country','genres','distributor','budget_vnd','source_url'):
            if prior.get(k):r[k]=prior[k]
        for k in ('director','cast','production_companies'):r[k]=append_names(prior.get(k),r.get(k))
    if source and not country_vn(d) and not (prior or {}).get('country'):r['country']='VN';r['source_url']=source
    people={};credits={};companies={}
    entries=[(x,'Diễn viên') for x in d.get('credits',{}).get('cast',[])]+[(x,x['job']) for x in d.get('credits',{}).get('crew',[]) if x.get('job') in ('Director','Co-Director','Producer','Executive Producer','Writer','Screenplay','Story','Creative Producer','Creative Director')]
    for x,role in entries:
        if not x.get('id') or not x.get('name'):continue
        pid='tmdb-person:'+str(x['id']);people[pid]=dict(talent_id=pid,name=x['name'],source_url='https://www.themoviedb.org/person/'+str(x['id']),updated_at=now());cid=f'{fid}:{pid}:{role}'
        credits[cid]=dict(credit_id=cid,film_id=fid,talent_id=pid,person_name=x['name'],role=role,source_url='https://www.themoviedb.org/movie/'+str(d['id']),updated_at=now())
    for c in d.get('production_companies',[]):
        if not c.get('id') or not c.get('name'):continue
        cid='tmdb-company:'+str(c['id']);companies[cid]=dict(company_id=cid,name=c['name'],role='Production company',source_url='https://www.themoviedb.org/company/'+str(c['id']),updated_at=now())
    return r,{**metadata(d),'film_id':fid},list(people.values()),list(credits.values()),list(companies.values())
def save_movies(book, entries, films):
    rows={k:[] for k in ('FILMS','FILM_METADATA','TALENTS','FILM_CREDITS','COMPANIES')}
    for d,source in entries:
        fid=resolve_tmdb(film_record(d),films)
        if not fid:continue
        rec=collect(d,films.get(fid),source,stable_id=fid)
        for tab,v in zip(rows,rec):rows[tab].extend(v if isinstance(v,list) else [v])
        films[fid]=rec[0]
    for tab,v in rows.items():upsert(book,tab,v)
    return len(rows['FILMS'])
def review(source, title, url, notes, sid=None, director='',dt=''):
    return dict(review_id=source.lower()+':'+key(sid or url),source=source,source_record_id=str(sid or url),title=title[:250],release_date_vn=dt,director=director,source_url=url,captured_at=now(),status='pending',notes=notes[:1000])
def insert_reviews(book, rows):
    old={r['review_id']:r for r in read_rows(book,'REVIEW_QUEUE')};return upsert(book,'REVIEW_QUEUE',[r for r in rows if r['review_id'] not in old])
def filmography(book, limit=4):
    films={x['film_id']:x for x in read_rows(book,'FILMS')}; existing={x['person_id']:x for x in read_rows(book,'PERSON_TRACK')}
    if '1918038' not in existing:upsert(book,'PERSON_TRACK',[dict(person_id='1918038',name='Võ Thanh Hòa',enabled='true',notes='DANAFF reference '+DANAFF)])
    # Populate a rotating queue of directors/producers from known credits, prioritize explicitly tracked persons.
    existing={x['person_id']:x for x in read_rows(book,'PERSON_TRACK')};candidates=Counter();names={}
    for c in read_rows(book,'FILM_CREDITS'):
        pid=c.get('talent_id','').removeprefix('tmdb-person:')
        if pid.isdigit() and c.get('role') in ('Director','Producer','Executive Producer'):
            candidates[pid]+=1;names[pid]=c.get('person_name','')
    upsert(book,'PERSON_TRACK',[dict(person_id=p,name=names[p],enabled='true',notes='Rotating known director/producer') for p,_ in candidates.most_common(250) if p not in existing])
    queue=[x for x in read_rows(book,'PERSON_TRACK') if x.get('enabled','').lower()=='true' and x['person_id'].isdigit()]
    queue.sort(key=lambda x:(bool(x.get('checked_at')),x.get('notes','').startswith('Rotating'),x.get('checked_at',''),x['person_id']))
    total=0;pending=[];errors=0
    for person in queue[:limit]:
        pid=person['person_id']; entries=[];uncertain=[]
        try:
            data=tmdb('person/'+pid+'/movie_credits',language='vi-VN'); ids={str(x['id']) for x in data.get('cast',[])+data.get('crew',[]) if x.get('id') and not x.get('adult')}
            # Search independent known film titles, even if person/movie_credits is incomplete.
            if pid=='1918038' and on('DANAFF_ALLOWED'):
                for title,year in SEEDS:
                    for m in tmdb('search/movie',query=title,year=year,language='vi-VN',include_adult='false').get('results',[]):
                        if m.get('id') and norm(title) in titles(m):ids.add(str(m['id']))
            checked=0
            for mid in sorted(ids,key=lambda i:('tmdb:'+i in films,i))[:100]:
                d=tmdb('movie/'+mid,language='vi-VN',append_to_response='credits,release_dates,videos');checked+=1
                fid='tmdb:'+mid; proof=None
                if pid=='1918038' and on('DANAFF_ALLOWED') and any(norm(t) in titles(d) and str(y)==str(d.get('release_date',''))[:4] for t,y in SEEDS) and person_is_director(d,pid):proof=DANAFF
                if country_vn(d) or fid in films or proof:entries.append((d,proof))
                elif d.get('original_language')=='vi':uncertain.append(review('TMDB_PERSON',d.get('title',''),'https://www.themoviedb.org/movie/'+mid,'Vietnamese language but country unverified; review before adding',mid))
                if len(entries)>=25:total+=save_movies(book,entries,films);entries=[]
            total+=save_movies(book,entries,films);pending.extend(uncertain)
            if pid=='1918038' and on('DANAFF_ALLOWED'):
                for title,year in SEEDS:
                    if not any(norm(title) in titles(f) and str(year)==f.get('release_year') and norm(person['name']) in {norm(x) for x in parts(f.get('director'))} for f in films.values()):
                        pending.append(review('DANAFF',title,DANAFF,f'Known director film; year={year}; TMDB match pending',str(pid)+':'+title,director=person['name']))
            upsert(book,'PERSON_TRACK',[dict(person_id=pid,checked_at=now())])
        except Exception:errors+=1
    insert_reviews(book,pending)
    return total,f'Filmography persons={min(limit,len(queue))}; failed={errors}; upserted={total}; review={len(pending)}; max 100 movie IDs/person'

def parse_bov_page(html,url):
    soup=BeautifulSoup(html,'html.parser')
    # Require public revenue label immediately followed by a single full VND amount.
    for el in soup.select('script,style,noscript,template,[hidden]'):el.decompose()
    lines=[' '.join(x.split()) for x in soup.stripped_strings]; amounts=[]
    for i,s in enumerate(lines[:-1]):
        if norm(s) not in ('doanh so','tong doanh so','tong doanh thu'):continue
        m=re.fullmatch(r'([0-9]{1,3}(?:[,.][0-9]{3})+|[0-9]+)\s*(?:₫|đ|VND)',lines[i+1],re.I)
        if m:
            amount=int(re.sub(r'\D','',m[1]));
            if 0<amount<10**13 and amount not in (888888,999999):amounts.append(amount)
    title='';dt='';director='';country=''
    for h in soup.select('h1,h2,h3'):
        v=h.get_text(' ',strip=True); n=norm(v)
        if n.startswith('doanh so phong ve phim '):v=re.sub(r'^Doanh số phòng vé phim\s+','',v,flags=re.I);n=norm(v)
        if not v or re.match(r'^\d',v) or n in ('details','storyline','doanh so','suat chieu','so ve ban ra','ty le lap day') or 'cao cap' in n or n.startswith('box office'):continue
        title=v;break
    def label(keys):
        for i,x in enumerate(lines):
            a,sep,b=x.partition(':')
            if norm(a) in keys and sep:
                return b.strip() or (lines[i+1] if i+1<len(lines) and not lines[i+1].endswith(':') and ':' not in lines[i+1] else '')
        return ''
    raw=label({'release date','ngay khoi chieu','ngay phat hanh'});director=label({'director','dao dien'});country=label({'country','quoc gia'})
    for fmt in ('%d/%m/%Y','%Y-%m-%d','%d-%m-%Y','%d-%b-%Y'):
        try:dt=datetime.strptime(raw,fmt).date().isoformat();break
        except ValueError:pass
    if not title or len(title)>250:return None
    return dict(title=title,release_date_vn=dt,director=director,country=country,amount=amounts[0] if len(set(amounts))==1 else None,url=url)
def match_bov(r,films):
    match=[f for f in films if norm(r['title']) in titles(f)]
    if len(match)!=1:return None
    f=match[0];dt=r['release_date_vn'];d=norm(r['director']);directors={norm(x) for x in parts(f.get('director'))}
    if dt and f.get('release_date_vn') and dt!=f['release_date_vn']:return None
    if dt and f.get('release_year') and dt[:4]!=f['release_year']:return None
    if d and directors and d not in directors:return None
    if not ((dt and f.get('release_date_vn')==dt) or (d and d in directors)):return None
    if 'VN' not in parts(f.get('country')):return None
    return f

def bov_fetcher():
    session=requests.Session();session.headers.update({'User-Agent':AGENT});robot=RobotFileParser(urljoin(BOV,'robots.txt'))
    r=session.get(robot.url,timeout=20,allow_redirects=False);r.raise_for_status()
    if r.status_code!=200:raise ValueError('robots unavailable')
    robot.parse(r.text.splitlines())
    def fetch(url):
        if urlparse(url).netloc!=urlparse(BOV).netloc or not robot.can_fetch(AGENT,url):raise PermissionError('source disallowed')
        time.sleep(max(2,robot.crawl_delay(AGENT) or 0));r=session.get(url,timeout=25,allow_redirects=False);r.raise_for_status()
        if r.status_code!=200:raise ValueError('unexpected HTTP')
        return r.text
    return fetch

def boxoffice(book, pages=2, historical=False):
    fetch=bov_fetcher();films=read_rows(book,'FILMS');pending=[];out=[];errors=0;links=set()
    page_count=12 # observed archive size; future page count may differ
    selected=range(1,page_count+1) if historical else sorted({1,2+(date.today().toordinal()%(page_count-1))})
    for n in list(selected)[:pages]:
        url=urljoin(BOV,'movie_category/phim-viet-nam/'+(f'page/{n}/' if n>1 else ''))
        try:
            soup=BeautifulSoup(fetch(url),'html.parser')
            for a in soup.select('a[href]'):
                u=urljoin(url,a['href']);p=urlparse(u)
                if p.netloc==urlparse(BOV).netloc and re.fullmatch(r'/movie/[^/]+/?',p.path):links.add(urljoin(BOV,p.path))
        except Exception:errors+=1
    # Refresh previously matched recent releases as well as the archive.
    if not historical:
        recent={f['film_id'] for f in films if str(f.get('release_date_vn',''))[:4] in (str(date.today().year),str(date.today().year-1))}
        tracked={r['source_url'] for r in read_rows(book,'BOX_OFFICE') if r['film_id'] in recent and urlparse(r['source_url']).netloc==urlparse(BOV).netloc and re.fullmatch(r'/movie/[^/]+/?',urlparse(r['source_url']).path)}
        links.update(sorted(tracked)[:40])
    # Known source explicitly confirmed; refresh it even if archive pagination changes.
    links.add(urljoin(BOV,'movie/sieu-lua-gap-sieu-lay/'))
    seen={(r['film_id'],r['source_url'],r['revenue_vnd']) for r in read_rows(book,'BOX_OFFICE') if r.get('as_of')==vn_day()}
    for u in sorted(links):
        try:
            r=parse_bov_page(fetch(u),u)
            if not r:errors+=1;continue
            f=match_bov(r,films)
            if not f or r['amount'] is None:
                pending.append(review('BOV',r['title'],u,'Unmatched/conflicting film or absent public gross; observed amount='+str(r['amount']),director=r['director'],dt=r['release_date_vn']));continue
            fid=f['film_id'];v=str(r['amount']);d=vn_day()
            if (fid,u,v) in seen:continue
            out.append(dict(snapshot_id='bov:'+key(fid,u,d,v),film_id=fid,as_of=d,revenue_period='total',revenue_vnd=v,scope='VN',source_url=u,captured_at=now()))
        except Exception:errors+=1
    upsert(book,'BOX_OFFICE',out);insert_reviews(book,pending)
    if not out and not pending and errors:raise RuntimeError('BOV unavailable or parser mismatch')
    return len(out),f'Observed public VN gross; as_of=capture date, not source timestamp; matched writes={len(out)}; review={len(pending)}; errors={errors}'

def mcp_payload(resp):
    resp.raise_for_status();raw=resp.text
    if 'text/event-stream' in resp.headers.get('Content-Type',''):
        for line in raw.splitlines():
            if line.startswith('data:'):
                x=json.loads(line[5:]);
                if 'result' in x or 'error' in x:return x
        return {}
    return resp.json()
def ticketbox(book):
    # Public read-only MCP catalog. Never book tickets or infer sold counts/gross.
    s=requests.Session();s.headers.update({'Accept':'application/json, text/event-stream','Content-Type':'application/json','User-Agent':AGENT});seq=0
    def rpc(method,params):
        nonlocal seq
        seq+=1;r=s.post(TICKET,json={'jsonrpc':'2.0','id':seq,'method':method,'params':params},timeout=25);sid=r.headers.get('Mcp-Session-Id')
        if sid:s.headers['Mcp-Session-Id']=sid
        obj=mcp_payload(r)
        if 'error' in obj:raise RuntimeError('Ticketbox MCP error')
        return obj.get('result',{})
    init=rpc('initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'FilmOS','version':'1.3.0'}});s.headers['MCP-Protocol-Version']=init.get('protocolVersion','2025-03-26')
    s.post(TICKET,json={'jsonrpc':'2.0','method':'notifications/initialized'},timeout=15).raise_for_status()
    tools=rpc('tools/list',{}).get('tools',[]);tool=next((t for t in tools if t.get('name')=='search_events'),None)
    if not tool:raise ValueError('Ticketbox search tool missing')
    schema=tool.get('inputSchema',{});props=schema.get('properties',{});query=next((x for x in ('keyword','query','search','search_query') if props.get(x,{}).get('type')=='string'),None)
    if not query or set(schema.get('required',[]))-{query}:raise ValueError('Ticketbox search schema changed')
    events={}
    def walk(x):
        if isinstance(x,list):
            for item in x:walk(item)
        elif isinstance(x,dict):
            title=x.get('title') or x.get('name') or x.get('eventName');url=x.get('eventUrl') or x.get('event_url') or x.get('url');dt=x.get('startDate') or x.get('start_date') or x.get('startTime') or ''
            if isinstance(title,str) and isinstance(url,str) and urlparse(url).scheme=='https' and urlparse(url).hostname in ('ticketbox.vn','www.ticketbox.vn'):
                eid='ticketbox:'+key(url);events[eid]=dict(event_id=eid,title=title[:250],start_date=str(dt)[:10] if re.match(r'^\d{4}-\d{2}-\d{2}',str(dt)) else '',source_url=url,captured_at=now())
            for v in x.values():walk(v)
        elif isinstance(x,str) and x.strip().startswith(('{','[')):
            try:walk(json.loads(x))
            except (ValueError,TypeError):pass
    for q in ('điện ảnh','chiếu phim','liên hoan phim','premiere'):
        result=rpc('tools/call',{'name':tool['name'],'arguments':{query:q}})
        if result.get('isError'):raise RuntimeError('Ticketbox search failed')
        walk(result)
    return upsert(book,'MARKET_EVENTS',list(events.values())),f'Ticketbox event candidates only; {len(events)} events parsed; no box office inference'

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['sync','coverage','boxoffice_backfill'],default='sync');a=p.parse_args();b=spreadsheet();init_sheet(b)
    sources={r['source_id'] for r in read_rows(b,'SOURCES')}
    records=[dict(source_id='ticketbox',name='Ticketbox',url='https://mcp.ticketbox.vn/',access_method='Read-only MCP',status='optional',notes='Events only, not cinema gross'),dict(source_id='danaff',name='DANAFF',url=DANAFF,access_method='Curated reference titles',status='optional',notes='Verify matches via TMDB IDs and director credits'),dict(source_id='bov_gross',name='Box Office Vietnam public gross',url=BOV,access_method='Authorized public pages',status='optional',notes='Observed amount; never use masked tickets/showtimes')]
    upsert(b,'SOURCES',[r for r in records if r['source_id'] not in sources])
    jobs=[]
    if a.mode!='boxoffice_backfill' and on('TMDB_ALLOWED'):jobs.append(('TMDB_PERSON',lambda:filmography(b,limit=8 if a.mode=='coverage' else 4)))
    if on('BOV_ALLOWED'):jobs.append(('BOV_GROSS',lambda:boxoffice(b,pages=12 if a.mode=='boxoffice_backfill' else 2,historical=a.mode=='boxoffice_backfill')))
    if a.mode!='boxoffice_backfill' and on('TICKETBOX_ALLOWED'):jobs.append(('TICKETBOX',lambda:ticketbox(b)))
    for source,fn in jobs:
        start=now();status='success';n=0
        try:n,msg=fn()
        except Exception as e:status='failed';msg=type(e).__name__
        upsert(b,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=start,finished_at=now(),source=source,status=status,rows_written=str(n),message=msg)])
        print(source,status,n,msg)
    # Source-specific errors do not destroy existing data or prevent export; read CRAWL_LOG.
if __name__=='__main__':main()
