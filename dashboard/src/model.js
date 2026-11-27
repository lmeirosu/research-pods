export const POLL_MS=2000;
export const REQUEST_TIMEOUT_MS=5000;
export const COMMUNICATION_WINDOW_MS=90000;
export const MESSAGE_MOTION_MS=8000;

export function messageInMotion(event,age){
 return communicationBasis(event)!=='unknown'&&Number.isFinite(age)&&age>=0&&age<MESSAGE_MOTION_MS;
}

export function communicationBasis(event){
 if(event?.evidence_basis==='observed_local_message')return 'observed';
 if(event?.evidence_basis==='reported_handoff')return 'reported';
 return 'unknown';
}
export function communicationKey(event){
 return JSON.stringify([event.source,event.evidence_basis,event.id]);
}
export function communicationHistory(snapshot){
 const agents=new Set(snapshot.agents.map(agent=>agent.id)),seen=new Set();
 return (snapshot.communications||[]).filter(event=>{
  if(!event||typeof event.id!=='string'||seen.has(communicationKey(event))||!Number.isFinite(Date.parse(event.at)))return false;
  if(!agents.has(event.from_agent_id)||!agents.has(event.to_agent_id)||event.from_agent_id===event.to_agent_id)return false;
  if(communicationBasis(event)==='unknown')return false;
  seen.add(communicationKey(event));return true;
 }).sort((a,b)=>Date.parse(b.at)-Date.parse(a.at)||a.id.localeCompare(b.id));
}
export function recentContacts(snapshot,now=Date.now(),available=true){
 if(!available)return [];
 const pairs=new Map();
 for(const event of communicationHistory(snapshot)){
  const age=now-Date.parse(event.at);
  if(age<0||age>=COMMUNICATION_WINDOW_MS)continue;
  const ids=[event.from_agent_id,event.to_agent_id].sort();
  const id=ids.map(encodeURIComponent).join('/');
  if(!pairs.has(id))pairs.set(id,{id,latest:event,events:[],age});
  pairs.get(id).events.push(event);
 }
 return [...pairs.values()];
}
export function activityHint(agent,activities,runs=[]){
 const reported=agent.reported||{},activity=activities.find(item=>item.id===reported.activity_id);
 const running=runs.filter(run=>run.owner===agent.id&&run.liveness?.state==='active'&&
  run.runner?.source==='pod.run-wrapper'&&Date.parse(run.started_at)>=(Date.parse(reported.updated_at)||0));
 if(running.length)return {text:running.map(run=>run.title||run.id).join(' · '),at:running[0].started_at,
  label:running.length===1?'Tracked run':'Tracked runs',run_id:running.length===1?running[0].id:null};
 if(reported.assignment)return {text:reported.assignment,at:reported.updated_at,label:'Reported activity',run_id:reported.run_id};
 if(activity?.title)return {text:activity.title,at:activity.updated_at,label:'Recorded activity',run_id:activity.run_id};
 return {text:'No activity reported',at:null,label:'Activity',run_id:reported.run_id};
}

export function agentOutputs(agent,artifacts){
 return artifacts.filter(file=>file.published_by===agent.id||
  (agent.reported?.activity_id&&file.activity_id===agent.reported.activity_id));
}

export function runtimeState(agent){
 const runtime=agent?.runtime;
 if(runtime?.freshness!=='fresh')return 'unknown';
 return ['active','idle','systemError','ended'].includes(runtime.state)?runtime.state:'unknown';
}
export function providerOf(agent){return agent?.provider||'codex';}
export function providerLabel(agent){
 const provider=providerOf(agent);
 return {codex:'Codex',claude:'Claude Code'}[provider]||`Unsupported provider (${provider})`;
}
export function snapshotFresh(snapshot,now=Date.now()){
 const when=Date.parse(snapshot?.generated_at);
 return Number.isFinite(when)&&now-when<=15000&&when-now<=10000;
}
export function podState(snapshot,connection,now=Date.now()){
 if(connection!=='connected')return {state:'unknown',label:connection==='connecting'?'Connecting':'Disconnected'};
 if(!snapshotFresh(snapshot,now))return {state:'unknown',label:'Observation stale'};
 const value=snapshot?.status;
 if(!['active','idle','unknown','setup'].includes(value?.state))return {state:'unknown',label:'Unknown'};
 return {state:value.state,label:value.label||{active:'Active',idle:'Idle · no work running',unknown:'Unknown',setup:'Setting up'}[value.state]};
}
export function progressText(progress){
 if(!progress||typeof progress!=='object')return '';
 const {completed,total}=progress;
 if(Number.isFinite(completed)&&Number.isFinite(total))return `${completed} / ${total}`;
 return Object.entries(progress).filter(([,value])=>['string','number'].includes(typeof value)).slice(0,3).map(([key,value])=>`${key.replaceAll('_',' ')}: ${value}`).join(' · ');
}
export function validateSnapshot(value){
 if(!value||value.schema_version!==1||!value.pod||typeof value.pod.id!=='string')throw new Error('Unsupported or malformed dashboard snapshot.');
 for(const key of ['agents','runs','activities','links','artifacts','events'])if(!Array.isArray(value[key]))throw new Error(`Snapshot is missing ${key}.`);
 if(value.decisions!==undefined&&!Array.isArray(value.decisions))throw new Error('Snapshot decisions must be an array.');
 if(value.communications!==undefined&&!Array.isArray(value.communications))throw new Error('Snapshot communications must be an array.');
 return value;
}
export function scopedRecords(snapshot,runId){
 const include=value=>runId==='all'||value.run_id===runId;
 return {activities:snapshot.activities.filter(include),artifacts:snapshot.artifacts.filter(include),links:snapshot.links.filter(value=>!value.run_id||include(value))};
}
export function recordIndex(snapshot){
 return new Map([
  ...snapshot.agents.map(value=>['agent:'+value.id,{kind:'agent',value}]),
  ...snapshot.runs.map(value=>['run:'+value.id,{kind:'run',value}]),
  ...snapshot.activities.map(value=>['activity:'+value.id,{kind:'activity',value}]),
  ...snapshot.artifacts.map(value=>['artifact:'+value.id,{kind:'artifact',value}]),
 ]);
}
export function safeThreadUrl(agent){
 return providerOf(agent)==='codex'&&agent.host_id&&agent.thread_id?`thread://${encodeURIComponent(agent.thread_id)}?hostId=${encodeURIComponent(agent.host_id)}`:null;
}
export function artifactURL(id,download=false){return `/api/artifacts/${encodeURIComponent(id)}${download?'/download':''}`;}

export const CARD = {width:244,height:224};
export const CELL = {radius:84,width:Math.sqrt(3)*84};
export const GRID_OFFSET = {x:0,y:-CELL.radius*.75};
export const HUB = {width:CELL.width*3,height:CELL.radius*3.5};
export function cellCenter(q,r){return {x:CELL.width*(q+r/2)+GRID_OFFSET.x,y:1.5*CELL.radius*r+GRID_OFFSET.y};}
export function hexPoints(x=0,y=0){return Array.from({length:6},(_,i)=>{const angle=(i*60-90)*Math.PI/180;return [x+CELL.radius*Math.cos(angle),y+CELL.radius*Math.sin(angle)];});}
export const WORK_CELLS=[{id:'decisions',q:-1,r:0},{id:'goal',q:0,r:0},{id:'build',q:1,r:0},{id:'results',q:-1,r:1},{id:'outputs',q:0,r:1}].map(cell=>({...cell,...cellCenter(cell.q,cell.r)}));
export function podLayout(ids){
 let rx=315,ry=248,points=[];
 const overlaps=(a,b,gap)=>Math.abs(a.x-b.x)<(a.width+b.width)/2+gap&&Math.abs(a.y-b.y)<(a.height+b.height)/2+gap;
 for(let attempt=0;attempt<100;attempt++){
  points=ids.map((id,index)=>{const angle=-Math.PI/2+index*2*Math.PI/ids.length;return {id,x:Math.cos(angle)*rx,y:Math.sin(angle)*ry,...CARD};});
  if(points.every((p,i)=>!overlaps(p,{x:0,y:0,...HUB},24)&&points.slice(i+1).every(q=>!overlaps(p,q,28))))break;
  rx*=1.06;ry*=1.06;
 }
 return new Map(points.map(p=>[p.id,{x:p.x-CARD.width/2,y:p.y-CARD.height/2}]));
}
export function podBounds(positions){
 const rectangles=[{x:-HUB.width/2,y:-HUB.height/2,...HUB},...[...positions.values()].map(p=>({...p,...CARD}))];
 const left=Math.min(...rectangles.map(p=>p.x)),top=Math.min(...rectangles.map(p=>p.y));
 const right=Math.max(...rectangles.map(p=>p.x+p.width)),bottom=Math.max(...rectangles.map(p=>p.y+p.height));
 const cx=(left+right)/2,cy=(top+bottom)/2,rx=(right-left)/2+CELL.width/2,ry=(bottom-top)/2+CELL.radius;
 const cells=[];
 for(let r=Math.floor((top-GRID_OFFSET.y)/(1.5*CELL.radius))-1;r<=Math.ceil((bottom-GRID_OFFSET.y)/(1.5*CELL.radius))+1;r++){
  const first=Math.floor((left-GRID_OFFSET.x)/CELL.width-r/2)-1,last=Math.ceil((right-GRID_OFFSET.x)/CELL.width-r/2)+1;
  for(let q=first;q<=last;q++){
   const {x,y}=cellCenter(q,r),inPod=((x-cx)/rx)**2+((y-cy)/ry)**2<=1;
   const underCard=rectangles.some(a=>x+CELL.width/2>a.x&&x-CELL.width/2<a.x+a.width&&y+CELL.radius>a.y&&y-CELL.radius<a.y+a.height);
   if(inPod||underCard)cells.push({q,r,x,y});
  }
 }
 const x=Math.min(...cells.map(c=>c.x-CELL.width/2)),y=Math.min(...cells.map(c=>c.y-CELL.radius));
 return {x,y,width:Math.max(...cells.map(c=>c.x+CELL.width/2))-x,height:Math.max(...cells.map(c=>c.y+CELL.radius))-y,cells};
}
export function sharedWork(snapshot,scope){
 const runs=snapshot.runs.filter(run=>scope==='all'||run.id===scope);
 return {runs,decisions:(snapshot.decisions||[]).filter(d=>(scope==='all'||d.run_id===scope)&&Array.isArray(d.agreed_by)&&d.agreed_by.length>0&&Array.isArray(d.evidence_ids)&&d.evidence_ids.length>0),activities:snapshot.activities.filter(a=>scope==='all'||a.run_id===scope),results:runs.filter(run=>run.summary),outputs:snapshot.artifacts.filter(a=>scope==='all'||a.run_id===scope)};
}
export function historyItems(snapshot,records,agentId){
 const names=new Map(snapshot.agents.map(a=>[a.id,a.name||a.id]));
 const contacts=communicationHistory(snapshot).filter(e=>!agentId||e.from_agent_id===agentId||e.to_agent_id===agentId);
 const reportedIds=new Set(contacts.filter(e=>communicationBasis(e)==='reported').map(e=>e.id));
 return [
  ...records.filter(e=>e.kind!=='communication'||!reportedIds.has(e.entity_id)).map(e=>({...e,key:'record-'+e.seq})),
  ...contacts.map(e=>({...e,key:'contact-'+communicationKey(e),communicationId:communicationKey(e),summary:`${names.get(e.from_agent_id)} → ${names.get(e.to_agent_id)} · ${communicationBasis(e)==='observed'?'local receipt':'reported handoff'}`})),
 ].sort((a,b)=>Date.parse(b.at)-Date.parse(a.at)||(b.seq||0)-(a.seq||0));
}

export function contactDetour({sourceX:sx,sourceY:sy,targetX:tx,targetY:ty}){
 const crosses=Array.from({length:31},(_,i)=>(i+1)/32).some(t=>Math.abs(sx+(tx-sx)*t)<HUB.width/2+16&&Math.abs(sy+(ty-sy)*t)<HUB.height/2+16);
 if(!crosses)return null;
 const start=Math.atan2(sy,sx);let delta=Math.atan2(ty,tx)-start;
 while(delta>Math.PI)delta-=2*Math.PI;
 while(delta< -Math.PI)delta+=2*Math.PI;
 const radius=Math.hypot(HUB.width/2,HUB.height/2)+36,angle=start+delta/2;
 const x=Math.cos(angle)*radius,y=Math.sin(angle)*radius;
 const cx=2*x-(sx+tx)/2,cy=2*y-(sy+ty)/2;
 return [`M ${sx},${sy} Q ${cx},${cy} ${tx},${ty}`,x,y];
}
