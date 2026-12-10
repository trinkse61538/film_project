"""FilmOS 1.4.10: resolve existing dated evidence before spending more crawl requests.
Historical press candidates are staged as pending only; no automatic approval.
"""
import argparse,csv,os,re,uuid
from pathlib import Path
from collections import Counter,defaultdict
from datetime import date,datetime,timedelta,timezone
from urllib.parse import urlsplit
import requests
import multi_revenue as m
import revenue_recovery as rr
from film_identity import norm,names,tmdb_id,resolve_tmdb
from coverage import parts,save_movies
from crawl import film_record,tmdb
from enrich import key
from revenue import latest_rows
from store import spreadsheet,init_sheet,read_rows,upsert

SEED=Path(__file__).with_name('historical_press_1410.tsv')

def suitable(r,today):
    d=m.parse_date(r.get('as_of','')); n=str(r.get('revenue_vnd',''))
    return (r.get('status')=='review' and rr.enabled_evidence(r) and r.get('scope')=='VN' and r.get('revenue_period')=='total' and bool(d) and d<=today and bool(re.fullmatch(r'\d{1,13}',n)) and 0<int(n)<10**13 and bool(rr.year(r)) and not any(x in r.get('reason','') for x in ('qualified_amount','scope_unconfirmed','manual_date_or_scope_review','non_cumulative')))

def title_matches(r,f):
    y=rr.year(r)
    return bool(rr.canonical(r.get('title'),y) in rr.nset(f,y) and 'VN' in parts(f.get('country')) and rr.year(f)==y)

def vn_dates(d):
    return {x.get('release_date','')[:10] for g in d.get('release_dates',{}).get('results',[]) if g.get('iso_3166_1')=='VN' for x in g.get('release_dates',[]) if x.get('type') in (2,3) and m.parse_date(x.get('release_date','')[:10])}

def detail_match(r,d,existing=None):
    """Exact title, VN country and source's VN release date among TMDB's *all* theatrical dates.
    TMDB's earliest preview date is not necessarily the wide release date.
    No title-only, near-date, or director-only promotion through this path.
    """
    f=film_record(d); y=rr.year(r); dt=r.get('release_date_vn','')
    if not dt or dt not in vn_dates(d) or not title_matches(r,f):return False
    if r.get('as_of','')<dt:return False
    directors=rr.dirs(r.get('director')); fd=rr.dirs(f.get('director'))
    if directors and (not fd or not directors&fd):return False
    if existing:
        if not title_matches(r,existing) or tmdb_id(existing)!=str(d['id']):return False
        ed=rr.dirs(existing.get('director'))
        if ed and fd and not ed&fd:return False
        if existing.get('release_date_vn') and existing['release_date_vn'] not in vn_dates(d):return False
    return True

def lookup_group(rows,films,fetch):
    first=rows[0]; y=rr.year(first); title=rr.canonical(first.get('title'),y)
    same=[f for f in films.values() if title in rr.nset(f,y) and 'VN' in parts(f.get('country'))]
    hits=[f for f in same if rr.year(f)==y]
    if len(hits)>1 or (same and not hits):return None,'catalogue_ambiguous_or_year_conflict'
    if hits:
        mid=tmdb_id(hits[0]); ids={mid} if mid else set()
    else:
        ids=set();queries=list(dict.fromkeys([first['title'],title]))[:2]
        for q in queries:
            for x in fetch('search/movie',query=q,language='vi-VN',include_adult='false').get('results',[])[:20]:
                if x.get('id') and not x.get('adult') and title in rr.nset(x,y):ids.add(str(x['id']))
    if not 1<=len(ids)<=4:return None,'tmdb_no_unique_search'
    choices=[]
    for mid in sorted(ids):
        d=fetch('movie/'+mid,language='vi-VN',append_to_response='credits,release_dates,videos')
        if str(d.get('id'))!=mid or d.get('adult'):continue
        if any(detail_match(r,d,hits[0] if hits else None) for r in rows):choices.append(d)
    if len(choices)!=1:return None,'tmdb_release_date_unconfirmed'
    return choices[0],'tmdb_exact_theatrical_date'

def stage_press(films,known,imports,start,end,seed=SEED):
    """Reviewed public citations from the v1.4.7 seed. Never overwrite decisions."""
    existing={x.get('import_id') for x in imports}; existing_keys={(x.get('film_id'),x.get('source_url'),x.get('as_of')) for x in imports}; out=[]
    by={f['film_id']:f for f in films}
    with seed.open(encoding='utf-8',newline='') as f:
        for r in csv.DictReader(f,delimiter='\t'):
            fid=r['film_id'];film=by.get(fid)
            if r['import_id'] in existing or (fid,r['source_url'],r['as_of']) in existing_keys or fid in known or not film:continue
            if not start<=int(r['release_year'])<=end or not title_matches(r,film):continue
            if film.get('release_date_vn') and r['as_of']<film['release_date_vn']:continue
            if urlsplit(r['source_url']).netloc not in ('thanhnien.vn','vnexpress.net'):continue
            out.append({**r,'approval':'pending','result':'','processed_at':''})
    return out

def run(book,start,end,limit=12,fetch=None,clock=None,stage=True):
    now=clock or datetime.now(timezone.utc); stamp=now.isoformat(timespec='seconds');today=now.date().isoformat()
    films={r['film_id']:r for r in read_rows(book,'FILMS')}; old=read_rows(book,'BOX_OFFICE'); known={r['film_id'] for r in latest_rows(old)}
    evidence=read_rows(book,'REVENUE_EVIDENCE'); states={r['state_id']:r for r in read_rows(book,'REVENUE_DISCOVERY_STATE')}
    counts=Counter(); groups=defaultdict(list); changed={}; updates=[]
    for r in evidence:
        if r.get('status')!='review' or not start<=rr.year(r)<=end:continue
        counts['review_rows']+=1
        if not suitable(r,today):counts['not_dated_or_not_eligible']+=1;continue
        matches=[f for f in films.values() if title_matches(r,f)]
        if len(matches)==1 and matches[0]['film_id'] in known:counts['already_covered']+=1;continue
        if len(matches)>1:counts['ambiguous']+=1;continue
        groups[(rr.year(r),rr.canonical(r.get('title'),rr.year(r)))].append(r)
    counts['eligible_groups']=len(groups)
    proofs=[p for p in read_rows(book,'FILM_DISCOVERY') if p.get('status')!='rejected' and p.get('country')=='VN' and p.get('source') in rr.discovery.FLAGS and rr.discovery.enabled(p['source']) and p.get('release_date_vn')]
    can_fetch=fetch is not None or (os.getenv('TMDB_ALLOWED','').lower()=='true' and bool(os.getenv('TMDB_TOKEN')))
    fetch=fetch or tmdb
    def gid(k):return 'completion1410:'+key(*k)
    ordered=sorted(groups,key=lambda k:(states.get(gid(k),{}).get('updated_at',''),-k[0],k[1]))
    for k in ordered:
        rows=groups[k]; sk=gid(k); unresolved=[]
        for r in rows:
            f,reason=rr.matching(r,films.values(),proofs)
            if f:
                if f['film_id'] not in known:changed[r['evidence_id']]=rr.recovery_evidence(r,f,reason,stamp)
            else:unresolved.append(r)
        if not unresolved:continue
        if not can_fetch:counts['tmdb_disabled']+=1;continue
        if states.get(sk,{}).get('next_due','')>stamp:counts['cooldown']+=1;continue
        if counts['tmdb_groups']>=limit:counts['budget_remaining']+=1;continue
        counts['tmdb_groups']+=1; reason='identity_review'; days=7
        try:
            d,reason=lookup_group(unresolved,films,fetch)
            if d:
                f=film_record(d); fid=resolve_tmdb(f,films)
                if fid and fid not in films:
                    save_movies(book,[(d,None)],films);counts['new_profiles']+=int(fid in films)
                if fid in films and fid not in known:
                    for r in unresolved:
                        if detail_match(r,d,films[fid]):changed[r['evidence_id']]=rr.recovery_evidence(r,films[fid],reason,stamp)
        except (requests.RequestException,RuntimeError,ValueError,KeyError,TypeError) as exc:
            counts['tmdb_errors']+=1; reason=type(exc).__name__;days=1
        updates.append(dict(state_id=sk,updated_at=stamp,next_due=(now+timedelta(days=days)).isoformat(timespec='seconds'),result=reason))
    merged={r['evidence_id']:r for r in evidence};merged.update(changed)
    snapshots=m.publish_candidates(list(merged.values()),[f for f in films.values() if start<=rr.year(f)<=end],old)
    upsert(book,'REVENUE_EVIDENCE',list(changed.values()));upsert(book,'BOX_OFFICE',snapshots); latest=latest_rows(old+snapshots);upsert(book,'BOX_OFFICE_LATEST',latest)
    upsert(book,'REVENUE_DISCOVERY_STATE',updates)
    if stage:
        pending=stage_press(list(films.values()),{r['film_id'] for r in latest},read_rows(book,'SOURCE_IMPORT'),start,end)
        upsert(book,'SOURCE_IMPORT',pending);counts['press_pending']=len(pending)
    counts['evidence_resolved']=len(changed);counts['new_films']=len({r['film_id'] for r in latest}-known);counts['latest']=len(latest)
    message='; '.join(f'{k}={v}' for k,v in sorted(counts.items()))
    upsert(book,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=stamp,finished_at=m.now(),source='REVENUE_COMPLETION_1410',status='partial' if counts['tmdb_errors'] else 'success',rows_written=str(counts['new_films']),message=message)])
    print('REVENUE_COMPLETION_1410',message,flush=True);return counts

def main():
    y=date.today().year;p=argparse.ArgumentParser();p.add_argument('--start',type=int,default=2013);p.add_argument('--end',type=int,default=y);p.add_argument('--limit',type=int,default=12);a=p.parse_args()
    if not 1900<=a.start<=a.end<=y+1 or not 0<=a.limit<=20:p.error('invalid range or limit')
    b=spreadsheet();init_sheet(b);run(b,a.start,a.end,a.limit)
if __name__=='__main__':main()
