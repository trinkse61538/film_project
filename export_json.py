"""Export approved public metadata only. Do not export contact details, documents or internal projects."""
import json, os, re
from pathlib import Path
from datetime import datetime, timezone
from store import spreadsheet, read_rows
from revenue import latest_rows, release_year
from film_identity import tmdb_id
from zoneinfo import ZoneInfo
PUBLIC = {
 'FILMS': 'film_id title original_title production_year release_year release_date_vn release_date_world country genres director cast production_companies distributor budget_vnd status source_url updated_at tmdb_id'.split(),
 'BOX_OFFICE': 'snapshot_id film_id as_of revenue_period revenue_vnd tickets scope source_url captured_at'.split(),
 'COMPANIES': 'company_id name role source_url updated_at'.split(),
 'TALENTS': 'talent_id name role source_url updated_at'.split(),
 'FILM_CREDITS': 'credit_id film_id talent_id person_name role source_url updated_at'.split(),
}
def clean(rows, fields):
    return [{k:r.get(k,'') for k in fields} for r in rows if r.get('source_url','').startswith(('https://','http://'))]
def revenue_coverage(films,latest):
    known={r['film_id'] for r in latest}; seen=set(); groups={}
    for f in films:
        fid=f.get('film_id')
        if not fid or fid in seen:continue
        seen.add(fid);y=str(release_year(f) or 'unknown');r=groups.setdefault(y,dict(year=y,films=0,with_revenue=0,vn_date=0,vn_date_with_revenue=0))
        r['films']+=1;r['with_revenue']+=int(fid in known)
        if f.get('release_date_vn'):
            r['vn_date']+=1;r['vn_date_with_revenue']+=int(fid in known)
    return sorted(groups.values(),key=lambda x:(x['year']=='unknown',x['year']))

def source_health(logs):
    sources={}
    for r in logs:
        name=r.get('source',''); stamp=r.get('finished_at','')
        if not name or not stamp:continue
        if name.startswith('BOV_REVENUE_'):name='BOV_REVENUE'
        h=sources.setdefault(name,dict(source=name,last_attempt='',last_success='',status=''))
        if stamp>=h['last_attempt']:h.update(last_attempt=stamp,status=r.get('status',''))
        if r.get('status')=='success' and stamp>h['last_success']:h['last_success']=stamp
    return sorted(sources.values(),key=lambda r:r['source'])

def build(book):
    result={k.lower():clean(read_rows(book,k), fields) for k,fields in PUBLIC.items()}
    result['box_office_latest']=latest_rows(result['box_office'])
    result['market_events']=clean(read_rows(book,'MARKET_EVENTS'),'event_id title start_date source_url captured_at'.split())
    # Full filmography is indexed from credits; never confuse producers with production companies.
    by_id={f['film_id']:f for f in result['films']}
    role_fields={'Director':'director','Co-Director':'director','Diễn viên':'cast','Producer':'producers','Executive Producer':'producers','Creative Producer':'creative_producers','Creative Director':'creative_directors','Writer':'writers','Screenplay':'writers','Story':'writers'}
    for c in result['film_credits']:
        f=by_id.get(c['film_id']); field=role_fields.get(c['role']); name=c['person_name']
        if f is not None and field and name:
            names=[v.strip() for v in f.get(field,'').split(';') if v.strip()]
            if name not in names:f[field]='; '.join(names+[name])
    result['film_metadata']=clean(read_rows(book,'FILM_METADATA'), 'film_id runtime_minutes poster_path synopsis trailer_url vn_release_type format_hint source_url updated_at'.split())
    result['field_evidence']=[r for r in clean(read_rows(book,'FIELD_EVIDENCE'),'film_id field value source_url status captured_at'.split()) if r['status']=='approved' and r['field'] in ('production_year','distributor','release_date_vn','budget_vnd')]
    # Only fill blank fields with a unique approved value; conflicts remain unresolved.
    for f in result['films']:
        for field in ('production_year','distributor','release_date_vn','budget_vnd'):
            ev=[r for r in result['field_evidence'] if r['film_id']==f['film_id'] and r['field']==field]
            vals={r['value'] for r in ev if r['value']}
            if not f.get(field) and len(vals)==1:f[field]=next(iter(vals))
    result['news']=[r for r in clean(read_rows(book,'NEWS'),'news_id film_id title published_at source_url verification_status'.split()) if r['verification_status']=='public_verified']
    result['upcoming_projects']=[{k:r.get(k,'') for k in ['project_id','film_id','title','stage','genres','producer','director','cast_confirmed','planned_release_date','source_url','updated_at']} for r in read_rows(book,'UPCOMING_PROJECTS') if r.get('verification_status','').lower()=='public_verified' and r.get('source_url','').startswith('https://')]
    logs=read_rows(book,'CRAWL_LOG')
    result['crawl_log']=[{k:r.get(k,'') for k in ('source','status','started_at','finished_at','rows_written','message')} for r in logs][-30:][::-1]
    result['source_health']=source_health(logs)
    result['revenue_coverage']=revenue_coverage(result['films'],result['box_office_latest'])
    discovery=read_rows(book,'FILM_DISCOVERY'); today=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date().isoformat()
    def vn_date(v):
        try:return datetime.fromisoformat(v).astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).date().isoformat()
        except (ValueError,TypeError):return ''
    first={}
    for x in discovery:
        fid=x.get('film_id');v=x.get('first_seen','')
        if fid and x.get('status')=='linked' and v:first[fid]=min(v,first.get(fid,v))
    created={x.get('film_id') for x in discovery if x.get('film_id') and vn_date(x.get('created_at',''))==today}
    result['discovery_summary']={'new_films_today':len(created),'observations':len(discovery),'linked_films':len(first),'first_seen_today':sum(vn_date(v)==today for v in first.values()),'without_tmdb':sum(not tmdb_id(f) for f in result['films']), 'unresolved_observations':sum(x.get('status') in ('pending','review') for x in discovery),'upcoming':sum(f.get('release_date_vn','')>today for f in result['films'])}
    result['updated_at']=datetime.now(timezone.utc).isoformat(); result['mode']='live';result['version']='1.4.6';return result
if __name__=='__main__':
    if os.getenv('PUBLIC_DATA_ALLOWED','').lower()!='true':raise SystemExit('Public data publication not enabled')
    out=Path('docs/data/database.json');out.parent.mkdir(exist_ok=True);out.write_text(json.dumps(build(spreadsheet()),ensure_ascii=False),encoding='utf-8')
