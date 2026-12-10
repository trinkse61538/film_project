"""FilmOS 1.5.4: offline, cited historical gross candidates; no direct revenue writes."""
import argparse, csv, hashlib, os, re, unicodedata, uuid
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

SEED = Path(__file__).with_name('historical_press_154.tsv')
TARGET = 300
HOSTS = {'hoahoctro.tienphong.vn','thethaovanhoa.vn','thanhnien.vn','tuoitre.vn','dantri.com.vn','znews.vn','sggp.org.vn','vnexpress.net','htv.vn','vtv.vn','kenh14.vn'}

def norm(v):
    return ' '.join(re.sub(r'[^a-z0-9]+',' ',''.join(c for c in unicodedata.normalize('NFD',str(v or '').lower().replace('đ','d')) if unicodedata.category(c)!='Mn')).split())

def names(f):
    return {norm(f.get('title')), norm(f.get('original_title'))}-{''}

def valid_date(s):
    try: return date.fromisoformat(s).isoformat()==s
    except (TypeError, ValueError): return False

def vn(f):
    return 'VN' in re.split(r'[;,|\s]+',str(f.get('country','')).upper().strip())

def source_ok(url):
    try:
        u=urlsplit(url)
        return u.scheme=='https' and u.netloc.lower().removeprefix('www.') in HOSTS and bool(u.path.strip('/')) and not u.query and not u.fragment
    except (ValueError,TypeError): return False

def load_seed(path=SEED):
    with Path(path).open(encoding='utf-8',newline='') as f: return list(csv.DictReader(f, delimiter='\t'))

def stage(films, known, imports, seeds, start, end, today):
    # Index all titles before filtering, so an already-covered duplicate cannot create a false unique match.
    index=defaultdict(dict)
    for f in films:
        if not f.get('film_id'): continue
        for name in names(f): index[(name,str(f.get('release_year','')))][f['film_id']]=f
    ids={r.get('import_id') for r in imports}
    keys={(r.get('film_id'),r.get('source_url'),r.get('as_of')) for r in imports if r.get('kind')=='revenue'}
    waiting={r.get('film_id') for r in imports if r.get('kind')=='revenue' and r.get('approval') in ('pending','approved')}
    stats=Counter(); audit=[]; pending=[]
    for r in seeds:
        y=r.get('release_year',''); day=r.get('as_of',''); amount=r.get('value',''); url=r.get('source_url',''); title=r.get('title','')
        aliases={norm(t) for t in [title,*r.get('aliases','').split('|')]}-{''}
        result='invalid'; fid=''
        if y.isdigit() and not start<=int(y)<=end: result='outside_range'
        elif not (y.isdigit() and aliases and valid_date(day) and day<=today and int(day[:4])>=int(y) and source_ok(url) and re.fullmatch(r'[0-9]{1,13}',amount) and 0<int(amount)<10**13 and r.get('note') and r.get('basis') in ('reported','milestone','publication_proxy')): pass
        else:
            matches={fid:f for a in aliases for fid,f in index.get((a,y),{}).items()}
            if not matches: result='not_in_catalogue'
            elif len(matches)!=1: result='ambiguous'
            else:
                fid,f=next(iter(matches.items())); rd=f.get('release_date_vn','')
                identity='press154:'+hashlib.sha256(('\n'.join([fid,url,day])).encode()).hexdigest()[:24]
                if not vn(f): result='not_vn'
                elif rd and (not valid_date(rd) or rd>day): result='date_mismatch'
                elif fid in known: result='covered'
                elif fid in waiting: result='already_waiting'
                elif identity in ids or (fid,url,day) in keys: result='previous_decision'
                else:
                    note=f"Historical press; {r['basis']}; {r['note']}; verify VN cumulative gross, date, scope and rights; NOT confirmed final"
                    if not rd: note+='; VN release date missing: verify theatrical identity'
                    pending.append(dict(import_id=identity,kind='revenue',film_id=fid,title=f['title'],release_year=y,field='',value=amount,as_of=day,scope='VN',revenue_period='total',source_url=url,approval='pending',result='review: '+note,processed_at=''))
                    ids.add(identity); keys.add((fid,url,day)); waiting.add(fid); result='staged'
        stats[result]+=1; audit.append(dict(title=title,year=y,film_id=fid,result=result,source_url=url))
    return pending,stats,audit

def research_queue(films, metadata, known, imports, start, end, today):
    meta={m.get('film_id'):m for m in metadata}; waiting={r.get('film_id') for r in imports if r.get('kind')=='revenue' and r.get('approval') in ('pending','approved')}
    out=[]
    for f in films:
        fid=f.get('film_id'); y=str(f.get('release_year','')); rd=f.get('release_date_vn',''); title=f.get('title','')
        if not fid or not title or fid in known or fid in waiting or not vn(f) or not y.isdigit() or not start<=int(y)<=end: continue
        if not valid_date(rd) or rd>today: continue
        m=meta.get(fid,{}); runtime=str(m.get('runtime_minutes','')); hint=norm(m.get('format_hint',''))
        if runtime.isdigit() and 0<int(runtime)<60 or any(t in hint for t in ('short','phim ngan','tv series','tv movie')): continue
        theatrical=str(m.get('vn_release_type','')).lower() in ('2','3','theatrical','theatrical (limited)')
        priority=(0 if theatrical else 1,0 if 2010<=int(y)<=2019 else 1,int(y),title)
        base=f'"{title}" {y} doanh thu phòng vé'
        def link(query): return 'https://www.google.com/search?'+urlencode({'q':query})
        out.append(dict(film_id=fid,title=title,year=y,priority=priority,press=link(base+' Việt Nam'),archive=link(base+' tổng kết phim Việt'),low=link(base+' triệu đồng thua lỗ')))
    return sorted(out,key=lambda r:r['priority'])

def report(stats,audit,queue,covered,pending):
    def safe(s): return re.sub(r'[\r\n|<>\[\]`\\]',' ',str(s))[:160]
    lines=['\n### FilmOS 1.5.4 — Historical Revenue Mining','',f'Covered: **{covered}/{TARGET}** · remaining: **{max(0,TARGET-covered)}** · newly pending: **{len(pending)}**','', 'Pending is NOT published revenue. Review before import.','', ' | '.join(f'{k}: {v}' for k,v in sorted(stats.items())), '', '| Film | Year | Status | Source |','|---|---:|---|---|']
    for a in audit:
        lines.append(f'| {safe(a["title"])} | {safe(a["year"])} | {safe(a["result"])} | '+(f'[Article]({a["source_url"]})' if source_ok(a['source_url']) else '—')+' |')
    lines.extend(['','#### Research queue (up to 120 missing theatrical candidates)','','| Film | Year | Press | Annual recap | Low gross |','|---|---:|---|---|---|'])
    for q in queue[:120]: lines.append(f'| {safe(q["title"])} | {q["year"]} | [Search]({q["press"]}) | [Search]({q["archive"]}) | [Search]({q["low"]}) |')
    return '\n'.join(lines)+'\n'

def run(book,start,end,*,clock=None,seed=SEED,dry_run=False):
    from store import read_rows,upsert
    from revenue import latest_rows
    now=clock or datetime.now(timezone.utc); stamp=now.isoformat(timespec='seconds'); today=now.astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).date().isoformat()
    films=read_rows(book,'FILMS'); known={r['film_id'] for r in latest_rows(read_rows(book,'BOX_OFFICE'))}; imports=read_rows(book,'SOURCE_IMPORT')
    pending,stats,audit=stage(films,known,imports,load_seed(seed),start,end,today)
    queue=research_queue(films,read_rows(book,'FILM_METADATA'),known,imports+pending,start,end,today)
    # Re-read approvals and revenue before staging, preserving any changes made during research.
    if pending and not dry_run:
        known={r['film_id'] for r in latest_rows(read_rows(book,'BOX_OFFICE'))}; imports=read_rows(book,'SOURCE_IMPORT')
        pending,stats,audit=stage(films,known,imports,load_seed(seed),start,end,today)
        queue=research_queue(films,read_rows(book,'FILM_METADATA'),known,imports+pending,start,end,today)
        if pending: upsert(book,'SOURCE_IMPORT',pending)
    msg='; '.join(f'{k}={v}' for k,v in sorted(stats.items()))+f'; latest={len(known)}; target_remaining={max(0,TARGET-len(known))}; queue={len(queue)}; dry_run={dry_run}; review only'
    if not dry_run: upsert(book,'CRAWL_LOG',[dict(run_id=str(uuid.uuid4()),started_at=stamp,finished_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),source='HISTORICAL_MINING_154',status='success',rows_written=str(len(pending)),message=msg)])
    print('HISTORICAL_MINING_154',msg,flush=True)
    if path:=os.getenv('GITHUB_STEP_SUMMARY'):
        with open(path,'a',encoding='utf-8') as f: f.write(report(stats,audit,queue,len(known),pending))
    return pending,stats

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--start',type=int,default=2010); p.add_argument('--end',type=int,default=date.today().year); p.add_argument('--dry-run',action='store_true'); a=p.parse_args()
    if not 1900<=a.start<=a.end<=date.today().year+1: p.error('invalid year range')
    from store import spreadsheet,init_sheet
    book=spreadsheet()
    if not a.dry_run: init_sheet(book)
    run(book,a.start,a.end,dry_run=a.dry_run)
