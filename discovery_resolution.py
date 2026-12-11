"""FilmOS 1.6.7.3. Public calendar normalization and persistent identity reconciliation.
No fuzzy merges, no revenue writes, no robots/permission bypass.
"""
import os, re, uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit, urlunsplit
from film_identity import norm, names

COUNTRY_REF=re.compile(r'ref=country-[1-9][0-9]{0,4}')
DATE_TOKEN=re.compile(r'(?<![\d/])([0-9]{1,2})\s*[/.-]\s*([0-9]{1,2})(?:\s*[/.-]\s*([0-9]{4}))?(?![\d/])')

def moveek_clean(u):
    """Only strip the observed country-list attribution parameter, never arbitrary query."""
    from calendar_expansion import url_ok
    try:
        p=urlsplit(u)
        if p.query and not COUNTRY_REF.fullmatch(p.query):return ''
        clean=urlunsplit((p.scheme,p.netloc,p.path,'',p.fragment))
        return clean if url_ok('MOVEEK',clean) else ''
    except (ValueError,TypeError):return ''

def moveek_annual(soup,url,year):
    from calendar_expansion import annual_heading, canonical, dmy
    heading=annual_heading(soup,year);out={};tracked=0;valid=0
    def title_ok(t):return 2<=len(t)<=180 and bool(re.search('[a-z]',norm(t))) and not norm(t).startswith(('phim viet','xem them','mua ve','lich chieu'))
    if heading:
        for a in soup.select('a[href]'):
            if a.find_parent(['aside','footer','nav','header']):continue
            raw=urljoin(url,a['href']);u=moveek_clean(raw)
            if not u:continue
            valid+=1;tagged=bool(COUNTRY_REF.fullmatch(urlsplit(raw).query));tracked+=tagged
            v=a.get_text(' ',strip=True);h=a.find(['h2','h3','h4']);title=h.get_text(' ',strip=True) if h else v
            # Date and title in same anchor, in either order.
            lead=re.fullmatch(r'\s*'+DATE_TOKEN.pattern+r'\s+(.+)',v)
            tail=re.fullmatch(r'(.+?)\s+'+DATE_TOKEN.pattern+r'\s*',v)
            ds=[]
            if lead:ds=[lead.groups()[:3]];title=lead[4].strip()
            elif tail:ds=[tail.groups()[1:]];title=tail[1].strip()
            elif tagged or a.find_parent(['h2','h3','h4']) or h:
                # Actual layout may use a heading and a neighboring date. Require one film
                # URL and one date in the nearest small card; never scan the whole list.
                if not title_ok(title):continue
                for parent in list(a.parents)[:4]:
                    if parent.name in ('body','html','main','section','article'):break
                    text=parent.get_text(' ',strip=True)
                    if len(text)>380:break
                    if norm(title) not in norm(text):continue
                    urls={moveek_clean(urljoin(url,x['href'])) for x in parent.select('a[href]')}-{''}
                    if urls!={u}:continue
                    matches=set(DATE_TOKEN.findall(text))
                    if len(matches)==1:ds=list(matches);break
                    if len(matches)>1:break
            if len(ds)!=1 or not title_ok(title):continue
            d,m,y=ds[0];dt=dmy(d,m,y or year)
            if not dt or dt.year!=year:continue
            row=dict(source='MOVEEK',source_url=u,title=title,date=dt.isoformat(),country=True,director='',kind='annual')
            k=canonical('MOVEEK',u)
            if k in out:
                if out[k] and (norm(out[k]['title']),out[k]['date'])!=(norm(title),row['date']):out[k]=None
            else:out[k]=row
    result=[r for r in out.values() if r]
    print('MOVEEK_DIAG1673',f'year={year}; heading={int(heading)}; movie_links={valid}; country_ref={tracked}; dated={len(result)}',flush=True)
    return result

def reconcile(book,read,write,t):
    """Promote fresh persisted candidates with exact corroboration; no implied date changes."""
    import calendar_expansion as c
    today=t.astimezone(c.TZ).date();stamp=t.isoformat(timespec='seconds');films=read(book,'FILMS');rows=read(book,'UPCOMING_PROJECTS');changes=[]
    def fresh(p):
        src=c.source_for(p.get('source_url',''));seen=c.day(str(p.get('updated_at',''))[:10]);d=c.day(p.get('planned_release_date'))
        return bool(str(p.get('project_id','')).startswith(c.PREFIX) and src and c.enabled(src) and seen and today-timedelta(days=14)<=seen<=today and c.in_window(d,today))
    evidence=[p for p in rows if fresh(p) and p.get('verification_status')=='public_verified']
    blocked={norm(p.get('title')) for p in rows if p.get('verification_status') in ('rejected','review')}
    for p in rows:
        if p.get('verification_status')!='candidate' or not fresh(p):continue
        title=norm(p.get('title'));dt=p['planned_release_date'];src=c.source_for(p['source_url']);hits=[f for f in films if title in names(f)]
        if not title or title in blocked or len(hits)>1:continue
        f=hits[0] if hits else {};aliases=names(f)|{title}
        if aliases&blocked:continue
        if f and (not c.is_vn(f) or str(f.get('status','')).lower() in c.STOP or (f.get('release_date_vn') and f['release_date_vn']!=dt) or (p.get('film_id') and p['film_id']!=f['film_id'])):continue
        if f and p.get('director') and f.get('director') and not c.director_ok(p,f):continue
        if not f and p.get('film_id'):continue
        related=[x for x in evidence if norm(x.get('title')) in aliases]
        if any(x['planned_release_date']!=dt for x in related):continue
        if any(x.get('verification_status')=='public_verified' and not str(x.get('project_id','')).startswith(('up1671:','up1672:','up1673:')) and norm(x.get('title')) in aliases and x.get('planned_release_date') and x['planned_release_date']!=dt for x in rows):continue
        independent=[x for x in related if c.source_for(x['source_url'])!=src and norm(x.get('title'))==title and (not x.get('director') or not p.get('director') or c.director_ok(p,x)) and (not x.get('film_id') or not f or x['film_id']==f['film_id'])]
        if not independent and not (f and c.director_ok(p,f)):continue
        # Do not refresh the observed timestamp: corroboration is not a new source observation.
        changes.append(dict(project_id=p['project_id'],film_id=f.get('film_id',''),verification_status='public_verified'))
    if changes:write(book,'UPCOMING_PROJECTS',changes)
    print(f'IDENTITY1673 candidates={sum(p.get("verification_status")=="candidate" and fresh(p) for p in rows)}; promoted={len(changes)}',flush=True)
    return len(changes)

# Opt-in discovery of early projects from public VTV cinema articles. Candidates only:
# prose and editorial italics cannot establish a unique film ID or exact theatrical date.
PRESS_FLAG='VTV_PROJECT_DISCOVERY_ALLOWED'
PRESS_HOSTS={'vtv.vn','www.vtv.vn'}
PRESS_LIST='https://vtv.vn/van-hoa-giai-tri/dien-anh.htm'
PRESS_SEEDS=['https://vtv.vn/loat-phim-2027-san-sang-hen-ngay-gap-khan-gia-100261111153441491.htm']
PRESS_PREFIX='up1673:press:'
STAGES=[('hau ky','Hậu kỳ'),('dong may','Đóng máy'),('khai may','Khai máy'),('bam may','Khai máy'),('ghi hinh','Đang sản xuất'),('dang quay','Đang sản xuất'),('casting','Casting'),('tuyen vai','Casting'),('cong bo','Công bố'),('du an','Dự án công bố'),('du kien ra mat','Dự kiến ra mắt')]

def press_url(u):
    try:
        p=urlsplit(u);return p.scheme=='https' and p.netloc in PRESS_HOSTS and not p.query and not p.fragment and bool(re.fullmatch(r'/[a-z0-9-]+-[0-9]{10,25}\.htm',p.path))
    except (TypeError,ValueError):return False

def press_links(soup):
    out={}
    for a in soup.select('a[href]'):
        if a.find_parent(['aside','footer','nav','header']):continue
        u=urljoin(PRESS_LIST,a['href']);title=a.get_text(' ',strip=True);n=norm(title)
        if press_url(u) and ('phim' in n or 'dien anh' in n) and any(k in n for k,_ in STAGES):out[u]=title
    return list(out)

def press_candidates(soup,u,t):
    from calendar_expansion import key
    if not press_url(u):return []
    h=soup.select_one('h1');body=soup.select_one('article .detail-content, .detail-content, .detail__content, .article-content, article')
    if not h or not body:return []
    context=norm(h.get_text(' ',strip=True)+' '+body.get_text(' ',strip=True)[:1800])
    if not any(x in context for x in ('dien anh viet','phim viet','phim dien anh','man anh rong','phim chieu rap')):return []
    if any(x in norm(h.get_text(' ',strip=True)) for x in ('phim truyen hinh','phim vtv','tap phim')):return []
    found={}
    for p in body.select('p'):
        if p.find_parent(['figure','figcaption','aside','blockquote','footer','nav']):continue
        v=p.get_text(' ',strip=True);n=norm(v)
        if not any(x in n for x in ('phim','du an','tac pham')) or any(x in n for x in ('phim truyen hinh','da ra rap','tung ra rap','da phat hanh')):continue
        stage=next((label for word,label in STAGES if word in n),None)
        if not stage:continue
        # One explicit italicized title in the same paragraph; ambiguous mentions skipped.
        ts={x.get_text(' ',strip=True).strip('“”"').strip() for x in p.select('i,em')};ts={x for x in ts if 2<=len(x)<=110 and re.search('[a-z]',norm(x))}
        if len(ts)!=1:continue
        title=next(iter(ts));nt=norm(title)
        if nt.startswith(('phim ','dien anh ','dao dien ')):continue
        pid=PRESS_PREFIX+key(u,nt)
        found[pid]=dict(project_id=pid,title=title,stage=stage+' · VTV (ứng viên)',source_url=u,updated_at=t.isoformat(timespec='seconds'),verification_status='candidate')
    return list(found.values())

def run_press(book,t=None,read=None,write=None,fetch=None):
    if os.getenv(PRESS_FLAG,'').lower()!='true':return 0
    from store import read_rows,upsert
    from multi_revenue import Fetcher,HOSTS,PageError,SourceStop,soup_of
    from calendar_expansion import key
    t=t or datetime.now(timezone.utc);stamp=t.isoformat(timespec='seconds');read=read or read_rows;write=write or upsert;HOSTS['VTV_PROJECT']=PRESS_HOSTS
    state={r['state_id']:r for r in read(book,'REVENUE_DISCOVERY_STATE')};root=PRESS_PREFIX+'root'
    if state.get(root,{}).get('next_due','')>stamp:print('PRESS1673 cooldown',flush=True);return 0
    fetch=fetch or Fetcher('VTV_PROJECT',limit=12);old={r['project_id']:r for r in read(book,'UPCOMING_PROJECTS')};films=read(book,'FILMS');changes=[];updates=[];errors=0;n=0;found=[]
    try:
        links=press_links(soup_of(fetch(PRESS_LIST)))
        # The dated, source-checked bootstrap article is only useful during this expansion sprint.
        seeds=PRESS_SEEDS if t.date().isoformat()<='2027-03-01' else []
        urls=list(dict.fromkeys(seeds+links))
        due=[u for u in urls if state.get(PRESS_PREFIX+key(u),{}).get('next_due','')<=stamp]
        due.sort(key=lambda u:state.get(PRESS_PREFIX+key(u),{}).get('updated_at',''))
        for u in due[:6]:
            n+=1;result='observed'
            try:
                h=fetch(u);candidates=press_candidates(soup_of(h),u,t);found.extend(candidates)
                for p in candidates:
                    title=norm(p['title']);prev=old.get(p['project_id'])
                    if prev or any(title in names(f) for f in films) or any(norm(r.get('title'))==title for r in list(old.values())+changes):continue
                    changes.append(p)
            except PageError:errors+=1;result='page_error'
            updates.append(dict(state_id=PRESS_PREFIX+key(u),url=u,updated_at=stamp,next_due=(t+timedelta(days=7 if result=='observed' else 1)).isoformat(timespec='seconds'),result=result))
    except (PageError,SourceStop) as e:errors+=1;print('PRESS1673 source stop/error',str(e),flush=True)
    updates.append(dict(state_id=root,url=PRESS_LIST,updated_at=stamp,next_due=(t+timedelta(hours=24)).isoformat(timespec='seconds'),result='partial' if errors else 'checked'))
    if changes:write(book,'UPCOMING_PROJECTS',changes)
    write(book,'REVENUE_DISCOVERY_STATE',updates)
    msg=f'articles={n}; extracted={len(found)}; new_candidates={len(changes)}; errors={errors}';print('PRESS1673',msg,flush=True)
    write(book,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=stamp,finished_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),source='VTV_PROJECT_1673',status='partial' if errors else 'success',rows_written=str(len(changes)),message=msg)])
    return len(changes)
