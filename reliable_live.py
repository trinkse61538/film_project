"""FilmOS 1.6.2: public legacy detail, conservative evidence fallback, live health.
Never bypass source permissions, robots, login, or existing cooldowns.
"""
import os, re, uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from collections import Counter
from bs4 import BeautifulSoup
import live_priority as lp
from film_identity import norm

LEGACY_HOST='v1.boxofficevietnam.com'
PERIODS={'doanh thu hom nay','doanh thu ngay','doanh thu cuoi tuan','doanh so hom nay','doanh so ngay','doanh so cuoi tuan','doanh so trong ky','doanh thu trong ky','doanh thu tuan','doanh so tuan','doanh thu hang ngay','doanh so hang ngay'}
TOTALS={'tong doanh thu','tong doanh so','doanh thu tich luy','doanh thu toan ky','tong doanh thu tich luy'}
PREFIXES=('bov149:','bov149v1:','bov161v1:','bov162v1:')

def safe_detail(url):
    try:
        p=urlsplit(url);return p.scheme=='https' and p.netloc==LEGACY_HOST and not p.query and not p.fragment and bool(re.fullmatch(r'/movie/[a-z0-9-]+/',p.path))
    except (ValueError,TypeError):return False

def recheck_old_parser(url,state):
    return safe_detail(url) and state.get('result')=='legacy_total_or_identity_unconfirmed'

def recheck_opt_in(url,state,fid,imports,now):
    """One permission-transition retry; never override robots/HTTP/decrease cooldowns.
    Old v1.6.2 ambiguous failures qualify only with matching staged evidence.
    New explicit awaiting-opt-in state qualifies directly; next parse replaces it.
    """
    if os.getenv('BOV_LEGACY_TOTAL_V162_ALLOWED','').lower()!='true' or not fid or not safe_detail(url):return False
    reason=state.get('result')
    if reason not in ('legacy_total_or_identity_unconfirmed_162','legacy_awaiting_opt_in_164'):return False
    stamp=parsed_time(state.get('updated_at')); due=parsed_time(state.get('next_due'))
    if not stamp or not due or not stamp<=now<due:return False
    if reason=='legacy_awaiting_opt_in_164':return True
    day=stamp.astimezone(lp.TZ).date().isoformat()
    return any(r.get('film_id')==fid and r.get('source_url')==url and r.get('kind')=='revenue' and r.get('scope')=='VN' and r.get('revenue_period')=='total' and r.get('as_of')==day and r.get('approval') in ('pending','approved') and str(r.get('result','')).startswith(('review: v1.6.2: nhãn Doanh số','applied')) and str(r.get('import_id','')).startswith('live161:') for r in imports)

def visible(html):
    s=BeautifulSoup(html,'html.parser')
    for el in s.select('script,style,noscript,template,[hidden],[aria-hidden="true"],.hidden,.d-none,.sr-only,[style]'):
        if el.parent and (el.name in ('script','style','noscript','template') or el.has_attr('hidden') or el.get('aria-hidden')=='true' or set(el.get('class',[]))&{'hidden','d-none','sr-only'} or re.search(r'display\s*:\s*none|visibility\s*:\s*hidden',el.get('style',''),re.I)):el.decompose()
    return s

def identity(rec,url,films,slug_ids):
    """Unique curated alias OR exact VN catalogue name and exact release date.
    No generic title-prefix or date tolerance; no automatic release-date change.
    """
    if not rec or not safe_detail(url):return None
    if rec.get('country') and norm(rec['country']) not in ('vn','viet nam','vietnam'):return None
    f=lp.match_me(rec,url,films)
    if f:return f if slug_ids=={f['film_id']} else None
    title=norm(rec.get('title'));dt=lp.as_date(rec.get('release_date_vn'))
    if not title or not dt:return None
    hits=[f for f in films if lp.vn(f) and title in lp.names(f) and f.get('release_date_vn')==dt.isoformat()]
    if len(hits)!=1:return None
    f=hits[0];a,b=lp.dirs(rec.get('director')),lp.dirs(f.get('director'))
    if a and b and not a&b:return None
    return f if slug_ids=={f['film_id']} else None

def legacy_amount(html,rec,url):
    """Read the public default film detail layout ONLY, not a ranking/period page.
    Requires one visible film heading, one generic amount, and no period controls.
    Source pricing describes per-film total; opt-in is still required for publication.
    """
    if not safe_detail(url) or not rec or not rec.get('amount') or not lp.as_date(rec.get('release_date_vn')):return None
    from revenue import parse_amount
    s=visible(html)
    if s.select_one('input[type=date],select[name*=period],input[name*=start_date],input[name*=end_date],select[name*=range],input[name*=from_date],input[name*=to_date]'):return None
    title=norm(rec.get('title'));headings=[norm(re.sub(r'^Doanh số phòng vé phim\s+','',h.get_text(' ',strip=True),flags=re.I)) for h in s.select('h1,h2,h3')]
    if headings.count(title)!=1:return None
    lines=[' '.join(x.split()) for x in s.stripped_strings]; hits=[];generic_count=0;seen_title=False
    for i,line in enumerate(lines):
        label,sep,val=line.partition(':');n=norm(label)
        if norm(re.sub(r'^Doanh số phòng vé phim\s+','',line,flags=re.I))==title:seen_title=True
        if n in TOTALS or n in PERIODS or re.match(r'^(?:doanh thu|doanh so) (?:theo|trong|tu ngay|ngay|tuan|thang|cuoi tuan|hom nay)\b',n):return None
        if n!='doanh so':continue
        generic_count+=1
        if not seen_title:return None
        v=val.strip() if sep and val.strip() else (lines[i+1] if i+1<len(lines) else '')
        a=parse_amount(v)
        if a is None and not (sep and val.strip()) and i+2<len(lines) and re.fullmatch(r'[\d,.]+',v) and lines[i+2].lower() in ('đ','₫','vnd'):a=parse_amount(v+' '+lines[i+2])
        if a is not None:hits.append(a)
    return hits[0] if generic_count==1 and len(hits)==1 and hits[0]==rec['amount'] else None

def generic_allowed(f,url,films):
    if os.getenv('BOV_LEGACY_TOTAL_V162_ALLOWED','').lower()=='true':return True
    # Retain the earlier explicit opt-in for the specific regression only.
    return url==lp.ME_URL and lp.allow_generic() and (lp.me_film(films) or {}).get('film_id')==f.get('film_id')

def parsed_time(v):
    try:
        t=datetime.fromisoformat(str(v).replace('Z','+00:00'));return t if t.tzinfo else None
    except (ValueError,TypeError):return None

def observed(r):
    try:
        u=urlsplit(r.get('source_url',''));sid=str(r.get('snapshot_id',''));n=int(r.get('revenue_vnd',''))
        return u.scheme=='https' and ((u.netloc=='boxofficevietnam.com' and sid.startswith('bov149:')) or (u.netloc==LEGACY_HOST and sid.startswith(PREFIXES[1:]))) and n>0 and r.get('scope')=='VN' and r.get('revenue_period')=='total' and lp.as_date(r.get('as_of')) and parsed_time(r.get('captured_at'))
    except (ValueError,TypeError):return False

def fallback_candidates(films,history,evidence,t,listed=()):
    """Reuse only dated, linked, verified alternative source evidence; manual review.
    No fetching extra endpoints or replacing an equal/newer accepted observation.
    """
    latest={}
    for r in history:
        d=lp.as_date(r.get('as_of'))
        if d and r.get('scope')=='VN' and r.get('revenue_period')=='total' and str(r.get('revenue_vnd','')).isdigit():latest[r.get('film_id')]=max(d,latest.get(r.get('film_id'),d))
    by={f['film_id']:f for f in films if lp.active(f,t,listed)};today=t.astimezone(lp.TZ).date();out=[]
    for r in evidence:
        f=by.get(r.get('film_id'));d=lp.as_date(r.get('as_of'));n=str(r.get('revenue_vnd',''))
        try:u=urlsplit(r.get('source_url',''))
        except (ValueError,TypeError):continue
        flag={'CINEMATONE':'CINEMATONE_ALLOWED','DOANHTHUPHIM':'DOANHTHUPHIM_ALLOWED','PRESS':'PRESS_REVENUE_ALLOWED','DANTRI':'DANTRI_REVENUE_ALLOWED','TIENPHONG':'TIENPHONG_REVENUE_ALLOWED'}.get(r.get('source'))
        if not flag or os.getenv(flag,'').lower()!='true':continue
        if not f or not d or not (today-timedelta(days=7)<=d<=today) or d<lp.as_date(f['release_date_vn']) or (f['film_id'] in latest and d<=latest[f['film_id']]):continue
        if r.get('status') not in ('verified','approved') or r.get('scope')!='VN' or r.get('revenue_period')!='total' or r.get('currency')!='VND' or not n.isdigit() or not 0<int(n)<10**13:continue
        if u.scheme!='https' or u.username or u.password or u.netloc not in {'cinematone.info','www.cinematone.info','doanhthuphim.vn','www.doanhthuphim.vn','tienphong.vn','dantri.com.vn','vietnamnet.vn','thanhnien.vn','tuoitre.vn','vnexpress.net'}:continue
        out.append((f,int(n),d.isoformat(),r['source_url']))
    return sorted(out,key=lambda x:(x[2],x[1]),reverse=True)

def fallback(book,films,history,t,listed,read,write,only_film=None):
    if only_film:films=[f for f in films if f['film_id']==only_film]
    count=0;seen=set()
    for f,n,d,u in fallback_candidates(films,history,read(book,'REVENUE_EVIDENCE'),t,listed):
        if f['film_id'] in seen:continue
        seen.add(f['film_id'])
        if lp.stage_candidate(book,f,n,d,u,'v1.6.2: bằng chứng nguồn thay thế đã liên kết; kiểm tra kỳ và quyền trước duyệt',read,write):count+=1
    return count

def health_status(logs,out):
    states={r.get('status') for r in logs}
    counts=Counter()
    for r in logs:
        for k,v in re.findall(r'(\w+)=(\d+)',r.get('message','')):counts[k]+=int(v)
    if out:return 'partial' if states&{'failed','partial'} or counts['decrease_review'] else 'success'
    if states&{'failed','partial'} or counts['decrease_review'] or counts['source_unavailable'] or counts['blocked'] or counts['page_error'] or (counts['eligible'] and counts['permission_disabled']==len(logs)):return 'no_new_degraded'
    if not counts['attempted'] and (counts['source_cooldown'] or counts['cooldown']):return 'cooldown'
    if counts['duplicate_slot_amount'] or counts['verified']:return 'no_change'
    return 'no_new' # no work, permission disabled or nothing due; never claim data collected

def record_health(book,logs,out,start,write,pending=0):
    status=health_status(logs,out);finished=datetime.now(timezone.utc).isoformat(timespec='seconds');n=len(out)
    write(book,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=start.isoformat(timespec='seconds'),finished_at=finished,source='LIVE_HEALTH_162',status=status,rows_written=str(n),message=f'new_snapshots={n}; fallback_pending={pending}; actual observations, not dashboard export')])
    print(f'LIVE_HEALTH_162 {status} new_snapshots={n}; fallback_pending={pending}',flush=True)
    return status

def workflow_report(logs,out):
    status=health_status(logs,out);n=len(out)
    if path:=os.getenv('GITHUB_OUTPUT'):
        with open(path,'a',encoding='utf-8') as f:f.write(f'live_health={status}\n')
    if path:=os.getenv('GITHUB_STEP_SUMMARY'):
        with open(path,'a',encoding='utf-8') as f:f.write(f'\n### Live data health\n\nStatus: **{status}** · New snapshots: **{n}**\n')
    if status in ('partial','no_new_degraded'):print('::warning::Live collection degraded; dashboard export can still succeed',flush=True)
    elif status=='cooldown':print('::warning::Live sources in cooldown; no new collection attempted',flush=True)
    return status

def public_health(films,history,logs,now=None):
    t=now or datetime.now(timezone.utc);recent={f['film_id']:lp.as_date(f['release_date_vn']) for f in films if lp.recent(f,t)}
    observations=[r for r in history if r.get('film_id') in recent and observed(r) and recent[r['film_id']]<=lp.as_date(r['as_of'])<=t.astimezone(lp.TZ).date() and parsed_time(r['captured_at'])<=t]
    last=max((r['captured_at'] for r in observations),key=lambda v:parsed_time(v),default='')
    checks=[r for r in logs if r.get('source')=='LIVE_HEALTH_162' and parsed_time(r.get('finished_at')) and parsed_time(r['finished_at'])<=t]
    check=max(checks,key=lambda r:parsed_time(r['finished_at']),default={});status=check.get('status','unknown')
    if status not in {'success','partial','no_new_degraded','no_change','no_new','cooldown'}:status='unknown'
    return dict(last_check=check.get('finished_at',''),last_observation=last,status=status,new_snapshots=int(check['rows_written']) if str(check.get('rows_written','')).isdigit() else 0)
