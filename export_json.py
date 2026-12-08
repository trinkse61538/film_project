"""Export approved public metadata only. Do not export contact details, documents or internal projects."""
import json, os, re
from pathlib import Path
from datetime import datetime, timezone
from store import spreadsheet, read_rows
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
    result['upcoming_projects']=[{k:r.get(k,'') for k in ['project_id','film_id','title','stage','genres','producer','director','cast_confirmed','planned_release_date','source_url','updated_at']} for r in read_rows(book,'UPCOMING_PROJECTS') if r.get('verification_status','').lower()=='public_verified' and r.get('source_url','').startswith('https://')]
    result['crawl_log']=[{k:r.get(k,'') for k in ('source','status','started_at','finished_at')} for r in read_rows(book,'CRAWL_LOG')][-30:][::-1]
    result['updated_at']=datetime.now(timezone.utc).isoformat(); result['mode']='live';return result
if __name__=='__main__':
    if os.getenv('PUBLIC_DATA_ALLOWED','').lower()!='true':raise SystemExit('Public data publication not enabled')
    out=Path('docs/data/database.json');out.parent.mkdir(exist_ok=True);out.write_text(json.dumps(build(spreadsheet()),ensure_ascii=False),encoding='utf-8')
