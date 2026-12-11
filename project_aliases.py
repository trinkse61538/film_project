"""Conservative project identity projection. No destructive FILMS/BOX_OFFICE changes.
Rules below are scoped to exact known film IDs and observed source paths; no fuzzy title merges.
"""
from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import urlsplit
import re, os
from film_identity import norm, names

# Observed production records, 2026-12-11: Moveek long title and TMDB film ID
# share a 2027-02-06 release date. CineLink and Cinematone corroborate short titles.
# New editions/sequels are NOT inferred from a colon, number or shared prefix.
RULES={
    'tmdb:1714304': dict(anchor='Loạn Thế', variants={'Loạn Thế: Nghĩa Khí Anh Hùng':('moveek.com','/phim/loan-the')}, date='2027-02-06'),
    'tmdb:1748399': dict(anchor='Thám Tử Kiên: Lời Nguyền Hoàng Kim', variants={'Thám Tử Kiên 2: Lời Nguyền Hoàng Kim':('moveek.com','/phim/tham-tu-kien-2-loi-nguyen-hoang-kim')}, date='2027-02-06'),
}

def safe_url(u):
    try:
        p=urlsplit(u or '')
        return p.scheme=='https' and bool(p.hostname) and not p.username and not p.password and p.port in (None,443) and not p.query and not p.fragment
    except (ValueError,TypeError):return False

def dateval(v):
    try:return date.fromisoformat(v) if date.fromisoformat(v).isoformat()==v else None
    except (ValueError,TypeError):return None

def verified(p):return str(p.get('verification_status','')).lower()=='public_verified' and safe_url(p.get('source_url'))
def current_source(p,today):
    if not verified(p):return False
    if str(p.get('project_id','')).startswith(('up1672:calendar:','up1671:moveek:')):
        host=(urlsplit(p['source_url']).hostname or '').removeprefix('www.')
        flag={'moveek.com':'MOVEEK_ALLOWED','cinematone.info':'CINEMATONE_ALLOWED','cinelink.vn':'CINELINK_DISCOVERY_ALLOWED'}.get(host)
        seen=dateval(str(p.get('updated_at',''))[:10])
        return bool(flag and os.getenv(flag,'').lower()=='true' and seen and today-timedelta(days=14)<=seen<=today)
    return True

def is_vn(f):return 'VN' in re.split(r'\s*[;,]\s*',str(f.get('country','')))
def title_clean(s):
    import unicodedata
    return ' '.join(unicodedata.normalize('NFC',str(s or '')).split())

def alias_projection(films,projects,today,projector):
    """Return canonical display, alias counts. All inputs unchanged.
    Only verified, explicitly scoped aliases can collapse across different normalized names.
    Existing IDs, official dates, manual decisions and raw source rows are preserved.
    """
    by={f['film_id']:f for f in films if f.get('film_id')}
    name_ids=defaultdict(set)
    for fid,f in by.items():
        for n in names(f):name_ids[n].add(fid)
    denied={norm(p.get('title')) for p in projects if str(p.get('verification_status','')).lower() in ('rejected','review')}
    copies=[];resolved=[];conflicts=set();aliases=defaultdict(set)
    for p in projects:
        q=dict(p);n=norm(p.get('title'));dt=dateval(p.get('planned_release_date'))
        # Only automatic public calendar observations, never manual decisions or candidates.
        if current_source(p,today) and str(p.get('project_id','')).startswith(('up1672:calendar:','up1671:moveek:')) and n not in denied:
            for fid,rule in RULES.items():
                f=by.get(fid)
                if not f or not is_vn(f) or norm(rule['anchor']) not in names(f) or names(f)&denied:continue
                if str(f.get('status','')).lower() in ('released','canceled','cancelled','rumored','rumoured'):continue
                v=next(((t,loc) for t,loc in rule['variants'].items() if norm(t)==n),None)
                if not v:continue
                u=urlsplit(p['source_url']);host,path=v[1]
                if (u.hostname or '').removeprefix('www.')!=host or u.path.rstrip('/')!=path:continue
                if p.get('film_id') not in ('',None,fid) or name_ids[n]-{fid}:continue
                # Date corroboration anchors the initial alias; if one source changes, do not
                # hide an identity ambiguity unless one of the two dates is the observed anchor.
                fd=dateval(f.get('release_date_vn'));anchor=dateval(rule['date'])
                if not dt or not fd or fd<today or dt<today or (dt!=fd and anchor not in (dt,fd)):continue
                q['title']=f['title'];q['film_id']=fid
                aliases[fid].add(title_clean(p['title']));resolved.append((p,q))
                if dt!=fd:conflicts.add(fid)
                break
        copies.append(q)
    base=[dict(r) for r in projector(films,copies,today)]
    # Expose only title variants supported by existing exact identity or the scoped rules.
    # Use the canonical display row already selected by the existing projection (manual wins).
    for row in base:
        fid=row.get('film_id','')
        if not fid:
            # Preserve manually approved unlinked project records verbatim.
            if not str(row.get('project_id','')).startswith(('up1671:','up1672:')):continue
            ids=name_ids.get(norm(row.get('title')),set())
            if len(ids)==1:fid=next(iter(ids))
        f=by.get(fid,{})
        if not f:continue
        alt=set(aliases.get(fid,()))
        for v in (f.get('title'),f.get('original_title')):
            if norm(v) and norm(v)!=norm(row.get('title')):alt.add(title_clean(v))
        # Same exact film ID in a public source is evidence; refuse collision with another ID.
        for p in copies:
            n=norm(p.get('title'))
            if current_source(p,today) and p.get('film_id')==fid and n and n not in denied and not name_ids[n]-{fid} and n!=norm(row.get('title')):
                alt.add(title_clean(p['title']))
        # remove orthographic duplicates, not just exact strings
        seen={norm(row.get('title'))};values=[]
        for v in sorted(alt,key=lambda x:(norm(x),x)):
            if norm(v) and norm(v) not in seen:values.append(v);seen.add(norm(v))
        if values:row['alternate_titles']='; '.join(values)
        if fid in conflicts:row['identity_note']='Nguồn tên thay thế có lịch khác; giữ lịch chính hiện có, cần đối chiếu.'
    return base,dict(resolved=len(resolved),aliases=sum(bool(r.get('alternate_titles')) for r in base),date_conflicts=len(conflicts))
