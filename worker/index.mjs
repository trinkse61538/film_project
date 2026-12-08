// Optional webhook beta: reads ONLY the permitted public dashboard snapshot.
// Configure secrets in Cloudflare, never in Git. No bot token is sent to browser.
import {filmAnswer} from './search.mjs';
const reply=(body,status=200)=>new Response(body,{status,headers:{'content-type':'text/plain;charset=utf-8'}});
export default {async fetch(request,env){
  const path=new URL(request.url).pathname;
  if(request.method==='GET'&&path==='/health')return reply('FilmOS webhook v1.1 beta');
  if(request.method!=='POST'||path!=='/webhook')return reply('Not found',404);
  if(!env.ZALO_WEBHOOK_SECRET||!env.ZALO_BOT_TOKEN||env.PUBLIC_DATA_ALLOWED!=='true')return reply('Not configured',503);
  if(request.headers.get('X-Bot-Api-Secret-Token')!==env.ZALO_WEBHOOK_SECRET)return reply('Forbidden',403);
  let e;try{e=await request.json()}catch{return reply('Invalid JSON',400)}
  const m=e.message;
  if(e.event_name!=='message.text.received'||!m?.text||!m.chat?.id||m.from?.is_bot)return reply('ok');
  try{
    const data=await fetch(env.DATABASE_URL||'https://film.khaitringuyen.com/data/database.json',{headers:{accept:'application/json'},cf:{cacheTtl:30}});
    if(!data.ok)throw Error('data');const db=await data.json();
    if(db.mode!=='live'||!Array.isArray(db.films))throw Error('data');
    const answer=filmAnswer(String(m.text).slice(0,500),db);
    const stamp=db.updated_at?'\nDB: '+db.updated_at.slice(0,16).replace('T',' ')+' UTC':'';
    const r=await fetch('https://bot-api.zaloplatforms.com/bot'+env.ZALO_BOT_TOKEN.trim()+'/sendMessage',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({chat_id:String(m.chat.id),text:String(answer).slice(0,1700)+stamp})});
    if(!r.ok||!(await r.json()).ok)throw Error('send');
    return reply('ok');
  }catch{return reply('Temporary failure',502)}
}};
