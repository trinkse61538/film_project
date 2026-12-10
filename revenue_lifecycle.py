"""FilmOS 1.5.0: conservative, date-based revenue scheduling and final review.
No data deletion, no final inference from age, no permission changes.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

TZ=ZoneInfo('Asia/Ho_Chi_Minh')
SHEET='REVENUE_LIFECYCLE'

def local_now(now=None):
    return (now or datetime.now(timezone.utc)).astimezone(TZ)

def age(f,now):
    try:return (local_now(now).date()-datetime.fromisoformat(f.get('release_date_vn','')).date()).days
    except (ValueError,TypeError):return None

def vn(f):return 'VN' in {x.strip() for x in str(f.get('country','')).split(';')}

def valid_url(s):
    try:
        p=urlsplit(str(s or ''));return p.scheme=='https' and bool(p.hostname) and not p.username and not p.password
    except ValueError:return False

def total(r):
    try:
        n=int(r.get('revenue_vnd',''))
        datetime.fromisoformat(r.get('as_of',''))
        return n if n>=0 and r.get('scope')=='VN' and r.get('revenue_period')=='total' and valid_url(r.get('source_url')) else None
    except (ValueError,TypeError):return None

def verified_period(r):
    if total(r) is None:return False
    h=urlsplit(r['source_url']).hostname;sid=str(r.get('snapshot_id',''))
    if h=='boxofficevietnam.com':return sid.startswith('bov149:')
    if h=='v1.boxofficevietnam.com':return sid.startswith(('bov149v1:','bov149hist:'))
    # Other accepted sources remain dated observations, not automatically final.
    return True

def latest_by_id(rows):
    by={}
    for r in rows:
        fid=r.get('film_id')
        if not fid or total(r) is None:continue
        if fid not in by or (r.get('as_of',''),r.get('captured_at',''))>(by[fid].get('as_of',''),by[fid].get('captured_at','')):by[fid]=r
    return by

def control_index(rows):return {r['film_id']:r for r in rows if r.get('film_id')}

def locked(f,r,c,now):
    a=age(f,now)
    return bool(vn(f) and a is not None and a>90 and c.get('decision')=='approved_final' and r and verified_period(r) and r.get('snapshot_id') and c.get('snapshot_id')==r['snapshot_id'] and c.get('release_date_vn')==f.get('release_date_vn') and r.get('as_of','')>=f.get('release_date_vn','') and valid_url(c.get('final_evidence_url')))

def classify(f,r,c,now):
    if not vn(f):return 'out_of_scope'
    a=age(f,now)
    if c.get('decision')=='watch':return 'live_watch'
    if a is not None:
        if a < -14:return 'upcoming'
        if a<0:return 'presale_candidate'
        if a<=60:return 'live_candidate'
        if a<=90:return 'cooling'
    if locked(f,r,c,now):return 'final_locked'
    if a is None:return 'unknown_date_covered' if r else 'unknown_date_missing'
    return 'historical_covered' if r else 'historical_missing'

LIVE={'live_watch','presale_candidate','live_candidate','cooling'}

def live_due(f,history,c,now):
    history=[x for x in history if x.get('film_id')==f.get('film_id')]
    r=latest_by_id(history).get(f['film_id']);status=classify(f,r,c,now)
    if status not in LIVE:return False
    t=local_now(now);period='AM' if t.hour<19 else 'PM'
    for x in history:
        if x.get('film_id')!=f['film_id'] or not verified_period(x) or urlsplit(x.get('source_url','')).hostname not in ('boxofficevietnam.com','v1.boxofficevietnam.com'):continue
        try:dt=datetime.fromisoformat(x.get('captured_at',''));assert dt.tzinfo;dt=dt.astimezone(TZ)
        except (ValueError,TypeError,AssertionError):continue
        if dt<=t and dt.date()==t.date() and (status=='cooling' or ('AM' if dt.hour<19 else 'PM')==period):return False
    return True

def historical_eligible(f,r,c,now):
    # Historical backfill only fills gaps or checks unverified old BOV totals.
    state=classify(f,r,c,now)
    return state in ('historical_missing','unknown_date_missing') or (state in ('historical_covered','unknown_date_covered') and not verified_period(r))

def stage_controls(films,latest,controls,now):
    by=latest_by_id(latest);c=control_index(controls);out=[]
    for f in films:
        fid=f.get('film_id');r=by.get(fid)
        if not fid or fid in c or classify(f,r,{},now)!='historical_covered' or not verified_period(r) or not r.get('snapshot_id'):continue
        out.append(dict(film_id=fid,title=f.get('title',''),release_date_vn=f.get('release_date_vn',''),snapshot_id=r['snapshot_id'],decision='pending',final_evidence_url='',notes='Confirm end-of-run gross before approved_final'))
    return out

def report(films,history,meta,controls,logs,now=None):
    now=now or datetime.now(timezone.utc);by=latest_by_id(history);ci=control_index(controls);mi={r.get('film_id'):r for r in meta};groups=Counter();years=defaultdict(lambda:dict(films=0,covered=0,theatrical=0,theatrical_covered=0));missing=[];review=[];amounts=[];seen=set();source_counts=Counter()
    for f in films:
        fid=f.get('film_id')
        if not fid or fid in seen:continue
        seen.add(fid);r=by.get(fid);c=ci.get(fid,{});s=classify(f,r,c,now);groups[s]+=1
        if not vn(f):continue
        a=age(f,now);y=str(f.get('release_year') or 'unknown');g=years[y];g['films']+=1;g['covered']+=int(bool(r));m=mi.get(fid,{})
        try:theatrical=a is not None and a>=0 and int(float(m.get('runtime_minutes','0')) or 0)>=40 and str(m.get('vn_release_type','')).strip().lower() in ('3','4','theatrical','theatrical (limited)','theatrical limited','limited_theatrical')
        except (ValueError,TypeError,OverflowError):theatrical=False
        if theatrical:g['theatrical']+=1;g['theatrical_covered']+=int(bool(r))
        if r:
            amounts.append(total(r));source_counts[urlsplit(r['source_url']).hostname]+=1
        if s in ('historical_missing','unknown_date_missing') and theatrical:missing.append(dict(film_id=fid,title=f.get('title',''),year=y,status=s))
        if c.get('decision')=='approved_final' and s!='final_locked':review.append(dict(film_id=fid,title=f.get('title',''),reason='final_lock_invalidated'))
    # Scheduled slot heartbeat only, never infer success from dashboard export.
    t=local_now(now);slots=[]
    for d in (t.date()-timedelta(days=1),t.date()):
        for h in (7,19):
            due=datetime.combine(d,datetime.min.time(),tzinfo=TZ).replace(hour=h,minute=17)
            if due<=t:slots.append(due)
    due=max(slots);key=due.strftime('%Y-%m-%d %H:%M');runs=[r for r in logs if r.get('source')=='LIFECYCLE_LIVE_150' and ('slot='+key+';') in r.get('message','')];last=max(runs,key=lambda r:r.get('finished_at',''),default={})
    state=last.get('status') or ('overdue' if t-due>timedelta(minutes=90) else 'waiting')
    return dict(groups=dict(groups),years=[dict(year=y,**v) for y,v in sorted(years.items(),reverse=True)],missing=sorted(missing,key=lambda x:(x['year'],x['title']),reverse=True)[:100],invalid_locks=review[:100],sample=dict(count=len(amounts),total_vnd=sum(amounts),mean_vnd=round(sum(amounts)/len(amounts)) if amounts else None,median_vnd=median(amounts) if amounts else None),sources=dict(source_counts),watchdog=dict(slot=key,status=state,last_finished=last.get('finished_at','')),generated_at=now.isoformat())

def main():
    p=argparse.ArgumentParser();p.add_argument('--stage',action='store_true');args=p.parse_args()
    from store import spreadsheet,init_sheet,read_rows,upsert
    b=spreadsheet();init_sheet(b);films=read_rows(b,'FILMS');hist=read_rows(b,'BOX_OFFICE');controls=read_rows(b,SHEET)
    if args.stage:
        rows=stage_controls(films,hist,controls,datetime.now(timezone.utc));upsert(b,SHEET,rows);controls+=rows;print('final_review_pending_new='+str(len(rows)))
    x=report(films,hist,read_rows(b,'FILM_METADATA'),controls,read_rows(b,'CRAWL_LOG'));print('LIFECYCLE_150',x['groups'],x['watchdog'])
if __name__=='__main__':main()
