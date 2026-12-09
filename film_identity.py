"""Resolve later TMDB records to a stable FilmOS ID without moving revenue/credits."""
import re, unicodedata

def norm(v):
    return ' '.join(re.sub(r'[^a-z0-9]+',' ',''.join(c for c in unicodedata.normalize('NFD',str(v or '').lower().replace('đ','d')) if unicodedata.category(c)!='Mn')).split())
def names(r):
    return {norm(r.get(k,'')) for k in ('title','original_title')}-{''}
def tmdb_id(r):
    v=str(r.get('tmdb_id','') or '')
    if v.isdigit():return v
    fid=str(r.get('film_id',''))
    return fid[5:] if re.fullmatch(r'tmdb:\d+',fid) else ''
def resolve_tmdb(record,films):
    """Return stable ID, or None for an unresolved local collision. No fuzzy merges."""
    mid=tmdb_id(record);canonical='tmdb:'+mid
    if not mid:raise ValueError('missing TMDB ID')
    attached=[f['film_id'] for f in films.values() if tmdb_id(f)==mid]
    if attached:return attached[0] if len(attached)==1 else None
    local=[f for f in films.values() if str(f.get('film_id','')).startswith('filmos:') and names(f)&names(record)]
    if not local:return canonical
    # A local title in a different confirmed year is a different release candidate.
    yr=str(record.get('release_year',''));dt=record.get('release_date_vn','')
    possible=[f for f in local if not yr or not f.get('release_year') or abs(int(yr)-int(f['release_year']))<=1] if yr.isdigit() and all(not f.get('release_year') or str(f['release_year']).isdigit() for f in local) else local
    if not possible:return canonical
    exact=[f for f in possible if dt and f.get('release_date_vn')==dt and not tmdb_id(f) and 'VN' in str(f.get('country','')).split('; ') and 'VN' in str(record.get('country','')).split('; ') and (not f.get('director') or not record.get('director') or {norm(x) for x in f['director'].split(';')}&{norm(x) for x in record['director'].split(';')})]
    return exact[0]['film_id'] if len(possible)==len(exact)==1 else None
