import assert from 'node:assert/strict';
import worker,{FilmState} from '../worker/index.mjs';
import {localPlan,execute,validatePlan} from '../worker/query.mjs';
const films=Array.from({length:24},(_,i)=>({film_id:String(i),title:'Tựa phim '+i,release_year:i<12?'2025':'2024',release_date_vn:'2025-01-01',director:i===0?'Bảo':'Võ Thanh Hòa',cast:'Bảo'}));films.push({film_id:'x',title:'Phim thiếu',release_year:'2025',director:'Bảo'});
const db={mode:'live',updated_at:'2026-12-08T10:00:00Z',films,box_office:films.slice(0,24).map(f=>({film_id:f.film_id,scope:'VN',revenue_period:'total',revenue_vnd:1000000000,as_of:'2026-12-08',source_url:'https://example.com/'+f.film_id})),source_health:[{source:'BOV_REVENUE',status:'success',last_attempt:'2026-12-08'}]};db.box_office.push({...db.box_office[0]}, {...db.box_office[0],film_id:'x',scope:'WORLD'});
let p=localPlan('kiểm tra xem database có bao nhiêu film có chính xác doanh thu rồi',db);assert.equal(p.intent,'revenue_count');assert.deepEqual(p.terms,[]);assert.match(execute(p,db).text,/24\/25/);
let follow=localPlan('cho tôi thông tin tựa của 82 film trên',db,p);assert.equal(follow.intent,'revenue_list');assert.deepEqual(follow.terms,[]);
let pages=0,seen=new Set(),offset=0;do{const r=execute(follow,db,offset);for(const m of r.text.matchAll(/Tựa phim (\d+)/g))seen.add(m[1]);offset=r.next;pages++;assert.ok(pages<10);}while(offset!=null);assert.equal(seen.size,24);
assert.equal(localPlan('/revenue 2025',db).year_from,2025);assert.match(execute(localPlan('/revenue count 2025',db),db).text,/12\/13/);assert.match(execute(localPlan('/missing 2025',db),db).text,/Phim thiếu/);assert.equal(localPlan('/top 20',db).limit,20);assert.match(execute(localPlan('/status',db),db).text,/BOV_REVENUE/);assert.equal(localPlan('?',db).command,'help');assert.equal(localPlan('cho tôi thông tin tựa của 82 film trên',db).command,'no_context');assert.equal(localPlan('Năm 2025 có bao nhiêu phim?',db).terms.length,0);assert.equal(localPlan('/talent Bảo',db).terms[0],'Bảo');
// End to end: exhausted quota does not prevent revenue count/list or /ai.
const m=new Map();m.set('chat_quota',{day:new Date(Date.now()+7*3600000).toISOString().slice(0,10),n:100});let sent=[],aiCalls=0;
const env={ZALO_BOT_TOKEN:'fake',AI_CHAT_LIMIT:'100',AI_DAILY_LIMIT:'300',AI_ENABLED:'true',DEEPSEEK_API_KEY:'fake'};
globalThis.fetch=async (u,o)=>{if(u.includes('/sendMessage')){sent.push(JSON.parse(o.body).text);return new Response('{"ok":true}')}if(u.includes('deepseek')){aiCalls++;throw Error('unexpected AI')}return new Response(JSON.stringify(db))};
const state=new FilmState({storage:{get:async k=>structuredClone(m.get(k)),put:async(k,v)=>m.set(k,structuredClone(v)),setAlarm:async()=>{}}},env);
async function ask(text,id){const r=await state.fetch(new Request('https://internal/event',{method:'POST',body:JSON.stringify({chat:'x',sender:'a',id,text})}));assert.equal(r.status,200);}
await ask('kiểm tra xem database có bao nhiêu film có chính xác doanh thu rồi','1');assert.match(sent.at(-1),/24\/25/);await ask('cho tôi thông tin tựa của 82 film trên','2');assert.match(sent.at(-1),/Tựa phim/);await ask('/more','3');assert.match(sent.at(-1),/Tựa phim/);await ask('/ai','4');assert.match(sent.at(-1),/100\/100/);await ask('?','5');assert.match(sent.at(-1),/Trợ lý điện ảnh/);assert.equal(aiCalls,0);assert.equal(m.get('chat_quota').n,100);assert.equal((await (await worker.fetch(new Request('https://test/health'),{},{})).text()),'FilmOS webhook v1.3.4');
console.log('Revenue query regression tests passed (local + mock webhook)');

// v1.4.1: explicit new subject must not inherit a previous revenue query.
const directorDb={...db,films:[...db.films,{film_id:'nqd1',title:'Tiệc Trăng Máu',director:'Nguyễn Quang Dũng',release_year:'2020'},{film_id:'nqd2',title:'Yêu Nhầm Bạn Thân',director:'Diệp Thế Vinh; Nguyễn Quang Dũng',release_year:'2025'}]};
for(const context of [undefined,p,follow,localPlan('/missing 2024',directorDb)]){
 for(const question of ['liệt kê các film của đạo diễn Nguyễn Quang Dũng','liệt kê các phim của Nguyễn Quang Dũng']){
  const plan=localPlan(question,directorDb,context);assert.equal(plan.intent,'list');assert.deepEqual(plan.terms,['Nguyễn Quang Dũng']);const result=execute(plan,directorDb);assert.match(result.text,/Tìm thấy 2 phim/);assert.match(result.text,/Tiệc Trăng Máu/);assert.doesNotMatch(result.text,/Tựa phim 0/);
 }
 const plan=localPlan('liệt kê các phim của đạo diễn Võ Thanh Hòa',directorDb,context);assert.equal(plan.intent,'list');assert.equal(plan.role,'director');
}
assert.equal(localPlan('liệt kê các phim trên',directorDb,p).intent,'revenue_list');
assert.equal(localPlan('liệt kê các phim trên',directorDb).command,'no_context');
assert.equal(localPlan('liệt kê các phim của đạo diễn Không Có Trong DB',directorDb,p),null);
// Mock a webhook with exhausted AI quota and a previous revenue context.
globalThis.fetch=async(u,o)=>{if(u.includes('/sendMessage')){sent.push(JSON.parse(o.body).text);return new Response('{"ok":true}')}if(u.includes('deepseek')){aiCalls++;throw Error('unexpected AI')}return new Response(JSON.stringify(directorDb))};
await ask('liệt kê các film của đạo diễn Nguyễn Quang Dũng','6');assert.match(sent.at(-1),/Tìm thấy 2 phim/);assert.match(sent.at(-1),/Tiệc Trăng Máu/);assert.equal(aiCalls,0);assert.equal(m.get('chat_quota').n,100);
console.log('Context routing regression tests passed');
