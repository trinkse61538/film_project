import {localPlan,execute,deepseekPlan,help,norm,validatePlan,semanticPlan,isFollow} from './query.mjs';
const reply=(body,status=200)=>new Response(body,{status,headers:{'content-type':'text/plain;charset=utf-8'}});
const log=(stage,detail='')=>console.log(stage,detail); // Never log messages, identifiers, URLs containing tokens, or secrets.
const day=()=>new Date(Date.now()+7*3600000).toISOString().slice(0,10);
const stamp=db=>db.updated_at&&!isNaN(Date.parse(db.updated_at))?'\nDB: '+new Intl.DateTimeFormat('vi-VN',{dateStyle:'short',timeStyle:'short',timeZone:'Asia/Ho_Chi_Minh'}).format(new Date(db.updated_at))+' (VN)':'';
const safeLimit=(v,d,max)=>/^\d+$/.test(String(v??''))?Math.min(max,Number(v)):d;
const ttl=120*60*1000, dedupTTL=24*3600000;
// Cache only validated plans, per sender and DB version. No raw chat stored.
async function cacheKey(sender,version,q,context){if(!version)return null;const bytes=new TextEncoder().encode(JSON.stringify([sender,version,q,context||null]));return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');}
async function loadDB(env){const r=await fetch(env.DATABASE_URL||'https://film.khaitringuyen.com/data/database.json',{headers:{accept:'application/json'},cf:{cacheTtl:30},signal:AbortSignal.timeout(10000)});if(!r.ok)throw Error('database_http_'+r.status);const db=await r.json();if(db.mode!=='live'||!Array.isArray(db.films))throw Error('database_not_live');return db;}
async function send(env,chat,text){const r=await fetch('https://bot-api.zaloplatforms.com/bot'+env.ZALO_BOT_TOKEN.trim()+'/sendMessage',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({chat_id:chat,text:String(text).slice(0,1800)}),signal:AbortSignal.timeout(8000)});if(!r.ok)throw Error('zalo_http_'+r.status);const d=await r.json();if(!d.ok)throw Error('zalo_api_'+(Number(d.error_code)||'unknown'));}
// Keep identities and conversation plans inside Cloudflare; AI sees only the current question and validated filters.
export class FilmState {
 constructor(state,env){this.state=state;this.env=env;this.queue=Promise.resolve();}
 fetch(request){const work=this.queue.then(()=>this.handle(request));this.queue=work.catch(()=>{});return work;}
 async handle(request){const path=new URL(request.url).pathname;const storage=this.state.storage;
  if(path==='/reserve'){const d=day(),prev=await storage.get('budget')||{},n=prev.day===d?prev.n:0,max=safeLimit(this.env.AI_DAILY_LIMIT,300,1000);if(n>=max)return reply('limit',429);await storage.put('budget',{day:d,n:n+1});return reply('ok');}
  if(path!=='/event')return reply('Not found',404);
  const {chat,sender,id,text}=await request.json();const t=Date.now();let seen=(await storage.get('seen')||[]).filter(x=>t-x.at<dedupTTL).slice(-199);if(id&&seen.some(x=>x.id===id)){log('duplicate');return reply('ok');}
  // One active conversation per sender within a chat. Bound storage and expire filters after 120 minutes.
  let contexts=(await storage.get('contexts')||[]).filter(x=>t-x.at<ttl);let context=contexts.find(x=>x.sender===sender);let result,plan=null,db=null;
  try{
   if(text.trim()==='/reset'){contexts=contexts.filter(x=>x.sender!==sender);result={text:'Đã xóa ngữ cảnh tra cứu của bạn.'};}
   else if(/^\/(help|start)$/.test(text.trim())){result={text:help};}
   else if(text.trim()==='/ai'){const d=day(),q=await storage.get('chat_quota')||{},used=q.day===d?q.n:0,cap=safeLimit(this.env.AI_CHAT_LIMIT,100,100);result={text:`AI hôm nay (cuộc trò chuyện): ${used}/${cap} lượt đã dùng; còn ${Math.max(0,cap-used)}. Trần toàn hệ thống ${safeLimit(this.env.AI_DAILY_LIMIT,300,1000)}/ngày. /revenue, /quality, /missing không dùng AI.`};}
   else{
    db=await loadDB(this.env);log('database_ok',String(db.films.length));
    const local=localPlan(text,db,context?.plan);
    if(local?.command==='help')result={text:help};
    else if(local?.command==='no_context')result={text:'Chưa có ngữ cảnh. Hãy hỏi /revenue hoặc /revenue count trước.'};
    else if(local?.command==='more'){
      if(context?.plan&&context.next!=null&&context.version===db.updated_at){plan=context.plan;result=execute(plan,db,context.next);}else result={text:'Không có trang tiếp theo hoặc database vừa cập nhật. Hãy hỏi lại câu ban đầu.'};
    }else{
      plan=local;let reason='';
      // Do not send obvious personal information or out-of-scope questions to an external AI API.
      const blocked=/(?:[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b\d{9,}\b|\b(?:so dien thoai|mat khau|api key|bot token|cccd|dia chi nha|kinh phi|goi von|hop tac|luot ve|loi nhuan|thi phan|thang|quy|tet|ngoai tru)\b)/i.test(norm(text))||/[\w.+-]+@[\w.-]+\.[a-z]{2,}/i.test(text);
      let cache=[],key=null;
      if(!plan&&!blocked&&this.env.DEEPSEEK_API_KEY&&this.env.AI_ENABLED==='true'){
        // Key incorporates the context to avoid reusing a plan for a different conversation state.
        key=await cacheKey(sender,db.updated_at,text,isFollow(norm(text))?context?.plan:null);
        if(key){cache=(await storage.get('plan_cache')||[]).filter(x=>t-x.at<ttl&&x.version===db.updated_at).slice(-31);const cached=cache.find(x=>x.key===key);const candidate=validatePlan(cached?.plan);if(candidate&&semanticPlan(text,candidate,context?.plan)){plan=candidate;log('ai_plan','cache_hit');}}
      }
      if(!plan&&!blocked&&this.env.DEEPSEEK_API_KEY&&this.env.AI_ENABLED==='true'){
        const d=day(),quota=await storage.get('chat_quota')||{},used=quota.day===d?quota.n:0;
        if(used>=safeLimit(this.env.AI_CHAT_LIMIT,100,100))reason='Đã đạt giới hạn AI cho cuộc hội thoại hôm nay.';
        else{
          const budget=this.env.FILM_STATE.get(this.env.FILM_STATE.idFromName('global-ai-budget'));
          const permit=await budget.fetch('https://internal/reserve',{method:'POST'});
          if(!permit.ok)reason='Đã đạt giới hạn AI toàn hệ thống hôm nay.';
          else{
            // Persist quota before provider call, even if it fails. Context is not raw chat history.
            await storage.put('chat_quota',{day:d,n:used+1});
            try{plan=await deepseekPlan(text,context?.plan,this.env.DEEPSEEK_API_KEY);log('ai_plan',plan?'valid':'unsupported');if(!plan)reason='Chưa xác định được truy vấn phù hợp; không tự đổi sang danh sách toàn bộ phim.';else if(key){cache=cache.filter(x=>x.key!==key);cache.push({key,at:t,version:db.updated_at,plan});await storage.put('plan_cache',cache.slice(-32));}}catch(e){reason='AI tạm thời không khả dụng.';log('ai_failed',/^deepseek_http_\d+$/.test(e.message)?e.message:'timeout_or_invalid');}
          }
        }
      }
      if(!plan&&!reason&&this.env.AI_ENABLED!=='true')reason='AI chưa được bật; các câu hỏi cơ bản vẫn hoạt động.';
      if(!plan&&!reason&&!this.env.DEEPSEEK_API_KEY)reason='Chưa cấu hình DeepSeek API Key.';
      if(plan){log(local?'local_query':'ai_query',plan.intent);result=execute(plan,db);}else result={text:(reason?reason+'\n':'')+'FilmOS chưa hỗ trợ hoặc chưa hiểu câu hỏi này. Thử /help, /film <tên phim>, hoặc hỏi số phim theo năm.'};
    }
   }
  }catch(e){log('query_failed',/^database_/.test(e.message)?e.message:'internal');result={text:'FilmOS chưa đọc được dữ liệu hoặc xử lý truy vấn. Vui lòng thử lại.'};plan=null;}
  try{await send(this.env,chat,result.text+(db?stamp(db):''));}catch(e){log('send_failed',/^zalo_(http|api)_/.test(e.message)?e.message:'network');return reply('send failed',502);}
  if(id){seen.push({id,at:t});await storage.put('seen',seen.slice(-200));}
  if(plan){contexts=contexts.filter(x=>x.sender!==sender);contexts.push({...context,sender,at:t,plan,next:result.next??null,version:db?.updated_at});}
  await storage.put('contexts',contexts.slice(-50));
  // Reset storage periodically; no raw messages are persisted.
  await storage.setAlarm(t+dedupTTL);log('sent');return reply('ok');
 }
 async alarm(){await this.state.storage.deleteAll();}
}
export default {async fetch(request,env,ctx){
 const path=new URL(request.url).pathname;
 if(request.method==='GET'&&path==='/health')return reply('FilmOS webhook v1.5.2');
 if(request.method!=='POST'||path!=='/webhook')return reply('Not found',404);
 if(!env.ZALO_WEBHOOK_SECRET||!env.ZALO_BOT_TOKEN||env.PUBLIC_DATA_ALLOWED!=='true'||!env.FILM_STATE){log('not_configured');return reply('Not configured',503);}
 if(request.headers.get('X-Bot-Api-Secret-Token')!==env.ZALO_WEBHOOK_SECRET){log('forbidden');return reply('Forbidden',403);}
 let e;try{e=await request.json()}catch{return reply('Invalid JSON',400);}
 const m=e.message;if(e.event_name!=='message.text.received'||!m?.text||!m.chat?.id||m.from?.is_bot){log('ignored_event');return reply('ok');}
 const chat=String(m.chat.id),sender=String(m.from?.id||m.sender?.id||'');
 // For unknown group sender, use message-specific context, never share context across users.
 const id=String(m.message_id||e.update_id||'');const person=sender||(m.chat?.type==='private'?'private':('event:'+id+':'+crypto.randomUUID()));
 const stub=env.FILM_STATE.get(env.FILM_STATE.idFromName('chat:'+chat));
 // Acknowledge quickly; async work is bounded by fetch timeouts. Failure is logged, not guaranteed replay.
 const task=stub.fetch('https://internal/event',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({chat,sender:person,id,text:String(m.text).slice(0,350)})}).then(r=>{if(!r.ok)log('event_failed',String(r.status));}).catch(()=>log('event_failed','internal'));
 ctx.waitUntil(task);return reply('ok');
}};
