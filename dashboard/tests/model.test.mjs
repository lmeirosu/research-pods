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

test('roster changes keep current positions, including drags, and place newcomers without overlaps',async()=>{
 const {placeAgents,podLayout,CARD,HUB}=await import('../src/model.js');
 const four=['a','b','c','d'],first=placeAgents(four,new Map());
 assert.deepEqual(first,podLayout(four));
 const dragged=new Map(first);dragged.set('a',{x:500,y:-520});dragged.set('c',{x:-760,y:40});
 const reordered=placeAgents(['d','c','b','a'],dragged);
 for(const id of four)assert.deepEqual(reordered.get(id),dragged.get(id),'reorder must not move '+id);
 const joined=placeAgents([...four,'e','f'],dragged);
 for(const id of four)assert.deepEqual(joined.get(id),dragged.get(id),'a join must not move '+id);
 const rectangles=[{x:-HUB.width/2,y:-HUB.height/2,...HUB},...[...joined.values()].map(p=>({...p,...CARD}))];
 for(const [i,a] of rectangles.entries())for(const b of rectangles.slice(i+1))assert(a.x+a.width<=b.x||b.x+b.width<=a.x||a.y+a.height<=b.y||b.y+b.height<=a.y,'newcomer overlaps '+JSON.stringify([a,b]));
 assert.deepEqual(placeAgents([...four,'e','f'],dragged),joined,'placement is deterministic');
 const left=placeAgents(['a','c'],joined);
 assert.deepEqual([...left.keys()],['a','c']);assert.deepEqual(left.get('a'),dragged.get('a'));
 const crowded=new Map([['a',{x:-CARD.width/2,y:-HUB.height/2-CARD.height-40}]]);
 for(const p of placeAgents(['a','b','c','d','e','f','g'],crowded).values())assert(Number.isFinite(p.x)&&Number.isFinite(p.y));
});
test('arrowheads sit on the recipient end and point along the recorded direction',async()=>{
 const {pathEnd,arrowHead,contactSides}=await import('../src/model.js');
 const forward=pathEnd('M 0,0 C 50,0 150,100 200,100'),reverse=pathEnd('M200,100 C150,100 50,0 0,0');
 assert.deepEqual([forward.x,forward.y],[200,100]);assert(Math.cos(forward.angle)>.9,'forward arrow points right');
 assert.deepEqual([reverse.x,reverse.y],[0,0]);assert(Math.cos(reverse.angle)<-.9,'reverse arrow points left');
 const quadratic=pathEnd('M -300,0 Q 0,-400 300,0');assert(Math.sin(quadratic.angle)>.5&&Math.cos(quadratic.angle)>.5);
 assert.equal(pathEnd('M 4,4 C 4,4 9,9 9,9').angle,Math.PI/4,'degenerate control point falls back to the chord');
 const tip=arrowHead({x:200,y:100,angle:0}).match(/-?[\d.]+/g).map(Number);
 assert.deepEqual(tip.slice(0,2),[200,100]);assert(tip.slice(2).filter((_,i)=>i%2===0).every(x=>x<200),'arrow body lies behind the tip');
 const {podLayout,contactPath,HUB}=await import('../src/model.js');
 const normal={Left:[-1,0],Right:[1,0],Top:[0,-1],Bottom:[0,1]},at=(p,name)=>({x:p.x+{Left:0,Right:244,Top:122,Bottom:122}[name],y:p.y+{Left:112,Right:112,Top:0,Bottom:224}[name]});
 const curve=d=>{const n=d.match(/-?[\d.]+(?:e-?\d+)?/g).map(Number),points=[];for(let i=2;i+5<n.length;i+=6){const [a,b,c,e]=[{x:n[i-2],y:n[i-1]},{x:n[i],y:n[i+1]},{x:n[i+2],y:n[i+3]},{x:n[i+4],y:n[i+5]}];for(let k=0;k<=40;k++){const t=k/40,u=1-t;points.push({x:u*u*u*a.x+3*u*u*t*b.x+3*u*t*t*c.x+t*t*t*e.x,y:u*u*u*a.y+3*u*u*t*b.y+3*u*t*t*c.y+t*t*t*e.y});}}return points;};
 const inside=(p,r)=>p.x>r.x+1&&p.x<r.x+244-1&&p.y>r.y+1&&p.y<r.y+224-1;
 const layouts=[2,3,4,5,6,8].map(count=>podLayout(Array.from({length:count},(_,i)=>'agent:'+i)));
 layouts.push(new Map([['a',{x:-122,y:-560}],['b',{x:340,y:120}],['c',{x:-700,y:-80}],['d',{x:-60,y:260}]]));
 for(const positions of layouts)for(const [fromId,a] of positions)for(const [toId,b] of positions){
  if(fromId===toId)continue;
  const sides=contactSides(a,b),s=at(a,sides.from),t=at(b,sides.to);
  const [d]=contactPath({sourceX:s.x,sourceY:s.y,targetX:t.x,targetY:t.y,sourcePosition:sides.from.toLowerCase(),targetPosition:sides.to.toLowerCase()});
  const points=curve(d),label=`${fromId}→${toId} ${sides.from}/${sides.to}`;
  assert(points.every(p=>Math.abs(p.x)>=HUB.width/2||Math.abs(p.y)>=HUB.height/2),'path crosses shared work: '+label);
  const end=pathEnd(d),base={x:end.x-Math.cos(end.angle)*26,y:end.y-Math.sin(end.angle)*26};
  assert(Math.hypot(end.x-t.x,end.y-t.y)<.01&&!inside(base,b)&&!inside(base,a),'arrowhead must sit outside the recipient, on its border: '+label);
  assert(Math.cos(end.angle)*normal[sides.to][0]+Math.sin(end.angle)*normal[sides.to][1]<-.5,'arrowhead must enter the recipient card: '+label);
 }
 const lower={x:300,y:260},upper={x:300,y:-560},between={x:300,y:-150},direct=contactSides(lower,upper),around=contactSides(lower,upper,[between]);
 assert.deepEqual([direct.from,direct.to],['Top','Bottom']);
 const s=at(lower,around.from),t=at(upper,around.to),[d]=contactPath({sourceX:s.x,sourceY:s.y,targetX:t.x,targetY:t.y,sourcePosition:around.from.toLowerCase(),targetPosition:around.to.toLowerCase()});
 assert(curve(d).every(p=>!inside(p,between)),'a clear route is preferred over passing under another card '+JSON.stringify(around));
});

test('shared-work signals come from record identity and content, not counts, order or scope',async()=>{
 const {sharedSignatures,sharedBaseline,sharedChanges,acknowledgeShared,updateBadge}=await import('../src/model.js');
 const decision=(id,run_id='r2')=>({id,run_id,title:'T '+id,summary:'S '+id,agreed_by:['a','b'],evidence_ids:['f2'],updated_at:'2026-11-28T00:00:00Z'});
 const base={agents:[{id:'a'},{id:'b'}],runs:[{id:'r1',summary:'Baseline only',state:'complete',updated_at:'x'},{id:'r2',summary:'Target under review',state:'running',progress:{completed:1,total:8}}],
  decisions:[decision('d1')],artifacts:[{id:'f1',run_id:'r1',path:'r1.json',state:'present',registered_sha256:'aa',sha256:'aa'},{id:'f2',run_id:'r2',path:'r2.json',state:'present',registered_sha256:'bb',sha256:'bb'}],activities:[],communications:[]};
 const baseline=sharedBaseline(sharedSignatures(base)),changes=next=>sharedChanges(baseline,sharedSignatures(next));
 assert.equal(changes(base).size,0,'first load and identical polls signal nothing');
 const shuffled={...base,runs:[...base.runs].reverse(),artifacts:[...base.artifacts].reverse(),decisions:[{...base.decisions[0],agreed_by:['b','a']}]};
 assert.equal(changes(shuffled).size,0,'reordering records signals nothing');
 const noise={...base,runs:base.runs.map(r=>({...r,updated_at:'later',progress:{completed:5,total:8}})),artifacts:base.artifacts.map(f=>({...f,sha256:'growing',verified_at:'later'}))};
 assert.equal(changes(noise).size,0,'timestamps, progress and observed draft hashes are not shared-record changes');
 assert.equal(changes({...base,runs:[...base.runs,{id:'r3',state:'complete'}]}).size,0,'a completed run without a summary is not a result');
 assert.equal(changes({...base,decisions:[...base.decisions,{...decision('pending'),agreed_by:[]}]}).size,0,'an unagreed decision is not shown or signaled');
 const added={...base,decisions:[...base.decisions,decision('d2')]};
 assert.deepEqual([...changes(added)].map(([k,c])=>[k,c.status]),[['decisions:d2','new']]);
 const edited={...added,runs:[base.runs[0],{...base.runs[1],summary:'Target result revised'}],artifacts:[base.artifacts[0],{...base.artifacts[1],state:'changed'}]};
 const all=changes(edited);
 assert.deepEqual([...all].map(([k,c])=>[k,c.status]).sort(),[['decisions:d2','new'],['outputs:f2','updated'],['results:r2','updated']],'same-count content changes are updates');
 assert.deepEqual(updateBadge(all,'decisions','r2'),{count:1,label:'New'});
 assert.deepEqual(updateBadge(all,'results','all'),{count:1,label:'Updated'});
 assert.equal(updateBadge(all,'decisions','r1'),null,'another run scope shows no signal for r2 records');
 const many=changes({...edited,decisions:[...edited.decisions,decision('d3'),{...decision('d4','r1'),evidence_ids:['f1']}]});
 assert.equal(updateBadge(many,'decisions','all').label,'3 new');assert.equal(updateBadge(many,'decisions','r2').label,'2 new');
 const acked=acknowledgeShared(baseline,sharedSignatures(edited),'decisions','r1');
 assert.equal(sharedChanges(acked,sharedSignatures(edited)).size,3,'acknowledging another scope leaves r2 signals');
 const seen=acknowledgeShared(baseline,sharedSignatures(edited),'decisions','r2'),left=sharedChanges(seen,sharedSignatures(edited));
 assert.deepEqual([...left.keys()].sort(),['outputs:f2','results:r2'],'acknowledging one category keeps the others');
 assert.equal(updateBadge(sharedChanges(seen,sharedSignatures({...edited,decisions:[...edited.decisions,decision('d5')]})),'decisions','all').label,'New','a later addition signals again');
 const mixed=sharedChanges(acknowledgeShared(acknowledgeShared(seen,sharedSignatures(edited),'results','all'),sharedSignatures(edited),'outputs','all'),sharedSignatures({...edited,artifacts:[...edited.artifacts.map(f=>f.id==='f1'?{...f,label:'Renamed'}:f),{id:'f3',run_id:'r2',path:'new.md',state:'planned'}]}));
 assert.equal(updateBadge(mixed,'outputs','all').label,'2 changes');
});

test('the live map keeps a recorded message for 12 s: 8 s of motion, then a 4 s fade, then removal',async()=>{
 const {recentContacts,liveOpacity,messageInMotion,LIVE_CONTACT_MS,MESSAGE_MOTION_MS}=await import('../src/model.js');
 assert.equal(LIVE_CONTACT_MS,12000);assert.equal(MESSAGE_MOTION_MS,8000);
 const now=Date.parse('2026-11-28T12:00:00Z'),event={id:'e',at:new Date(now).toISOString(),from_agent_id:'a',to_agent_id:'b',source:'pod.reported_handoff',evidence_basis:'reported_handoff'};
 const snapshot={agents:[{id:'a'},{id:'b'}],communications:[event]};
 for(const [age,shown,moving,opacity] of [[0,1,true,1],[7999,1,true,1],[8000,1,false,1],[10000,1,false,.5],[11999,1,false,.00025],[12000,0,false,0],[60000,0,false,0]]){
  assert.equal(recentContacts(snapshot,now+age).length,shown,'shown at '+age);
  assert.equal(messageInMotion(event,age),moving,'motion at '+age);
  assert(Math.abs(liveOpacity(age)-opacity)<1e-9,'opacity at '+age);
 }
 assert.equal(recentContacts(snapshot,now-1).length,0,'a future timestamp is not live');
 assert.equal(recentContacts(snapshot,now+1000,false).length,0,'unavailable observation shows no live line');
 assert.equal(recentContacts({...snapshot,communications:[{...event,to_agent_id:'unknown'}]},now+1000).length,0);
 const reverse={...event,id:'r',at:new Date(now+3000).toISOString(),from_agent_id:'b',to_agent_id:'a'};
 const [pair]=recentContacts({...snapshot,communications:[event,reverse]},now+4000);
 assert.deepEqual([pair.latest.from_agent_id,pair.latest.to_agent_id],['b','a'],'a real reverse message flips the live direction');
 assert.equal(recentContacts({...snapshot,communications:[event,reverse]},now+14000)[0].latest.id,'r','an older message leaves first');
});
