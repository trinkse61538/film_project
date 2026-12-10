"""Historical citations and conservative NEWS/RSS headline candidates.
All output is pending; never publishes revenue or scrapes search results.
"""
import csv, os, re, uuid
from pathlib import Path
from datetime import date
from urllib.parse import urlsplit
from collections import defaultdict
from coverage import parts
from enrich import key
from film_identity import norm
from multi_revenue import now, vn_amount
from revenue import latest_rows
from store import read_rows, upsert, spreadsheet, init_sheet

SEED=Path(__file__).with_name('historical_press_1411.tsv')
HOSTS={'vnexpress.net','ngoisao.vnexpress.net','thanhnien.vn','tuoitre.vn','dantri.com.vn','dansinh.dantri.com.vn','vietnamnet.vn','tienphong.vn','hoahoctro.tienphong.vn','sggp.org.vn','vietnamfinance.vn','nld.com.vn','suckhoedoisong.vn'}
def trusted(url):
    try:
        p=urlsplit(url)
        return p.scheme=='https' and p.netloc.lower().removeprefix('www.') in HOSTS and bool(p.path.strip('/')) and not p.fragment and not p.username and not p.password
    except (ValueError,TypeError):return False

def iso(s):
    try:return date.fromisoformat(s).isoformat()==s
    except (ValueError,TypeError):return False

def eligible(f, start,end,known):
    y=str(f.get('release_year',''))
    return f.get('film_id') not in known and y.isdigit() and start<=int(y)<=end and 'VN' in parts(f.get('country')) and bool(f.get('title'))

def make(f, amount, day, url, note):
    return dict(import_id='press1411:'+key(f['film_id'],url,day),kind='revenue',film_id=f['film_id'],title=f['title'],release_year=str(f['release_year']),field='',value=str(amount),as_of=day,scope='VN',revenue_period='total',source_url=url,approval='pending',result='review: '+note,processed_at='')

def seed_candidates(films,start,end,known,today,seed=SEED):
    by={f['film_id']:f for f in films};out=[]
    with seed.open(encoding='utf-8',newline='') as fp:
        for r in csv.DictReader(fp,delimiter='\t'):
            f=by.get(r['film_id']); day=r['as_of']; amount=r['value']
            if not f or not eligible(f,start,end,known) or str(f['release_year'])!=r['release_year']:continue
            if norm(r['title']) not in {norm(f.get('title','')),norm(f.get('original_title',''))}:continue
            if not trusted(r['source_url']) or not iso(day) or day>today or day<(f.get('release_date_vn') or ''):continue
            if not re.fullmatch(r'[0-9]{1,13}',amount) or not 0<int(amount)<10**13:continue
            out.append(make(f,amount,day,r['source_url'],r['note']))
    return out

# Require a quoted film title, explicit cumulative wording and explicit domestic scope.
# Never infer scope from a Vietnamese publisher or from the film's country.
HEAD=re.compile(r'''["“‘']([^"”’']{4,100})["”’']\s+(?:đã\s+)?(?:đạt tổng doanh thu|thu về tổng cộng|đạt doanh thu|thu về|thu)\s+(\d+(?:[,.]\d+)?\s+(?:tỷ|tỉ|triệu)(?:\s+đồng)?)\s+(?:tại phòng vé Việt Nam|ở phòng vé Việt Nam|tại Việt Nam|ở Việt Nam|tại phòng vé trong nước|ở phòng vé trong nước)(?:\s+sau\s+\d+\s+(?:ngày|tuần)(?:\s+công chiếu)?)?[.!]?$''',re.I)
# Only complete, unqualified amounts. For arbitrary news, pending review is mandatory.
def headline_candidates(news,films,start,end,known,today):
    by=defaultdict(dict)
    for f in films:
        for n in {norm(f.get('title','')),norm(f.get('original_title',''))}-{''}:by[n][f['film_id']]=f
    out=[]
    for r in news:
        url=r.get('source_url','');day=r.get('published_at','')[:10];headline=str(r.get('title','')).strip()
        if not trusted(url) or not iso(day) or day>today:continue
        m=HEAD.fullmatch(headline)
        if not m:continue
        # "thu" without a cumulative cue may be a period-only gross.
        if not re.search(r'tổng|sau\s+\d+\s+(?:ngày|tuần)',headline,re.I):continue
        matches=by.get(norm(m[1]),{})
        if len(matches)!=1:continue
        f=next(iter(matches.values()));rd=f.get('release_date_vn') or ''
        if not eligible(f,start,end,known) or not iso(rd) or day<rd:continue
        if int(day[:4])-int(f['release_year'])>2:continue
        n=vn_amount(m[2].replace('tỉ','tỷ'))
        if n:out.append(make(f,n,day,url,'RSS headline candidate; confirm total VN since release and exact observation date in article before approving'))
    return out

def stage(films,known,imports,news,start,end,today,enable_news=False,seed=SEED):
    # Respect prior decisions; only stage a single candidate for each missing film per run.
    ids={r.get('import_id') for r in imports};keys={(r.get('film_id'),r.get('source_url'),r.get('as_of')) for r in imports}
    waiting={r.get('film_id') for r in imports if r.get('kind')=='revenue' and r.get('approval') in ('pending','approved')}
    candidates=seed_candidates(films,start,end,known,today,seed)
    if enable_news:candidates+=headline_candidates(news,films,start,end,known,today)
    out=[]
    for r in candidates:
        k=(r['film_id'],r['source_url'],r['as_of'])
        if r['import_id'] in ids or k in keys or r['film_id'] in waiting:continue
        out.append(r);ids.add(r['import_id']);keys.add(k);waiting.add(r['film_id'])
    return out

def run(book,start,end):
    started=now();films=read_rows(book,'FILMS');known={r['film_id'] for r in latest_rows(read_rows(book,'BOX_OFFICE'))}
    imports=read_rows(book,'SOURCE_IMPORT');enabled=os.getenv('PRESS_HUNTER_ALLOWED','').lower()=='true'
    news=read_rows(book,'NEWS') if enabled else []
    pending=stage(films,known,imports,news,start,end,date.today().isoformat(),enabled)
    upsert(book,'SOURCE_IMPORT',pending)
    message=f'pending={len(pending)}; known={len(known)}; rss_enabled={str(enabled).lower()}; news_scanned={len(news)}; manual review required'
    upsert(book,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=started,finished_at=now(),source='PRESS_EXPANSION_1411',status='success',rows_written=str(len(pending)),message=message)])
    print('PRESS_EXPANSION_1411',message,flush=True);return pending

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--start',type=int,default=2013);p.add_argument('--end',type=int,default=date.today().year);a=p.parse_args()
    if not 1900<=a.start<=a.end<=date.today().year+1:p.error('invalid year range')
    book=spreadsheet();init_sheet(book);run(book,a.start,a.end)
