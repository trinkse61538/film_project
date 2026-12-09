"""Additive enrichment; all third-party data must be authorized before enablement."""
import hashlib, os, re, time, unicodedata
from datetime import date, datetime, timezone
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup
from store import read_rows, upsert
from film_identity import tmdb_id

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def key(*parts): return hashlib.sha256('|'.join(map(str,parts)).encode()).hexdigest()[:24]
def norm(v):
    return ' '.join(re.sub(r'[^a-z0-9]+',' ',''.join(c for c in unicodedata.normalize('NFD',str(v).lower().replace('đ','d')) if unicodedata.category(c)!='Mn')).split())
def url_ok(v):
    p=urlparse(str(v)); return p.scheme=='https' and bool(p.hostname) and not p.username and not p.password

def metadata(d):
    vn=[r for g in d.get('release_dates',{}).get('results',[]) if g.get('iso_3166_1')=='VN' for r in g.get('release_dates',[]) if r.get('type') in (2,3) and r.get('release_date')]
    runtime=d.get('runtime') or ''
    hint='short_candidate' if isinstance(runtime,int) and 0<runtime<40 else ('feature_length_candidate' if isinstance(runtime,int) and runtime>=40 else 'unknown')
    trailers=[v for v in d.get('videos',{}).get('results',[]) if v.get('site')=='YouTube' and v.get('type')=='Trailer' and re.fullmatch(r'[A-Za-z0-9_-]{11}',v.get('key',''))]
    trailers.sort(key=lambda v:bool(v.get('official')),reverse=True)
    poster=d.get('poster_path') or ''
    return dict(film_id='tmdb:'+str(d['id']),runtime_minutes=runtime,poster_path=poster if re.fullmatch(r'/[A-Za-z0-9_.-]+',poster) else '',synopsis=(d.get('overview') or '')[:3000],trailer_url='https://www.youtube.com/watch?v='+trailers[0]['key'] if trailers else '',vn_release_type='theatrical' if any(r['type']==3 for r in vn) else ('limited_theatrical' if vn else 'unknown'),format_hint=hint,source_url='https://www.themoviedb.org/movie/'+str(d['id']),updated_at=now())

def enrich_tmdb(book, fetch, limit=120):
    films=read_rows(book,'FILMS'); old={x['film_id']:x for x in read_rows(book,'FILM_METADATA')}; out=[]; errors=0
    candidates=[x for x in films if tmdb_id(x) and (not old.get(x['film_id']) or old[x['film_id']].get('updated_at','')[:10] < (date.today().replace(day=1)).isoformat())]
    candidates.sort(key=lambda x:(bool(old.get(x['film_id'])),old.get(x['film_id'],{}).get('updated_at',''),x['film_id']))
    for f in candidates[:limit]:
        try: out.append({**metadata(fetch('movie/'+tmdb_id(f),language='vi-VN',append_to_response='release_dates,videos')),'film_id':f['film_id']})
        except requests.RequestException: errors+=1
        if len(out)>=40: upsert(book,'FILM_METADATA',out); out=[]
    upsert(book,'FILM_METADATA',out)
    return min(limit,len(candidates))-errors, f'Metadata attempts={min(limit,len(candidates))}; errors={errors}; remaining={max(0,len(candidates)-limit)}'

def match_film(row, films):
    fid=row.get('film_id',''); title=norm(row.get('title','')); year=str(row.get('release_year',''))
    if fid:
        match=[x for x in films if x['film_id']==fid]
        if len(match)!=1:return None,'unknown film_id'
        if title and title not in [norm(match[0].get(k,'')) for k in ('title','original_title')]:return None,'film_id/title mismatch'
        if year and year!=match[0].get('release_year'):return None,'film_id/year mismatch'
        return match[0],''
    if not title or not re.fullmatch(r'\d{4}',year):return None,'film_id or title+year required'
    match=[x for x in films if x.get('release_year')==year and title in [norm(x.get(k,'')) for k in ('title','original_title')]]
    if len(match)!=1:return None,'no unique exact title/year match'
    return None,'candidate film_id='+match[0]['film_id']+'; fill film_id and approve again'

def iso_date(v):
    try: return date.fromisoformat(v).isoformat()==v
    except (ValueError,TypeError):return False

def import_record(r, films):
    if not url_ok(r.get('source_url','')):raise ValueError('HTTPS source_url required')
    kind=r.get('kind','').lower(); value=r.get('value','').strip(); asof=r.get('as_of','')
    f, err=match_film(r,films)
    if not f:raise ValueError(err)
    fid=f['film_id']; source=r['source_url']; field=r.get('field','')
    if kind=='revenue':
        if not re.fullmatch(r'\d{1,16}',value) or not iso_date(asof) or asof>date.today().isoformat() or r.get('scope')!='VN' or r.get('revenue_period')!='total':raise ValueError('total VN revenue in integer VND and past/current ISO as_of required')
        return 'BOX_OFFICE',dict(snapshot_id='import:'+key(fid,source,asof,'total','VN'),film_id=fid,as_of=asof,revenue_period='total',revenue_vnd=value,scope='VN',source_url=source,captured_at=now())
    if kind=='film':
        if field not in ('production_year','distributor','release_date_vn','budget_vnd'):raise ValueError('unsupported film field')
        if not value:raise ValueError('value required')
        if field=='production_year' and (not re.fullmatch(r'\d{4}',value) or not 1800<=int(value)<=date.today().year):raise ValueError('production year invalid')
        if field=='release_date_vn' and not iso_date(value):raise ValueError('ISO release date required')
        if field=='budget_vnd' and not re.fullmatch(r'\d{1,16}',value):raise ValueError('integer VND required')
        return 'FIELD_EVIDENCE',dict(evidence_id='import:'+key(fid,field,value,source),film_id=fid,field=field,value=value,source_url=source,status='approved',captured_at=now())
    if kind=='project':
        if field!='planned_release_date' or not iso_date(value):raise ValueError('project requires planned_release_date in ISO')
        return 'UPCOMING_PROJECTS',dict(project_id='import:'+key(fid,source),film_id=fid,title=f['title'],stage='Lịch phát hành công bố',planned_release_date=value,source_url=source,updated_at=now(),verification_status='public_verified')
    if kind=='news':
        if not value or not iso_date(asof):raise ValueError('news title and ISO publication date required')
        return 'NEWS',dict(news_id='import:'+key(source),film_id=fid,title=value[:300],published_at=asof,source_url=source,verification_status='public_verified')
    raise ValueError('unsupported kind')

def process_imports(book):
    films=read_rows(book,'FILMS'); imports=read_rows(book,'SOURCE_IMPORT'); n=0; failed=0
    for r in imports:
        if r.get('approval')!='approved' or r.get('result')=='applied':continue
        try:
            tab, record=import_record(r,films)
            upsert(book,tab,[record]); result='applied';n+=1
        except ValueError as e:result='review: '+str(e);failed+=1
        upsert(book,'SOURCE_IMPORT',[dict(import_id=r['import_id'],result=result,processed_at=now())])
    return n,f'Approved imports applied={n}; review={failed}'

def wikidata(book,limit=150,fetch=None,sleep=time.sleep):
    """Small independent batches; preserve successful batches on network failures."""
    fetch=fetch or requests.get
    existing={r['evidence_id'] for r in read_rows(book,'FIELD_EVIDENCE')}; films=read_rows(book,'FILMS')
    ids=sorted({x['film_id'].split(':')[1] for x in films if re.fullmatch(r'tmdb:\d+',x['film_id'])})
    if not ids:return 0,'No TMDB IDs','success'
    offset=(date.today().toordinal()*limit)%len(ids); ids=(ids[offset:]+ids[:offset])[:limit]
    written=0; checked=0; failed=0; consecutive=0; errors=set()
    for i in range(0,len(ids),15):
        batch=ids[i:i+15];values=' '.join('"'+x+'"' for x in batch)
        q='SELECT DISTINCT ?item ?mid ?distributorLabel WHERE { VALUES ?mid { '+values+' } ?item wdt:P4947 ?mid; wdt:P750 ?distributor. SERVICE wikibase:label { bd:serviceParam wikibase:language "vi,en". } } LIMIT 500'
        bindings=None; stop=False
        for attempt in range(2):
            try:
                res=fetch('https://query.wikidata.org/sparql',params={'query':q,'format':'json'},headers={'User-Agent':'FilmOS/1.3.3 (https://film.khaitringuyen.com; research metadata)','Accept':'application/sparql-results+json'},timeout=(8,25));res.raise_for_status()
                bindings=res.json()['results']['bindings']
                if not isinstance(bindings,list):raise ValueError('invalid response')
                break
            except (requests.RequestException, ValueError, KeyError, TypeError) as e:
                code=getattr(getattr(e,'response',None),'status_code',None)
                errors.add('HTTP_'+str(code) if code else type(e).__name__)
                if code in (401,403,429,451):stop=True;break
                if code and code<500 and code!=408:break
                if attempt==0:sleep(4)
        if bindings is None:
            failed+=len(batch);consecutive+=1
            if stop or consecutive>=2:break
            continue
        checked+=len(batch);consecutive=0;out=[]
        for r in bindings:
            try:
                mid=r['mid']['value'];val=r['distributorLabel']['value'];source=r['item']['value'].replace('http://','https://',1)
                if mid not in batch or not val or not re.fullmatch(r'https://www.wikidata.org/entity/Q[1-9]\d*',source):continue
            except (KeyError,TypeError,AttributeError):continue
            fid='tmdb:'+mid;eid='wd:'+key(fid,'distributor',val,source)
            if eid not in existing:out.append(dict(evidence_id=eid,film_id=fid,field='distributor',value=val,source_url=source,status='pending',captured_at=now()));existing.add(eid)
        # Sheet errors propagate; only source fetch failures are nonfatal.
        written+=upsert(book,'FIELD_EVIDENCE',out)
        sleep(1)
    status='success' if checked==len(ids) else ('partial' if checked else 'failed')
    return written,f'Wikidata candidates; checked={checked}/{len(ids)}; failed={failed}; deferred={len(ids)-checked-failed}; errors={",".join(sorted(errors)) or "none"}; territory not inferred',status

def feeds(book):
    """Operator-approved RSS/Atom URLs. Titles/links only; no automatic factual extraction."""
    from email.utils import parsedate_to_datetime
    existing={r['news_id'] for r in read_rows(book,'NEWS')}; out=[]
    for cfg in read_rows(book,'FEED_CONFIG'):
        if cfg.get('enabled')!='true' or not url_ok(cfg.get('url','')):continue
        res=requests.get(cfg['url'],headers={'User-Agent':'FilmOS/1.1 (https://film.khaitringuyen.com)'},timeout=25,stream=True);res.raise_for_status()
        with res:
            raw=b''
            for chunk in res.iter_content(65536):
                raw+=chunk
                if len(raw)>2_000_000:raise ValueError('Feed too large')
        soup=BeautifulSoup(raw,'xml')
        for item in soup.find_all(['item','entry'],limit=50):
            t=item.find('title'); link=item.find('link'); d=item.find(['pubDate','published','updated']); title=t.get_text(strip=True) if t else ''; url=(link.get('href') or link.get_text(strip=True)) if link else ''
            if not title or not url_ok(url):continue
            eid='rss:'+key(url)
            if eid in existing:continue
            published=''
            if d:
                try:published=parsedate_to_datetime(d.get_text(strip=True)).date().isoformat()
                except (ValueError,TypeError):
                    rawdate=d.get_text(strip=True)[:10];published=rawdate if iso_date(rawdate) else ''
            out.append(dict(news_id=eid,title=title[:300],source_url=url,published_at=published,verification_status='pending'));existing.add(eid)
    return upsert(book,'NEWS',out),'RSS candidates only; no inferred project data'
