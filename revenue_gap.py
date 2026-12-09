"""Detail-first, opt-in DTP acquisition. Slugs are scheduling hints only.
No numeric seeds, inferred dates, global totals or automatic fuzzy merges.
"""
import re
from collections import Counter
from datetime import date, timedelta
from urllib.parse import urljoin, urlparse
import multi_revenue as m
from film_identity import norm
from coverage import parts
from enrich import key

# Public detail links observed in the DTP directory (2026-12-09).
# Not revenue records; every observation must be parsed and validated live.
SEEDS = {
 'bo-gia','cua-lai-vo-bau','tiec-trang-mau','lat-mat-48h','lat-mat-4-nha-co-khach',
 'sieu-sao-sieu-ngo','trang-quynh','chang-vo-cua-em','thang-nam-ruc-ro','chi-chi-em-em',
 'rom','gai-gia-lam-chieu-2','chuyen-ma-gan-nha','gai-gia-lam-chieu-v','thien-than-ho-menh',
 'song-lang','lat-mat-ba-chang-khuyet','chi-muoi-ba-3-ngay-sinh-tu','gai-gia-lam-chieu-3',
 'con-nhot-mot-chong','nha-ba-nu','lam-giau-voi-ma','ngay-xua-co-mot-chuyen-tinh',
 'cong-tu-bac-lieu','dao-pho-va-piano','phi-phong-quy-mau-rung-thieng','heo-5-mong',
 'thien-duong-mau','den-am-hon','an-mang-karaoke','me-min','em-chua-18',
 'em-la-ba-noi-cua-anh','de-mai-tinh-2','toi-thay-hoa-vang-tren-co-xanh','my-nhan-ke',
}
DETAIL = re.compile(r'/phim/[a-zA-Z0-9-]+/?$')
RANK_START = re.compile(r'#\s*\d{1,3}\s*(?=(?:19|20)\d{2}\b)')
AMOUNT = r'(\d+(?:[,.]\d+)?)\s*(tỷ|tỉ|triệu)\s*(?:đồng|VNĐ|VND)?'

def amount(n,unit):return m.vn_amount(n+' '+('tỷ' if unit.lower()=='tỉ' else unit))
def slug(u):return norm(urlparse(u).path.rstrip('/').split('/')[-1])
def valid_detail(u):return m.valid_url('DOANHTHUPHIM',u) and bool(DETAIL.fullmatch(urlparse(u).path))
def lines(s):return [' '.join(v.split()) for v in s.stripped_strings]

def rank_rows(html):
    """Handles both '#7 2021' and glued '#72021'; no arbitrary rank/title join."""
    s=m.soup_of(html);flat=' '.join(lines(s));out={}
    for chunk in RANK_START.split(flat)[1:]:
        hit=re.match(r'((?:19|20)\d{2})\s*(.{1,180}?)\s*Đ\s*D\s*:\s*(.{1,120}?)\s*(?:(hơn|gần|khoảng)\s+)?'+AMOUNT+r'\s*(?:Chi tiết|$)',chunk,re.I)
        if not hit:continue
        y,t,d,q,n,u=hit.groups();a=amount(n,u)
        if not a:continue
        r=dict(title=t.strip(),release_year=y,director=d.strip(),revenue_vnd=str(a),original_value=' '.join(x for x in (q,n,u) if x),qualifier=q or '')
        out[(norm(t),y)]=r
    return list(out.values())

def directory(html,base=m.DTP):
    s=m.soup_of(html);flat=norm(s.get_text(' ',strip=True));links={}
    domestic=('bang xep hang doanh thu phong ve viet nam' in flat or 'phim quoc te chieu tai viet nam' in flat or 'bang xep hang doanh thu phong ve tai viet nam' in flat)
    rows=rank_rows(html)
    for a in s.select('a[href]'):
        u=urljoin(base,a['href']).rstrip('/')
        if not valid_detail(u):continue
        title=a.get_text(' ',strip=True);hints={}
        if norm(title) not in ('','chi tiet','xem chi tiet','xem phim'):hints['title']=title
        for node in [a,*list(a.parents)[:5]]:
            t=node.get_text(' ',strip=True)
            if len(t)>550:break
            rs=rank_rows(str(node))
            if len(rs)==1 and norm(rs[0]['title'])==slug(u):hints=rs[0];break
        if not hints.get('release_year'):
            rs=[r for r in rows if norm(r['title'])==slug(u)]
            if len(rs)==1:hints=rs[0]
        hints={**hints,'source_url':u,'vn_ranking':domestic and bool(hints.get('revenue_vnd'))}
        if u not in links or len(hints)>len(links[u]):links[u]=hints
    # Known public seeds are only scheduling hints when absent from the listing.
    for v in sorted(SEEDS if links or 'bang xep hang doanh thu' in flat else ()):
        u='https://doanhthuphim.vn/phim/'+v
        if u not in links:
            rs=[r for r in rows if norm(r['title'])==slug(u)]
            links[u]={**(rs[0] if len(rs)==1 else {}),'source_url':u,'vn_ranking':False}
    return links,rows

def detail(html,url,hint=None):
    """Return dated observations plus reason; country and identity checked at publication.
    Domestic scope may come from a specific dated statement or exact corroboration
    by a Vietnam-market chart on this same source. Never use the page update date.
    """
    hint=hint or {};s=m.soup_of(html);h=s.select_one('h1')
    if not valid_detail(url) or not h:return [],'no_profile_heading'
    ht=h.get_text(' ',strip=True);match=re.fullmatch(r'(?:Doanh thu phim|Doanh thu)\s+(.+?)\s*(?:\(((?:19|20)\d{2})\))?',ht,re.I)
    if match:t=match[1].strip();hy=match[2] or ''
    elif hint.get('title') and norm(ht)==norm(hint['title']):t=ht;hy=''
    else:return [],'no_profile_heading'
    if not t or len(t)>180:return [],'no_profile_heading'
    if hint.get('release_year') and hint.get('title') and norm(t)!=norm(hint['title']):return [],'heading_conflict'
    if not hint.get('release_year') and norm(t)!=slug(url) and norm(t)!=norm(hint.get('title')):return [],'heading_slug_unconfirmed'
    # Use only metadata before first content heading, never a related film below.
    lead=[]
    for el in h.next_elements:
        if getattr(el,'name',None) in ('h1','h2','h3'):break
        if isinstance(el,str):lead.append(str(el))
        if sum(map(len,lead))>1600:break
    header=' '.join(' '.join(lead).split()); header=re.sub(r'^'+re.escape(ht)+r'\s*','',header,flags=re.I)
    yr=re.match(r'\s*((?:19|20)\d{2})\b',header)
    rd=re.search(r'Khởi chiếu\s*:\s*(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2})',header,re.I)
    d=m.parse_date(rd[1]) if rd else ''
    dr=re.search(r'Đạo diễn\s*:\s*(.{1,180}?)(?=\s*[·•|]\s*|\s*Khởi chiếu\s*:|\s*Diễn viên\s*:|$)',header,re.I)
    director=dr[1].strip() if dr else hint.get('director','')
    y=hy or (yr[1] if yr else '') or (d[:4] if d else '') or str(hint.get('release_year',''))
    if not re.fullmatch(r'(?:19|20)\d{2}',y):return [],'missing_release_year'
    if hint.get('release_year') and str(hint['release_year'])!=y:return [],'release_year_conflict'
    if d and abs(int(d[:4])-int(y))>1:return [],'release_year_conflict'
    flat=' '.join(lines(s));out=[];why='no_dated_milestone'
    pat=r'Theo số liệu công bố gần nhất\s*\(((?:[^()]|\([^()]*\))*)\)\s*,\s*([^()]{1,180}?)\s+đạt\s+(?:(khoảng|hơn|gần)\s*)?'+AMOUNT+r'\s*,\s*theo\s+([^.;]{2,100})'
    for x in re.finditer(pat,flat,re.I):
        context,title,q,n,unit,publisher=x.groups();ctx=norm(context);q=(q or '').lower()
        if norm(title)!=norm(t):why='milestone_title_conflict';continue
        if any(z in ctx for z in ('toan cau','quoc te','the gioi','nuoc ngoai','trong nam','doanh thu ngay','doanh thu tuan')):why='non_domestic_or_non_cumulative';continue
        # Only a dated cumulative milestone, not daily/weekly gross or a forecast.
        if not any(z in ctx for z in ('ket thuc chieu','roi rap','tong ket phong ve','doanh thu tich luy','luy ke','tong doanh thu','sau ','moc ')):why='non_cumulative';continue
        dates=re.findall(r'\b\d{1,2}/\d{1,2}/\d{4}\b',context)
        if len(dates)!=1:why='missing_or_ambiguous_date';continue
        dt=m.parse_date(dates[0]);a=amount(n,unit)
        if not dt or dt>date.today().isoformat() or dt[:4]<y or (d and dt<d) or not a:why='invalid_date_or_amount';continue
        explicit=bool(re.search(r'\b(?:tai|o) (?:vn|viet nam)\b|\b(?:phong ve viet nam|phong ve trong nuoc|rap viet)\b',ctx))
        bov='box office vietnam' in norm(publisher) and any(z in ctx for z in ('roi rap','ket thuc chieu','tong ket phong ve'))
        chart=bool(hint.get('vn_ranking') and norm(hint.get('title'))==norm(t) and str(hint.get('release_year'))==y and str(hint.get('revenue_vnd'))==str(a) and not hint.get('qualifier') and 'tong ket phong ve' in ctx)
        # Match a single dated milestone card, not arbitrary article/sidebar text.
        local=False
        for li in s.select('li'):
            v=li.get_text(' ',strip=True); nv=norm(v)
            if len(v)>1500 or not re.search(r'Nguồn\s*:',v,re.I) or not re.search(r'\b(?:'+re.escape(dates[0])+r')\b',v):continue
            if not re.search(r'(?<![\d,.])'+re.escape(n)+r'\s*'+re.escape(unit)+r'\b',v,re.I):continue
            if re.search(r'\b(?:phong ve viet nam|phong ve trong nuoc|rap viet|tai vn|tai viet nam)\b',nv) and not any(z in nv for z in ('toan cau','the gioi','quoc te','nuoc ngoai')):local=True
        scope='VN' if explicit or bov or chart or local else 'unknown'
        # Bounds are review only, not exact total. Rounded reported totals are allowed.
        status='eligible' if scope=='VN' and q not in ('hơn','gần') else 'review'
        why='dated_domestic' if status=='eligible' else ('qualified_amount_review' if q in ('hơn','gần') else 'scope_unconfirmed')
        out.append(dict(title=t,release_year=y,release_date_vn=d,director=director,as_of=dt,revenue_vnd=str(a),original_value=' '.join(z for z in (q,n,unit) if z),currency='VND',source_url=url,source='DOANHTHUPHIM',scope=scope,revenue_period='total' if status=='eligible' else 'review_total',method='dated reported gross; '+('VN chart corroboration; ' if chart else '')+'publisher='+publisher.strip()[:70],status=status,reason=why))
    if not out:return [],why
    last=max(out,key=lambda r:r['as_of']);return [last],last['reason']

def select(links,films,known,state,start,end,stamp,limit):
    """Prioritize exact slug/title scheduling hits, then rotate unknown details.
    A missing index title/year/director never blocks a fetch.
    """
    from revenue_recovery import year,nset,canonical
    ix={}
    for f in films:
        if 'VN' not in parts(f.get('country')):continue
        y=year(f)
        for t in nset(f,y):ix.setdefault(t,[]).append(f)
    stats=Counter();jobs=[]
    for u,h in links.items():
        k='gap-dtp:'+key(u); old=state.get('recovery-dtp:'+key(u),{});st=state.get(k,{})
        # Old parser misses can be revisited once. Never reset access denial or 404.
        if st.get('next_due','')>stamp or (old.get('next_due','')>stamp and any(v in old.get('result','').lower() for v in ('403','429','404','401','451','robots'))):stats['cooldown']+=1;continue
        hy=year(h) or (int(st['offset']) if str(st.get('offset','')).isdigit() and 1900<=int(st['offset'])<=2100 else 0);t=canonical(h.get('title'),hy) if hy else norm(h.get('title'));hits={f['film_id']:f for name in (t,slug(u)) if name for f in ix.get(name,[])}
        inrange=[f for f in hits.values() if start<=year(f)<=end]
        if hy and not start<=hy<=end and not inrange:stats['outside']+=1;continue
        if hits and not inrange:stats['outside']+=1;continue
        if inrange and all(f['film_id'] in known for f in inrange) and len(hits)==len(inrange):stats['known']+=1;continue
        missing=[f for f in inrange if f['film_id'] not in known]
        priority=0 if missing else 1 if hy and start<=hy<=end else 2
        jobs.append((priority,st.get('updated_at',''),-(max([year(f) for f in missing]+[hy or 0])),u,h,k))
    stats['eligible']=len(jobs)
    return sorted(jobs,key=lambda x:x[:4])[:limit],stats
