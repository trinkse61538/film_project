import assert from 'node:assert/strict';import worker from '../worker/index.mjs';
const env={ZALO_WEBHOOK_SECRET:'testsecret123',ZALO_BOT_TOKEN:'fake',PUBLIC_DATA_ALLOWED:'true'};
assert.equal((await worker.fetch(new Request('https://test/health'),env)).status,200);
assert.equal((await worker.fetch(new Request('https://test/webhook',{method:'POST',body:'{}'}),env)).status,403);
let sent=false;globalThis.fetch=async(url,opts)=>{if(url.includes('/sendMessage')){sent=true;assert.equal(JSON.parse(opts.body).chat_id,'7');return new Response('{"ok":true}')}return new Response(JSON.stringify({mode:'live',films:[{film_id:'a',title:'A',release_year:'2025'}]}))};
const r=await worker.fetch(new Request('https://test/webhook',{method:'POST',headers:{'X-Bot-Api-Secret-Token':'testsecret123'},body:JSON.stringify({event_name:'message.text.received',message:{text:'Năm 2025 có bao nhiêu phim?',chat:{id:'7'}}})}),env);assert.equal(r.status,200);assert.ok(sent);console.log('Worker mock tests passed');
