"""FilmOS 1.6.7.2: public calendar evidence, not authoritative film/revenue writes.
Existing Fetcher enforces robots, source consent, bounded requests and redirects.
"""
import os, re, hashlib, uuid
from datetime import date, datetime, timedelta, timezone
from collections import defaultdict
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
from film_identity import norm, names

TZ=ZoneInfo('Asia/Ho_Chi_Minh')
PREFIX='up1672:calendar:'
HOSTS={'MOVEEK':{'moveek.com','www.moveek.com'},'CINEMATONE':{'cinematone.info','www.cinematone.info'},'CINELINK':{'cinelink.vn','www.cinelink.vn'}}
FLAGS={'MOVEEK':'MOVEEK_ALLOWED','CINEMATONE':'CINEMATONE_ALLOWED','CINELINK':'CINELINK_DISCOVERY_ALLOWED'}
PAGES={'CINEMATONE':'https://cinematone.info/movies/comingup/','CINELINK':'https://cinelink.vn/lich-chieu-phim'}
PAT={'MOVEEK':r'/phim/[a-z0-9-]+/?','CINEMATONE':r'/movies/[\w%-]+\.htm','CINELINK':r'/(?:index\.php/)?lich-chieu-phim/detail/[a-z0-9-]+/?'}
PLANNED={'planned','announced','in production','post production','pre production','pre-production','post-production'}
STOP={'released','canceled','cancelled','rumored','rumoured'}
LABELS={'MOVEEK':'Moveek','CINEMATONE':'Cinematone','CINELINK':'CineLink'}
DATE=r'(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})'
D_M=r'(\d{1,2})\s*[/.-]\s*(\d{1,2})(?:\s*[/.-]\s*(\d{4}))?'
MOJIBAKE=re.compile(r'(?:Ã|Â|Ä|Æ)[\u0080-\u00bf\u2010-\u203f]|á[º»]|\ufffd')

def enabled(src):return os.getenv(FLAGS[src],'').lower()=='true'
def key(*x):return hashlib.sha256('\0'.join(map(str,x)).encode()).hexdigest()[:32]
def day(s):
    try:
        d=date.fromisoformat(str(s));return d if d.isoformat()==s else None
    except (ValueError,TypeError):return None

def dmy(d,m,y):
    try:return date(int(y),int(m),int(d))
    except (ValueError,TypeError):return None

def in_window(d,today):return bool(d and today<=d<=today+timedelta(days=730))
def url_ok(src,u):
    try:
        p=urlsplit(u)
        return p.scheme=='https' and p.netloc in HOSTS[src] and not p.query and not p.fragment and bool(re.fullmatch(PAT[src],p.path)) and not (src=='CINEMATONE' and p.path.lower().endswith('/vietnam.htm'))
    except (ValueError,TypeError,KeyError):return False

def canonical(src,u):
    p=urlsplit(u);path=p.path.rstrip('/')
    if src=='CINELINK':path=path.removeprefix('/index.php')
    return path

def source_for(u):return next((s for s in HOSTS if url_ok(s,u)),None)
def is_vn(f):return 'VN' in re.split(r'\s*[;,]\s*',str(f.get('country','')))

def decode_html(response,source):
    """UTF-8 first from bytes; if invalid, explicit supported Vietnamese encoding only."""
    raw=response.content;enc='utf-8-sig'
    try:html=raw.decode(enc,'strict')
    except UnicodeDecodeError:
        content_type=response.headers.get('Content-Type','')
        m=re.search(r'charset\s*=\s*["\']?([\w-]+)',content_type,re.I)
        meta=re.search(rb'charset\s*=\s*["\']?([\w-]+)',raw[:8192],re.I)
        declared=(meta.group(1).decode('ascii') if meta else (m.group(1) if m else '')).lower()
        if declared not in ('windows-1258','cp1258','utf-16','utf-16le','utf-16be'):raise ValueError('calendar_invalid_encoding')
        enc=declared;html=raw.decode(enc,'strict')
    soup=BeautifulSoup(html,'html.parser')
    labels=[x.get_text(' ',strip=True) for x in soup.select('title,h1,h2')[:10]]
    if any(MOJIBAKE.search(x) for x in labels):raise ValueError('calendar_mojibake')
    print('CALENDAR_ENCODING_1672',source,'path='+urlsplit(response.url or '').path,'decoded='+enc,'bytes='+str(len(raw)),flush=True)
    return html

def annual_heading(soup,year):
    labels=[norm(h.get_text(' ',strip=True)) for h in soup.select('h1,h2')]
    return any(re.search(r'\bphim\b.*\bviet nam\b.*\b'+str(year)+r'\b',x) for x in labels)

def moveek_annual(soup,url,year):
    """Annual VN calendar is a source claim, not proof of official theatrical date."""
    out={};heading=annual_heading(soup,year)
    if heading:
        for a in soup.select('a[href]'):
            if a.find_parent(['aside','footer','nav']):continue
            u=urljoin(url,a['href']);v=a.get_text(' ',strip=True)
            if not url_ok('MOVEEK',u):continue
            # Explicit date and title in same anchor. Also support a time/date element inside the link.
            m=re.fullmatch(r'\s*'+D_M+r'\s+(.+)',v)
            if not m:continue
            d=dmy(m[1],m[2],m[3] or year);title=m[4].strip()
            if not d or d.year!=year or not 2<=len(title)<=180 or not re.search('[a-z]',norm(title)):continue
            if norm(title).startswith(('phim viet','xem them')):continue
            obs=dict(source='MOVEEK',source_url=u,title=title,date=d.isoformat(),country=True,director='',kind='annual')
            k=canonical('MOVEEK',u)
            if k in out and out[k]!=obs:out[k]=None
            elif k not in out:out[k]=obs
    print('MOVEEK_DIAG1672',f'year={year}; heading={int(heading)}; anchors={len(soup.select("a[href]"))}; movie_links={sum(url_ok("MOVEEK",urljoin(url,a["href"])) for a in soup.select("a[href]"))}; dated={sum(v is not None for v in out.values())}',flush=True)
    return [v for v in out.values() if v]

def list_cinema(src,soup,url):
    """Only recognized calendar pages. Detail must corroborate country/date."""
    headings=[norm(h.get_text(' ',strip=True)) for h in soup.select('h1,h2')]
    if src=='CINEMATONE' and not any('lich phat hanh phim chieu rap' in h or 'phim viet nam sap chieu' in h for h in headings):return []
    if src=='CINELINK' and not any(h in ('phim chieu rap','phim sap chieu','lich chieu phim') for h in headings):return []
    anchors=defaultdict(list)
    for a in soup.select('a[href]'):
        if a.find_parent(['aside','footer','nav']):continue
        u=urljoin(url,a['href'])
        if url_ok(src,u):anchors[u].append(a)
    jobs=[]
    for u,aa in anchors.items():
        if src=='CINEMATONE':
            # Require explicit VN badge on a link to the same detail, not a nearby unrelated card.
            marked=any(norm(a.get_text(' ',strip=True)).startswith('phim viet') or any(norm(i.get('alt','')).startswith('phim viet') for i in a.select('img[alt]')) for a in aa)
            if not marked:continue
            titles=[a.get_text(' ',strip=True) for a in aa if 2<=len(a.get_text(' ',strip=True))<=180 and not norm(a.get_text(' ',strip=True)).startswith('phim viet')]
            if not titles:continue
            jobs.append(dict(url=u,title=titles[0],date=''))
        else:
            # Full CineLink card is an anchor; ignore currently showing/past films.
            vals=[]
            for a in aa:
                v=a.get_text(' ',strip=True);n=norm(v)
                if not re.search(r'\bsap chieu\b',n):continue
                ds={dmy(*m) for m in re.findall(r'(?i)Khởi\s+chiếu\s*:?\s*'+DATE,v)}-{None}
                if len(ds)!=1:continue
                # Some cards contain a heading; validate if present, otherwise detail h1 is required.
                h=a.find(['h2','h3','h4','h5']);title=h.get_text(' ',strip=True) if h else ''
                vals.append((next(iter(ds)).isoformat(),title))
            if vals and len({d for d,_ in vals})==1:jobs.append(dict(url=u,title=next((t for _,t in vals if t),''),date=vals[0][0]))
    return jobs

def parse_detail(src,soup,u,job):
    if not url_ok(src,u):return None
    h=soup.select_one('h1')
    if not h:return None
    title=re.sub(r'\s*\((?:19|20)\d{2}\)\s*$','',h.get_text(' ',strip=True)).strip()
    if not 2<=len(title)<=180 or (job.get('title') and norm(title)!=norm(re.sub(r'\s*\((?:19|20)\d{2}\)\s*$','',job['title']))):return None
    lines=[]
    for node in h.next_elements:
        if getattr(node,'name',None) in ('h2','h3','h4','h5') and any(k in norm(node.get_text(' ',strip=True)) for k in ('phim hay dang chieu','phim lien quan','phim cung','danh gia va cam nhan','san sang tham gia')):break
        if isinstance(node,str) and node.strip():lines.append(node.strip())
    dates=set();country=False;foreign=False;director=''
    # Cinematone country anchor may be before h1; require explicit country route and text.
    if src=='CINEMATONE':country=any(norm(a.get_text(' ',strip=True))=='viet nam' and urlsplit(urljoin(u,a.get('href',''))).netloc in HOSTS[src] and re.fullmatch(r'/movies/nations/vietnam(?:\.htm|/|-[0-9]{4}\.htm)?',urlsplit(urljoin(u,a.get('href',''))).path) for a in soup.select('a[href]'))
    for i,v in enumerate(lines):
        n=norm(v);nxt=lines[i+1] if i+1<len(lines) else ''
        for m in re.findall(r'(?i)^(?:Dự\s+kiến\s+)?(?:Ngày\s+)?(?:khởi\s+chiếu|phát\s+hành\s+tại\s+Việt\s+Nam)\s*:?\s*'+DATE,v):
            d=dmy(*m)
            if d:dates.add(d)
        if n in ('khoi chieu','ngay khoi chieu','du kien khoi chieu','phat hanh tai viet nam'):
            m=re.match(DATE,nxt)
            if m and (d:=dmy(*m.groups())):dates.add(d)
            m=re.fullmatch(r'(\d{1,2})\s+tháng\s+(\d{1,2}),?\s+(\d{4})',nxt,re.I)
            if m and (d:=dmy(*m.groups())):dates.add(d)
        if n=='quoc gia' or n.startswith('quoc gia '):
            v2=norm(nxt) if n=='quoc gia' else n.removeprefix('quoc gia ')
            if re.search(r'\bviet nam\b',v2):country=True
            elif v2:foreign=True
        if n=='dao dien' and 0<len(nxt)<120:director=nxt
        elif re.match(r'^Đạo diễn\s*:',v,re.I):director=v.split(':',1)[1].strip()[:120]
    if len(dates)!=1 or (foreign and not country):return None
    d=next(iter(dates));listed=day(job.get('date'))
    if listed and listed!=d:return None
    if src=='CINEMATONE' and not country:return None
    return dict(source=src,source_url=u,title=title,date=d.isoformat(),country=country,director=director,kind='detail')

def source_id(o):return PREFIX+o['source'].lower()+':'+key(canonical(o['source'],o['source_url']))
def match_films(o,films):return [f for f in films if norm(o.get('title')) in names(f)]
def director_ok(o,f):
    a={norm(x) for x in str(o.get('director','')).split(';') if norm(x)};b={norm(x) for x in str(f.get('director','')).split(';') if norm(x)}
    return bool(a&b)

def stage(book,observations,read,write,t):
    today=t.astimezone(TZ).date();stamp=t.isoformat(timespec='seconds');films=read(book,'FILMS');old={r['project_id']:r for r in read(book,'UPCOMING_PROJECTS')};changes={};reviews={}
    valid=[o for o in observations if o.get('source') in HOSTS and enabled(o['source']) and url_ok(o['source'],o.get('source_url','')) and in_window(day(o.get('date')),today) and norm(o.get('title'))]
    # Conflicting same-source observations cannot overwrite one another.
    by_id=defaultdict(list)
    for o in valid:by_id[source_id(o)].append(o)
    def review(o,pid,reason):
        rid=PREFIX+'review:'+key(pid,o['date'],reason)
        reviews[rid]=dict(review_id=rid,source=o['source'],source_record_id=pid,title=o['title'],release_date_vn=o['date'],source_url=o['source_url'],captured_at=stamp,status='pending',notes=reason)
    for pid,oo in by_id.items():
        o=sorted(oo,key=lambda x:(x.get('kind')!='detail',not bool(x.get('director'))))[0];prev=old.get(pid,{})
        if prev.get('verification_status') in ('rejected','review'):continue
        if len({(norm(x['title']),x['date']) for x in oo})!=1:
            changes[pid]=dict(project_id=pid,title=o['title'],source_url=o['source_url'],verification_status='review',updated_at=stamp)
            review(o,pid,'Calendar listing/detail conflict; check source');continue
        hits=match_films(o,films);f=hits[0] if len(hits)==1 else {}
        if len(hits)>1 or (f and not is_vn(f)) or (f and str(f.get('status','')).lower() in STOP):continue
        proof=o.get('country') or (f and director_ok(o,f)) or any(x.get('country') and norm(x['title'])==norm(o['title']) and x['date']==o['date'] for x in valid if x['source']!=o['source'])
        # Prior dated verified source can corroborate identity, not a changed date.
        if not proof:
            proof=any(p.get('verification_status')=='public_verified' and str(p.get('project_id','')).startswith(PREFIX) and (ps:=source_for(p.get('source_url',''))) not in (None,o['source']) and enabled(ps) and norm(p.get('title'))==norm(o['title']) and p.get('planned_release_date')==o['date'] and (d:=day(str(p.get('updated_at',''))[:10])) and today-timedelta(days=14)<=d<=today for p in old.values())
        if prev and (norm(prev.get('title'))!=norm(o['title']) or prev.get('planned_release_date')!=o['date']):
            changes[pid]=dict(project_id=pid,verification_status='review',updated_at=stamp);review(o,pid,'Calendar date/title changed; previous '+str(prev.get('planned_release_date','')));continue
        manual=[p for p in old.values() if not str(p.get('project_id','')).startswith(('up1671:','up1672:')) and p.get('verification_status')=='public_verified' and norm(p.get('title'))==norm(o['title']) and p.get('planned_release_date')]
        if any(p['planned_release_date']!=o['date'] for p in manual):
            review(o,pid,'Calendar date differs from manually verified project');continue
        if f and f.get('release_date_vn') and f['release_date_vn']!=o['date']:
            review(o,pid,'Calendar date differs from existing FILMS date '+f['release_date_vn']);continue
        if f and o.get('director') and f.get('director') and not director_ok(o,f):
            review(o,pid,'Calendar director differs; verify identity');continue
        row=dict(project_id=pid,title=o['title'],film_id=f.get('film_id',''),stage='Lịch dự kiến · '+LABELS[o['source']]+' (nguồn lịch)',director=o.get('director',''),planned_release_date=o['date'],source_url=o['source_url'],updated_at=stamp,verification_status='public_verified' if proof else 'candidate')
        if prev.get('verification_status')=='public_verified' and not proof:continue
        # Refresh at most once/day, preserve manually entered other fields.
        if any(str(prev.get(k,''))!=str(v) for k,v in row.items() if k!='updated_at') or str(prev.get('updated_at',''))[:10]!=stamp[:10]:changes[pid]=row
    prospective={**old,**{k:{**old.get(k,{}),**v} for k,v in changes.items()}}
    groups=defaultdict(list)
    for p in prospective.values():
        if str(p.get('project_id','')).startswith(PREFIX) and p.get('verification_status')=='public_verified' and in_window(day(p.get('planned_release_date')),today) and (src:=source_for(p.get('source_url',''))) and enabled(src) and (seen:=day(str(p.get('updated_at',''))[:10])) and today-timedelta(days=14)<=seen<=today:
            groups[p.get('film_id') or norm(p.get('title'))].append(p)
    for pp in groups.values():
        if len({p['planned_release_date'] for p in pp})>1:
            for p in pp:
                review(dict(source=source_for(p['source_url']) or 'CALENDAR',title=p['title'],date=p['planned_release_date'],source_url=p['source_url']),p['project_id'],'Calendar sources disagree; do not auto-publish a new date')
    if reviews:
        existing={r['review_id'] for r in read(book,'REVIEW_QUEUE')};new=[r for k,r in reviews.items() if k not in existing]
        if new:write(book,'REVIEW_QUEUE',new)
    if changes:write(book,'UPCOMING_PROJECTS',list(changes.values()))
    print('CALENDAR_STAGE1672',f'observations={len(valid)}; writes={len(changes)}; verified={sum(r.get("verification_status")=="public_verified" for r in changes.values())}; candidates={sum(r.get("verification_status")=="candidate" for r in changes.values())}; conflicts={len(reviews)}',flush=True)
    return len(changes)

def overlay(base,films,projects,today):
    """Add one-source tentative calendar rows; never overwrite a dated or manual project."""
    rows=[dict(p) for p in base];groups=defaultdict(list)
    blocked={norm(p.get('title')) for p in projects if p.get('verification_status') in ('rejected','review')}
    blocked_ids={f['film_id'] for f in films if f.get('film_id') and names(f)&blocked}
    for p in projects:
        u=p.get('source_url','');src=source_for(u);seen=day(str(p.get('updated_at',''))[:10]);d=day(p.get('planned_release_date'))
        if str(p.get('project_id','')).startswith(PREFIX) and p.get('verification_status')=='public_verified' and src and enabled(src) and in_window(d,today) and seen and today-timedelta(days=14)<=seen<=today and norm(p.get('title')) not in blocked:
            title=norm(p.get('title'));matches=[f for f in films if title in names(f)]
            if len(matches)>1 or (matches and matches[0].get('film_id') in blocked_ids):continue
            groups[matches[0]['film_id'] if matches else 'title:'+title].append(p)
    for _,pp in groups.items():
        if len({p['planned_release_date'] for p in pp})!=1:continue
        p=sorted(pp,key=lambda r:({'MOVEEK':0,'CINEMATONE':1,'CINELINK':2}.get(source_for(r['source_url']),9),r['project_id']))[0]
        title=norm(p.get('title'));matches=[f for f in films if title in names(f)]
        if len(matches)>1:continue
        f=matches[0] if matches else {};fid=f.get('film_id','')
        if f and (not is_vn(f) or str(f.get('status','')).lower() in STOP or (f.get('release_date_vn') and f['release_date_vn']!=p['planned_release_date'])):continue
        ix=[i for i,r in enumerate(rows) if (fid and r.get('film_id')==fid) or norm(r.get('title'))==title]
        if ix:
            if len(ix)!=1:continue
            old=rows[ix[0]]
            if old.get('planned_release_date') or not str(old.get('project_id','')).startswith('up1671:film:'):continue
            rows[ix[0]]={**old,'planned_release_date':p['planned_release_date'],'stage':str(old.get('stage',''))+' · lịch dự kiến '+LABELS[source_for(p['source_url'])],'source_url':p['source_url'],'updated_at':p.get('updated_at','')}
        else:
            if f and str(f.get('status','')).lower() not in PLANNED:continue
            rows.append({**p,'film_id':fid})
    return sorted(rows,key=lambda p:(not bool(p.get('planned_release_date')),p.get('planned_release_date',''),norm(p.get('title'))))

def run(book,t=None,fetchers=None,read=None,write=None):
    from multi_revenue import Fetcher, PageError, SourceStop, HOSTS as FETCH_HOSTS, soup_of
    from store import read_rows,upsert
    t=t or datetime.now(timezone.utc);today=t.astimezone(TZ).date();stamp=t.isoformat(timespec='seconds');read=read or read_rows;write=write or upsert
    FETCH_HOSTS.update({k:v for k,v in HOSTS.items() if k=='CINELINK'})
    state={r['state_id']:r for r in read(book,'REVENUE_DISCOVERY_STATE')};obs=[];updates=[];logs=[]
    for src,url in PAGES.items():
        if not enabled(src):continue
        n=0;errors=0;jobs=[];root=PREFIX+src.lower()+':root'
        if state.get(root,{}).get('next_due','')>stamp:
            print('CALENDAR1672',src,'source_cooldown',flush=True);continue
        try:
            fetch=fetchers[src] if fetchers is not None else Fetcher(src,limit=22)
            jobs=list_cinema(src,soup_of(fetch(url)),url)
            if not jobs:raise PageError('calendar_no_supported_links')
            # Prioritize URLs never checked; skip past dates and per-URL cooldowns.
            def sid(j):return PREFIX+src.lower()+':detail:'+key(canonical(src,j['url']))
            jobs=[j for j in jobs if not j['date'] or in_window(day(j['date']),today)]
            due=[j for j in jobs if state.get(sid(j),{}).get('next_due','')<=stamp]
            due.sort(key=lambda j:(state.get(sid(j),{}).get('updated_at',''),j.get('date',''),j['url']))
            for j in due[:12]:
                n+=1;result='unverified_detail'
                try:
                    o=parse_detail(src,soup_of(fetch(j['url'])),j['url'],j)
                    if o:obs.append(o);result='observed'
                    else:errors+=1
                except PageError:errors+=1;result='page_error'
                updates.append(dict(state_id=sid(j),url=j['url'],updated_at=stamp,next_due=(t+timedelta(days=1)).isoformat(timespec='seconds'),result=result))
        except SourceStop as e:
            errors+=1;updates.append(dict(state_id=root,updated_at=stamp,next_due=(t+timedelta(hours=24)).isoformat(timespec='seconds'),result='source_stop'))
            print('CALENDAR1672',src,'source_stop',str(e),flush=True)
        except PageError as e:
            errors+=1;updates.append(dict(state_id=root,updated_at=stamp,next_due=(t+timedelta(hours=8)).isoformat(timespec='seconds'),result='list_error'))
            print('CALENDAR1672',src,'list_error',str(e),flush=True)
        msg=f'links={len(jobs)}; details={n}; errors={errors}';print('CALENDAR1672',src,msg,flush=True)
        logs.append(dict(run_id=str(uuid.uuid4()),started_at=stamp,finished_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),source='CALENDAR_'+src+'_1672',status='partial' if errors else 'success',rows_written='0',message=msg))
    if updates:write(book,'REVENUE_DISCOVERY_STATE',updates)
    if logs:write(book,'CRAWL_LOG',logs)
    return stage(book,obs,read,write,t) if obs else 0
