"""FilmOS 1.6.5: conservative autonomous ingestion and exception digest.
No new network collection, no permission escalation, no automatic approval of ambiguous evidence.
"""
import os, re, hashlib, json
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

TZ=ZoneInfo('Asia/Ho_Chi_Minh')
FLAGS={'DOANHTHUPHIM':'DOANHTHUPHIM_ALLOWED','CINEMATONE':'CINEMATONE_ALLOWED','PRESS':'PRESS_REVENUE_ALLOWED','DANTRI':'DANTRI_REVENUE_ALLOWED','TIENPHONG':'TIENPHONG_REVENUE_ALLOWED'}
HOSTS={'DOANHTHUPHIM':{'doanhthuphim.vn'},'CINEMATONE':{'cinematone.info'},'PRESS':{'vietnamnet.vn','vnexpress.net','thanhnien.vn','tuoitre.vn','tienphong.vn','dantri.com.vn'},'DANTRI':{'dantri.com.vn'},'TIENPHONG':{'tienphong.vn'}}
STATE='auto165:telegram-digest'
def enabled(k):return os.getenv(k,'').lower()=='true'
def day(v):
    try:
        s=str(v);d=datetime.strptime(s,'%Y-%m-%d').date();return d if d.isoformat()==s else None
    except (ValueError,TypeError):return None

def amount(v):
    s=str(v);return int(s) if re.fullmatch(r'\d{1,13}',s) and 0<int(s)<10**13 else None

def host(u):
    try:
        p=urlsplit(u);return p.hostname.removeprefix('www.') if p.scheme=='https' and not p.username and not p.password and p.port in (None,443) else ''
    except (ValueError,TypeError,AttributeError):return ''

def digest(*x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()[:32]
def near(f,today):
    d=day(f.get('release_date_vn'));return bool(d and abs((d-today).days)<=30)
def valid_total(r):return r.get('scope')=='VN' and r.get('revenue_period')=='total'
def fact(r,field='revenue_vnd'):return (r.get('film_id'),r.get('as_of'),amount(r.get(field)),r.get('source_url'))
def verified_snapshot(r):return str(r.get('snapshot_id','')).startswith(('bov149:','bov149v1:','bov161v1:','bov162v1:','auto165:')) and valid_total(r)

def eligible(e,f,today,norm):
    src=e.get('source');d=day(e.get('as_of'));rd=day(f.get('release_date_vn'))
    if not near(f,today) or not d or not rd or not max(rd,today-timedelta(days=7))<=d<=today:return False
    if not re.search(r'(^|[^A-Z])VN($|[^A-Z])',str(f.get('country','')).upper()):return False
    if not valid_total(e) or e.get('currency')!='VND' or amount(e.get('revenue_vnd')) is None:return False
    if src not in FLAGS or not enabled(FLAGS[src]) or host(e.get('source_url')) not in HOSTS[src]:return False
    if not e.get('title') or norm(e['title']) not in {norm(f.get('title','')),norm(f.get('original_title',''))}:return False
    if e.get('release_date_vn')!=f.get('release_date_vn') or str(e.get('release_year'))!=str(f.get('release_year')):return False
    if e.get('status')=='approved':return True # explicitly approved evidence, still validate facts
    # Only the existing dated domestic cumulative DTP parser is eligible for automatic reuse.
    # A different hostname alone does not establish independent provenance.
    method=str(e.get('method',''));publisher=method.removeprefix('dated domestic cumulative report; publisher=').strip()
    return e.get('status')=='verified' and src=='DOANHTHUPHIM' and method.startswith('dated domestic cumulative report; publisher=') and bool(publisher) and publisher.lower() not in {'unknown','n/a','—','-','không rõ'}

def plan(films,history,evidence,imports,today,norm):
    by={f['film_id']:f for f in films if f.get('film_id')};prior=defaultdict(list);observed=defaultdict(list);queue=defaultdict(list)
    for r in history:
        if valid_total(r) and day(r.get('as_of')) and amount(r.get('revenue_vnd')) is not None:prior[r.get('film_id')].append(r)
    for r in evidence:
        if valid_total(r) and day(r.get('as_of')) and amount(r.get('revenue_vnd')) is not None and r.get('status')!='rejected':observed[r.get('film_id')].append(r)
    for r in imports:
        if r.get('kind')=='revenue' and valid_total(r):queue[r.get('film_id')].append(r)
    candidates=[];conflicts=[]
    for fid,rows in observed.items():
        f=by.get(fid)
        if not f:continue
        valid=[e for e in rows if eligible(e,f,today,norm)]
        if not valid:continue
        d=max(e['as_of'] for e in valid);group=[e for e in valid if e['as_of']==d];e=sorted(group,key=lambda r:(r.get('status')!='approved',r.get('source_url',''),r.get('evidence_id','')))[0];n=amount(e['revenue_vnd']);existing=prior[fid]
        if any(r['as_of']>d for r in existing):continue
        if any(r.get('approval')=='rejected' and r.get('source_url')==e['source_url'] and r.get('as_of')==d for r in queue[fid]):continue
        same=[r for r in rows+existing if r['as_of']==d]
        pending_same=[r for r in queue[fid] if r.get('as_of')==d and r.get('approval') in ('pending','approved') and r.get('result')!='applied']
        if any(amount(r.get('revenue_vnd'))!=n for r in same) or any(amount(r.get('value'))!=n for r in pending_same) or any(amount(r.get('revenue_vnd'))>n for r in existing if r['as_of']<d):
            conflicts.append((f,e,'Doanh thu xung đột cùng ngày hoặc giảm so với mốc trước'));continue
        if any(r['as_of']==d for r in existing):continue # never overwrite existing same-day record
        candidates.append((f,e))
    return candidates,conflicts

def review_row(f,e,reason,stamp):
    return dict(review_id='auto165:'+digest(f['film_id'],e.get('source_url'),e.get('as_of'),reason),source='AUTO165',source_record_id=f['film_id'],title=f.get('title',''),release_date_vn=f.get('release_date_vn',''),source_url=e.get('source_url',''),captured_at=stamp,status='pending',notes=reason+'; mốc '+str(e.get('as_of','')))

def stage_decrease(book,f,url,day_s,previous,n,read,write):
    stamp=datetime.now(timezone.utc).isoformat(timespec='seconds');row=review_row(f,{'source_url':url,'as_of':day_s},f'Doanh thu tích lũy giảm: {previous} → {n} VND; xác minh kỳ',stamp)
    if not any(x.get('review_id')==row['review_id'] for x in read(book,'REVIEW_QUEUE')):write(book,'REVIEW_QUEUE',[row])

def review_items(films,imports,reviews,discovery,today):
    by={f['film_id']:f for f in films if f.get('film_id')};items=[]
    def add(sheet,r,ident,reason,date_s):
        d=day(date_s);urgent=bool(d and abs((d-today).days)<=30)
        items.append(dict(sheet=sheet,id=str(r.get(ident,'')),title=str(r.get('title') or by.get(r.get('film_id'),{}).get('title') or 'Chưa rõ tên'),reason=reason,urgent=urgent))
    for r in imports:
        if r.get('approval') not in ('pending','approved') or r.get('result')=='applied':continue
        if r.get('approval')=='approved' and not str(r.get('result','')).startswith('review:'):continue # approved queued for automatic import
        f=by.get(r.get('film_id'),{});d=f.get('release_date_vn') or (r.get('value') if r.get('field') in ('release_date_vn','planned_release_date') else '')
        add('SOURCE_IMPORT',r,'import_id','Đã duyệt nhưng nhập thất bại' if r.get('approval')=='approved' else 'Cần xác minh nguồn / kỳ / giá trị',d)
    for r in reviews:
        if r.get('status') in ('pending','review'):
            add('REVIEW_QUEUE',r,'review_id','Kiểm tra xung đột hoặc nhận diện: '+str(r.get('notes',''))[:180],r.get('release_date_vn'))
    for r in discovery:
        if r.get('status')=='review' and any(x in str(r.get('reason','')).lower() for x in ('conflict','changed title/date')):
            add('FILM_DISCOVERY',r,'discovery_id','Xung đột danh tính hoặc lịch chiếu',r.get('release_date_vn'))
    return [x for x in items if x['id']]

def counts(items):return {'urgent':sum(x['urgent'] for x in items),'total':len(items)}
def notify(book,items,today,read,write,post=None):
    urgent=sorted((x for x in items if x['urgent']),key=lambda x:(x['sheet'],x['id']))
    if not urgent:return 'nothing_urgent'
    if not enabled('FILMOS_REVIEW_TELEGRAM_ALLOWED'):return 'disabled'
    token=os.getenv('FILMOS_TELEGRAM_BOT_TOKEN','');chat=os.getenv('FILMOS_TELEGRAM_CHAT_ID','')
    if not re.fullmatch(r'\d+:[A-Za-z0-9_-]+',token) or not re.fullmatch(r'-?\d+',chat):return 'missing_config'
    fp=digest(today.isoformat(),[(x['sheet'],x['id']) for x in urgent]);old=next((r for r in read(book,'REVENUE_DISCOVERY_STATE') if r.get('state_id')==STATE),{})
    if old.get('result')==fp:return 'already_notified'
    if post is None:
        import requests
        post=requests.post
    # Private delivery only, no amounts, notes or sheet IDs in public logs.
    lines=[f'FilmOS: {len(urgent)} mục cần kiểm tra (phim ±30 ngày).']
    for x in urgent[:10]:lines.append(f"• {x['title'][:100]} — {x['sheet']}: {x['reason'][:100]}")
    if len(urgent)>10:lines.append(f'... và {len(urgent)-10} mục khác.')
    url=getattr(book,'url','');lines.append('Mở Google Sheets: '+url if isinstance(url,str) and url.startswith('https://docs.google.com/spreadsheets/') else 'Mở Google Sheets FilmOS để kiểm tra các tab nêu trên.')
    try:
        res=post('https://api.telegram.org/bot'+token+'/sendMessage',json={'chat_id':chat,'text':'\n'.join(lines),'disable_web_page_preview':True,**({'reply_markup':{'inline_keyboard':[[{'text':'Xem mục doanh thu cần duyệt','callback_data':'pending'}]]}} if enabled('FILMOS_TELEGRAM_CONTROL_ALLOWED') else {})},timeout=15)
        if not res.ok or res.json().get('ok') is not True:return 'delivery_failed'
    except Exception:return 'delivery_failed' # no exception text: request URL may contain token
    write(book,'REVENUE_DISCOVERY_STATE',[dict(state_id=STATE,updated_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),result=fp)])
    return 'sent'

def run(book,read,write,norm,apply_approved,latest_rows,now=None):
    t=now or datetime.now(timezone.utc);today=t.astimezone(TZ).date();stamp=t.isoformat(timespec='seconds')
    films=read(book,'FILMS');history=read(book,'BOX_OFFICE');evidence=read(book,'REVENUE_EVIDENCE');imports=read(book,'SOURCE_IMPORT');reviews=read(book,'REVIEW_QUEUE');discovery=read(book,'FILM_DISCOVERY')
    added=0;closed=0;manual=0;conflict_count=0
    if enabled('FILMOS_AUTO_APPROVAL_ALLOWED'):
        # Human approvals are applied by the existing importer. Do not touch rejected decisions.
        manual,_=apply_approved(book);history=read(book,'BOX_OFFICE');imports=read(book,'SOURCE_IMPORT')
        candidates,conflicts=plan(films,history,evidence,imports,today,norm);conflict_count=len(conflicts)
        out=[dict(snapshot_id='auto165:'+digest(f['film_id'],e['source_url'],e['as_of'],e['revenue_vnd']),film_id=f['film_id'],as_of=e['as_of'],revenue_period='total',revenue_vnd=str(e['revenue_vnd']),scope='VN',source_url=e['source_url'],captured_at=stamp) for f,e in candidates]
        if out:write(book,'BOX_OFFICE',out);history+=out;added=len(out)
        existing_ids={r.get('review_id') for r in reviews};new=[review_row(f,e,reason,stamp) for f,e,reason in conflicts];new=[r for r in new if r['review_id'] not in existing_ids]
        if new:write(book,'REVIEW_QUEUE',new);reviews+=new
        # Close only identical pending candidates already covered by verified observations.
        # Never overwrite an amount, date, source, or a prior rejected/manual decision.
        facts={fact(r) for r in history if verified_snapshot(r)}
        changes=[dict(import_id=r['import_id'],approval='approved',result='applied',processed_at=stamp) for r in imports if r.get('kind')=='revenue' and valid_total(r) and r.get('approval')=='pending' and fact(r,'value') in facts and amount(r.get('value')) is not None]
        if changes:write(book,'SOURCE_IMPORT',changes);closed=len(changes);ids={r['import_id'] for r in changes};imports=[{**r,'approval':'approved','result':'applied'} if r.get('import_id') in ids else r for r in imports]
        if out or manual:write(book,'BOX_OFFICE_LATEST',latest_rows(history))
    items=review_items(films,imports,reviews,discovery,today);c=counts(items);status=notify(book,items,today,read,write)
    report=dict(**c,auto_added=added,duplicate_closed=closed,manual_applied=manual,conflicts=conflict_count,notification=status)
    print('AUTO165 '+json.dumps(report),flush=True)
    if p:=os.getenv('GITHUB_STEP_SUMMARY'):
        with open(p,'a',encoding='utf-8') as f:f.write(f"\n### FilmOS exception review\n\nAuto observations: {added} · Duplicate candidates closed: {closed} · Human approvals imported: {manual} · Urgent review items: **{c['urgent']}** · All review items: {c['total']} · Private notification: {status}.\n\nReview tabs: SOURCE_IMPORT, REVIEW_QUEUE, FILM_DISCOVERY. No private rows published.\n")
    if c['urgent']:print(f"::warning::FilmOS has {c['urgent']} near-release review items; see private Sheets or Telegram.")
    if status in ('missing_config','delivery_failed'):print('::warning::FilmOS review notification not delivered; see private Sheets.')
    return report

def public_counts(book,read,now=None):
    if not enabled('FILMOS_PUBLIC_REVIEW_COUNT_ALLOWED'):return None
    today=(now or datetime.now(timezone.utc)).astimezone(TZ).date()
    return counts(review_items(read(book,'FILMS'),read(book,'SOURCE_IMPORT'),read(book,'REVIEW_QUEUE'),read(book,'FILM_DISCOVERY'),today))

def main():
    from store import spreadsheet,read_rows,upsert
    from enrich import process_imports
    from film_identity import norm
    from revenue import latest_rows
    run(spreadsheet(),read_rows,upsert,norm,process_imports,latest_rows)
if __name__=='__main__':main()
