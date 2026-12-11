"""Upcoming project projection and conservative Moveek discovery helpers (1.6.7.1)."""
import re, hashlib
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo
from collections import defaultdict
import unicodedata

TZ=ZoneInfo('Asia/Ho_Chi_Minh')
PREFIX='up1671:'
FIELDS='project_id film_id title stage genres producer director cast_confirmed planned_release_date source_url updated_at alternate_titles identity_note'.split()
PLANNED={'planned','announced','in production','post production','pre production','pre-production','post-production'}
STOP={'released','canceled','cancelled','rumored'}

def norm(s):
    return ' '.join(re.sub(r'[^a-z0-9]+',' ',''.join(c for c in unicodedata.normalize('NFD',str(s or '').lower().replace('đ','d')) if unicodedata.category(c)!='Mn')).split())
def day(s):
    try:
        d=date.fromisoformat(str(s));return d if d.isoformat()==s else None
    except (ValueError,TypeError):return None

def valid_url(s):
    try:
        p=urlsplit(s);return p.scheme=='https' and bool(p.hostname) and not p.username and not p.password and p.port in (None,443)
    except (ValueError,TypeError):return False

def moveek_url(u):
    if not valid_url(u):return False
    p=urlsplit(u);return p.hostname in ('moveek.com','www.moveek.com') and not p.query and not p.fragment and bool(re.fullmatch(r'/phim/[a-z0-9-]+/?',p.path))

def key(*parts):return hashlib.sha256('\0'.join(map(str,parts)).encode()).hexdigest()[:32]
def horizon(t):
    d=t.astimezone(TZ).date();return d+timedelta(days=730)
def long_windows(t):
    d=t.astimezone(TZ).date();out=[(d+timedelta(days=1),d+timedelta(days=30)),(d-timedelta(days=30),d)]
    lo=d+timedelta(days=31);end=horizon(t)
    while lo<=end:
        hi=min(lo+timedelta(days=119),end);out.append((lo,hi));lo=hi+timedelta(days=1)
    return out

DATE_PREFIX=re.compile(r'^\s*(\d{1,2})\s*[/.-]\s*(\d{1,2})(?:\s*[/.-]\s*(\d{4}))?\s+(.+)$')
def annual_links(soup,url,year,detail_url):
    """Only confirmed VN annual pages; date-in-anchor plus legacy heading links."""
    if not any('phim' in norm(h.get_text(' ',strip=True)) and 'viet nam' in norm(h.get_text(' ',strip=True)) and str(year) in norm(h.get_text(' ',strip=True)) for h in soup.select('h1')):return {}
    out={}
    for a in soup.select('a[href]'):
        if a.find_parent(['aside','footer','nav','header']):continue
        u=urljoin(url,a['href']);t=a.get_text(' ',strip=True);m=DATE_PREFIX.match(t)
        if not detail_url('MOVEEK',u):continue
        if m:
            try:date(int(m[3] or year),int(m[2]),int(m[1]))
            except ValueError:continue
            if m[3] and int(m[3])!=year:continue
            t=m[4].strip()
        elif not (a.find_parent(['h2','h3','h4']) or a.find(['h2','h3','h4'])):
            # Date in the same small card, not a generic sidebar link.
            texts=[p.get_text(' ',strip=True) for p in list(a.parents)[:2]]
            if not any(len(x)<350 and re.search(r'(?<!\d)\d{1,2}/\d{1,2}(?!\d)',x) for x in texts):continue
        t=re.sub(r'^\s*(?:Bán vé trước|Chiếu sớm)\s*[:·-]?\s*','',t,flags=re.I)
        if 2<=len(t)<=180 and re.search('[a-z]',norm(t)) and not norm(t).startswith('phim viet'):out[u]=t
    return out

def general_links(soup,url):
    # Mixed-country listing; require explicit VN proof on detail before ingestion.
    if not any(norm(h.get_text(' ',strip=True)) in ('phim sap chieu','phim dang chieu') for h in soup.select('h1')):return {}
    out={}
    for a in soup.select('a[href]'):
        if a.find_parent(['aside','footer','nav','header']):continue
        u=urljoin(url,a['href']);t=a.get_text(' ',strip=True);m=DATE_PREFIX.match(t)
        if m and moveek_url(u):
            t=re.sub(r'^\s*(?:Bán vé trước|Chiếu sớm)\s*[:·-]?\s*','',m[4],flags=re.I).strip()
            if 2<=len(t)<=180 and re.search('[a-z]',norm(t)):out[u]=t
    return out

def moveek_detail(soup,url,title,annual=True):
    if not moveek_url(url) or not title:return None
    h=soup.select_one('h1')
    if not h:return None
    t=re.sub(r'\s*\((?:19|20)\d{2}\)\s*$','',h.get_text(' ',strip=True)).strip()
    if not t or len(t)>180 or norm(t)!=norm(re.sub(r'\s*\((?:19|20)\d{2}\)\s*$','',title)):return None
    # Stop before related titles/reviews. Only inspect the film's own visible block.
    lines=[]
    for node in h.next_elements:
        if getattr(node,'name',None) in ('h2','h3') and any(x in norm(node.get_text(' ',strip=True)) for x in ('danh gia','tin tuc','phim dang chieu khac','phim viet sap chieu','phim sap chieu khac','phim lien quan')):break
        if isinstance(node,str) and node.strip():lines.append(node.strip())
    dates=set();standalone=set();director='';genres='';runtime='';country=False;foreign=False
    def parse(s):
        m=re.fullmatch(r'(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})',s.strip())
        if m:
            try:return date(int(m[3]),int(m[2]),int(m[1])).isoformat()
            except ValueError:return ''
        d=day(s.strip());return d.isoformat() if d else ''
    for i,v in enumerate(lines):
        n=norm(v);nxt=lines[i+1] if i+1<len(lines) else ''
        if n in ('khoi chieu','du kien khoi chieu','ngay khoi chieu','ngay phat hanh','phat hanh tai viet nam') and parse(nxt):dates.add(parse(nxt))
        m=re.match(r'^(?:Dự kiến\s+)?(?:Ngày\s+)?(?:khởi chiếu|phát hành(?: tại Việt Nam)?)\s*[:·]?\s*(\d{1,2}[/.-]\d{1,2}[/.-]\d{4})(?!\d)',v,re.I)
        if m and parse(m[1]):dates.add(parse(m[1]))
        if parse(v):standalone.add(parse(v))
        if n=='quoc gia' or n.startswith('quoc gia '):
            c=norm(nxt) if n=='quoc gia' else n.removeprefix('quoc gia ')
            if re.search(r'\bviet nam\b',c):country=True
            elif c:foreign=True
        if n=='dao dien' and nxt and len(nxt)<100:director=nxt
        if n=='the loai' and nxt and len(nxt)<100:genres=nxt
        if re.fullmatch(r'\d{2,3}\s*phút',v,re.I):runtime=re.search(r'\d+',v)[0]
    if foreign and not country:return None
    if not (annual or country):return None
    ds=dates or standalone
    if len(ds)!=1:return None
    return dict(title=t,release_date_vn=next(iter(ds)),director=director,genres=genres,runtime_minutes=runtime,country='VN')

def project_for(f,today):
    fid=f.get('film_id','');title=f.get('title','');u=f.get('source_url','');status=str(f.get('status','')).strip().lower();raw=f.get('release_date_vn','');d=day(raw);world=day(f.get('release_date_world'))
    if not fid or not title or not valid_url(u) or 'VN' not in re.split(r'\s*[;,]\s*',str(f.get('country',''))) or status in STOP:return None
    if raw and (not d or not today<=d<=today+timedelta(days=730)):return None
    if not d and (status not in PLANNED or (world and not today<=world<=today+timedelta(days=730))):return None
    return dict(project_id=PREFIX+'film:'+key(fid),film_id=fid,title=title,stage=f.get('status') if status in PLANNED else 'Lịch dự kiến',genres=f.get('genres',''),producer=f.get('production_companies',''),director=f.get('director',''),cast_confirmed=f.get('cast',''),planned_release_date=d.isoformat() if d else '',source_url=u,updated_at=f.get('updated_at',''),verification_status='public_verified')

def source_project(r,today,stamp):
    d=day(r.get('release_date_vn'));u=r.get('source_url','')
    if not d or not today<=d<=today+timedelta(days=730) or not moveek_url(u) or r.get('country')!='VN' or not r.get('title'):return None
    return dict(project_id=PREFIX+'moveek:'+key(urlsplit(u).path.rstrip('/')),title=r['title'],stage='Lịch dự kiến · Moveek (1 nguồn)',genres=r.get('genres',''),director=r.get('director',''),planned_release_date=d.isoformat(),source_url=u,updated_at=stamp,verification_status='public_verified')

def _visible_projects_1671(films,projects,today):
    """Manual records win; stable IDs/title aliases dedupe; auto rows cannot override conflicts."""
    by={f.get('film_id'):f for f in films if f.get('film_id')}; aliases=defaultdict(set)
    for f in by.values():
        for n in (norm(f.get('title')),norm(f.get('original_title'))):
            if n:aliases[n].add(f['film_id'])
    blocked={p.get('project_id') for p in projects if p.get('verification_status') in ('rejected','review')}
    derived=[p for f in by.values() if (p:=project_for(f,today)) and p['project_id'] not in blocked]
    out=[];used_ids=set();used_names=set()
    def push(p):
        n=norm(p.get('title'));fid=p.get('film_id','')
        if not fid and len(aliases.get(n,()))==1:fid=next(iter(aliases[n]))
        if not n or (fid and fid in used_ids) or n in used_names:return
        out.append(p);used_names.add(n)
        if fid:
            used_ids.add(fid);f=by.get(fid,{})
            used_names.update(x for x in (norm(f.get('title')),norm(f.get('original_title'))) if x)
    for p in projects:
        if str(p.get('project_id','')).startswith(PREFIX) or p.get('verification_status','').lower()!='public_verified' or not valid_url(p.get('source_url','')):continue
        d=day(p.get('planned_release_date'));raw=p.get('planned_release_date','')
        if raw and (not d or d<today):continue
        fid=p.get('film_id','');f=by.get(fid,{})
        if str(f.get('status','')).lower() in STOP or (day(f.get('release_date_vn')) and day(f['release_date_vn'])<today):continue
        push(p)
    for p in derived:push(p)
    src=[p for p in projects if str(p.get('project_id','')).startswith(PREFIX+'moveek:') and p.get('verification_status')=='public_verified' and moveek_url(p.get('source_url','')) and day(p.get('planned_release_date')) and today<=day(p['planned_release_date'])<=today+timedelta(days=730)]
    groups=defaultdict(list)
    for p in src:groups[norm(p.get('title'))].append(p)
    for n,rows in groups.items():
        if n in aliases or len({r['planned_release_date'] for r in rows})!=1:continue # existing film or unresolved source conflict
        push(sorted(rows,key=lambda r:r.get('project_id',''))[0])
    return sorted(out,key=lambda p:(not bool(p.get('planned_release_date')),p.get('planned_release_date',''),norm(p.get('title'))))

def _project_before_aliases(films,projects,today):
    from calendar_expansion import PREFIX as CALENDAR_PREFIX, overlay
    base=_visible_projects_1671(films,[p for p in projects if not str(p.get('project_id','')).startswith(CALENDAR_PREFIX)],today)
    return overlay(base,films,projects,today)

def visible_projects(films,projects,today):
    from project_aliases import alias_projection
    return alias_projection(films,projects,today,_project_before_aliases)[0]

def stage_sources(book,observations,films,read,write,t):
    today=t.astimezone(TZ).date();stamp=t.isoformat(timespec='seconds');old={r['project_id']:r for r in read(book,'UPCOMING_PROJECTS')};changes=[];reviews=[]
    for r in observations:
        url=r.get('source_url','');d=day(r.get('release_date_vn'))
        if not moveek_url(url) or not d or not r.get('title') or r.get('country')!='VN':continue
        pid=PREFIX+'moveek:'+key(urlsplit(url).path.rstrip('/'));prev=old.get(pid,{})
        if prev and prev.get('verification_status') not in ('public_verified',''):continue # preserve manual decision/review
        if prev and (norm(prev.get('title'))!=norm(r['title']) or prev.get('planned_release_date')!=d.isoformat()):
            changes.append(dict(project_id=pid,verification_status='review',updated_at=stamp))
            reviews.append(dict(review_id=PREFIX+'change:'+key(pid,d,r['title']),source='MOVEEK',source_record_id=pid,title=r['title'],release_date_vn=d.isoformat(),source_url=url,captured_at=stamp,status='pending',notes='Upcoming project date/title conflict: old '+str(prev.get('planned_release_date',''))+'; observed '+d.isoformat()+'. Check source and UPCOMING_PROJECTS before updating.'))
            continue
        p=source_project(r,today,stamp)
        if p and not prev and r.get('status')!='linked' and 'conflict' not in r.get('reason','').lower() and 'changed title/date' not in r.get('reason','').lower():changes.append(p)
    if reviews:
        ids={r['review_id'] for r in read(book,'REVIEW_QUEUE')};new=[r for r in reviews if r['review_id'] not in ids]
        if new:write(book,'REVIEW_QUEUE',new)
    if changes:write(book,'UPCOMING_PROJECTS',changes)
    return len(changes)

def sync(book,read,write,t=None):
    t=t or datetime.now(timezone.utc);today=t.astimezone(TZ).date();films=read(book,'FILMS');projects=read(book,'UPCOMING_PROJECTS');old={r['project_id']:r for r in projects};visible=_project_before_aliases(films,projects,today);changes=[];keep={r['project_id'] for r in visible}
    for p in visible:
        if not p['project_id'].startswith(PREFIX+'film:'):continue
        prev=old.get(p['project_id'],{})
        if prev.get('verification_status') in ('rejected','review'):continue
        if any(str(prev.get(k,''))!=str(p.get(k,'')) for k in p):changes.append(p)
    for k,p in old.items():
        if k.startswith(PREFIX+'film:') and k not in keep and p.get('verification_status')=='public_verified':changes.append(dict(project_id=k,verification_status='archived'))
    if changes:write(book,'UPCOMING_PROJECTS',changes)
    from project_aliases import alias_projection
    visible,alias_stats=alias_projection(films,projects,today,_project_before_aliases)
    print('ALIAS1674', 'raw_visible='+str(len(keep))+'; canonical_visible='+str(len(visible))+'; '+ '; '.join(f'{k}={v}' for k,v in alias_stats.items()),flush=True)
    print(f'UPCOMING1671 visible={len(visible)}; dated={sum(bool(p.get("planned_release_date")) for p in visible)}; undated={sum(not p.get("planned_release_date") for p in visible)}; writes={len(changes)}',flush=True)
    return visible

if __name__=='__main__':
    from store import spreadsheet,read_rows,upsert
    sync(spreadsheet(),read_rows,upsert)
