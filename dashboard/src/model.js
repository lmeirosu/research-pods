export const POLL_MS=2000;
export const REQUEST_TIMEOUT_MS=5000;
export const MESSAGE_MOTION_MS=8000;
export const LIVE_CONTACT_MS=12000;
export const PACKET_TRIP_S=1.1;

export function messageInMotion(event,age){
 return communicationBasis(event)!=='unknown'&&Number.isFinite(age)&&age>=0&&age<MESSAGE_MOTION_MS;
}
export function liveOpacity(age){
 if(!Number.isFinite(age)||age<0||age>=LIVE_CONTACT_MS)return 0;
 return age<MESSAGE_MOTION_MS?1:(LIVE_CONTACT_MS-age)/(LIVE_CONTACT_MS-MESSAGE_MOTION_MS);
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
  if(age<0||age>=LIVE_CONTACT_MS)continue;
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
const overlaps=(a,b,gap)=>Math.abs(a.x-b.x)<(a.width+b.width)/2+gap&&Math.abs(a.y-b.y)<(a.height+b.height)/2+gap;
export function podLayout(ids){
 let rx=315,ry=248,points=[];
 for(let attempt=0;attempt<100;attempt++){
  points=ids.map((id,index)=>{const angle=-Math.PI/2+index*2*Math.PI/ids.length;return {id,x:Math.cos(angle)*rx,y:Math.sin(angle)*ry,...CARD};});
  if(points.every((p,i)=>!overlaps(p,{x:0,y:0,...HUB},24)&&points.slice(i+1).every(q=>!overlaps(p,q,28))))break;
  rx*=1.06;ry*=1.06;
 }
 return new Map(points.map(p=>[p.id,{x:p.x-CARD.width/2,y:p.y-CARD.height/2}]));
}
export function placeAgents(ids,previous=new Map()){
 if(!ids.some(id=>previous.has(id)))return podLayout(ids);
 const ideal=podLayout(ids),placed=new Map(ids.filter(id=>previous.has(id)).map(id=>[id,{x:previous.get(id).x,y:previous.get(id).y}]));
 const box=p=>({x:p.x+CARD.width/2,y:p.y+CARD.height/2,...CARD}),hub={x:0,y:0,...HUB};
 const free=p=>!overlaps(box(p),hub,24)&&[...placed.values()].every(q=>!overlaps(box(p),box(q),28));
 const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
 for(const id of ids){
  if(placed.has(id))continue;
  const want=ideal.get(id);let best=free(want)?want:null;
  for(let scale=1;!best&&scale<60;scale*=1.06)for(let step=0;step<36;step++){
   const angle=-Math.PI/2+step*Math.PI/18,candidate={x:Math.cos(angle)*315*scale-CARD.width/2,y:Math.sin(angle)*248*scale-CARD.height/2};
   if(free(candidate)&&(!best||distance(candidate,want)<distance(best,want)))best=candidate;
  }
  placed.set(id,best);
 }
 return new Map(ids.map(id=>[id,placed.get(id)]));
}
export function pathEnd(path){
 const n=String(path).match(/-?\d*\.?\d+(?:e[-+]?\d+)?/gi)?.map(Number)||[];
 if(n.length<4)return null;
 const [cx,cy,x,y]=n.slice(-4),[sx,sy]=n,tangent=x!==cx||y!==cy;
 return {x,y,angle:tangent?Math.atan2(y-cy,x-cx):Math.atan2(y-sy,x-sx)};
}
export function arrowHead({x,y,angle},length=12,half=7){
 const ux=Math.cos(angle),uy=Math.sin(angle),bx=x-ux*length,by=y-uy*length,nx=-uy*half,ny=ux*half;
 const point=(px,py)=>`${+px.toFixed(2)},${+py.toFixed(2)}`;
 return `M ${point(x,y)} L ${point(bx+nx,by+ny)} L ${point(x-ux*length*.7,y-uy*length*.7)} L ${point(bx-nx,by-ny)} Z`;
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

const SIDES={Left:[0,.5,-1,0],Right:[1,.5,1,0],Top:[.5,0,0,-1],Bottom:[.5,1,0,1]};
const along=(p,[,,nx,ny],k)=>({x:p.x+nx*k,y:p.y+ny*k});
const bezier=([a,b,c,d],t)=>{const u=1-t;return {x:u*u*u*a.x+3*u*u*t*b.x+3*u*t*t*c.x+t*t*t*d.x,y:u*u*u*a.y+3*u*u*t*b.y+3*u*t*t*c.y+t*t*t*d.y};};
const samples=parts=>parts.flatMap(part=>Array.from({length:49},(_,i)=>bezier(part,i/48)));
const inHub=p=>Math.abs(p.x)<HUB.width/2+16&&Math.abs(p.y)<HUB.height/2+16;
const side=name=>SIDES[name[0].toUpperCase()+name.slice(1)]||[.5,.5,0,0];
function detourPoint(s,t){
 const start=Math.atan2(s.y,s.x);let delta=Math.atan2(t.y,t.x)-start;
 while(delta>Math.PI)delta-=2*Math.PI;
 while(delta< -Math.PI)delta+=2*Math.PI;
 const angle=start+delta/2,radius=Math.hypot(HUB.width/2,HUB.height/2)+36,turn=delta<0?-1:1;
 return {x:Math.cos(angle)*radius,y:Math.sin(angle)*radius,tangent:[,,-Math.sin(angle)*turn,Math.cos(angle)*turn]};
}
function contactParts(s,from,t,to){
 const k=Math.max(50,Math.hypot(t.x-s.x,t.y-s.y)*.4),direct=[[s,along(s,from,k),along(t,to,k),t]];
 if(!samples(direct).some(inHub))return direct;
 const w=detourPoint(s,t),k1=Math.max(40,Math.hypot(w.x-s.x,w.y-s.y)*.45),k2=Math.max(40,Math.hypot(t.x-w.x,t.y-w.y)*.45);
 return [[s,along(s,from,k1),along(w,w.tangent,-k1),w],[w,along(w,w.tangent,k2),along(t,to,k2),t]];
}
export function contactPath({sourceX,sourceY,targetX,targetY,sourcePosition,targetPosition}){
 const s={x:sourceX,y:sourceY},t={x:targetX,y:targetY},parts=contactParts(s,side(sourcePosition),t,side(targetPosition));
 const label=parts.length>1?parts[0][3]:bezier(parts[0],.5),point=p=>`${+p.x.toFixed(2)},${+p.y.toFixed(2)}`;
 return [`M ${point(s)} `+parts.map(([,a,b,c])=>`C ${point(a)} ${point(b)} ${point(c)}`).join(' '),label.x,label.y];
}
export function contactSides(a,b,others=[],size=CARD){
 const box=p=>({x:p.x,y:p.y,width:p.width||size.width,height:p.height||size.height}),A=box(a),B=box(b),obstacles=others.map(box);
 const point=(r,name)=>({x:r.x+r.width*SIDES[name][0],y:r.y+r.height*SIDES[name][1]});
 const inside=(p,r)=>p.x>r.x+2&&p.x<r.x+r.width-2&&p.y>r.y+2&&p.y<r.y+r.height-2;
 let best=null;
 for(const from of Object.keys(SIDES))for(const to of Object.keys(SIDES)){
  const parts=contactParts(point(A,from),SIDES[from],point(B,to),SIDES[to]),points=samples(parts);
  if(parts.length>1||points.some(p=>inside(p,A)||inside(p,B)))continue;
  const length=points.slice(1).reduce((sum,p,i)=>sum+Math.hypot(p.x-points[i].x,p.y-points[i].y),0)+60*points.filter(p=>obstacles.some(r=>inside(p,r))).length;
  if(!best||length<best.length)best={from,to,length};
 }
 if(best)return {from:best.from,to:best.to};
 const w=detourPoint({x:A.x+A.width/2,y:A.y+A.height/2},{x:B.x+B.width/2,y:B.y+B.height/2});
 const facing=r=>Object.keys(SIDES).reduce((pick,name)=>{const p=point(r,name),score=(w.x-p.x)*SIDES[name][2]+(w.y-p.y)*SIDES[name][3];return score>pick.score?{name,score}:pick;},{score:-Infinity}).name;
 return {from:facing(A),to:facing(B)};
}
export function sharedSignatures(snapshot){
 const all=sharedWork(snapshot,'all'),entries=[
  ...all.decisions.map(d=>['decisions:'+d.id,{category:'decisions',run_id:d.run_id,fingerprint:JSON.stringify([d.title,d.summary,[...d.agreed_by].sort(),[...d.evidence_ids].sort()])}]),
  ...all.results.map(run=>['results:'+run.id,{category:'results',run_id:run.id,fingerprint:JSON.stringify([run.summary])}]),
  ...all.outputs.map(file=>['outputs:'+file.id,{category:'outputs',run_id:file.run_id,fingerprint:JSON.stringify([file.path,file.label,file.state,file.registered_sha256??null])}]),
 ];
 return new Map(entries);
}
export function sharedChanges(baseline,current){
 const changes=new Map();
 for(const [key,entry] of current){
  const seen=baseline.get(key);
  if(seen!==entry.fingerprint)changes.set(key,{...entry,status:seen===undefined?'new':'updated'});
 }
 return changes;
}
const inScope=(entry,scope)=>scope==='all'||entry.run_id===scope;
export function acknowledgeShared(baseline,current,category,scope){
 const next=new Map(baseline);
 for(const [key,entry] of current)if(entry.category===category&&inScope(entry,scope))next.set(key,entry.fingerprint);
 return next;
}
export function updateBadge(changes,category,scope){
 const items=[...changes.values()].filter(c=>c.category===category&&inScope(c,scope)),fresh=items.filter(c=>c.status==='new').length;
 if(!items.length)return null;
 const label=items.length===1?(fresh?'New':'Updated'):fresh===items.length?`${items.length} new`:fresh?`${items.length} changes`:`${items.length} updated`;
 return {count:items.length,label};
}
export const sharedBaseline=current=>new Map([...current].map(([key,entry])=>[key,entry.fingerprint]));
