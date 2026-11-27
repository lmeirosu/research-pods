import test from 'node:test';
import assert from 'node:assert/strict';
import {startPolling} from '../src/polling.js';
import {activityHint,agentOutputs,messageInMotion,MESSAGE_MOTION_MS} from '../src/model.js';

const flush=()=>new Promise(resolve=>setImmediate(resolve));
function fixture(){
 const page=new EventTarget();page.hidden=false;
 const timers=new Map();let next=0;
 const clock={setTimeout:fn=>{timers.set(++next,fn);return next;},clearTimeout:id=>timers.delete(id)};
 const hide=value=>{page.hidden=value;page.dispatchEvent(new Event('visibilitychange'));};
 const tick=()=>{const callbacks=[...timers.values()];timers.clear();callbacks.forEach(fn=>fn());};
 return {page,clock,hide,tick,timers};
}
test('hidden tabs stop requests and refresh immediately when shown',async()=>{
 const f=fixture(),values=[];let requests=0;
 const stop=startPolling({...f,interval:2000,task:async()=>++requests,onValue:v=>values.push(v)});
 await flush();f.tick();await flush();assert.equal(requests,2);
 f.hide(true);f.tick();await flush();assert.equal(requests,2);assert.equal(f.timers.size,0);
 f.hide(false);await flush();assert.equal(requests,3);assert.deepEqual(values,[1,2,3]);
 stop();assert.equal(f.timers.size,0);
});
test('aborted or late responses cannot restore stale green state after tab suspension',async()=>{
 const f=fixture(),pending=[],values=[];let pauses=0;
 const stop=startPolling({...f,interval:2000,task:signal=>new Promise(resolve=>pending.push({signal,resolve})),onValue:v=>values.push(v),onPause:()=>pauses++});
 f.hide(true);assert.equal(pending[0].signal.aborted,true);
 f.hide(false);pending[0].resolve('old');await flush();assert.deepEqual(values,[]);
 pending[1].resolve('fresh');await flush();assert.deepEqual(values,['fresh']);assert.equal(pauses,2);
 stop();
});
test('failed polls retry without overlap and hidden startup makes no requests',async()=>{
 const f=fixture();f.page.hidden=true;let calls=0,errors=0;
 const stop=startPolling({...f,interval:2000,task:async()=>{calls++;throw new Error('offline');},onValue:()=>assert.fail(),onError:()=>errors++});
 await flush();assert.equal(calls,0);f.hide(false);await flush();assert.equal(errors,1);
 f.tick();await flush();assert.equal(errors,2);stop();f.hide(false);await flush();assert.equal(calls,2);
});
test('runner hints need fresh execution evidence and yield to newer reported work',()=>{
 const agent={id:'builder',reported:{assignment:'Old work',updated_at:'2026-11-15T10:00:00Z'}};
 const run={id:'r1',owner:'builder',title:'Run contrast',started_at:'2026-11-15T10:01:00Z',runner:{source:'pod.run-wrapper'},liveness:{state:'active'}};
 assert.equal(activityHint(agent,[],[run]).label,'Tracked run');
 assert.equal(activityHint(agent,[],[run,{...run,id:'r2'}]).label,'Tracked runs');
 assert.equal(activityHint(agent,[],[{...run,liveness:{state:'unknown'}}]).text,'Old work');
 assert.equal(activityHint(agent,[],[{...run,liveness:{state:'terminal'}}]).text,'Old work');
 assert.equal(activityHint({...agent,reported:{assignment:'Reviewing a different result',updated_at:'2026-11-15T10:02:00Z'}},[],[run]).label,'Reported activity');
});
test('agents without an activity see only outputs explicitly attributed to them',()=>{
 const files=[{id:'other',published_by:'other'},{id:'unassigned'},{id:'report',published_by:'checker'},{id:'linked',activity_id:'check'}];
 assert.deepEqual(agentOutputs({id:'checker'},files).map(f=>f.id),['report']);
 assert.deepEqual(agentOutputs({id:'checker',reported:{activity_id:'check'}},files).map(f=>f.id),['report','linked']);
});
test('message motion is bounded by source age and requires attributed communication',()=>{
 const event={evidence_basis:'observed_local_message'};
 assert.equal(messageInMotion(event,0),true);
 assert.equal(messageInMotion(event,MESSAGE_MOTION_MS-1),true);
 for(const age of [-1,MESSAGE_MOTION_MS,90000,NaN])assert.equal(messageInMotion(event,age),false);
 assert.equal(messageInMotion({},0),false);
 assert.equal(messageInMotion({evidence_basis:'reported_handoff'},0),true);
});
