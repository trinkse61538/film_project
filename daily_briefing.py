"""Private daily report using accepted FilmOS observations only; no crawl or bot polling changes."""
import os, re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
from collections import defaultdict

TZ=ZoneInfo('Asia/Ho_Chi_Minh')
STATE='brief167:'
SITE='https://film.khaitringuyen.com/'

def dateval(v):
    try:
        d=datetime.strptime(str(v),'%Y-%m-%d').date()
        return d if d.isoformat()==v else None
    except (ValueError,TypeError):return None

def instant(v):
    try:
        d=datetime.fromisoformat(str(v).replace('Z','+00:00'))
        return d.astimezone(timezone.utc) if d.tzinfo is not None else None
    except (ValueError,TypeError,OverflowError):return None

def amount(v):
    s=str(v)
    return int(s) if re.fullmatch(r'\d{1,13}',s) and 0<=int(s)<10**13 else None

def source_ok(v):
    try:
        p=urlsplit(v);return p.scheme in ('https','http') and bool(p.hostname) and not p.username and not p.password
    except (ValueError,TypeError,AttributeError):return False

def vn(f):return 'VN' in re.split(r'[^A-Z]+',str(f.get('country','')).upper())
def title(f):return ' '.join(str(f.get('title') or 'Chưa rõ tên').split())[:95]
def money(n):
    if n==0:return '0 đ'
    if abs(n)>=10**9:return f'{n/1e9:,.2f}'.replace(',','_').replace('.',',').replace('_','.')+' tỷ'
    if abs(n)>=10**6:return f'{n/1e6:,.2f}'.replace(',','_').replace('.',',').replace('_','.')+' triệu'
    return f'{n:,}'.replace(',','.')+' đ'

def report(films,history,logs,review_count,now):
    local=now.astimezone(TZ);today=local.date()
    by={f['film_id']:f for f in films if f.get('film_id') and vn(f) and dateval(f.get('release_date_vn')) and source_ok(f.get('source_url',''))}
    recent={fid:f for fid,f in by.items() if 0<=(today-dateval(f['release_date_vn'])).days<=30}
    future=sorted((f for f in by.values() if 0<(dateval(f['release_date_vn'])-today).days<=30),key=lambda f:(f['release_date_vn'],title(f)))
    obs=defaultdict(list)
    for r in history:
        fid=r.get('film_id');d=dateval(r.get('as_of'));n=amount(r.get('revenue_vnd'));t=instant(r.get('captured_at'));u=r.get('source_url','')
        if fid not in recent or not d or not dateval(recent[fid]['release_date_vn'])<=d<=today or n is None or not t or t>now or d>t.astimezone(TZ).date() or not source_ok(u) or r.get('scope')!='VN' or r.get('revenue_period')!='total':continue
        obs[fid].append((d,t,n,u))
    # Latest per film, but do not arbitrarily select among conflicting observations with identical timestamps.
    latest={};ambiguous=0
    for fid,rs in obs.items():
        k=max((r[0],r[1]) for r in rs);ties=[r for r in rs if r[:2]==k]
        if len({r[2] for r in ties})!=1:ambiguous+=1;continue
        latest[fid]=sorted(ties,key=lambda r:r[3])[0]
    ranking=sorted(latest.items(),key=lambda kv:(-kv[1][2],title(recent[kv[0]])))
    fresh=sum(r[0]==today for r in latest.values());yesterday=sum(r[0]==today-timedelta(days=1) for r in latest.values())
    lines=[f'FILMOS MORNING BRIEF | {local:%d/%m/%Y %H:%M} ICT','', 'PHÒNG VÉ • Phim Việt Nam ra rạp 30 ngày qua (gồm hôm nay)',f'• {len(recent)} phim | {len(latest)} có mốc doanh thu hợp lệ',f'• Tổng tích lũy theo mốc gần nhất: {money(sum(r[2] for r in latest.values())) if latest else "Chưa có dữ liệu"}',f'• Mốc hôm nay: {fresh} | Hôm qua: {yesterday} | Cũ hơn: {len(latest)-fresh-yesterday}', 'Không phải doanh thu riêng hôm nay hoặc toàn thị trường. Các phim có thể có mốc khác ngày.']
    if ambiguous:lines.append(f'• {ambiguous} phim có mốc trùng thời điểm nhưng xung đột, chưa tính.')
    lines+=['','TOP DOANH THU TÍCH LŨY']
    for i,(fid,r) in enumerate(ranking[:5],1):lines.append(f'{i}. {title(recent[fid])} — {money(r[2])} ({r[0]:%d/%m})')
    if not ranking:lines.append('Chưa có mốc hợp lệ.')
    moves=[]
    # Compare consecutive observation dates (not exact 24h); same source URL only, latest day must be today/yesterday.
    for fid,r in latest.items():
        if r[0]<today-timedelta(days=1):continue
        prior=[x for x in obs[fid] if x[0]==r[0]-timedelta(days=1) and x[3]==r[3] and x[1]<r[1]]
        if not prior:continue
        t=max(x[1] for x in prior);ns={x[2] for x in prior if x[1]==t}
        if len(ns)!=1:continue
        delta=r[2]-next(iter(ns))
        if delta<0:continue # cannot treat corrections as negative sales
        moves.append((delta,fid,r[0]))
    lines+=['','BIẾN ĐỘNG MỐC TÍCH LŨY • cùng URL nguồn, hai ngày liền nhau']
    for delta,fid,d in sorted(moves,key=lambda x:(-x[0],x[1]))[:3]:lines.append(f'• {title(recent[fid])}: +{money(delta)} ({d-timedelta(days=1):%d/%m} → {d:%d/%m})')
    if not moves:lines.append('Chưa đủ cặp mốc gần đây để so sánh.')
    lines.append('Chênh lệch mốc ghi nhận, không phải doanh thu 24 giờ chính xác.')
    new=sorted((f for f in recent.values() if 0<=(today-dateval(f['release_date_vn'])).days<=6),key=lambda f:(f['release_date_vn'],title(f)))
    lines+=['',f'PHIM RA RẠP 7 NGÀY QUA • {len(new)} phim']
    lines.extend(f'• {dateval(f["release_date_vn"]):%d/%m} — {title(f)}' for f in new[:5])
    if not new:lines.append('Chưa có phim trong dữ liệu.')
    lines+=['',f'LỊCH DỰ KIẾN 30 NGÀY TỚI • {len(future)} phim']
    lines.extend(f'• {dateval(f["release_date_vn"]):%d/%m} — {title(f)}' for f in future[:7])
    if not future:lines.append('Chưa có lịch trong dữ liệu.')
    checks=[(instant(r.get('finished_at')),r) for r in logs if r.get('source')=='LIVE_HEALTH_162' and instant(r.get('finished_at')) and instant(r.get('finished_at'))<=now]
    last=max(checks,key=lambda x:x[0],default=None)
    labels={'success':'Có cập nhật','partial':'Cập nhật một phần','no_new_degraded':'Nguồn lỗi / chưa có mốc mới','cooldown':'Nguồn tạm nghỉ','no_change':'Không đổi','no_new':'Chưa có mốc mới'}
    lines+=['','CHẤT LƯỢNG DỮ LIỆU']
    if last:
        t,r=last;lines.append(f'• Kiểm tra live gần nhất: {t.astimezone(TZ):%d/%m %H:%M} — {labels.get(r.get("status"),"Chưa rõ")}')
        if now-t>timedelta(hours=15):lines.append('• Lượt kiểm tra live đã quá 15 giờ.')
    else:lines.append('• Chưa ghi nhận lượt kiểm tra live.')
    lines.append(f'• {len(recent)-len(latest)} phim gần đây chưa có mốc hợp lệ.')
    lines.append(f'• Hàng đợi cần xem xét: {review_count} mục gần ngày chiếu (mọi loại ngoại lệ, không đồng nghĩa số nút Approve).')
    lines+=['',SITE]
    return '\n'.join(lines)

def due(now,manual=False):
    return manual or 8<=now.astimezone(TZ).hour<12

def run(book,read,write,review_items,post,token,owner,now,manual=False):
    if not due(now,manual):return 'outside_window'
    if not re.fullmatch(r'\d+:[A-Za-z0-9_-]+',token) or not re.fullmatch(r'[1-9]\d*',owner):return 'missing_config'
    day=now.astimezone(TZ).date();sid=STATE+day.isoformat();stamp=now.isoformat(timespec='seconds')
    state=next((r for r in read(book,'REVENUE_DISCOVERY_STATE') if r.get('state_id')==sid),{})
    if state.get('result') in ('sent','sending','uncertain'):return 'already_'+state['result']
    if state.get('result')=='retry' and (n:=instant(state.get('next_due'))) and n>now:return 'retry_later'
    films=read(book,'FILMS');history=read(book,'BOX_OFFICE');logs=read(book,'CRAWL_LOG')
    items=review_items(films,read(book,'SOURCE_IMPORT'),read(book,'REVIEW_QUEUE'),read(book,'FILM_DISCOVERY'),day)
    message=report(films,history,logs,sum(bool(x.get('urgent')) for x in items),now)
    # Current workflows share a single concurrency group. Claim before sending; ambiguous delivery is never retried automatically.
    write(book,'REVENUE_DISCOVERY_STATE',[dict(state_id=sid,updated_at=stamp,result='sending')])
    status='uncertain';extra={}
    try:
        r=post('https://api.telegram.org/bot'+token+'/sendMessage',json={'chat_id':owner,'text':message,'disable_web_page_preview':True},timeout=20,allow_redirects=False)
        data=r.json()
        if r.ok and data.get('ok') is True:status='sent'
        elif r.status_code in (400,401,403,404,429) and data.get('ok') is False and data.get('error_code')==r.status_code:
            status='retry';delay=data.get('parameters',{}).get('retry_after',900)
            delay=delay if isinstance(delay,int) and not isinstance(delay,bool) and delay>0 else 900
            extra['next_due']=(now+timedelta(seconds=min(max(delay,60),86400))).isoformat()
    except Exception:pass # no credentials or response text in logs
    write(book,'REVENUE_DISCOVERY_STATE',[dict(state_id=sid,updated_at=stamp,result=status,**extra)])
    return status

def main():
    if os.getenv('FILMOS_DAILY_BRIEFING_ALLOWED','').lower()!='true':return
    now=datetime.now(timezone.utc);manual=os.getenv('MODE')=='daily_briefing'
    if not due(now,manual):return
    try:
        import requests
        from store import spreadsheet,read_rows,upsert
        from autonomous import review_items
        status=run(spreadsheet(),read_rows,upsert,review_items,requests.post,os.getenv('FILMOS_TELEGRAM_BOT_TOKEN',''),os.getenv('FILMOS_TELEGRAM_CHAT_ID',''),now,manual)
    except Exception:status='failed' # do not print URLs or credentials
    print('BRIEF167 '+status,flush=True)
    if path:=os.getenv('GITHUB_STEP_SUMMARY'):
        with open(path,'a',encoding='utf-8') as f:f.write(f'\n### Daily market briefing\n\nStatus: {status}. Target 08:00 ICT; automatic window 08:00–12:00.\n')
    if status in ('missing_config','failed','retry','uncertain','already_sending','already_uncertain'):print('::warning::Daily briefing not confirmed; inspect private Telegram and delivery state before retrying.')
if __name__=='__main__':main()
