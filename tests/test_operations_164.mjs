import assert from 'node:assert/strict';
import worker,{SlotLedger} from '../scheduler/src/index.mjs';
import H from '../docs/live-health.js';
const now=new Date('2026-12-11T07:15:00Z');
assert.match(H.text({live_health:{last_check:now.toISOString(),status:'cooldown'}},now),/Nguồn đang tạm nghỉ/);
const logs=[],old=console.log,oldErr=console.error;console.log=x=>logs.push(x);console.error=x=>logs.push(x);
try{
 let pending;
 const env={SCHEDULER_ENABLED:'true',GITHUB_TOKEN:'secret-not-for-log',SLOTS:{idFromName:x=>x,get:()=>({fetch:async()=>Response.json({status:'nothing_due'})})}};
 await worker.scheduled({cron:'*/15 * * * *',scheduledTime:+now},env,{waitUntil:p=>{pending=p}});await pending;
 const a=logs.map(JSON.parse);assert.equal(a[0].event,'cron_tick_start');assert.equal(a[0].enabled,true);assert.equal(a[0].token_configured,true);assert.equal(a[1].event,'cron_tick_result');assert.equal(a[1].status,'nothing_due');assert.ok(!logs.join(' ').includes(env.GITHUB_TOKEN));
 logs.length=0;env.SLOTS.get=()=>({fetch:async()=>{throw Error('secret-not-for-log')}});
 await worker.scheduled({scheduledTime:+now},env,{waitUntil:p=>{pending=p}});await assert.rejects(pending);assert.equal(JSON.parse(logs[1]).event,'cron_tick_error');assert.ok(!logs.join(' ').includes(env.GITHUB_TOKEN));
 const ledger=new SlotLedger({}, {SCHEDULER_ENABLED:'false'});assert.equal((await (await ledger.fetch(new Request('https://internal/tick',{method:'POST'}))).json()).reason,'scheduler_disabled');
 const missing=new SlotLedger({}, {SCHEDULER_ENABLED:'true'});assert.equal((await (await missing.fetch(new Request('https://internal/tick',{method:'POST'}))).json()).reason,'missing_token');
}finally{console.log=old;console.error=oldErr;}
console.log('Operations v1.6.4 JS checks passed');
