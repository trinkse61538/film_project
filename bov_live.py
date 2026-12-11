"""FilmOS 1.4.9: public movie-detail lifetime observations, never daily cards.
No login, hidden endpoints, browser evasion or forced retry of blocked URLs.
"""
import argparse, os, re, time, uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser
from collections import Counter
import requests
from bs4 import BeautifulSoup
from revenue import BOV, Blocked, SourceError, PublicFetcher, age_days, parse_amount, parse_page, match_verified, latest_rows, iso, slot, slug, slug_index, candidate_ids
from coverage import parts, titles
from enrich import norm, key
from store import spreadsheet, init_sheet, read_rows, upsert
import live_priority as lp
import reliable_live as rl

NEW='https://boxofficevietnam.com/'
AGENT='FilmOS/1.4.9 (https://film.khaitringuyen.com; public film research)'
LABELS={'tong doanh thu','tong doanh so','doanh thu tich luy','doanh thu toan ky','tong doanh thu tich luy'}

def enabled(name):return os.getenv(name,'').lower()=='true'
def new_url(u):
    p=urlsplit(u)
    if p.scheme=='https' and p.netloc in ('boxofficevietnam.com','v1.boxofficevietnam.com') and not p.query and not p.fragment and re.fullmatch(r'/movie/[a-zA-Z0-9-]+/?',p.path):return NEW.rstrip('/')+p.path.rstrip('/')
    return ''

def visible(html):
    s=BeautifulSoup(html,'html.parser')
    for e in s.select('script,style,noscript,template,[hidden],[aria-hidden="true"],.hidden,.d-none,.sr-only,[style]'):
        if e.attrs is None:continue
        if e.name in ('script','style','noscript','template') or e.has_attr('hidden') or e.get('aria-hidden')=='true' or set(e.get('class',[]))&{'hidden','d-none','sr-only'} or re.search(r'display\s*:\s*none|visibility\s*:\s*hidden',e.get('style',''),re.I):e.decompose()
    return s

def explicit_total(html):
    s=visible(html); lines=[' '.join(v.split()) for v in s.stripped_strings]; amounts=set()
    for i,line in enumerate(lines):
        label,sep,val=line.partition(':')
        if norm(label) not in LABELS:continue
        value=val.strip() if sep and val.strip() else (lines[i+1] if i+1<len(lines) else '')
        n=parse_amount(value)
        if n is None and i+2<len(lines) and re.fullmatch(r'[\d,.]+',value) and lines[i+2].lower() in ('đ','₫','vnd'):n=parse_amount(value+' '+lines[i+2])
        if n is not None:amounts.add(n)
    return next(iter(amounts)) if len(amounts)==1 else None

def parse_new(html,url,films):
    if not new_url(url) or urlsplit(url).netloc!='boxofficevietnam.com':return None,'not_new_movie_detail'
    s=visible(html); h=s.find('h1'); title=h.get_text(' ',strip=True) if h else ''
    if not title:return None,'no_movie_heading'
    lines=[' '.join(v.split()) for v in s.stripped_strings]
    try:i=lines.index(title)
    except ValueError:return None,'heading_not_visible'
    # Require displayed movie metadata, not page slug alone or a country elsewhere in the footer.
    meta=' '.join(lines[i+1:i+8]); match=re.search(r'\b((?:19|20)\d{2})\b\s*(?:[|·•]\s*)?\d{1,3}\s*(?:phút|min(?:utes?)?)\s*(?:[|·•]\s*)?(VN|Việt Nam|Vietnam)\b',meta,re.I)
    if not match:return None,'year_or_vn_scope_unconfirmed'
    director=''
    for j,line in enumerate(lines):
        a,sep,b=line.partition(':')
        if norm(a)=='dao dien':director=b.strip() if sep and b.strip() else (lines[j+1] if j+1<len(lines) else '');break
    if not director:return None,'director_unconfirmed'
    rec=dict(title=title,source_year=match[1],country='VN',director=director,release_date_vn='')
    f=match_verified(rec,films) or lp.match_me_new(rec,url,films)
    if not f or (norm(title) not in titles(f) and not lp.match_me_new(rec,url,films)) or str(f.get('release_year',''))!=match[1]:return None,'identity_unmatched'
    if f['film_id'] not in candidate_ids(url,slug_index(films)):return None,'slug_unconfirmed'
    n=explicit_total(html)
    if n is None:return None,'no_explicit_lifetime_total'
    return (f,n),'ok'

class NewFetcher:
    def __init__(self):
        self.s=requests.Session(); self.s.headers.update({'User-Agent':AGENT});self.last=0;self.count=0
        r=self.s.get(NEW+'robots.txt',timeout=20,allow_redirects=False)
        # Fail closed on HTML/SPA fallback, missing or unverifiable policy.
        if r.status_code!=200 or 'html' in r.headers.get('Content-Type','').lower() or not re.search(r'^\s*User-agent\s*:',r.text,re.I|re.M):raise Blocked('new robots unavailable; no crawl')
        self.robot=RobotFileParser();self.robot.parse(r.text.splitlines());self.delay=max(3,self.robot.crawl_delay(AGENT) or 0)
        rr=self.robot.request_rate(AGENT)
        if rr and rr.requests:self.delay=max(self.delay,rr.seconds/rr.requests)
    def __call__(self,url):
        if new_url(url)!=url or not self.robot.can_fetch(AGENT,url):raise SourceError('new URL not permitted')
        if self.count>=48:raise Blocked('request budget reached')
        time.sleep(max(0,self.delay-(time.monotonic()-self.last)));self.count+=1;self.last=time.monotonic()
        r=self.s.get(url,timeout=20,allow_redirects=False)
        if r.status_code in (401,403,429,451):raise Blocked('HTTP '+str(r.status_code))
        if r.status_code!=200:raise SourceError('HTTP '+str(r.status_code))
        if 'html' not in r.headers.get('Content-Type','').lower():raise SourceError('not HTML')
        try:html=r.content.decode('utf-8-sig')
        except UnicodeDecodeError:raise SourceError('invalid UTF-8')
        # Only render a permitted successful public document, never after robots/access failure.
        if enabled('BOV_BROWSER_ALLOWED') and not visible(html).find('h1') and 'dang tai' in norm(visible(html).get_text(' ',strip=True)):
            from bov_browser import render_detail
            time.sleep(self.delay)
            try:html=render_detail(url,self.robot,AGENT)
            except (Blocked,SourceError):raise
            except Exception as exc:raise SourceError('browser initialization/render failed: '+type(exc).__name__) from exc
            finally:self.last=time.monotonic()
        return html

def trusted_new(r):return str(r.get('snapshot_id','')).startswith('bov149:') and urlsplit(r.get('source_url','')).netloc=='boxofficevietnam.com'

def candidates(films,maps,old,now,watch_ids=()):
    hot={f['film_id']:f for f in films if 'VN' in parts(f.get('country')) and (f['film_id'] in watch_ids or ((a:=age_days(f,now)) is not None and -14<=a<=90))}
    mapping={}
    for r in maps:
        if r.get('film_id') in hot and r.get('status') in ('verified','manual_approved') and (u:=new_url(r.get('source_url',''))):mapping.setdefault(r['film_id'],set()).add(u)
    for r in old:
        if trusted_new(r) and r.get('film_id') in hot:mapping.setdefault(r['film_id'],set()).add(new_url(r['source_url']))
    out=[];idx=slug_index(films)
    for fid,f in hot.items():
        urls=mapping.get(fid) or {NEW+'movie/'+slug(f.get('title',''))}
        if lp.curated_url(f,films):urls={lp.curated_url(f,films)} | set(mapping.get(fid,()))
        # Ambiguous or empty names are never used to generate URLs.
        for u in sorted(urls):
            if new_url(u) and candidate_ids(u,idx)=={fid}:out.append((fid,u))
    return out

def run(book,now=None,new_fetch=None,old_fetch=None,limit=48,only_film=None,smart=False,recent_only=False):
    t=now or datetime.now(timezone.utc);day,period=slot(t);stamp=iso(t)
    films=read_rows(book,'FILMS');old=read_rows(book,'BOX_OFFICE');maps=read_rows(book,'BOX_OFFICE_MAPPING');states={r['state_id']:r for r in read_rows(book,'REVENUE_DISCOVERY_STATE')}
    listed=lp.listed_ids(states.values(),t)
    if smart:
        from revenue_lifecycle import SHEET,control_index,live_due
        controls=control_index(read_rows(book,SHEET));watch={fid for fid,c in controls.items() if c.get('decision')=='watch'}
        jobs=candidates(films,maps,old,t,watch);by={f['film_id']:f for f in films};before=len(jobs)
        jobs=[(fid,u) for fid,u in jobs if only_film or lp.priority_due(by[fid],old,controls.get(fid,{}),t,live_due,listed)]
        print(f'LIFECYCLE_LIVE_FILTER_150 eligible={len(jobs)}; already_observed={before-len(jobs)}')
    else:jobs=candidates(films,maps,old,t)
    by={f['film_id']:f for f in films}; covered={r['film_id'] for r in latest_rows(old)}
    if recent_only:jobs=[j for j in jobs if lp.active(by[j[0]],t,listed)]
    if only_film:jobs=[j for j in jobs if j[0]==only_film]
    ids={r.get('snapshot_id') for r in old};known_new={r['film_id'] for r in old if trusted_new(r)};out=[];stats=[];done=set();nleft=min(48,max(1,limit))
    def state_id(u):return 'bov149:'+key(u)
    # Only read the import queue for the specific migration that can use it.
    permission_retry=enabled('BOV_LEGACY_TOTAL_V162_ALLOWED')
    imports=read_rows(book,'SOURCE_IMPORT') if permission_retry and any(r.get('result')=='legacy_total_or_identity_unconfirmed_162' for r in states.values()) else []
    def due(u,fid=None):
        state=states.get(state_id(u),{})
        # Retain v1.6.2 migration and permit a single newly-authorized detail retry.
        if rl.recheck_old_parser(u,state) or rl.recheck_opt_in(u,state,fid,imports,t):return True
        try:return datetime.fromisoformat(states.get(state_id(u),{}).get('next_due',''))<=t
        except (ValueError,TypeError):return True
    def log(source,status,counts,started):
        stats.append(dict(run_id=str(uuid.uuid4()),started_at=started,finished_at=iso(now or datetime.now(timezone.utc)),source=source,status=status,rows_written=str(counts.get('snapshots',0)),message='; '.join(f'{k}={v}' for k,v in sorted(counts.items()))))
        print(source,status,stats[-1]['message'])
    for source,use,factory in [('BOV_LIVE_NEW_149',enabled('BOV_NEW_ALLOWED') or new_fetch is not None,lambda:new_fetch or NewFetcher()),('BOV_LIVE_LEGACY_149',enabled('BOV_ALLOWED') or old_fetch is not None,lambda:old_fetch or PublicFetcher())]:
        start=iso(now or datetime.now(timezone.utc));counts=Counter();updates=[];offset=len(out);isnew=source=='BOV_LIVE_NEW_149';root=NEW if isnew else BOV
        selected=[(fid,u if isnew else BOV.rstrip('/')+urlsplit(u).path+'/') for fid,u in jobs if fid not in done and (isnew or fid not in known_new)]
        counts['eligible']=len(selected)
        if not use:counts['permission_disabled']=1;log(source,'skipped',counts,start);continue
        if not selected:log(source,'skipped',counts,start);continue
        if not due(root):counts['source_cooldown']=1;log(source,'skipped',counts,start);continue
        if not any(due(u,fid) for fid,u in selected):counts['cooldown']=len(selected);log(source,'skipped',counts,start);continue
        try:get=factory()
        except (Blocked,SourceError,requests.RequestException) as e:
            counts['source_unavailable']=1;print(source,str(e) if isinstance(e,(Blocked,SourceError)) else type(e).__name__);upsert(book,'REVENUE_DISCOVERY_STATE',[dict(state_id=state_id(root),url=root,updated_at=stamp,next_due=iso(t+timedelta(hours=12)),result='source_unavailable')]);log(source,'failed',counts,start);continue
        selected.sort(key=lambda x:(lp.priority_key(by[x[0]],covered,t,listed), not (lp.curated_url(by[x[0]],films) and new_url(x[1])==lp.curated_url(by[x[0]],films)),states.get(state_id(x[1]),{}).get('updated_at',''),x[1]));blocked=False
        for fid,u in selected:
            if fid in done:continue
            if not due(u,fid):counts['cooldown']+=1;continue
            if nleft<=0 or (isnew and enabled('BOV_ALLOWED') and nleft<=12 and counts['verified']<counts['attempted']):counts['budget_remaining_jobs']+=1;continue
            nleft-=1;counts['attempted']+=1;reason='';next_due=t
            try:
                html=get(u);generic=False;awaiting_opt_in=False
                if isnew:parsed,reason=parse_new(html,u,films)
                else:
                    # Legacy fallback is permitted only when the page explicitly labels a cumulative total.
                    r=parse_page(html,u);slug_ids=candidate_ids(u,slug_index(films));f=(match_verified(r,films) or rl.identity(r,u,films,slug_ids)) if r else None;n=explicit_total(html)
                    # A generic label needs stronger exact detail identity than the old matcher.
                    if n is None and lp.active(by[fid],t,listed):
                        gf=rl.identity(r,u,films,slug_ids)
                        observed=rl.legacy_amount(html,r,u) if gf and gf['film_id']==fid else None
                        if observed is not None:
                            if rl.generic_allowed(gf,u,films):f=gf;n=observed;generic=True
                            else:
                                awaiting_opt_in=True
                                counts['awaiting_opt_in']+=1
                                if lp.stage_candidate(book,gf,observed,day,u,'v1.6.2: nhãn Doanh số trang chi tiết; xác nhận tổng VN và quyền dùng trước duyệt. '+lp.BOV_TERMS,read_rows,upsert):counts['pending_review']+=1
                        elif not gf:counts['identity_unconfirmed_162']+=1
                        else:counts['detail_amount_unconfirmed_162']+=1
                    parsed=(f,n) if f and n is not None and slug_ids=={f['film_id']} else None;reason='ok' if parsed else 'legacy_awaiting_opt_in_164' if awaiting_opt_in else 'legacy_total_or_identity_unconfirmed_164'
                if not parsed or parsed[0]['film_id']!=fid:
                    counts[reason if not parsed else 'identity_mismatch']+=1;next_due=t+timedelta(hours=12)
                    print(source,urlsplit(u).path,reason if not parsed else 'identity_mismatch')
                    if isnew and counts['no_movie_heading']>=3:
                        counts['render_required']=1;blocked=True
                        updates.append(dict(state_id=state_id(root),url=root,updated_at=stamp,next_due=iso(t+timedelta(hours=12)),result='render_required'))
                        break
                    continue
                n=parsed[1];p=lp.live_slot(t)[1] if lp.active(by[fid],t,listed) else period;sid=('bov149:' if isnew else 'bov162v1:' if generic else 'bov149v1:')+key(fid,u,day,p,n);counts['verified']+=1;done.add(fid)
                prev=next((r for r in sorted(old,key=lambda r:(r.get('as_of',''),r.get('captured_at','')),reverse=True) if r.get('film_id')==fid and r.get('source_url')==u and r.get('scope')=='VN' and r.get('revenue_period')=='total' and str(r.get('revenue_vnd','')).isdigit()),None)
                if prev and (trusted_new(prev) or str(prev.get('snapshot_id','')).startswith(('bov149v1:','bov149hist:','bov161v1:','bov162v1:'))) and n<int(prev['revenue_vnd']):
                    from autonomous import stage_decrease
                    stage_decrease(book,by[fid],u,day,prev['revenue_vnd'],n,read_rows,upsert)
                    counts['decrease_review']+=1;reason='decrease_review';next_due=t+timedelta(hours=12);continue
                if sid in ids:counts['duplicate_slot_amount']+=1;continue
                out.append(dict(snapshot_id=sid,film_id=fid,as_of=day,revenue_period='total',revenue_vnd=str(n),scope='VN',source_url=u,captured_at=iso(now or datetime.now(timezone.utc))));ids.add(sid);counts['snapshots']+=1
            except Blocked as e:
                reason='blocked';counts['blocked']+=1;blocked=True;next_due=t+timedelta(hours=12);print(source,str(e))
            except (SourceError,requests.RequestException) as e:
                reason=str(e) if isinstance(e,SourceError) else type(e).__name__;counts['page_error']+=1;next_due=t+timedelta(hours=12);print(source,urlsplit(u).path,reason)
            finally:updates.append(dict(state_id=state_id(u),url=u,updated_at=stamp,next_due=iso(next_due),result=reason or 'ok'))
            if blocked:
                updates.append(dict(state_id=state_id(root),url=root,updated_at=stamp,next_due=iso(t+timedelta(hours=12)),result='blocked'));break
        # Persist observations before progress markers, so a crash is safely repeatable.
        upsert(book,'BOX_OFFICE',out[offset:]);upsert(book,'REVENUE_DISCOVERY_STATE',updates)
        status='success' if counts['verified'] and counts['verified']==counts['attempted'] and not counts['decrease_review'] and not counts['budget_remaining_jobs'] and not counts['cooldown'] else 'partial' if counts['verified'] else 'failed' if counts['attempted'] else 'skipped'
        log(source,status,counts,start)
    if not only_film or (lp.me_film(films) or {}).get('film_id')==only_film:
        if lp.press_fallback(book,films,old+out,t,read_rows,upsert):print('LIVE161: press fallback staged; manual review required')
    pending=rl.fallback(book,films,old+out,t,listed,read_rows,upsert,only_film)
    upsert(book,'BOX_OFFICE_LATEST',latest_rows(old+out));upsert(book,'CRAWL_LOG',stats)
    rl.record_health(book,stats,out,t,upsert,pending)
    return out,stats

def main():
    p=argparse.ArgumentParser();p.add_argument('--film-id');p.add_argument('--smart',action='store_true');p.add_argument('--recent-only',action='store_true');p.add_argument('--limit',type=int,default=48);a=p.parse_args();b=spreadsheet();init_sheet(b)
    start=datetime.now(timezone.utc);out,logs=run(b,limit=a.limit,only_film=a.film_id,smart=a.smart,recent_only=a.recent_only)
    rl.workflow_report(logs,out)
    if os.getenv('GITHUB_EVENT_NAME')=='schedule' and os.getenv('FILMOS_SCHEDULE')=='17 0,12 * * *':
        from revenue_lifecycle import local_now
        local=local_now(start);expected=local.replace(hour=19 if local.hour>=19 else 7,minute=17,second=0,microsecond=0)
        if expected<=local and local-expected<=timedelta(hours=6):
            states={r['status'] for r in logs};status='success' if states=={'success'} or ('success' in states and states<={'success','skipped'}) else 'partial' if states&{'success','partial'} else 'failed' if 'failed' in states else 'skipped'
            upsert(b,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=iso(start),finished_at=iso(datetime.now(timezone.utc)),source='LIFECYCLE_LIVE_150',status=status,rows_written=str(len(out)),message='slot='+expected.strftime('%Y-%m-%d %H:%M')+'; scheduled attempt; see BOV_LIVE logs')])
if __name__=='__main__':main()
