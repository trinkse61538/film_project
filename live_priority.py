"""FilmOS 1.6.1: recent-film scheduling and a narrow, sourced identity exception.
Never overwrite release dates, never turn a daily/weekend number into a total.
"""
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
import re, os
from film_identity import norm

TZ=ZoneInfo('Asia/Ho_Chi_Minh')
ME_URL='https://v1.boxofficevietnam.com/movie/me-min-giao-keo-voi-quy/'
ME_NEW='https://boxofficevietnam.com/movie/me-min-giao-keo-voi-quy'
ME_NAMES={'me min','me min giao keo voi quy'}
ME_DATE='2026-12-02'; ME_BOV_DATE='2026-11-27'
ME_PROOF='https://moveek.com/phim/me-min/'
ME_PROOF2='https://www.galaxycine.vn/dat-ve/me-min/'
BOV_TERMS='https://v1.boxofficevietnam.com/pricing-plan/'
PRESS='https://tienphong.vn/nguy-co-lo-nang-voi-du-an-cua-thuy-ngan-steven-nguyen-post1901116.tpo'

def as_date(v):
    try:return date.fromisoformat(str(v))
    except (ValueError,TypeError):return None

def age(f,t):
    d=as_date(f.get('release_date_vn'));return (t.astimezone(TZ).date()-d).days if d else None

def vn(f):return 'VN' in {x.strip() for x in str(f.get('country','')).split(';')}
def names(f):return {norm(f.get('title')),norm(f.get('original_title'))}-{''}
def dirs(v):return {norm(x) for x in re.split(r'[;,/]',str(v or '')) if norm(x)}

def me_film(films):
    # A specific, independently corroborated title/date pair, not a fuzzy matching rule.
    possible=[f for f in films if vn(f) and str(f.get('release_year'))=='2026' and names(f)&ME_NAMES]
    if len(possible)!=1:return None
    f=possible[0]
    if f.get('release_date_vn')!=ME_DATE or (dirs(f.get('director')) and 'jack carry on' not in dirs(f.get('director'))):return None
    return f

def curated_url(f,films):
    hit=me_film(films)
    return ME_NEW if hit and hit['film_id']==f['film_id'] else ''

def match_me(rec,url,films):
    if url not in (ME_URL,ME_NEW) or not rec:return None
    if norm(rec.get('title'))!='me min giao keo voi quy':return None
    if rec.get('release_date_vn') not in (ME_DATE,ME_BOV_DATE):return None
    if rec.get('country') and norm(rec['country']) not in ('vn','viet nam','vietnam'):return None
    if dirs(rec.get('director')) and 'jack carry on' not in dirs(rec['director']):return None
    return me_film(films)

def match_me_new(rec,url,films):
    if url!=ME_NEW or norm(rec.get('title'))!='me min giao keo voi quy' or str(rec.get('source_year'))!='2026' or 'jack carry on' not in dirs(rec.get('director')) or norm(rec.get('country')) not in ('vn','viet nam','vietnam'):return None
    return me_film(films)

def recent(f,t):
    a=age(f,t);return vn(f) and a is not None and 0<=a<=30

def live_slot(t):
    local=t.astimezone(TZ);return local.date().isoformat(),str(local.hour//6)

def listed_ids(states,t):
    result=set()
    for r in states:
        if not str(r.get('state_id','')).startswith('live161:listed:') or r.get('result')!='listed_now':continue
        try:
            dt=datetime.fromisoformat(r['updated_at']);assert dt.tzinfo
            u=urlsplit(r['url']);assert u.scheme=='https' and u.netloc in ('moveek.com','www.moveek.com') and re.fullmatch(r'/phim/[a-z0-9-]+/?',u.path) and not u.query and not u.fragment
        except (KeyError,ValueError,TypeError,AssertionError):continue
        if timedelta(0)<=t-dt<timedelta(hours=24):result.add(r['state_id'].removeprefix('live161:listed:'))
    return result

def active(f,t,listed=()):
    a=age(f,t);return recent(f,t) or (vn(f) and f.get('film_id') in listed and a is not None and 0<=a<=90)

def priority_due(f,history,c,t,old_due,listed=()):
    if not active(f,t,listed):return old_due(f,history,c,t)
    from revenue_lifecycle import verified_period
    for r in history:
        if r.get('film_id')!=f['film_id'] or urlsplit(r.get('source_url','')).hostname not in ('boxofficevietnam.com','v1.boxofficevietnam.com'):continue
        if not (verified_period(r) or str(r.get('snapshot_id','')).startswith(('bov161v1:','bov162v1:'))):continue
        try:dt=datetime.fromisoformat(r['captured_at']);assert dt.tzinfo
        except (KeyError,ValueError,AssertionError,TypeError):continue
        if dt<=t and live_slot(dt)==live_slot(t):return False
    return True

def priority_key(f,known,t,listed=()):
    a=age(f,t)
    if a is None:return (5,0)
    if active(f,t,listed):return (0 if f['film_id'] not in known else 1,0 if f['film_id'] in listed else 1)
    if -14<=a<0:return (2,0)
    if 30<a<=90:return (3,0)
    return (4,0)

def generic_detail_amount(html,rec,url):
    # ONLY curated default legacy detail; source pricing documents free per-film totals.
    # Reject any visible competing period label, date filters, conflicting amount or absent title.
    if url!=ME_URL or not rec or not rec.get('amount'):return None
    from bov_live import visible, LABELS
    from revenue import parse_amount
    s=visible(html)
    if s.select_one('input[type=date],select[name*=period],input[name*=start_date],input[name*=end_date],select[name*=range]'):return None
    lines=[' '.join(v.split()) for v in s.stripped_strings];amounts=[]
    for i,line in enumerate(lines):
        label,sep,val=line.partition(':');n=norm(label)
        if n in LABELS or n in {'doanh thu hom nay','doanh thu ngay','doanh thu cuoi tuan','doanh so hom nay','doanh so cuoi tuan','doanh so trong ky','doanh thu trong ky'}:return None
        if n!='doanh so':continue
        v=val.strip() if sep and val.strip() else (lines[i+1] if i+1<len(lines) else '')
        amount=parse_amount(v)
        if amount is None and i+2<len(lines):amount=parse_amount(v+' '+lines[i+2])
        if amount is not None:amounts.append(amount)
    return amounts[0] if len(amounts)==1 and amounts[0]==rec['amount'] else None

def allow_generic():return os.getenv('BOV_LEGACY_DETAIL_TOTAL_ALLOWED','').lower()=='true'

def stage_candidate(book,f,n,day,url,note,read,upsert):
    from enrich import key
    if not f or not n or not as_date(day) or day<f.get('release_date_vn',''):return False
    # Do not overwrite prior decisions or repeatedly create rows awaiting review.
    rows=read(book,'SOURCE_IMPORT');fid=f['film_id'];iid='live161:'+key(fid,url,day,n)
    if any(r.get('import_id')==iid or (r.get('film_id')==fid and r.get('source_url')==url and r.get('as_of')==day) or (r.get('film_id')==fid and r.get('kind')=='revenue' and r.get('approval') in ('pending','approved') and r.get('result')!='applied') for r in rows):return False
    upsert(book,'SOURCE_IMPORT',[dict(import_id=iid,kind='revenue',film_id=fid,title=f['title'],release_year=str(f['release_year']),field='',value=str(n),as_of=day,scope='VN',revenue_period='total',source_url=url,approval='pending',result='review: '+note,processed_at='')]);return True

def press_fallback(book,films,history,t,read,upsert):
    f=me_film(films);today=t.astimezone(TZ).date().isoformat()
    if not f or not recent(f,t) or today<'2026-12-08':return False
    from revenue import latest_rows
    if any(r['film_id']==f['film_id'] for r in latest_rows(history)):return False
    # Published 08 Dec; the article's underlying weekend observation may be earlier.
    return stage_candidate(book,f,26370000000,'2026-12-08',PRESS,'Tiền Phong 08/12/2026: tổng 26,37 tỷ; ngày bài báo là mốc công bố, kiểm tra kỳ và quyền sử dụng trước duyệt. Không phải doanh thu cuối kỳ.',read,upsert)
