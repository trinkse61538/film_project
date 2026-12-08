"""Export approved public metadata only. Do not export contact details, documents or internal projects."""
import json, os, re
from pathlib import Path
from datetime import datetime, timezone
from store import spreadsheet, read_rows
from revenue import latest_rows
PUBLIC = {
 'FILMS': 'film_id title original_title production_year release_year release_date_vn release_date_world country genres director cast production_companies distributor budget_vnd status source_url updated_at'.split(),
 'BOX_OFFICE': 'snapshot_id film_id as_of revenue_period revenue_vnd tickets scope source_url captured_at'.split(),
 'COMPANIES': 'company_id name role source_url updated_at'.split(),
 'TALENTS': 'talent_id name role source_url updated_at'.split(),
 'FILM_CREDITS': 'credit_id film_id talent_id person_name role source_url updated_at'.split(),
}
def clean(rows, fields):
    return [{k:r.get(k,'') for k in fields} for r in rows if r.get('source_url','').startswith(('https://','http://'))]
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
    result['crawl_log']=[{k:r.get(k,'') for k in ('source','status','started_at','finished_at','rows_written','message')} for r in read_rows(book,'CRAWL_LOG')][-30:][::-1]
    result['updated_at']=datetime.now(timezone.utc).isoformat(); result['mode']='live';result['version']='1.3.1';return result
if __name__=='__main__':
    if os.getenv('PUBLIC_DATA_ALLOWED','').lower()!='true':raise SystemExit('Public data publication not enabled')
    out=Path('docs/data/database.json');out.parent.mkdir(exist_ok=True);out.write_text(json.dumps(build(spreadsheet()),ensure_ascii=False),encoding='utf-8')
