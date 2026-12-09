"""Detail-first, opt-in DTP acquisition. Slugs are scheduling hints only.
No numeric seeds, inferred dates, global totals or automatic fuzzy merges.
"""
import re, json, hashlib
from bs4 import BeautifulSoup
from collections import Counter
from datetime import date, timedelta
from urllib.parse import urljoin, urlparse, unquote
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
RANK_START = re.compile(r'#\s*\d{1,3}\s*[·•|–—-]?\s*(?=(?:19|20)\d{2}\b)')
AMOUNT = r'(\d+(?:[,.]\d+)?)\s*(tỷ|tỉ|triệu)\s*(?:đồng|VNĐ|VND)?'

def amount(n,unit):return m.vn_amount(n+' '+('tỷ' if unit.lower()=='tỉ' else unit))
def slug(u):return norm(unquote(urlparse(u).path.rstrip('/').split('/')[-1]))
def valid_detail(u):return m.valid_url('DOANHTHUPHIM',u) and bool(DETAIL.fullmatch(urlparse(u).path))
def lines(s):return [' '.join(v.split()) for v in s.stripped_strings]

# Only explicit presentation decorations are removed. Never strip a sequel number
# or use substring/fuzzy matching to publish a revenue record.
def title_label(text):
    t=' '.join(str(text or '').split())
    t=re.sub(r'^Doanh thu(?:\s+phim)?\s*[:–—-]?\s+', '', t, flags=re.I)
    t=re.sub(r'\s*[|–—-]\s*(?:Doanh Thu Phim(?:\.vn)?|DoanhThuPhim(?:\.vn)?|Box Office Vietnam)\s*$', '', t, flags=re.I)
    t=re.sub(r'\s*[|:–—]\s*(?:doanh thu\s*)?(?:khoảng\s+|hơn\s+|gần\s+)?'+AMOUNT+r'\s*$', '', t, flags=re.I)
    hit=re.search(r'\s*\(((?:19|20)\d{2})\)\s*$',t)
    y=hit[1] if hit else ''
    if hit:t=t[:hit.start()].strip()
    if norm(t) in ('','doanh thu','doanh thu phim','chi tiet','xem chi tiet','xem phim','bang xep hang doanh thu','doanh thu phong ve','thong tin phim','chi tiet phim','ho so phim'):return '',y
    return t,y

def same_name(a,b,y=0):
    from revenue_recovery import canonical
    x,z=norm(a),norm(b)
    if not x or not z:return False
    return x==z or bool(y and canonical(x,y)==canonical(z,y))

def slug_matches(u,t,y=0):
    # Optional URL year suffix only when it equals independently observed year.
    k=slug(u); alternatives=[k]
    if y and k.endswith(' '+str(y)):alternatives.append(k[:-5])
    return any(same_name(t,a,y) for a in alternatives)

def page_metadata(html,url):
    raw=BeautifulSoup(html,'html.parser'); out=[]
    # OG / JSON-LD must explicitly refer to this detail URL, not a homepage or related film.
    def same_url(v):
        q=urljoin(url,str(v or ''))
        return bool(v and valid_detail(q) and slug(q)==slug(url))
    canon=raw.select_one('link[rel~=canonical]');ogurl=raw.select_one('meta[property="og:url"]')
    urls=[v for v in (canon.get('href') if canon else '',ogurl.get('content') if ogurl else '') if v]
    if urls and not all(same_url(v) for v in urls):return [],True
    if urls:
        for node in raw.select('meta[property="og:title"],meta[name="twitter:title"]'):
            t,y=title_label(node.get('content'));out.append((t,y,'meta'))
        if raw.title:
            t,y=title_label(raw.title.get_text(' ',strip=True));out.append((t,y,'title'))
    for node in raw.select('script[type="application/ld+json"]')[:20]:
        try:data=json.loads(node.string or node.get_text())
        except (ValueError,TypeError):continue
        items=data if isinstance(data,list) else [data]
        for item in items[:40]:
            if not isinstance(item,dict):continue
            graph=item.get('@graph',[])
            for movie in [item]+(graph[:40] if isinstance(graph,list) else []):
                if not isinstance(movie,dict):continue
                typ=movie.get('@type',[]);typ=[typ] if isinstance(typ,str) else typ
                if not isinstance(typ,list) or 'Movie' not in typ:continue
                v=movie.get('url') or movie.get('@id')
                if v and (not isinstance(v,str) or not same_url(v)):continue
                if not v and not urls:continue
                t,y=title_label(movie.get('name'));out.append((t,y,'jsonld'))
    return [x for x in out if x[0]],False

def diagnostics(html,url):
    # Public page metadata only, bounded; never persist whole HTML or headers/secrets.
    raw=BeautifulSoup(html,'html.parser')
    def safe(t):return ' '.join(str(t or '').split())[:180]
    canon=raw.select_one('link[rel~=canonical]');og=raw.select_one('meta[property="og:title"]')
    return dict(bytes=len(html.encode('utf-8')),sha256=hashlib.sha256(html.encode('utf-8')).hexdigest()[:16],
        slug=slug(url),h1=[safe(x.get_text(' ',strip=True)) for x in raw.select('h1')[:4]],
        title=safe(raw.title.get_text(' ',strip=True) if raw.title else ''),og_title=safe(og.get('content') if og else ''),
        canonical_path=safe(urlparse(canon.get('href','')).path if canon else ''),jsonld=len(raw.select('script[type="application/ld+json"]')))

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
    hint=hint or {};s=m.soup_of(html)
    if not valid_detail(url):return [],'no_profile_heading'
    metadata,conflict=page_metadata(html,url)
    if conflict:return [],'canonical_url_conflict'
    headings=s.select('h1');h=headings[0] if headings else None
    # Gather actual visible header metadata, never invent year/date/director from URL.
    lead=[]
    if h:
        for el in h.next_elements:
            if getattr(el,'name',None) in ('h1','h2','h3'):break
            if isinstance(el,str):lead.append(str(el))
            if sum(map(len,lead))>1600:break
    header=' '.join(' '.join(lead).split())
    ht=h.get_text(' ',strip=True) if h else ''
    if ht:header=re.sub(r'^'+re.escape(ht)+r'\s*','',header,flags=re.I)
    yr=re.match(r'\s*((?:19|20)\d{2})\b',header)
    rd=re.search(r'Khởi chiếu\s*:\s*(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2})',header,re.I)
    d=m.parse_date(rd[1]) if rd else ''
    dr=re.search(r'Đạo diễn\s*:\s*(.{1,180}?)(?=\s*[·•|]\s*|\s*Khởi chiếu\s*:|\s*Diễn viên\s*:|$)',header,re.I)
    director=dr[1].strip() if dr else ''
    observed=[]
    for node in headings[:5]:
        t,hy=title_label(node.get_text(' ',strip=True))
        if t:observed.append((t,hy,'h1'))
    # An explicit meaningful H1 takes precedence. Structured metadata is a fallback,
    # and never silently overrides a conflicting movie heading.
    options=observed or metadata
    if not options:return [],'no_profile_heading'
    hy_hint=str(hint.get('release_year',''))
    matches=[]
    for t,hy,origin in options:
        y=hy or (yr[1] if yr else '') or (d[:4] if d else '') or hy_hint
        yn=int(y) if re.fullmatch(r'(?:19|20)\d{2}',y) else 0
        if not t or len(t)>180:continue
        if slug_matches(url,t,yn) or (hy_hint and hint.get('title') and same_name(t,hint['title'],yn) and slug_matches(url,hint['title'],yn)):
            matches.append((t,y,origin))
    if not matches:return [],'heading_slug_unconfirmed'
    t,y,origin=matches[0];yn=int(y) if re.fullmatch(r'(?:19|20)\d{2}',y) else 0
    if not yn:return [],'missing_release_year'
    if any(not same_name(t,x,yn) or (hy and hy!=y) for x,hy,_ in options):return [],'heading_conflict'
    if any(hy and hy!=y for x,hy,_ in metadata if same_name(t,x,yn)):return [],'release_year_conflict'
    if yr and yr[1]!=y:return [],'release_year_conflict'
    if hy_hint and hy_hint!=y:return [],'release_year_conflict'
    if hint.get('title') and hy_hint and not same_name(t,hint['title'],yn):return [],'heading_conflict'
    if d and abs(int(d[:4])-yn)>1:return [],'release_year_conflict'
    # Directory director is allowed only from a same-title, same-year source card.
    if not director and hy_hint==y and same_name(t,hint.get('title'),yn):director=hint.get('director','')
    flat=' '.join(lines(s));out=[];why='no_dated_milestone'
    pat=r'Theo số liệu công bố gần nhất\s*\(((?:[^()]|\([^()]*\))*)\)\s*,\s*([^()]{1,180}?)\s+đạt\s+(?:(khoảng|hơn|gần)\s*)?'+AMOUNT+r'\s*,\s*theo\s+([^.;]{2,100})'
    for x in re.finditer(pat,flat,re.I):
        context,title,q,n,unit,publisher=x.groups();ctx=norm(context);q=(q or '').lower()
        if not same_name(title,t,yn):why='milestone_title_conflict';continue
        if any(z in ctx for z in ('toan cau','quoc te','the gioi','nuoc ngoai','trong nam','doanh thu ngay','doanh thu tuan')):why='non_domestic_or_non_cumulative';continue
        # Only a dated cumulative milestone, not daily/weekly gross or a forecast.
        if not any(z in ctx for z in ('ket thuc chieu','roi rap','tong ket phong ve','doanh thu tich luy','luy ke','tong doanh thu','sau ','moc ')):why='non_cumulative';continue
        dates=re.findall(r'\b\d{1,2}/\d{1,2}/\d{4}\b',context)
        if len(dates)!=1:why='missing_or_ambiguous_date';continue
        dt=m.parse_date(dates[0]);a=amount(n,unit)
        if not dt or dt>date.today().isoformat() or dt[:4]<y or (d and dt<d) or not a:why='invalid_date_or_amount';continue
        explicit=bool(re.search(r'\b(?:tai|o) (?:vn|viet nam)\b|\b(?:phong ve viet nam|phong ve trong nuoc|rap viet)\b',ctx))
        bov='box office vietnam' in norm(publisher) and any(z in ctx for z in ('roi rap','ket thuc chieu','tong ket phong ve'))
        chart=bool(hint.get('vn_ranking') and same_name(hint.get('title'),t,yn) and str(hint.get('release_year'))==y and str(hint.get('revenue_vnd'))==str(a) and not hint.get('qualifier') and 'tong ket phong ve' in ctx)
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
        out.append(dict(title=t,release_year=y,release_date_vn=d,director=director,as_of=dt,revenue_vnd=str(a),original_value=' '.join(z for z in (q,n,unit) if z),currency='VND',source_url=url,source='DOANHTHUPHIM',scope=scope,revenue_period='total' if status=='eligible' else 'review_total',method='dated reported gross; URL/title '+origin+'; '+('VN chart corroboration; ' if chart else '')+'publisher='+publisher.strip()[:70],status=status,reason=why))
    if not out:return [],why
    last=max(out,key=lambda r:r['as_of']);return [last],last['reason']

def select(links,films,known,state,start,end,stamp,limit):
    """Prioritize exact slug/title scheduling hits, then rotate unknown details.
    A missing index title/year/director never blocks a fetch.
    """
    from revenue_recovery import year,nset,canonical
    ix={};foreign=set()
    for f in films:
        y=year(f)
        variants={norm(f.get('title')),norm(f.get('original_title'))}|nset(f,y)
        from revenue_recovery import ALIASES
        variants|={a for (ay,a),target in ALIASES.items() if ay==y and target in variants}
        for t in variants-{''}:
            keys={t,t+' '+str(y)} if y else {t}
            if 'VN' not in parts(f.get('country')):
                if f.get('country'):foreign.update(keys)
                continue
            for v in keys:ix.setdefault(v,[]).append(f)
    stats=Counter();jobs=[]
    resettable={'heading_slug_unconfirmed','no_profile_heading','no_dated_milestone','heading_conflict','missing_release_year'}
    for u,h in links.items():
        suffix=key(u);k='gap148-dtp:'+suffix
        old=state.get('recovery-dtp:'+suffix,{})
        prev=state.get('gap-dtp:'+suffix,{})
        prev147=state.get('gap147-dtp:'+suffix,{})
        current=state.get(k,{})
        st=current or prev147 or prev
        # One retry per URL for a previous parser failure; retain all access cooldowns.
        reopen=not current and (prev147 or prev).get('result') in resettable
        access_block=lambda v:any(x in str(v.get('result','')).lower() for x in ('403','429','404','401','451','robots')) and v.get('next_due','')>stamp
        if any(access_block(v) for v in (old,prev,prev147,current)) or (st.get('next_due','')>stamp and not reopen):stats['cooldown']+=1;continue
        hy=year(h) or (int(st['offset']) if str(st.get('offset','')).isdigit() and 1900<=int(st['offset'])<=2100 else 0)
        t=canonical(h.get('title'),hy) if hy else norm(h.get('title'))
        hits={f['film_id']:f for name in (t,slug(u)) if name for f in ix.get(name,[])}
        if not hits and slug(u) in foreign:stats['foreign_known']+=1;continue
        inrange=[f for f in hits.values() if start<=year(f)<=end]
        if hy and not start<=hy<=end and not inrange:stats['outside']+=1;continue
        if hits and not inrange:stats['outside']+=1;continue
        if inrange and all(f['film_id'] in known for f in inrange) and len(hits)==len(inrange):stats['known']+=1;continue
        missing=[f for f in inrange if f['film_id'] not in known]
        priority=0 if missing else 1 if hy and start<=hy<=end else 2
        if reopen:stats['parser_retry_eligible']+=1
        jobs.append((priority,st.get('updated_at',''),-(max([year(f) for f in missing]+[hy or 0])),u,h,k))
    stats['eligible']=len(jobs)
    return sorted(jobs,key=lambda x:x[:4])[:limit],stats
