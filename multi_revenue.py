"""Opt-in public revenue discovery. No paywalls, search scraping, or AI.
Cinematone: dated VN observations with source FX. DTP: undated candidates only.
VietnamNet: a narrowly scoped dated 2024 table, no generic prose inference.
"""
import argparse, os, re, time, uuid
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup
from store import spreadsheet, init_sheet, read_rows, upsert
from coverage import titles, parts
from enrich import norm, key
from revenue import latest_rows, release_year

CINE='https://cinematone.info'
DTP='https://doanhthuphim.vn/tong-hop'
DANTRI='https://dantri.com.vn/giai-tri/dien-anh-viet-2025-cu-no-3000-ty-dong-va-giac-mo-tren-dai-lo-oscar-20251230234702190.htm'
TIENPHONG='https://tienphong.vn/50-phim-viet-chen-chan-ra-rap-29-phim-nga-ngua-va-lo-nang-post1901403.tpo'
CINE_DIRECT={2025:{CINE+'/movies/profit/Mang-Me-Di-Bo-2025.htm':'Mang Mẹ Đi Bỏ',CINE+'/movies/profit/Mua-Do-2025.htm':'Mưa Đỏ',CINE+'/movies/profit/Truy-Tim-Long-Dien-Huong.htm':'Truy Tìm Long Diên Hương'},2026:{CINE+'/movies/profit/Miss-Phantom.htm':'Bóng Ma Nhà Hát'}}
PRESS='https://vietnamnet.vn/10-phim-viet-lo-nang-nhat-2024-canh-nong-khong-cuu-noi-doanh-thu-cham-day-2355405.html'
AGENT='FilmOS/1.4.6 (https://film.khaitringuyen.com; public film data research)'
FLAGS={'CINEMATONE':'CINEMATONE_ALLOWED','DOANHTHUPHIM':'DOANHTHUPHIM_ALLOWED','PRESS':'PRESS_REVENUE_ALLOWED','DANTRI':'DANTRI_REVENUE_ALLOWED','TIENPHONG':'TIENPHONG_REVENUE_ALLOWED'}
HOSTS={'CINEMATONE':{'cinematone.info','www.cinematone.info'},'DOANHTHUPHIM':{'doanhthuphim.vn','www.doanhthuphim.vn'},'PRESS':{'vietnamnet.vn','www.vietnamnet.vn'},'DANTRI':{'dantri.com.vn','www.dantri.com.vn'},'TIENPHONG':{'tienphong.vn','www.tienphong.vn'},'MOJO':{'www.boxofficemojo.com','boxofficemojo.com'}}
class SourceStop(RuntimeError):pass
class PageError(RuntimeError):pass

def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def enabled(s):return s in FLAGS and os.getenv(FLAGS[s],'').lower()=='true'
def valid_url(s,u):
    p=urlparse(u)
    if s=='MOJO':return p.scheme=='https' and p.netloc in HOSTS['MOJO'] and bool(re.fullmatch(r'/year/(?:19|20)\d{2}/',p.path)) and p.query=='area=VN' and not p.fragment
    return s in HOSTS and p.scheme=='https' and p.netloc in HOSTS[s] and not p.fragment and not p.query and not re.search(r'/(?:login|signin|register|account|dang-nhap)(?:/|$)',p.path,re.I)
# DTP serves UTF-8 HTML even when the HTTP charset is missing or misleading.
# Decode original bytes, never re-encode requests.Response.text.
_DTP_MOJIBAKE = re.compile(r'(?:Ã|Â|Ä|Æ)[\u0080-\u00bf]|á[º»][\u0080-\u00bf]')

def decode_dtp_html(response):
    try:
        html = response.content.decode('utf-8-sig', errors='strict')
    except UnicodeDecodeError as exc:
        raise PageError('dtp_invalid_utf8') from exc
    # Detect source-side double encoding in headings without guessing repairs.
    head = BeautifulSoup(html, 'html.parser')
    labels = [x.get_text(' ', strip=True) for x in head.select('title,h1')[:8]]
    labels += [x.get('content', '') for x in head.select('meta[property="og:title"]')[:2]]
    if any(_DTP_MOJIBAKE.search(v) or '\ufffd' in v for v in labels):
        raise PageError('dtp_mojibake_after_utf8')
    print('DTP_ENCODING_148', urlparse(response.url or '').path,
          'requests_encoding='+str(response.encoding), 'decoded=utf-8',
          'bytes='+str(len(response.content)), flush=True)
    return html

class Fetcher:
    def __init__(self,source,limit=45):
        self.source=source;self.limit=limit;self.calls=0;self.last=0;self.robots={};self.session=requests.Session();self.session.headers['User-Agent']=AGENT
    def get(self,u,delay):
        if self.calls>=self.limit:raise SourceStop('request budget reached')
        time.sleep(max(0,delay-(time.monotonic()-self.last)));self.last=time.monotonic();self.calls+=1
        try:return self.session.get(u,timeout=(8,20),allow_redirects=False)
        except requests.RequestException as e:raise PageError(type(e).__name__) from e
    def __call__(self,u):
        seen=set()
        for _ in range(4):
            if not valid_url(self.source,u) or u in seen:raise PageError('unsafe redirect or loop')
            seen.add(u);p=urlparse(u);host=p.netloc
            if host not in self.robots:
                robot=RobotFileParser('https://'+host+'/robots.txt');r=self.get(robot.url,3)
                if r.status_code!=200 or 'html' in r.headers.get('Content-Type','').lower() or r.text.lstrip().startswith('<'):raise SourceStop('robots unavailable')
                robot.parse(r.text.splitlines());delay=max(3,robot.crawl_delay(AGENT) or 0);rr=robot.request_rate(AGENT)
                if rr and rr.requests:delay=max(delay,rr.seconds/rr.requests)
                self.robots[host]=(robot,delay)
            robot,delay=self.robots[host]
            if not robot.can_fetch(AGENT,u):raise SourceStop('robots disallows URL')
            r=self.get(u,delay)
            if r.status_code in (401,403,429,451):raise SourceStop('HTTP '+str(r.status_code))
            if r.status_code in (301,302,303,307,308):
                if not r.headers.get('Location'):raise PageError('redirect missing Location')
                u=urljoin(u,r.headers['Location']);continue
            if r.status_code!=200:raise PageError('HTTP '+str(r.status_code))
            if 'html' not in r.headers.get('Content-Type','').lower():raise PageError('not HTML')
            if self.source in ('MOVEEK','CINEMATONE','CINELINK'):
                from calendar_expansion import decode_html
                try:return decode_html(r,self.source)
                except (ValueError,UnicodeError) as e:raise PageError('calendar_decode_failed') from e
            return decode_dtp_html(r) if self.source == 'DOANHTHUPHIM' else r.text
        raise PageError('redirect limit')

def soup_of(html):
    s=BeautifulSoup(html,'html.parser')
    for x in s.select('script,style,noscript,template,[hidden],[aria-hidden=true],.d-none,.hidden,.sr-only'):
        if x.parent:x.decompose()
    for x in s.select('[style]'):
        if x.parent and re.search(r'display\s*:\s*none|visibility\s*:\s*hidden',x.get('style',''),re.I):x.decompose()
    return s

def parse_date(s):
    for fmt in ('%d/%m/%Y','%d/%m/%y','%Y-%m-%d'):
        try:return datetime.strptime(s.strip(),fmt).date().isoformat()
        except ValueError:pass
    return ''
def number(s):
    # Decimal comma or dot; no thousands interpretation except explicit FX.
    if not re.fullmatch(r'\d+(?:[,.]\d+)?',s):return None
    try:return Decimal(s.replace(',','.'))
    except InvalidOperation:return None

def vn_amount(s):
    m=re.fullmatch(r'\s*(\d+(?:[,.]\d+)?)\s*(ty|trieu)(?:\s+dong)?\s*',norm_money(s))
    if not m:return None
    n=number(m[1])* (10**9 if m[2]=='ty' else 10**6)
    return int(n) if 0<n<10**13 else None

def norm_money(s):
    import unicodedata
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD',s.lower().replace('đ','d')) if not unicodedata.combining(c)).split())
def usd_amount(s):
    m=re.fullmatch(r'(\d+(?:[,.]\d+)?)\s*(trieu|nghin|ngan|million|thousand|m|k)?(?:\s*usd)?',norm_money(s))
    if not m:return None
    return number(m[1])*({'trieu':10**6,'million':10**6,'m':10**6,'nghin':1000,'ngan':1000,'thousand':1000,'k':1000}.get(m[2],1))
def fx_amount(s):
    if not re.fullmatch(r'\d{2}[,.]\d{3}|\d{5}',s.strip()):return None
    n=int(re.sub(r'\D','',s));return n if 15000<=n<=40000 else None

def cine_links(html,base):
    s=soup_of(html);out={}
    for a in s.select('a[href]'):
        u=urljoin(base,a['href']);p=urlparse(u);title=a.get_text(' ',strip=True)
        m=re.fullmatch(r'/movies/(?:profit/)?([\w%-]+\.htm)',p.path)
        if not valid_url('CINEMATONE',u) or not m or p.query or not title or norm(title).startswith('phim viet'):continue
        # Derived public route is a candidate, verified by page title/date before import.
        dest=CINE+'/movies/profit/'+m[1];out[dest]=title
    return out

def parse_cine(html,url):
    s=soup_of(html);title='';year='';vn_date=''
    # Breadcrumb is explicitly labelled title (year), not a navigation card.
    for a in s.select('a[href]'):
        v=a.get_text(' ',strip=True);m=re.fullmatch(r'(.+)\s*\(((?:19|20)\d{2})\)',v)
        if m and urlparse(url).path.rsplit('/',1)[-1]==urlparse(urljoin(url,a['href'])).path.rsplit('/',1)[-1]:title,year=m[1].strip(),m[2];break
    lines=list(s.stripped_strings)
    for i,v in enumerate(lines[:-1]):
        if norm(v)=='phat hanh tai viet nam':vn_date=parse_date(lines[i+1]);break
    if not title or not vn_date:return []
    out=[]
    for table in s.select('table'):
        rows=[[c.get_text(' ',strip=True) for c in tr.find_all(['th','td'],recursive=False)] for tr in table.select('tr')]
        for i,header in enumerate(rows):
            h=[norm(c) for c in header]
            if not all(x in h for x in ('ngay cap nhat','viet nam','ty gia')):continue
            idx=[h.index(x) for x in ('ngay cap nhat','viet nam','ty gia')]
            for row in rows[i+1:]:
                if len(row)<=max(idx):continue
                d=parse_date(row[idx[0]]);usd=usd_amount(row[idx[1]]);fx=fx_amount(row[idx[2]])
                if not d or d<vn_date or d>date.today().isoformat() or not usd or not fx:continue
                amount=int((usd*fx).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
                if 0<amount<10**13:out.append(dict(title=title,release_year=year,release_date_vn=vn_date,as_of=d,revenue_vnd=str(amount),original_value=row[idx[1]],currency='USD',fx=str(fx),source_url=url,source='CINEMATONE',method='VN dated cumulative; rounded USD × source FX'))
            break
    return sorted(out,key=lambda r:r['as_of'])[-1:]

def parse_dtp(html,url=DTP):
    # Import lazily to avoid a module cycle; rankings stay undated review candidates.
    from revenue_gap import directory
    links,rankings=directory(html,url)
    by_title={(norm(r['title']),r['release_year']):r for r in links.values() if r.get('revenue_vnd')}
    return [{**r,**by_title.get((norm(r['title']),r['release_year']),{'source_url':url}),'source':'DOANHTHUPHIM','currency':'VND','as_of':'','method':'undated ranking; review only'} for r in rankings]

PRESS_TITLES={'biet doi hot girl','doa hoa mong manh','domino loi thoat cuoi cung','cu li khong bao gio khoc','tra','an mang lau 4','sang den','b4s truoc gio yeu','mong vuot','mua he dep nhat'}
def parse_press(html,url=PRESS):
    s=soup_of(html);flat=norm(s.get_text(' ',strip=True));out=[]
    if 'tinh den het ngay 20 12 2024' not in flat or 'box office vietnam' not in flat:return []
    for el in s.select('h2,h3,h4,li'):
        m=re.fullmatch(r'\s*\d{1,2}\.\s*(.+):\s*(\d+(?:[,.]\d+)?)\s*(tỷ|triệu)\s*đồng\s*',el.get_text(' ',strip=True),re.I)
        if not m or norm(m[1]) not in PRESS_TITLES:continue
        n=vn_amount(m[2]+' '+m[3]);
        if n:out.append(dict(title=m[1],release_year='2024',as_of='2024-12-20',revenue_vnd=str(n),original_value=m[2]+' '+m[3],currency='VND',source_url=url,source='PRESS',method='dated VietnamNet/BOV 2024 summary; rounded'))
    return list({norm(r['title']):r for r in out}.values())

def parse_recent_press(html,url,source):
    # Only these reviewed articles, explicit domestic market and publication date; reported rounded observations.
    s=soup_of(html); flat=' '.join(s.stripped_strings); normalized=norm(flat);out=[]
    if source=='DANTRI' and url==DANTRI:
        if not re.search(r'31/12/2025',flat) or 'phong ve trong nuoc' not in normalized:return []
        sections=[p.get_text(' ',strip=True) for p in s.select('p') if norm(p.get_text(' ',strip=True)).startswith(('diem ten top 10 phim viet','danh sach nay gom'))]
        allowed={'mua do','bo tu bao thu','tu chien tren khong','tham tu kien ky an khong dau','nha gia tien','lat mat 8 vong tay nang','nu hon bac ty','truy tim long dien huong','dia dao mat troi trong bong toi','mang me di bo','tiem cam do co choi co chiu','doi gi mo di','mua tren canh buom','bit mat bat nai','trai tim que quat','the he ky tich','doi hanh xac','thai chieu tai'}
        for line in sections:
            for m in re.finditer(r'(?:lần lượt là:|như:|,|;)\s*([^(),;]{1,130}?)\s*\((\d+(?:[,.]\d+)?)\s*(tỷ|triệu)\s*đồng\)',line,re.I):
                title=m[1].strip();a=vn_amount(m[2]+' '+m[3]);n=norm(title)
                if n not in allowed or not a:continue
                out.append(dict(title=title,release_year='2025',as_of='2025-12-31',revenue_vnd=str(a),original_value=m[2]+' '+m[3],currency='VND',source_url=url,source=source,method='rounded domestic gross reported on publication date; not audited final'))
    elif source=='TIENPHONG' and url==TIENPHONG:
        # Strictly verify the date and contextual passage at runtime; only explicitly scoped totals.
        if not re.search(r'(?:0?9/12/2026|2026-12-09)',flat) or 'doanh thu phim viet' not in normalized:return []
        for title in ('Bẫy tiền','Bóng ma nhà hát','Một thời ta đã yêu'):
            for m in re.finditer(re.escape(title)+r'\s*(?:thu\s*)?(?:khoảng\s*)?(\d+(?:[,.]\d+)?)\s*(tỷ|triệu)\s*đồng',flat,re.I):
                a=vn_amount(m[1]+' '+m[2]);
                if a:out.append(dict(title=title,release_year='2026',as_of='2026-12-09',revenue_vnd=str(a),original_value=m[1]+' '+m[2],currency='VND',source_url=url,source=source,method='rounded domestic gross reported on publication date; not audited final'))
    return list({norm(r['title']):r for r in out}.values())

def match(r,films):
    # Exact normalized title and unique release year; Cinematone additionally needs VN date.
    y=str(r.get('release_year',''));t=norm(r.get('title',''));d=r.get('release_date_vn','');director=norm(r.get('director',''))
    found=[]
    for f in films:
        if 'VN' not in parts(f.get('country')) or t not in titles(f):continue
        fy=release_year(f) or 0
        same_date=bool(d and d==f.get('release_date_vn'))
        if str(fy)!=y and not (r.get('source')=='CINEMATONE' and same_date and y.isdigit() and abs(fy-int(y))<=1):continue
        if director and director not in {norm(x) for x in parts(f.get('director'))}:continue
        if d and f.get('release_date_vn') and d!=f['release_date_vn']:continue
        found.append(f)
    return found[0] if len(found)==1 else None

def evidence(r,films,stamp):
    f=match(r,films);status='review';reason='identity_unmatched' if not f else 'manual_date_or_scope_review'
    if f and r.get('as_of') and r['source']=='CINEMATONE' and r.get('release_date_vn')==f.get('release_date_vn') and r.get('release_date_vn'):
        status='verified';reason='exact title/year/VN release date'
    # News summary uses exact title/year and a known VN release; no generic article extraction.
    if f and r.get('as_of') and r['source']=='PRESS' and f.get('release_date_vn','')[:4]=='2024':status='verified';reason='exact title/year and dated VN summary'
    if f and r.get('as_of') and r['source'] in ('DANTRI','TIENPHONG') and f.get('release_date_vn','')[:4]==str(r.get('release_year')):status='verified';reason='exact title/year; rounded VN report at publication date'
    return {**r,'evidence_id':'multi:'+key(r['source'],r['source_url'],norm(r['title']),r.get('as_of',''),r['revenue_vnd']),'film_id':f['film_id'] if f else '', 'status':status,'reason':reason,'captured_at':stamp,'scope':'VN','revenue_period':'total'}

def publish_candidates(rows,films,old):
    # Never replace existing revenue with a secondary source. Choose most recent eligible dated evidence for missing films.
    known={r['film_id'] for r in latest_rows(old)};eligible={f['film_id']:f for f in films};out={};conflicts=set()
    for r in rows:
        if r.get('status') not in ('verified','approved') or not enabled(r.get('source','')) or r.get('film_id') not in eligible or r['film_id'] in known:continue
        if r.get('scope')!='VN' or r.get('revenue_period')!='total' or not valid_url(r['source'],r.get('source_url','')):continue
        d=parse_date(r.get('as_of',''));n=r.get('revenue_vnd','')
        if not d or d>date.today().isoformat() or not re.fullmatch(r'\d{1,13}',str(n)) or not 0<int(n)<10**13:continue
        fid=r['film_id'];f=eligible[fid]
        if 'VN' not in parts(f.get('country')) or (f.get('release_date_vn') and d<f['release_date_vn']):continue
        a=dict(snapshot_id='multi:'+key(r['evidence_id'],fid,d),film_id=fid,as_of=d,revenue_period='total',revenue_vnd=str(n),scope='VN',source_url=r['source_url'],captured_at=now())
        if fid in out and d==out[fid]['as_of'] and n!=out[fid]['revenue_vnd']:conflicts.add(fid)
        if fid not in out or d>out[fid]['as_of']:out[fid]=a
    return [a for fid,a in out.items() if fid not in conflicts]

def run(book,start,end,mode='discovery',fetchers=None):
    stamp=now();films=read_rows(book,'FILMS');old=read_rows(book,'BOX_OFFICE');prior=read_rows(book,'REVENUE_EVIDENCE');state={r['state_id']:r for r in read_rows(book,'REVENUE_DISCOVERY_STATE')};candidates=[];stats=[]
    known={r['film_id'] for r in latest_rows(old)}
    def fetcher(s):return fetchers[s] if fetchers is not None else Fetcher(s)
    def log(s,status,msg,n=0):stats.append(dict(run_id=str(uuid.uuid4()),started_at=stamp,finished_at=now(),source=s+'_144',status=status,rows_written=str(n),message=msg))
    def eligible(f):return start<= (release_year(f) or 0)<=end
    pool=[f for f in films if eligible(f)]
    if mode!='reconcile':
        if enabled('CINEMATONE'):
            rows=[];attempted=0;errs=0;status='success';updates=[]
            try:
                get=fetcher('CINEMATONE');years=list(range(max(2013 if mode=='discovery' else 2018,start),end+1));years.sort(reverse=True)
                if years:
                    # Continue through up to three year lists per run instead of wasting a run on an empty year.
                    # Shared URL state prevents repeated detail requests across different manual year ranges.
                    cursor='cine:'+str(start)+':'+str(end);pos=int(state.get(cursor,{}).get('offset','0') or 0)%len(years)
                    old_urls={r['url']:r for r in state.values() if r.get('url')}
                    budget=25 if mode=='discovery' else 12; year_cap=min(3,len(years)); scanned=0; unknown_attempted=0
                    for step in range(year_cap):
                        if attempted>=budget:break
                        year=years[pos];url=CINE+f'/movies/nations/vietnam/{year}.htm'
                        try:links={**cine_links(get(url),url),**CINE_DIRECT.get(year,{})}
                        except PageError as e:
                            errs+=1;log('CINEMATONE_YEAR','partial',f'year={year}; {e}');pos=(pos+1)%len(years);updates.append(dict(state_id=cursor,offset=str(pos),updated_at=stamp,result='year_page_error'));continue
                        if not links:
                            errs+=1;log('CINEMATONE_YEAR','partial',f'year={year}; no film links');pos=(pos+1)%len(years);updates.append(dict(state_id=cursor,offset=str(pos),updated_at=stamp,result='year_no_links'));continue
                        scanned+=1;matched_jobs=[];unknown_jobs=[]
                        for u,t in links.items():
                            # Title links can have a year suffix. The detail page remains the source of truth.
                            label=re.sub(r'\s*\((?:19|20)\d{2}\)\s*$','',t).strip()
                            matches=[f for f in pool if release_year(f)==year and norm(label) in titles(f) and 'VN' in parts(f.get('country'))]
                            if len(matches)==1 and matches[0]['film_id'] in known:continue
                            prev=old_urls.get(u,{});due=prev.get('next_due','')
                            if due and due>stamp:continue
                            if len(matches)==1:matched_jobs.append((u,t))
                            else:unknown_jobs.append((u,t))
                        # A small budget for unknown titles finds alias/missing-film evidence without inventing identities.
                        direct=CINE_DIRECT.get(year,{})
                        matched_jobs.sort(key=lambda item:item[0] not in direct)
                        unknown_jobs.sort(key=lambda item:item[0] not in direct)
                        jobs=matched_jobs+unknown_jobs[:max(0,5-unknown_attempted)]
                        done=0
                        for u,t in jobs[:max(0,budget-attempted)]:
                            attempted+=1;done+=1
                            if (u,t) in unknown_jobs:unknown_attempted+=1
                            try:
                                got=parse_cine(get(u),u);rows.extend(got);result='observed' if got else 'no_vn_table'
                            except PageError as e:errs+=1;result=str(e)
                            update=dict(state_id='cine-url:'+key(u),url=u,updated_at=stamp,next_due=(datetime.now(timezone.utc)+timedelta(days=7)).isoformat(timespec='seconds'),result=result)
                            updates.append(update);old_urls[u]=update
                        # Preserve position if known matching jobs remain. Unknowns get a bounded rotating sample.
                        if done<len(matched_jobs):break
                        pos=(pos+1)%len(years);updates.append(dict(state_id=cursor,offset=str(pos),updated_at=stamp,result='year_scanned'))
                    log('CINEMATONE_SCAN','success',f'years_scanned={scanned}; unknown_attempted={unknown_attempted}; cursor={pos}')
            except (SourceStop,PageError,ValueError) as e:errs+=1;status='partial';log('CINEMATONE_STOP','partial',str(e))
            upsert(book,'REVENUE_DISCOVERY_STATE',updates);candidates.extend(rows);log('CINEMATONE','partial' if errs else status,f'attempted={attempted}; candidates={len(rows)}; errors={errs}',len(rows))
        if enabled('DOANHTHUPHIM'):
            try:
                rows=parse_dtp(fetcher('DOANHTHUPHIM')(DTP));candidates.extend(rows);log('DOANHTHUPHIM','success' if rows else 'partial',f'undated candidates={len(rows)}; review only',len(rows))
            except (SourceStop,PageError) as e:log('DOANHTHUPHIM','partial',str(e))
        if enabled('PRESS') and start<=2024<=end:
            try:
                rows=parse_press(fetcher('PRESS')(PRESS));candidates.extend(rows);log('PRESS','success' if rows else 'partial',f'2024 dated candidates={len(rows)}',len(rows))
            except (SourceStop,PageError) as e:log('PRESS','partial',str(e))
        for source,url,year in [('DANTRI',DANTRI,2025),('TIENPHONG',TIENPHONG,2026)]:
            if not enabled(source) or not start<=year<=end:continue
            if any(r.get('source')==source and r.get('source_url')==url for r in prior):continue
            try:
                rows=parse_recent_press(fetcher(source)(url),url,source);candidates.extend(rows);log(source,'success' if rows else 'partial',f'dated rounded candidates={len(rows)}',len(rows))
            except (SourceStop,PageError) as e:log(source,'partial',str(e))
    for source in FLAGS:
        if not enabled(source):log(source,'skipped','source not enabled; permission required')
    fresh=[evidence(r,films,stamp) for r in candidates if start<=int(r.get('release_year','0'))<=end or (r.get('release_date_vn','')[:4].isdigit() and start<=int(r['release_date_vn'][:4])<=end)];prev={r['evidence_id']:r for r in prior};merged={**prev}
    for r in fresh:
        if prev.get(r['evidence_id'],{}).get('status') in ('approved','rejected','verified'):continue
        merged[r['evidence_id']]=r
    # Reevaluate unmatched candidates without requiring a fresh fetch, preserve explicit reviewer decisions.
    if mode in ('reconcile','discovery','live'):
        fresh_ids={x['evidence_id'] for x in fresh}
        for k,r in prev.items():
            if k not in fresh_ids and r.get('status')=='review' and r.get('source') in ('CINEMATONE','PRESS','DANTRI','TIENPHONG') and r.get('scope')=='VN' and r.get('revenue_period')=='total' and enabled(r['source']) and (start<=int(r.get('release_year') or 0)<=end or (r.get('release_date_vn','')[:4].isdigit() and start<=int(r['release_date_vn'][:4])<=end)):merged[k]=evidence(r,films,stamp)
    changes=[r for k,r in merged.items() if r!=prev.get(k)];upsert(book,'REVENUE_EVIDENCE',changes)
    snapshots=publish_candidates(list(merged.values()),pool,old);upsert(book,'BOX_OFFICE',snapshots);latest=latest_rows(old+snapshots);upsert(book,'BOX_OFFICE_LATEST',latest)
    log('MULTI_REVENUE','success' if snapshots or not any(s['status']=='partial' for s in stats) else 'partial',f'range={start}-{end}; mode={mode}; candidates={len(fresh)}; new_films={len(snapshots)}; latest={len(latest)}',len(snapshots));upsert(book,'CRAWL_LOG',stats)
    for s in stats:print(s['source'],s['status'],s['message'])
    return len(snapshots)

def main():
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['discovery','reconcile','live'],default='discovery');p.add_argument('--start',type=int);p.add_argument('--end',type=int,default=date.today().year);a=p.parse_args()
    if a.start is None:a.start=max(2018,a.end-2) if a.mode=='live' else 2018
    if not 1800<=a.start<=a.end<=2100:p.error('invalid range')
    b=spreadsheet();init_sheet(b);run(b,a.start,a.end,a.mode)
if __name__=='__main__':main()
