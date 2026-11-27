import test from 'node:test';
import assert from 'node:assert/strict';
import {artifactURL,podState,providerLabel,recordIndex,runtimeState,safeThreadUrl,scopedRecords,validateSnapshot} from '../src/model.js';

test('only Codex identities get a Codex chat link and providers stay labelled',()=>{
 const id='11111111-2222-4333-8444-555555555555';
 assert.equal(safeThreadUrl({host_id:'local',thread_id:id}),`thread://${id}?hostId=local`);
 assert.equal(safeThreadUrl({provider:'claude',host_id:'local',thread_id:id}),null);
 assert.equal(safeThreadUrl({provider:'other',host_id:'local',thread_id:id}),null);
 assert.equal(providerLabel({}),'Codex');
 assert.equal(providerLabel({provider:'claude'}),'Claude Code');
 assert.match(providerLabel({provider:'remote-x'}),/Unsupported provider/);
});
test('an ended session is shown only while its receipt is fresh',()=>{
 assert.equal(runtimeState({runtime:{state:'ended',freshness:'fresh'}}),'ended');
 assert.equal(runtimeState({runtime:{state:'ended',freshness:'stale'}}),'unknown');
 assert.equal(runtimeState({runtime:{state:'active',freshness:'future'}}),'unknown');
});

test('stale and unloaded runtime observations never become active or idle',()=>{
 assert.equal(runtimeState({runtime:{state:'active',freshness:'stale'}}),'unknown');
 assert.equal(runtimeState({runtime:{state:'notLoaded',freshness:'fresh'}}),'unknown');
 assert.equal(runtimeState({reported:{state:'working'}}),'unknown');
 assert.equal(runtimeState({runtime:{state:'idle',freshness:'fresh'}}),'idle');
});
test('lost connection and old snapshots override green pod status',()=>{
 const now=Date.now(),snapshot={generated_at:new Date(now).toISOString(),status:{state:'active',label:'Active'}};
 assert.equal(podState(snapshot,'connected',now).state,'active');
 assert.equal(podState(snapshot,'disconnected',now).state,'unknown');
 assert.equal(podState(snapshot,'connected',now+16000).state,'unknown');
 assert.equal(podState({...snapshot,generated_at:'bad'},'connected',now).state,'unknown');
});
test('run scopes keep evidence distinct and retain global relationships',()=>{
 const snapshot={agents:[{id:'bee'}],runs:[{id:'r1'},{id:'r2'}],activities:[{id:'a1',run_id:'r1'},{id:'a2',run_id:'r2'}],artifacts:[{id:'f1',run_id:'r1'},{id:'f2',run_id:'r2'}],links:[{id:'l1',run_id:'r1'},{id:'l2',run_id:'r2'},{id:'global'}]};
 const r1=scopedRecords(snapshot,'r1');assert.deepEqual(r1.activities.map(x=>x.id),['a1']);assert.deepEqual(r1.artifacts.map(x=>x.id),['f1']);assert.deepEqual(r1.links.map(x=>x.id),['l1','global']);
 assert.equal(recordIndex(snapshot).get('activity:a2').value.run_id,'r2');
});
test('artifact IDs remain one encoded URL segment',()=>{assert.equal(artifactURL('../a?b#c'),'/api/artifacts/..%2Fa%3Fb%23c');});
test('malformed snapshots are rejected before replacing the current observation',()=>{assert.throws(()=>validateSnapshot({schema_version:2}));assert.throws(()=>validateSnapshot({schema_version:1,pod:{id:'p'},agents:[]}));});

test('recent contacts require attributable non-future evidence and expire from source time',async()=>{
 const {communicationHistory,recentContacts}=await import('../src/model.js');
 const now=Date.now(),event={id:'one',at:new Date(now-5000).toISOString(),from_agent_id:'a',to_agent_id:'b',source:'codex.local_collaboration',evidence_basis:'observed_local_message'};
 const snapshot={agents:[{id:'a'},{id:'b'}],communications:[event,{...event,id:'future',at:new Date(now+1).toISOString()},{...event,id:'old',at:new Date(now-90000).toISOString()},{...event,id:'unknown',to_agent_id:'missing'},{...event,id:'unsupported',evidence_basis:'assumed'}],links:[{source:'agent:a',target:'agent:b',updated_at:new Date(now).toISOString()}]};
 assert.equal(communicationHistory(snapshot).length,3);
 assert.deepEqual(recentContacts(snapshot,now).map(contact=>contact.latest.id),['one']);
 assert.equal(recentContacts({...snapshot,communications:[event]},now+85000).length,0);
 assert.equal(recentContacts(snapshot,now,false).length,0);
 assert.equal(recentContacts({...snapshot,communications:[]},now).length,0);
});
test('latest direction is exact while reverse and same-ID sources remain inspectable',async()=>{
 const {communicationHistory,communicationKey,recentContacts}=await import('../src/model.js');
 const now=Date.now(),native={id:'shared',at:new Date(now-2000).toISOString(),from_agent_id:'a',to_agent_id:'b',source:'codex.local_collaboration',evidence_basis:'observed_local_message'};
 const reported={...native,at:new Date(now-1000).toISOString(),from_agent_id:'b',to_agent_id:'a',source:'pod.reported_handoff',evidence_basis:'reported_handoff'};
 const snapshot={agents:[{id:'a'},{id:'b'}],communications:[native,reported,native]};
 assert.equal(communicationHistory(snapshot).length,2);
 assert.notEqual(communicationKey(native),communicationKey(reported));
 const [pair]=recentContacts(snapshot,now);assert.equal(pair.events.length,2);assert.equal(pair.latest.from_agent_id,'b');assert.equal(pair.latest.to_agent_id,'a');
});
test('activity hints retain reported provenance without changing runtime',async()=>{
 const {activityHint}=await import('../src/model.js');
 const agent={runtime:{state:'idle',freshness:'fresh'},reported:{assignment:'Checking evidence',updated_at:'2026-11-14T12:00:00Z',activity_id:'a',run_id:'r1'}};
 assert.equal(activityHint(agent,[]).text,'Checking evidence');
 assert.equal(activityHint(agent,[]).at,agent.reported.updated_at);
 assert.equal(runtimeState(agent),'idle');
 assert.equal(activityHint({reported:{activity_id:'a'}},[{id:'a',title:'Separate check',updated_at:'time'}]).label,'Recorded activity');
});

test('agent rings reserve the shared center and grow without overlaps',async()=>{
 const {podLayout,podBounds,CARD,HUB,CELL}=await import('../src/model.js');
 for(const count of [1,2,3,4,6,8,12,20]){
  const ids=Array.from({length:count},(_,i)=>'agent:'+i),positions=podLayout(ids),bounds=podBounds(positions);
  const rectangles=[{x:-HUB.width/2,y:-HUB.height/2,...HUB},...[...positions.values()].map(p=>({...p,...CARD}))];
  for(const [i,a] of rectangles.entries())for(const b of rectangles.slice(i+1))assert(a.x+a.width<=b.x||b.x+b.width<=a.x||a.y+a.height<=b.y||b.y+b.height<=a.y,`Overlap with ${count} agents`);
  for(const a of rectangles){
   assert(a.x>=bounds.x&&a.y>=bounds.y&&a.x+a.width<=bounds.x+bounds.width&&a.y+a.height<=bounds.y+bounds.height);
   for(const x of [a.x,a.x+a.width])for(const y of [a.y,a.y+a.height])assert(bounds.cells.some(c=>Math.abs(x-c.x)<=CELL.width/2+.001&&Math.abs(y-c.y)<=CELL.radius-Math.abs(x-c.x)/Math.sqrt(3)+.001),`Card corner outside pod cells: ${count}`);
  }
  assert.deepEqual(podLayout(ids),positions);
 }
});
test('central summaries stay in their run; historical work is never inferred from current assignment',async()=>{
 const {sharedWork,historyItems}=await import('../src/model.js');
 const snapshot={agents:[{id:'a',name:'A'},{id:'b',name:'B'}],runs:[{id:'r1',summary:'Old result',decision:'Stop'},{id:'r2'}],activities:[{id:'work',run_id:'r2'}],artifacts:[{id:'file',run_id:'r1'}],communications:[]};
 assert.equal(sharedWork(snapshot,'r2').decisions.length,0);assert.equal(sharedWork(snapshot,'r2').outputs.length,0);assert.equal(sharedWork(snapshot,'all').results.length,1);
 assert.equal(sharedWork(snapshot,'r1').decisions.length,0,'A run conclusion is not a recorded agreement');
 snapshot.decisions=[{id:'d1',run_id:'r1',agreed_by:['a','b'],evidence_ids:['file']},{id:'d2',run_id:'r1',agreed_by:['a'],evidence_ids:['file']},{id:'pending',run_id:'r2',agreed_by:[],evidence_ids:[]}];
 assert.equal(sharedWork(snapshot,'r1').decisions.length,2);assert.equal(sharedWork(snapshot,'r2').decisions.length,0);
 const records=[{seq:1,at:'2026-11-14T10:00:00Z',summary:'Original work',agent_id:'a'}];
 assert.equal(historyItems(snapshot,records,'a')[0].summary,'Original work');
 snapshot.communications=[{id:'c',at:'2026-11-14T11:00:00Z',from_agent_id:'a',to_agent_id:'b',source:'pod.reported_handoff',evidence_basis:'reported_handoff'}];
 assert.equal(historyItems(snapshot,[...records,{seq:2,kind:'communication',entity_id:'c'}],'b').filter(e=>e.communicationId).length,1);
 assert.equal(historyItems(snapshot,[{seq:2,kind:'communication',entity_id:'c'}],'b').length,1);
});

test('pod cells form a connected patch and shared work occupies the same grid',async()=>{
 const {podLayout,podBounds,cellCenter,WORK_CELLS}=await import('../src/model.js');
 const bounds=podBounds(podLayout(['a','b','c','d'])),cells=new Set(bounds.cells.map(c=>`${c.q},${c.r}`));
 for(const c of WORK_CELLS){assert(cells.has(`${c.q},${c.r}`));assert.deepEqual({x:c.x,y:c.y},cellCenter(c.q,c.r));}
 const visited=new Set(),queue=[bounds.cells[0]];
 while(queue.length){const c=queue.pop(),key=`${c.q},${c.r}`;if(visited.has(key))continue;visited.add(key);for(const [dq,dr] of [[1,-1],[1,0],[0,1],[-1,1],[-1,0],[0,-1]]){const q=c.q+dq,r=c.r+dr;if(cells.has(`${q},${r}`)&&!visited.has(`${q},${r}`))queue.push({q,r});}}
 assert.equal(visited.size,cells.size);
});
