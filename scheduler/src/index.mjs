// Separate scheduler; no public action endpoint, no credentials in URLs/logs.
export const schedule=[['01:17','revenue_hot'],['07:17','revenue_live'],['08:37','sync'],['11:17','release_watch'],['13:17','revenue_hot'],['15:17','release_watch'],['19:17','revenue_live'],['23:17','release_watch']];
const DAY=86400000, MIN=60000, OFFSET=7*60*MIN;
export function dueSlots(now,lookback=90){
 if(!Number.isFinite(now))return [];
 const local=new Date(now+OFFSET),midnight=Date.UTC(local.getUTCFullYear(),local.getUTCMonth(),local.getUTCDate());
 const slots=[];
 for(const day of [midnight-DAY,midnight])for(const [hhmm,mode] of schedule){
  const [h,m]=hhmm.split(':').map(Number),at=day+(h*60+m)*MIN-OFFSET;
  if(at<=now&&now-at<=lookback*MIN)slots.push({id:new Date(at+OFFSET).toISOString().slice(0,16),mode,at});
 }
 // Do not dispatch a backlog of identical modes. Freshest due slot per mode.
 const byMode=new Map(slots.sort((a,b)=>a.at-b.at).map(x=>[x.mode,x]));
 return [...byMode.values()].sort((a,b)=>b.at-a.at);
}
const REPO='trinkse61538/film_project';
export async function github(env,path,opts={},get=fetch){
 return get(`https://api.github.com/repos/${REPO}/${path}`,{signal:AbortSignal.timeout(15000),...opts,headers:{Authorization:`Bearer ${env.GITHUB_TOKEN}`,Accept:'application/vnd.github+json','User-Agent':'FilmOS-scheduler/1.6.6','X-GitHub-Api-Version':'2022-11-28',...(opts.headers||{})}});
}
// Check for active/queued workflow; fail closed on API errors. A separate operator
// dispatch between check and POST is still possible; workflow concurrency remains on.
export async function busy(env,get=fetch){
 for(const status of ['queued','in_progress','waiting','pending','requested']){
  const r=await github(env,`actions/workflows/film.yml/runs?branch=main&status=${status}&per_page=1`,{},get);
  if(!r.ok)throw Error('GitHub list HTTP '+r.status);
  const d=await r.json();if(!Array.isArray(d.workflow_runs))throw Error('invalid GitHub run list');if(d.workflow_runs.length)return true;
 }
 return false;
}
export async function dispatch(env,slot,get=fetch){
 const r=await github(env,'actions/workflows/film.yml/dispatches',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ref:'main',inputs:{mode:slot.mode,schedule_slot:slot.id}})},get);
 return {ok:r.ok,status:r.status};
}
export class SlotLedger {
 constructor(state,env){this.state=state;this.env=env;}
 async fetch(request){
  if(request.method!=='POST')return new Response('Method not allowed',{status:405});
  const now=Date.now();if(this.env.SCHEDULER_ENABLED!=='true'||!this.env.GITHUB_TOKEN)return Response.json({status:'disabled',reason:this.env.SCHEDULER_ENABLED!=='true'?'scheduler_disabled':'missing_token'});
  const slots=dueSlots(now);const poll=this.env.TELEGRAM_POLL_ENABLED==='true';
  if(!slots.length&&!poll)return Response.json({status:'nothing_due'});
  const store=this.state.storage;
  // A single global lease prevents overlapping ticks. A crash delays new dispatches
  // for 5 minutes; claimed slots are not retried automatically (ambiguous POST).
  const lock=await store.transaction(async txn=>{const old=await txn.get('lease');if(old&&old>now)return false;await txn.put('lease',now+5*MIN);return true;});
  if(!lock)return Response.json({status:'locked'});
  try{
   const old=await store.list({prefix:'slot:'});for(const [key,v] of old)if(v.at<now-3*DAY)await store.delete(key);
   const pending=[];for(const s of slots)if(!await store.get('slot:'+s.id))pending.push(s);
   if(!pending.length&&poll){
    const at=Math.floor(now/(15*MIN))*15*MIN;
    const slot={id:new Date(at+OFFSET).toISOString().slice(0,16)+'-tg',mode:'telegram_control',at};
    if(!await store.get('slot:'+slot.id))pending.push(slot);
   }
   if(!pending.length)return Response.json({status:'already_handled'});
   if(await busy(this.env))return Response.json({status:'runner_busy'});
   // At most one dispatch per tick; oldest due slot first, next tick can catch up.
   const slot=pending.at(-1),key='slot:'+slot.id;
   await store.put(key,{at:slot.at,mode:slot.mode,status:'claimed'});
   try{const r=await dispatch(this.env,slot);await store.put(key,{at:slot.at,mode:slot.mode,status:r.ok?'accepted':'http_error',http:r.status});console.log('FilmOS scheduler',slot.id,slot.mode,r.status);return Response.json({status:r.ok?'accepted':'http_error',slot:slot.id,http:r.status});}
   catch{await store.put(key,{at:slot.at,mode:slot.mode,status:'uncertain'});console.log('FilmOS scheduler uncertain',slot.id,slot.mode);return Response.json({status:'uncertain',slot:slot.id});}
  }catch(e){console.log('FilmOS scheduler pre-dispatch error',String(e.message));return Response.json({status:'pre_dispatch_error'});}
  finally{await store.delete('lease');}
 }
}
export default {
 async scheduled(event,env,ctx){
  const started=Date.now();const scheduledAt=Number.isFinite(event?.scheduledTime)?new Date(event.scheduledTime).toISOString():null;
  console.log(JSON.stringify({event:'cron_tick_start',version:'1.6.6',scheduled_at:scheduledAt,cron:event?.cron||'',enabled:env.SCHEDULER_ENABLED==='true',token_configured:!!env.GITHUB_TOKEN}));
  ctx.waitUntil((async()=>{
   try{const id=env.SLOTS.idFromName('film-project-main');const res=await env.SLOTS.get(id).fetch('https://internal/tick',{method:'POST'});if(!res.ok)throw Error('ledger HTTP '+res.status);const d=await res.json();console.log(JSON.stringify({event:'cron_tick_result',status:d.status,slot:d.slot||null,http:d.http||null,reason:d.reason||null,duration_ms:Date.now()-started}));}
   catch(e){console.error(JSON.stringify({event:'cron_tick_error',kind:e?.name||'Error'}));throw e;}
  })());
 },
 async fetch(){return new Response('FilmOS scheduler: cron only',{status:404});}
};
