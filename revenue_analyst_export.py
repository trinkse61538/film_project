"""Public, read-only analysis projection. Never publish review rows or notes."""
from datetime import date, datetime, timezone
from urllib.parse import urlsplit
from revenue_lifecycle import classify, control_index, latest_by_id

FIELDS = 'evidence_id film_id source_url as_of revenue_vnd currency scope revenue_period status captured_at'.split()

def public_evidence(rows, films):
    ids = {f['film_id'] for f in films if f.get('film_id')}
    out = []
    for r in rows:
        if r.get('status') != 'verified' or r.get('film_id') not in ids or r.get('scope') != 'VN' or r.get('revenue_period') != 'total' or str(r.get('currency','')).upper() not in ('','VND'):
            continue
        try:
            url = urlsplit(r.get('source_url',''))
            if url.scheme not in ('http','https') or not url.hostname or url.username or url.password: continue
            raw = str(r.get('revenue_vnd',''))
            if not raw.isascii() or not raw.isdigit() or int(raw) > 9007199254740991: continue
            if date.fromisoformat(r.get('as_of','')).isoformat() != r.get('as_of'): continue
        except (ValueError, TypeError):
            continue
        out.append({k:r.get(k,'') for k in FIELDS})
    return out

def lifecycle_states(films,history,controls,now=None):
    now=now or datetime.now(timezone.utc)
    latest=latest_by_id(history);ci=control_index(controls)
    return [{'film_id':fid,'status':classify(f,latest.get(fid),ci.get(fid,{}),now)} for fid,f in {f['film_id']:f for f in films if f.get('film_id')}.items()]
