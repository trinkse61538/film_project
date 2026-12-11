"""Bounded VN theatrical discovery: recent 30 days and next 30 days, across year boundary.
TMDB official API only with existing consent; never overwrite an established conflicting date.
"""
import os, uuid
from datetime import datetime, timedelta, timezone
from collections import Counter
from live_priority import TZ, as_date, vn

def windows(t):
    d=t.astimezone(TZ).date();return [(d+timedelta(days=1),d+timedelta(days=30)),(d-timedelta(days=30),d)]

def priority_links(html,source_url,expected,now=None):
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin,urlsplit
    import re
    from film_identity import norm
    s=BeautifulSoup(html,'html.parser')
    for el in s.select('script,style,noscript,template,[hidden],[aria-hidden=true],.d-none,.hidden'):
        if el.parent:el.decompose()
    if not any(norm(h.get_text(' ',strip=True))==expected for h in s.select('h1')):return set()
    found=set();today=(now or datetime.now(timezone.utc)).astimezone(TZ).date()
    for a in s.select('a[href]'):
        p=urlsplit(urljoin(source_url,a['href']))
        if not (p.scheme=='https' and p.netloc in ('moveek.com','www.moveek.com') and not p.query and not p.fragment and re.fullmatch(r'/phim/[a-z0-9-]+/?',p.path)):continue
        if expected=='phim sap chieu':
            texts=[a.get_text(' ',strip=True)] + [x.get_text(' ',strip=True) for x in list(a.parents)[:2] if len(x.get_text(' ',strip=True))<260]
            matches=set()
            for text in texts:
                dates=set(re.findall(r'(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{4}))?(?![\d/])',text))
                if len(dates)==1:matches=dates;break
            if not matches:continue
            d,m,y=next(iter(matches));candidates=[]
            for year in ([int(y)] if y else [today.year,today.year+1]):
                try:candidates.append(today.replace(year=year,month=int(m),day=int(d)))
                except ValueError:pass
            if not any(0<=(x-today).days<=30 for x in candidates):continue
        found.add(p.path.rstrip('/'))
    return found

def priority_job(u,t,films,priority_paths,now,last_checked):
    from film_identity import norm, names
    from urllib.parse import urlsplit
    day=now.astimezone(TZ).date();matches=[f for f in films.values() if norm(t) in names(f)] if t else []
    dates=[as_date(f.get('release_date_vn')) for f in matches];ages=[(d-day).days for d in dates if d]
    in_window=any(-30<=a<=30 for a in ages)
    listed=urlsplit(u).path.rstrip('/') in priority_paths
    return (not listed,not in_window,bool(matches),last_checked,u)

def listing_signal(row,films,now):
    from live_priority import names,ME_NAMES,me_film,ME_DATE
    from film_identity import norm
    from urllib.parse import urlsplit
    u=urlsplit(row.get('source_url',''));dt=as_date(row.get('release_date_vn'));today=now.astimezone(TZ).date()
    if not dt or not 0<=(today-dt).days<=90 or row.get('country')!='VN' or u.netloc not in ('moveek.com','www.moveek.com') or u.scheme!='https':return None
    hits=[f for f in films.values() if vn(f) and norm(row.get('title')) in names(f) and f.get('release_date_vn')==dt.isoformat()]
    if not hits and norm(row.get('title')) in ME_NAMES and dt.isoformat()==ME_DATE:
        f=me_film(list(films.values()));hits=[f] if f else []
    if len(hits)!=1:return None
    return dict(state_id='live161:listed:'+hits[0]['film_id'],url=row['source_url'],updated_at=now.isoformat(timespec='seconds'),next_due=(now+timedelta(hours=24)).isoformat(timespec='seconds'),result='listed_now')

def tmdb_refresh(book,t=None,fetch=None,read=None,write=None,save=None,record=None,resolve=None,review_fn=None,long_range=False):
    from store import read_rows, upsert
    from crawl import tmdb, film_record
    from coverage import save_movies, review, insert_reviews
    from film_identity import resolve_tmdb,tmdb_id
    import requests
    t=t or datetime.now(timezone.utc);stamp=t.isoformat(timespec='seconds');read=read or read_rows;write=write or upsert;save=save or save_movies;record=record or film_record;resolve=resolve or resolve_tmdb;review_fn=review_fn or insert_reviews
    s=Counter()
    if fetch is None and (os.getenv('TMDB_ALLOWED','').lower()!='true' or not os.getenv('TMDB_TOKEN')):return {'disabled':1}
    fetch=fetch or tmdb
    films={r['film_id']:r for r in read(book,'FILMS')};by_mid={tmdb_id(f):f for f in films.values() if tmdb_id(f)}
    states={r['state_id']:r for r in read(book,'REVENUE_DISCOVERY_STATE')};ids={};ranges=windows(t);updates=[];reviews=[];entries=[]
    if long_range:
        from upcoming_intelligence import long_windows
        ranges=long_windows(t)
    root='live161:tmdb:stop'
    if states.get(root,{}).get('next_due','')>stamp:return {'source_cooldown':1}
    try:
        for lo,hi in ranges:
            for page in (1,2):
                data=fetch('discover/movie',with_origin_country='VN',region='VN',with_release_type='2|3',**{'release_date.gte':lo.isoformat(),'release_date.lte':hi.isoformat()},language='vi-VN',sort_by='release_date.asc',include_adult='false',page=page)
                for r in data.get('results',[]):
                    mid=str(r.get('id',''))
                    if mid.isdigit() and not r.get('adult'):ids.setdefault(mid,len(ids))
                if page>=int(data.get('total_pages',1)):break
                if page==2:s['page_limit']+=1
        if long_range:
            # Yearly primary-date search also finds planned films without confirmed VN theatrical dates.
            for year in sorted({lo.year for lo,hi in ranges}|{hi.year for lo,hi in ranges}):
                for page in (1,2):
                    data=fetch('discover/movie',with_origin_country='VN',primary_release_year=year,language='vi-VN',sort_by='primary_release_date.desc',include_adult='false',page=page)
                    for r in data.get('results',[]):
                        mid=str(r.get('id',''));wd=as_date(r.get('release_date'))
                        if mid.isdigit() and not r.get('adult') and wd and t.astimezone(TZ).date()<=wd<=ranges[-1][1]:ids.setdefault(mid,len(ids))
                    if page>=int(data.get('total_pages',1)):break
        # Also refresh known near-term titles, even if the discover result omits them.
        for mid,f in by_mid.items():
            dt=as_date(f.get('release_date_vn'))
            if dt and any(lo<=dt<=hi for lo,hi in ranges):ids.setdefault(mid,len(ids))
        jobs=sorted(ids,key=lambda mid:(mid in by_mid,states.get('live161:tmdb:'+mid,{}).get('updated_at',''),ids[mid]))
        for mid in jobs:
            sid='live161:tmdb:'+mid
            if states.get(sid,{}).get('next_due','')>stamp:continue
            if s['details']>=24:s['budget_remaining']+=1;continue
            s['details']+=1
            data=fetch('movie/'+mid,language='vi-VN',append_to_response='credits,release_dates,videos');f=record(data);dt=as_date(f.get('release_date_vn'));prior=by_mid.get(mid)
            wd=as_date(f.get('release_date_world'))
            planned=long_range and vn(f) and not dt and not (prior or {}).get('release_date_vn') and str(f.get('status','')).lower() in ('planned','announced','in production','post production','pre production') and wd and t.astimezone(TZ).date()<=wd<=ranges[-1][1]
            if planned and resolve(f,films):entries.append((data,None));result='planned_vn_date_unknown';s['matched']+=1
            elif not vn(f) or not dt:result='outside_window_or_vn_unconfirmed' 
            elif prior and prior.get('release_date_vn') and prior['release_date_vn']!=f['release_date_vn']:
                result='date_conflict_review';reviews.append(review('TMDB',f['title'],f['source_url'],'v1.6.1: old VN date '+prior['release_date_vn']+'; source now '+f['release_date_vn']+'; verify before changing',mid+':'+f['release_date_vn'],dt=f['release_date_vn']));s['date_conflicts']+=1
            elif not any(lo<=dt<=hi for lo,hi in ranges):result='outside_window_or_vn_unconfirmed'
            elif not resolve(f,films):result='identity_conflict'
            else:entries.append((data,None));result='verified_window';s['matched']+=1
            updates.append(dict(state_id=sid,url='https://www.themoviedb.org/movie/'+mid,updated_at=stamp,next_due=(t+timedelta(hours=24)).isoformat(timespec='seconds'),result=result))
    except (requests.RequestException,RuntimeError,ValueError,KeyError,TypeError) as e:
        s['source_error']+=1;updates.append(dict(state_id=root,url='',updated_at=stamp,next_due=(t+timedelta(hours=12)).isoformat(timespec='seconds'),result=type(e).__name__))
    if entries:s['saved']=save(book,entries,films)
    if reviews:review_fn(book,reviews)
    if updates:write(book,'REVENUE_DISCOVERY_STATE',updates)
    write(book,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=stamp,finished_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),source='RELEASE_WATCH_161',status='partial' if s['source_error'] or s['page_limit'] or s['budget_remaining'] else 'success',rows_written=str(s['saved']),message='; '.join(f'{k}={v}' for k,v in sorted(s.items())))])
    return dict(s)

def main():
    from store import spreadsheet,init_sheet
    from film_discovery import run
    b=spreadsheet();init_sheet(b);t=datetime.now(timezone.utc);print('RELEASE_WATCH_161',tmdb_refresh(b,t,long_range=True),flush=True)
    from upcoming_intelligence import long_windows
    ranges=long_windows(t);start=min(x[0].year for x in ranges);end=max(x[1].year for x in ranges)
    run(b,start,end,clock=t,priority=True)
    from calendar_expansion import run as expand_calendar
    expand_calendar(b,t=t)
    from discovery_resolution import run_press
    run_press(b,t=t)

if __name__=='__main__':main()
