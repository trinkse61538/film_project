"""Private Telegram polling; no webhook, no public write endpoint."""
import os, re, json, hashlib
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
TZ=ZoneInfo('Asia/Ho_Chi_Minh')
STATE='telegram166:offset'
FIELDS=('import_id','film_id','title','release_year','kind','field','value','as_of','scope','revenue_period','source_url','approval','result')
def fingerprint(r):
    return hashlib.sha256(json.dumps([r.get(k,'') for k in FIELDS],ensure_ascii=False).encode()).hexdigest()[:32]
def authorized(update,owner):
    q=update.get('callback_query');m=q.get('message',{}) if q else update.get('message',{});sender=q.get('from',{}) if q else m.get('from',{})
    return m.get('chat',{}).get('type')=='private' and str(m.get('chat',{}).get('id'))==owner and str(sender.get('id'))==owner

def source_allowed(r,env=os.environ):
    try:
        p=urlsplit(r.get('source_url',''));h=p.hostname.removeprefix('www.')
        if p.scheme!='https' or p.username or p.password or p.port not in (None,443):return False
    except (ValueError,AttributeError,TypeError):return False
    flags={'v1.boxofficevietnam.com':'BOV_ALLOWED','boxofficevietnam.com':'BOV_NEW_ALLOWED','doanhthuphim.vn':'DOANHTHUPHIM_ALLOWED','cinematone.info':'CINEMATONE_ALLOWED','tienphong.vn':'TIENPHONG_REVENUE_ALLOWED','dantri.com.vn':'DANTRI_REVENUE_ALLOWED','vnexpress.net':'PRESS_REVENUE_ALLOWED','thanhnien.vn':'PRESS_REVENUE_ALLOWED','tuoitre.vn':'PRESS_REVENUE_ALLOWED','vietnamnet.vn':'PRESS_REVENUE_ALLOWED'}
    return h in flags and env.get(flags[h],'').lower()=='true'
def pending(r):return r.get('approval')=='pending' and r.get('result')!='applied' and r.get('kind')=='revenue'
def dateval(s):
    try:return datetime.strptime(s,'%Y-%m-%d').date()
    except (ValueError,TypeError):return None

def valid(r,films,today):
    f=[f for f in films if f.get('film_id')==r.get('film_id') and f.get('film_id')]
    d=dateval(r.get('as_of'));rd=dateval(f[0].get('release_date_vn')) if len(f)==1 else None
    n=str(r.get('value',''))
    return pending(r) and len(f)==1 and f[0].get('title')==r.get('title') and str(f[0].get('release_year'))==str(r.get('release_year')) and 'VN' in re.split(r'[^A-Z]+',f[0].get('country','').upper()) and rd and d and rd<=d<=today and r.get('scope')=='VN' and r.get('revenue_period')=='total' and re.fullmatch(r'\d{1,13}',n) and 0<int(n)<10**13 and source_allowed(r)

def decide(book,fp,action,read,write,import_record,latest_rows,today):
    rows=[r for r in read(book,'SOURCE_IMPORT') if fingerprint(r)==fp and pending(r)]
    if len(rows)!=1:return 'Mục đã thay đổi hoặc đã xử lý. Gõ /pending để tải lại.',False
    r=rows[0];iid=r['import_id'];stamp=datetime.now(timezone.utc).isoformat(timespec='seconds')
    if action=='reject':
        write(book,'SOURCE_IMPORT',[dict(import_id=iid,approval='rejected',result='rejected via Telegram',processed_at=stamp)])
        return 'Đã từ chối ứng viên.',True
    films=read(book,'FILMS')
    if not valid(r,films,today):return 'Không đủ điều kiện nhập qua bot. Kiểm tra Google Sheets.',False
    try:tab,record=import_record(r,films)
    except ValueError:return 'Importer từ chối dữ liệu. Kiểm tra Google Sheets.',False
    if tab!='BOX_OFFICE' or record.get('film_id')!=r['film_id']:return 'Không khớp danh tính.',False
    history=read(book,'BOX_OFFICE');n=int(r['value']);d=r['as_of']
    prior=[x for x in history if x.get('film_id')==r['film_id'] and x.get('scope')=='VN' and x.get('revenue_period')=='total' and str(x.get('revenue_vnd','')).isdigit()]
    if any((x['as_of']==d and int(x['revenue_vnd'])!=n) or (x['as_of']<d and int(x['revenue_vnd'])>n) or x['as_of']>d for x in prior):return 'Mốc xung đột, giảm hoặc cũ hơn dữ liệu hiện có. Cần kiểm tra trong Sheets.',False
    if not any(x.get('snapshot_id')==record['snapshot_id'] or (x.get('source_url')==r['source_url'] and x.get('as_of')==d and int(x['revenue_vnd'])==n) for x in prior):write(book,tab,[record]);history.append(record)
    write(book,'BOX_OFFICE_LATEST',latest_rows(history))
    write(book,'SOURCE_IMPORT',[dict(import_id=iid,approval='approved',result='applied',processed_at=stamp)])
    return 'Đã nhập doanh thu. Dashboard cập nhật sau khi export/deploy.',True

def money(n):return f'{int(n):,}'.replace(',','.')+' đ'
def report(book,command,read,today):
    films=read(book,'FILMS');by={f['film_id']:f for f in films};recent=[f for f in films if (d:=dateval(f.get('release_date_vn'))) and 0<=(today-d).days<=30];ids={f['film_id'] for f in recent}
    if command=='/upcoming':
        fs=sorted([f for f in films if (d:=dateval(f.get('release_date_vn'))) and 0<(d-today).days<=30],key=lambda f:f['release_date_vn']);return 'Lịch dự kiến 30 ngày tới:\n'+('\n'.join(f"{f['release_date_vn']} · {f['title']}" for f in fs[:25]) or 'Chưa có dữ liệu')
    if command=='/status':
        logs=[r for r in read(book,'CRAWL_LOG') if r.get('source')=='LIVE_HEALTH_162'];last=max(logs,key=lambda r:r.get('finished_at',''),default={});return 'Live data: '+str(last.get('status','unknown'))+'\nMốc kiểm tra: '+str(last.get('finished_at','—'))+'\nhttps://film.khaitringuyen.com/'
    history=read(book,'BOX_OFFICE');latest={}
    for r in history:
        if r.get('film_id') not in ids or r.get('scope')!='VN' or r.get('revenue_period')!='total' or not str(r.get('revenue_vnd','')).isdigit():continue
        d=dateval(r.get('as_of'));rd=dateval(by[r['film_id']].get('release_date_vn'))
        if not d or not rd or not rd<=d<=today:continue
        old=latest.get(r['film_id'],{});
        if (r['as_of'],r.get('captured_at',''))>(old.get('as_of',''),old.get('captured_at','')):latest[r['film_id']]=r
    rank=sorted(latest.values(),key=lambda r:int(r['revenue_vnd']),reverse=True)
    lines=[f'Phim ra rạp 30 ngày: {len(recent)} · Có mốc doanh thu: {len(rank)}','Tổng tích lũy ghi nhận: '+money(sum(int(r['revenue_vnd']) for r in rank))]
    lines += [f"{by[r['film_id']]['title']} · {money(r['revenue_vnd'])} ({r['as_of']})" for r in rank[:10]]
    return '\n'.join(lines)+'\nKhông phải doanh thu riêng hôm nay hoặc toàn thị trường.'

def run(book,read,write,import_record,latest_rows,api,owner,now=None):
    today=(now or datetime.now(timezone.utc)).astimezone(TZ).date();state=next((r for r in read(book,'REVENUE_DISCOVERY_STATE') if r.get('state_id')==STATE),{});offset=int(state.get('offset') or 0);changed=False
    def send(text,keyboard=None):
        p={'chat_id':owner,'text':text[:3900],'disable_web_page_preview':True}
        if keyboard:p['reply_markup']={'inline_keyboard':keyboard}
        return api('sendMessage',p)
    def show_pending():
        rows=[r for r in read(book,'SOURCE_IMPORT') if pending(r)];films=read(book,'FILMS');by={f['film_id']:f for f in films};rows.sort(key=lambda r:(not (dateval(by.get(r.get('film_id'),{}).get('release_date_vn')) and abs((dateval(by[r['film_id']]['release_date_vn'])-today).days)<=30),r.get('as_of','')),reverse=False)
        send(f'{len(rows)} ứng viên doanh thu. Hiển thị tối đa 10 mục; các xung đột danh tính/lịch chiếu vẫn xử lý trong Sheets.')
        for r in rows[:10]:
            fp=fingerprint(r);text=f"{r.get('title')}\n{r.get('value')} VND · {r.get('as_of')}\nNguồn: {r.get('source_url')}\n{r.get('result','')[:300]}"
            buttons=[[{'text':'Reject','callback_data':'r:'+fp}]]
            if valid(r,films,today):buttons[0].insert(0,{'text':'Approve','callback_data':'a:'+fp})
            send(text,buttons)
    updates=api('getUpdates',{'offset':offset,'timeout':0,'limit':50,'allowed_updates':['message','callback_query']})
    for u in sorted(updates,key=lambda x:x['update_id']):
        if u['update_id']<offset:continue
        if authorized(u,owner):
            q=u.get('callback_query')
            if q:
                data=q.get('data','')
                try:api('answerCallbackQuery',{'callback_query_id':q['id'],'text':'Đang xử lý'})
                except RuntimeError:pass # expired callback acknowledgement is harmless
                if data=='pending':show_pending()
                elif re.fullmatch(r'[ar]:[0-9a-f]{32}',data):
                    msg,did=decide(book,data[2:],'approve' if data[0]=='a' else 'reject',read,write,import_record,latest_rows,today);changed|=did;send(msg)
            else:
                cmd=u.get('message',{}).get('text','').split(' ',1)[0].split('@',1)[0]
                if cmd=='/pending':show_pending()
                elif cmd in ('/today','/top','/upcoming','/status','/report'):send(report(book,cmd,read,today))
                elif cmd in ('/start','/help'):send('/pending · /today · /top · /upcoming · /status · /report\nChỉ duyệt doanh thu sau khi xem nguồn.')
        offset=u['update_id']+1;write(book,'REVENUE_DISCOVERY_STATE',[dict(state_id=STATE,offset=str(offset),updated_at=datetime.now(timezone.utc).isoformat(timespec='seconds'))])
    return changed

def main():
    if os.getenv('FILMOS_TELEGRAM_CONTROL_ALLOWED','').lower()!='true':return
    owner=os.getenv('FILMOS_TELEGRAM_CHAT_ID','');token=os.getenv('FILMOS_TELEGRAM_BOT_TOKEN','')
    if not re.fullmatch(r'[1-9]\d*',owner) or not re.fullmatch(r'\d+:[A-Za-z0-9_-]+',token):raise SystemExit('Telegram control configuration missing')
    import requests
    from store import spreadsheet,read_rows,upsert
    from enrich import import_record
    from revenue import latest_rows
    def api(method,payload):
        try:
            r=requests.post('https://api.telegram.org/bot'+token+'/'+method,json=payload,timeout=20);v=r.json()
            if not r.ok or v.get('ok') is not True:raise ValueError()
            return v['result']
        except Exception:raise RuntimeError('Telegram API failed: '+method) from None
    try:changed=run(spreadsheet(),read_rows,upsert,import_record,latest_rows,api,owner)
    except Exception:raise SystemExit('Telegram control failed; check configuration or Sheets; no token logged') from None
    print('TELEGRAM166 changed='+str(changed).lower())
    if path:=os.getenv('GITHUB_OUTPUT'):
        with open(path,'a') as f:f.write('changed='+str(changed).lower()+'\n')
if __name__=='__main__':main()
