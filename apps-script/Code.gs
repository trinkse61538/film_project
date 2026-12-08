const SHEET_ID='1mDGdBOOjcBm6SF3Q_2aE9GjfV3MoYj0EJCMx4fF_NPU';
function readPublic(name,fields){const sh=SpreadsheetApp.openById(SHEET_ID).getSheetByName(name);if(!sh||sh.getLastRow()<2)return [];const a=sh.getDataRange().getValues(),h=a.shift();return a.filter(r=>r[0]).map(r=>Object.fromEntries(fields.map(k=>[k,r[h.indexOf(k)] instanceof Date?Utilities.formatDate(r[h.indexOf(k)],'Asia/Ho_Chi_Minh','yyyy-MM-dd'):String(r[h.indexOf(k)]??'')]))).filter(r=>/^https?:\/\//.test(r.source_url||''));}
function botDatabase(){
  const films=readPublic('FILMS','film_id title original_title production_year release_year release_date_vn director cast production_companies distributor source_url'.split(' '));
  const evidence=readPublic('FIELD_EVIDENCE','film_id field value source_url status captured_at'.split(' ')).filter(e=>e.status==='approved');
  for(const f of films)for(const k of ['production_year','distributor','release_date_vn']){
    const values=[...new Set(evidence.filter(e=>e.film_id===f.film_id&&e.field===k).map(e=>e.value).filter(Boolean))];
    if(!f[k]&&values.length===1)f[k]=values[0];
  }
  return {films,field_evidence:evidence,box_office:readPublic('BOX_OFFICE','film_id as_of revenue_period revenue_vnd scope source_url captured_at'.split(' '))};
}
function zalo(method,payload){const token=PropertiesService.getScriptProperties().getProperty('ZALO_BOT_TOKEN')?.trim();if(!token)throw new Error('Missing ZALO_BOT_TOKEN');let r;try{r=UrlFetchApp.fetch('https://bot-api.zaloplatforms.com/bot'+token+'/'+method,{method:'post',contentType:'application/json',payload:JSON.stringify(payload),muteHttpExceptions:true});}catch(e){throw new Error('Zalo request failed');}const code=r.getResponseCode();if(method==='getUpdates'&&code===408)return null;if(code<200||code>=300)throw new Error('Zalo HTTP '+code);let data=JSON.parse(r.getContentText());if(data.ok===false){if(method==='getUpdates'&&Number(data.error_code)===408)return null;throw new Error('Zalo API error '+String(data.error_code||'unknown'));}return data.result??data;}
// Manual test only. Long polling every minute exceeds daily trigger quotas.
function pollZalo(){
  const lock=LockService.getScriptLock();if(!lock.tryLock(1000)){console.log('Busy');return;}
  try{
    const p=PropertiesService.getScriptProperties();if(p.getProperty('PUBLIC_DATA_ALLOWED')!=='true'){console.log('PUBLIC_DATA_ALLOWED disabled');return;}
    console.log('FilmOS đang chờ tin nhắn Zalo...');
    const update=zalo('getUpdates',{timeout:30});if(!update){console.log('Không có tin nhắn mới');return;}
    const data=update.result??update,events=Array.isArray(data)?data:[data];let db;
    console.log('Số sự kiện: '+events.length);
    for(const e of events){const m=e.message;console.log('Loại sự kiện: '+e.event_name);
      if(e.event_name!=='message.text.received'||!m||!m.text||!m.chat?.id||m.from?.is_bot)continue;
      const id=String(m.message_id||e.update_id||'');const seen=JSON.parse(p.getProperty('seen_updates')||'[]');if(id&&seen.includes(id))continue;
      db=db||botDatabase();console.log('Số phim: '+db.films.length);
      const answer=String(filmAnswer(String(m.text).slice(0,500),db)||'Chưa có thông tin');
      zalo('sendMessage',{chat_id:String(m.chat.id),text:answer.slice(0,1800)});console.log('Đã gửi phản hồi');
      if(id){seen.push(id);p.setProperty('seen_updates',JSON.stringify(seen.slice(-50)));}
    }
  }finally{lock.releaseLock();}
}
function testBot(){console.log(JSON.stringify(zalo('getMe',{})));}
function testQuery(){console.log(filmAnswer('Năm 2025 có bao nhiêu phim?',botDatabase()));}
function installBot(){throw new Error('v1.1: long polling chỉ dùng thủ công; dùng webhook Worker cho chạy liên tục. Chạy stopBot để gỡ trigger cũ.');}
function stopBot(){for(const t of ScriptApp.getProjectTriggers())if(t.getHandlerFunction()==='pollZalo')ScriptApp.deleteTrigger(t);}
