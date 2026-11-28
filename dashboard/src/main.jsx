import {Research} from './Research.jsx';
import React,{useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {ReactFlow,ReactFlowProvider,Handle,Position,BaseEdge,EdgeLabelRenderer,applyNodeChanges,useStore,useUpdateNodeInternals} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import './style.css';
import './map.css';
import {History} from './History.jsx';
import {startPolling} from './polling.js';
import {HoneycombBackground,PodBoundary,WorkHub,WorkInspector} from './SharedWork.jsx';
import {POLL_MS,REQUEST_TIMEOUT_MS,LIVE_CONTACT_MS,liveOpacity,PACKET_TRIP_S,HUB,placeAgents,pathEnd,arrowHead,podBounds,contactPath,contactSides,sharedSignatures,sharedBaseline,sharedChanges,acknowledgeShared,updateBadge,activityHint,agentOutputs,artifactURL,communicationBasis,communicationHistory,communicationKey,messageInMotion,podState,progressText,recentContacts,providerLabel,recordIndex,runtimeState,safeThreadUrl,snapshotFresh,validateSnapshot} from './model.js';

const tones=['honey','teal','lavender','sage','blue','peach'];
const reduced=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
const label=value=>String(value??'Unknown').replaceAll('_',' ');
const time=value=>Number.isFinite(Date.parse(value))?new Date(value).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit'}):'Not observed';
const countLabel=(count,singular,plural=singular+'s')=>`${count} ${count===1?singular:plural}`;
const sameView=(a,b)=>!!a&&!!b&&Math.abs(a.x-b.x)<.5&&Math.abs(a.y-b.y)<.5&&Math.abs(a.zoom-b.zoom)<1e-3;

function readToken(){
 const fragment=location.hash.slice(1),params=new URLSearchParams(fragment);
 let token=params.get('token')||(!fragment.includes('=')?fragment:'');
 try{if(token)sessionStorage.setItem('research-pods-token',token);else token=sessionStorage.getItem('research-pods-token')||'';}catch{}
 if(fragment)history.replaceState(null,'',location.pathname+location.search);
 return token;
}
function useAPI(){
 const [token]=useState(readToken);
 return useCallback(async(path,{signal,download=false}={})=>{
  if(!token)throw new Error('Open the dashboard URL printed by pod setup. Its access token is missing.');
  const controller=new AbortController(),abort=()=>controller.abort();
  signal?.addEventListener('abort',abort,{once:true});
  if(signal?.aborted)controller.abort();
  const timeout=setTimeout(abort,REQUEST_TIMEOUT_MS);
  try{
   const response=await fetch(path,{headers:{Authorization:`Bearer ${token}`},signal:controller.signal,cache:'no-store',credentials:'omit',redirect:'error'});
   if(!response.ok){let error;try{error=await response.json();}catch{}throw new Error(error?.error||error?.message||(response.status===401?'The access token is missing or expired. Reopen the dashboard URL from pod setup.':`Request failed (${response.status}).`));}
   return download?await response.blob():await response.json();
  }catch(error){if(controller.signal.aborted&&!signal?.aborted)throw new Error('The dashboard did not respond in time.');throw error;}
  finally{clearTimeout(timeout);signal?.removeEventListener('abort',abort);}
 },[token]);
}
function useSnapshot(api){
 const [state,setState]=useState({snapshot:null,connection:'connecting',error:null,receivedAt:null});
 useEffect(()=>startPolling({interval:POLL_MS,
  task:async signal=>validateSnapshot(await api('/api/snapshot',{signal})),
  onValue:snapshot=>setState({snapshot,connection:'connected',error:null,receivedAt:Date.now()}),
  onError:error=>setState(previous=>({...previous,connection:'disconnected',error:error.message})),
  onPause:()=>setState(previous=>({...previous,connection:'connecting'})),
 }),[api]);
 return state;
}
function Bee(){return <span className="bee" aria-hidden="true"><span className="bee-body"/></span>;}
function Ports(){return ['Left','Right','Top','Bottom'].flatMap(side=>[<Handle key={'s'+side} id={'s'+side} type="source" position={Position[side]} isConnectable={false}/>,<Handle key={'t'+side} id={'t'+side} type="target" position={Position[side]} isConnectable={false}/>]);}
function useOnScreen(){
 const ref=useRef(null),[seen,setSeen]=useState({page:!document.hidden,view:false});
 useEffect(()=>{
  const page=()=>setSeen(prev=>({...prev,page:!document.hidden}));
  document.addEventListener('visibilitychange',page);
  const observer=typeof IntersectionObserver==='function'?new IntersectionObserver(([entry])=>setSeen(prev=>({...prev,view:entry.isIntersecting}))):null;
  if(observer&&ref.current)observer.observe(ref.current);else setSeen(prev=>({...prev,view:true}));
  return()=>{document.removeEventListener('visibilitychange',page);observer?.disconnect();};
 },[]);
 return [ref,seen.page&&seen.view];
}
function AgentNode({data,selected}){
 const agent=data.value,state=data.available?runtimeState(agent):'unknown',hint=data.hint,[ref,onScreen]=useOnScreen();
 return <div ref={ref} className={`bee-node ${data.tone}${selected?' selected':''}${state==='active'?' is-live':''}${state==='active'&&onScreen?' is-moving':''}${data.message?' message-'+data.message:''}`} data-agent={agent.id} style={{'--bee-phase':data.phase+'s'}}>
  <Ports/><div className="bee-header"><div className="avatar"><Bee/></div><div><div className="bee-name">{agent.name||agent.id}</div><div className="bee-id">{agent.id}</div></div></div>
  <div className={`bee-status ${state}`}><i aria-hidden="true"/>{state==='active'?'Runtime active':state==='idle'?'Runtime idle':state==='systemError'?'Runtime error':state==='ended'?'Session ended':'Runtime unknown'}</div>
  {data.message&&<span className="message-signal">{data.message==='out'?'Message out':'Message in'}</span>}<div className="activity-hint"><div className="hint-meta"><span>{hint.label}</span><time dateTime={hint.at||undefined}>{hint.at?time(hint.at):'Time unknown'}</time></div><div className="bee-task" title={hint.text}>{hint.text}</div>{hint.run_id&&<div className="bee-scope">{hint.run_id}{agent.reported?.state?' · '+label(agent.reported.state):''}</div>}</div>
 </div>;
}
function ContactEdge(props){
 const [path,x,y]=contactPath(props),{event,age,pulse,fromName,toName}=props.data,reported=communicationBasis(event)==='reported';
 const moving=messageInMotion(event,age),color=reported?'var(--contact-reported)':'var(--contact-observed)',emphasis=props.selected||pulse;
 const opacity=liveOpacity(age),end=pathEnd(path);
 return <><g className={`contact ${reported?'reported':'observed'}${moving?' moving':''}`} data-from={event.from_agent_id} data-to={event.to_agent_id} style={{opacity}}>
  <BaseEdge path={path} interactionWidth={24} style={{stroke:color,strokeWidth:emphasis?2.5:1.7,strokeDasharray:reported?'5 6':undefined}}/>
  {end&&<path className="contact-arrow" d={arrowHead(end,emphasis?14:12,emphasis?8:7)} fill={color} data-tip-x={end.x} data-tip-y={end.y} pointerEvents="none"/>}
 </g>
 {(props.selected||pulse)&&<EdgeLabelRenderer><div className={`edge-label ${reported?'reported':'exchange'}`} style={{transform:`translate(-50%,-50%) translate(${x}px,${y}px)`}}>{fromName} → {toName} · {reported?'Reported handoff':'Local receipt'} · {Math.floor(age/1000)}s ago</div></EdgeLabelRenderer>}
 {moving&&!reduced()&&<Packet key={communicationKey(event)} event={event} color={color} reported={reported} path={path}/>}</>;
}
function Packet({event,color,reported,path}){
 const motion=useRef(null),[started,setStarted]=useState(false);
 useEffect(()=>{const frame=requestAnimationFrame(()=>{motion.current?.beginElement?.();setStarted(true);});return()=>cancelAnimationFrame(frame);},[]);
 return <g className="message-particle" data-from={event.from_agent_id} data-to={event.to_agent_id} visibility={started?undefined:'hidden'} pointerEvents="none" aria-hidden="true">
  <circle r="10" fill={reported?'var(--contact-reported)':'var(--honey)'} opacity=".2"/>
  <circle r="5" className="packet-dot" fill={reported?'var(--paper)':'var(--honey)'} stroke={color} strokeWidth="2"/>
  <animateMotion ref={motion} begin="indefinite" dur={`${PACKET_TRIP_S}s`} repeatCount="indefinite" path={path}/>
 </g>;
}
const nodeTypes={agent:AgentNode,pod:PodBoundary,hub:WorkHub},edgeTypes={contact:ContactEdge};

function AgentGraph({snapshot,scope,selected,onSelect,available,now,shared}){
 const [nodes,setNodes]=useState([]),[flash,setFlash]=useState(new Set()),[instance,setInstance]=useState(null);
 const updateNodeInternals=useUpdateNodeInternals();
 const nodeRoster=JSON.stringify(nodes.filter(node=>node.type==='agent').map(node=>node.id));
 useEffect(()=>{const ids=JSON.parse(nodeRoster);if(ids.length)updateNodeInternals(ids);},[nodeRoster,updateNodeInternals]);
 const positions=useRef(new Map()),colors=useRef(new Map()),seenEvents=useRef(null),firstFit=useRef(''),roster=useRef('');
 const contacts=useMemo(()=>recentContacts(snapshot,now,available),[snapshot,now,available]);
 const communicationObserver=snapshot.communication_observer;
 useEffect(()=>{
  const signature=JSON.stringify(snapshot.agents.map(a=>a.id).sort());
  if(roster.current!==signature){roster.current=signature;positions.current=placeAgents(snapshot.agents.map(a=>'agent:'+a.id),positions.current);}
  const agents=snapshot.agents.map((agent,index)=>{
   const id='agent:'+agent.id;
   if(!colors.current.has(id))colors.current.set(id,tones[colors.current.size%tones.length]);
   const message=available&&communicationHistory(snapshot).find(e=>flash.has(communicationKey(e))&&(e.from_agent_id===agent.id||e.to_agent_id===agent.id));
   return {id,type:'agent',position:positions.current.get(id),zIndex:2,selected:selected===id,ariaLabel:agent.name||agent.id,data:{value:agent,tone:colors.current.get(id),phase:-index*.73,available,message:message?(message.from_agent_id===agent.id?'out':'in'):null,hint:activityHint(agent,snapshot.activities,snapshot.runs)}};
  });
  const bounds=podBounds(positions.current);
  setNodes(previous=>{
   const measured=new Map(previous.map(node=>[node.id,node]));
   return (agents.length?[
   {id:'pod-boundary',type:'pod',position:{x:bounds.x,y:bounds.y},zIndex:-2,draggable:false,selectable:false,focusable:false,style:{pointerEvents:'none'},data:{...bounds,count:agents.length}},
   {id:'shared-work',type:'hub',position:{x:-HUB.width/2,y:-HUB.height/2},zIndex:3,draggable:false,selectable:false,focusable:false,data:{snapshot,scope,selected,...shared}},
   ...agents,
  ]:[]).map(node=>({...measured.get(node.id),...node}));
  });
 },[snapshot,scope,selected,available,flash,onSelect,shared]);
 useEffect(()=>{
  const history=communicationHistory(snapshot);
  if(seenEvents.current===null){seenEvents.current=new Set(history.map(communicationKey));return;}
  const next=new Set();
  for(const event of history){
   const age=Date.now()-Date.parse(event.at);
   if(available&&!seenEvents.current.has(communicationKey(event))&&age>=0&&age<=5000)next.add(communicationKey(event));
   seenEvents.current.add(communicationKey(event));
  }
  if(!available){setFlash(new Set());return;}
  if(next.size){setFlash(next);const timer=setTimeout(()=>setFlash(new Set()),1600);return()=>clearTimeout(timer);}
 },[snapshot.communications,available]);
 const width=useStore(s=>s.width),height=useStore(s=>s.height),pane=useRef(null),fitted=useRef(null);
 const fit=useCallback(duration=>instance?.fitView({padding:.1,minZoom:.12,maxZoom:1,duration}).then(()=>{fitted.current=instance.getViewport();}),[instance]);
 useEffect(()=>{if(instance&&nodes.length&&firstFit.current!==roster.current){firstFit.current=roster.current;const timer=setTimeout(()=>fit(0),120);return()=>clearTimeout(timer);}},[instance,nodes.length,fit]);
 useEffect(()=>{
  const previous=pane.current;
  if(!instance||!width||!height)return;
  pane.current={width,height};
  if(!previous||(previous.width===width&&previous.height===height))return;
  const view=instance.getViewport();
  if(!fitted.current||sameView(view,fitted.current))fit(0);
  else instance.setViewport({x:view.x+(width-previous.width)/2,y:view.y+(height-previous.height)/2,zoom:view.zoom});
 },[instance,width,height,fit]);
 const onNodesChange=useCallback(changes=>setNodes(previous=>{const next=applyNodeChanges(changes,previous);for(const node of next)if(node.type==='agent')positions.current.set(node.id,node.position);const bounds=podBounds(positions.current);return next.map(node=>node.type==='pod'?{...node,position:{x:bounds.x,y:bounds.y},data:{...node.data,...bounds}}:node);}),[]);
 const edges=useMemo(()=>{
  const byId=new Map(nodes.map(node=>[node.id,node]));
  return contacts.flatMap(contact=>{
   const event=contact.latest,source='agent:'+event.from_agent_id,target='agent:'+event.to_agent_id,a=byId.get(source),b=byId.get(target);
   if(!a||!b)return [];
   const {from,to}=contactSides({...a.position,...a.measured},{...b.position,...b.measured},nodes.filter(node=>node.type==='agent'&&node!==a&&node!==b).map(node=>({...node.position,...node.measured})));
   const fromName=a.data.value.name||event.from_agent_id,toName=b.data.value.name||event.to_agent_id;
   return [{id:contact.id,source,target,sourceHandle:'s'+from,targetHandle:'t'+to,type:'contact',selected:selected==='communication:'+communicationKey(event),ariaLabel:`Latest contact: ${fromName} to ${toName}`,data:{event,age:contact.age,pulse:flash.has(communicationKey(event)),fromName,toName}}];
  });
 },[nodes,contacts,selected,flash]);
 const observerLabel=!available?'Communication observation paused':communicationObserver?.state==='available'?'Communication metadata available':communicationObserver?.state==='partial'?'Partial communication coverage':'Communication observation unavailable';
 return <section className="canvas-area" aria-label="Agent collaboration map">
  <div className="canvas-top"><div className="live-label">Live collaboration <small>All agents · messages from the last {LIVE_CONTACT_MS/1000} seconds</small></div><div className="canvas-controls"><button onClick={()=>fit(reduced()?0:250)}>Center</button><button aria-label="Zoom out" onClick={()=>instance?.zoomOut({duration:reduced()?0:150})}>−</button><button aria-label="Zoom in" onClick={()=>instance?.zoomIn({duration:reduced()?0:150})}>+</button></div></div>
  <div className="graph" onKeyDown={event=>{if(!['Enter',' '].includes(event.key)||event.target.closest('button'))return;const element=event.target.closest('.react-flow__node,.react-flow__edge');if(element){event.preventDefault();const edge=edges.find(item=>item.id===element.dataset.id);onSelect(edge?'communication:'+communicationKey(edge.data.event):element.dataset.id);}}}>
   <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes} onNodesChange={onNodesChange} onNodeClick={(_,node)=>{if(node.type==='agent')onSelect(node.id);}} onEdgeClick={(_,edge)=>onSelect('communication:'+communicationKey(edge.data.event))} onPaneClick={()=>onSelect(null)} onInit={setInstance} nodesConnectable={false} edgesReconnectable={false} deleteKeyCode={null} selectionKeyCode={null} zoomOnScroll={false} zoomOnDoubleClick={false} preventScrolling={false} minZoom={.12} maxZoom={1.8} colorMode="system" aria-label="Agents and recent communication"><HoneycombBackground/></ReactFlow>
   {!nodes.length&&<div className="graph-empty"><div className="avatar"><Bee/></div><h3>The pod is being set up</h3><p>Registered agents will appear here as the team takes shape.</p></div>}
   {nodes.length>0&&!edges.length&&<p className="contact-empty">{available&&communicationObserver?.state==='available'?'No recent contacts recorded':'No recent verified contacts to display'}</p>}
  </div>
  <div className="graph-foot"><div className="key"><span><i className="line exchange"/>Local receipt</span><span><i className="line reported"/>Reported handoff</span></div><span>Arrow points from sender to recipient · a dot travels for 8 s after a recorded message, then the line fades · select a line to inspect</span></div>
  <div className="communication-coverage">{observerLabel}<span>{countLabel(snapshot.agents.length,'agent')}</span></div>
 </section>;
}

function Fields({values}){return <dl className="fields">{values.filter(([,value])=>value!==undefined&&value!==null&&value!=='').map(([name,value])=><div key={name}><dt>{name}</dt><dd>{typeof value==='object'?JSON.stringify(value):String(value)}</dd></div>)}</dl>;}
function CommunicationInspector({snapshot,event,onClose,onSelect,now}){
 const agents=new Map(snapshot.agents.map(agent=>[agent.id,agent.name||agent.id]));
 const basis=communicationBasis(event),age=now-Date.parse(event.at),recent=age>=0&&age<LIVE_CONTACT_MS;
 const related=communicationHistory(snapshot).filter(item=>[event.from_agent_id,event.to_agent_id].includes(item.from_agent_id)&&[event.from_agent_id,event.to_agent_id].includes(item.to_agent_id)).slice(0,12);
 const heading=`${agents.get(event.from_agent_id)||event.from_agent_id} → ${agents.get(event.to_agent_id)||event.to_agent_id}`;
 return <aside className="inspector" aria-label="Selected record"><div className="inspector-head"><div><div className="eyebrow">Recorded contact</div><h3>{heading}</h3></div><button className="text-button" onClick={onClose}>Close</button></div>
  <p className="detail-copy">{basis==='observed'?'A message was recorded in local runtime history. This does not establish readback, understanding or agreement.':'An agent explicitly reported this handoff. Receipt, understanding and agreement are not verified.'}</p>
  <Fields values={[
   ['Evidence',basis==='observed'?'Observed local receipt':'Reported handoff'],['Kind',label(event.kind)],['Timestamp',event.at],['Source',event.source],['Evidence basis',event.evidence_basis],['Run',event.run_id||'Not attributed to a run'],['Live map',age<0?'Future timestamp; excluded':recent?`Shown for ${LIVE_CONTACT_MS/1000} s after the recorded time`:'No longer on the live map; retained as history'],['Event ID',event.id],
  ]}/>
  <div className="contact-history"><h4>Contacts between these agents</h4><p className="detail-copy">The map shows the latest direction. Earlier directions remain here.</p>{related.map(item=><button key={communicationKey(item)} aria-pressed={communicationKey(item)===communicationKey(event)} onClick={()=>onSelect('communication:'+communicationKey(item))}><span>{agents.get(item.from_agent_id)} → {agents.get(item.to_agent_id)}</span><small>{time(item.at)} · {communicationBasis(item)==='observed'?'Local receipt':'Reported handoff'}</small></button>)}</div>
 </aside>;
}
function Inspector({snapshot,selected,onClose,onRun,onSelect,observationAvailable,now,api}){
 const [tab,setTab]=useState('Overview');
 useEffect(()=>setTab(selected?.startsWith('agent:')?'History':'Overview'),[selected]);
 const communication=selected?.startsWith('communication:')?communicationHistory(snapshot).find(event=>communicationKey(event)===selected.slice(14)):null;
 if(communication)return <CommunicationInspector snapshot={snapshot} event={communication} onClose={onClose} onSelect={onSelect} now={now}/>;
 const index=recordIndex(snapshot);let record=index.get(selected),link;
 if(selected?.startsWith('link:')){link=snapshot.links.find(item=>item.id===selected.slice(5));if(link)record={kind:'link',value:link};}
 if(!record)return null;
 const {kind,value}=record,agent=kind==='agent',files=snapshot.artifacts.filter(file=>kind==='activity'?file.activity_id===value.id:kind==='run'?file.run_id===value.id:agent?agentOutputs(value,[file]).length>0:false);
 let fields=[];
 if(agent)fields=[['Runtime observation',observationAvailable?runtimeState(value):'unknown'],['Last recorded runtime',observationAvailable?undefined:value.runtime?.state],['Runtime observed at',value.runtime?.observed_at],['Runtime source',value.runtime?.source],['Runtime freshness',value.runtime?.freshness],['Reported work',value.reported?.state],['Activity updated at',activityHint(value,snapshot.activities,snapshot.runs).at],['Run',value.reported?.run_id],['Runtime provider',providerLabel(value)],['Host / thread',value.thread_id?`${value.host_id} / ${value.thread_id}`:'Not registered']];
 else if(kind==='link')fields=[['From',index.get(value.source)?.value.name||index.get(value.source)?.value.title||value.source],['To',index.get(value.target)?.value.name||index.get(value.target)?.value.title||value.target],['Run',value.run_id],['Recorded at',value.updated_at]];
 else fields=[['State',value.state],['Run',value.run_id||value.id],['Owner',value.owner],['Progress',progressText(value.progress)],['Updated',value.updated_at],['Decision',value.decision]];
 const thread=agent?safeThreadUrl(value):null;
 const relationships=snapshot.links.filter(item=>item.source===selected||item.target===selected);
 const endpoint=id=>{const record=index.get(id)?.value;return record?.name||record?.title||record?.label||id;};
 return <aside className="inspector" aria-label="Selected record"><div className="inspector-head"><div>{agent&&<div className="avatar"><Bee/></div>}<div className="eyebrow">{label(kind)}</div><h3>{value.name||value.title||value.label||value.id}</h3></div><button className="text-button" onClick={onClose}>Close</button></div>
  <div className="tabs" role="tablist" aria-label="Record details">{(agent?['History','Overview','Outputs']:['Overview','Outputs']).map(name=><button key={name} role="tab" id={'record-'+name} aria-selected={tab===name} aria-controls="record-panel" onClick={()=>setTab(name)}>{name}</button>)}</div>
  <div id="record-panel" role="tabpanel" aria-labelledby={'record-'+tab}>{tab==='History'?<History key={value.id} snapshot={snapshot} api={api} agentId={value.id} onSelect={onSelect}/>:tab==='Overview'?<><p className="detail-copy">{(agent?activityHint(value,snapshot.activities,snapshot.runs).text:null)||value.summary||value.role||(kind==='link'?'Delivery and scientific acceptance are separate.':'No summary recorded.')}</p><Fields values={fields}/><div className="detail-actions">{agent&&value.reported?.activity_id&&<button onClick={()=>{if(value.reported.run_id)onRun(value.reported.run_id);onSelect('activity:'+value.reported.activity_id);}}>Inspect assigned work</button>}{thread&&<a href={thread}>Open Codex chat</a>}</div>{relationships.length>0&&<details className="recorded-relationships"><summary>Saved relationships · {relationships.length}</summary>{relationships.map(item=><button key={item.id} onClick={()=>onSelect('link:'+item.id)}><span>{endpoint(item.source)} → {endpoint(item.target)}</span><small>{item.label||label(item.kind)} · {time(item.updated_at)}</small></button>)}</details>}</>:files.length?files.map(file=><div className="artifact-reference" key={file.id}>{file.label||file.path}<span>{file.path} · {label(file.state)}</span></div>):<p className="detail-copy">No outputs registered for this record.</p>}</div>
 </aside>;
}

function OutputPreview({artifact,api,onClose}){
 const [preview,setPreview]=useState(null),[error,setError]=useState(null),[downloading,setDownloading]=useState(false);
 useEffect(()=>{const controller=new AbortController();setPreview(null);setError(null);api(artifactURL(artifact.id),{signal:controller.signal}).then(setPreview).catch(error=>{if(!controller.signal.aborted)setError(error.message);});return()=>controller.abort();},[artifact.id,artifact.sha256,artifact.updated_at,api]);
 const download=async()=>{setDownloading(true);try{const blob=await api(artifactURL(artifact.id,true),{download:true}),url=URL.createObjectURL(blob),anchor=document.createElement('a');anchor.href=url;anchor.download=artifact.path?.split(/[\\/]/).pop()||artifact.id;anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(error){setError(error.message);}finally{setDownloading(false);}};
 return <div className="output-preview" aria-live="polite"><div className="output-preview-head"><strong>{artifact.label||artifact.path}</strong><div><button onClick={download} disabled={downloading||artifact.state==='missing'}>{downloading?'Downloading…':'Download'}</button><button className="text-button" onClick={onClose}>Close preview</button></div></div><p className="output-path">{artifact.path}</p>
  {artifact.state==='changed'&&<p className="warning">This file changed after it was registered. Inspect its current contents and recorded provenance.</p>}
  {error?<p className="error" role="alert">{error}</p>:preview?<><pre aria-label="Output preview">{typeof preview.text==='string'?preview.text:'No text preview available.'}</pre>{preview.truncated&&<p className="small">Preview truncated. Download the full registered output.</p>}</>:<p className="detail-copy">Loading output…</p>}
  {preview?.sha256&&<p className="digest">SHA-256 {preview.sha256}</p>}
 </div>;
}
function Results({snapshot,scope,onRun,onSelect,api,outputId,setOutputId}){
 const run=snapshot.runs.find(item=>item.id===scope),activities=snapshot.activities.filter(item=>item.run_id===scope),files=snapshot.artifacts.filter(item=>item.run_id===scope),output=files.find(item=>item.id===outputId);
 if(!run)return <section className="results" aria-label="Results and outputs"><div className="results-head"><h3>Results & outputs</h3><span>{snapshot.runs.length} runs</span></div>{snapshot.runs.length?<div className="run-results-list">{snapshot.runs.map(item=><button key={item.id} onClick={()=>onRun(item.id)}><span><strong>{item.title||item.id}</strong><small>{item.id} · {label(item.state)}</small></span><span>{snapshot.artifacts.filter(file=>file.run_id===item.id).length} outputs →</span></button>)}</div>:<p className="detail-copy">No runs have been registered. Each run’s activities, findings and outputs will be kept separately.</p>}</section>;
 return <section className="results" aria-label="Results and outputs"><div className="results-head"><h3>Results & outputs</h3><span>{run.id} · {run.title}</span></div><div className="results-grid"><div><h4>{run.title||run.id}</h4><p className="result-copy">{run.summary||'No result summary recorded yet.'}</p>{run.decision&&<p className="decision"><strong>Run conclusion:</strong> {run.decision}</p>}<div className="run-facts"><span>{label(run.state)}</span><span>{countLabel(activities.length,'activity','activities')}</span><span>{countLabel(files.length,'output')}</span>{progressText(run.progress)&&<span>{progressText(run.progress)}</span>}</div><details className="activities"><summary>Activities in {run.id}</summary>{activities.length?<ol>{activities.map(item=><li key={item.id}><button onClick={()=>onSelect('activity:'+item.id)}>{item.title||item.id}</button><span>{label(item.state)}</span></li>)}</ol>:<p>No activities recorded.</p>}</details></div>
  <div className="output-list" aria-label={'Outputs for '+run.id}>{files.length?files.map(file=><button key={file.id} className="output-button" aria-pressed={output?.id===file.id} disabled={file.state==='missing'} onClick={()=>setOutputId(output?.id===file.id?null:file.id)}><span>{file.label||file.path||file.id}<small>{file.path}</small></span><small>{label(file.state)}</small></button>):<p className="detail-copy">No outputs registered for this run.</p>}</div></div>{output&&<OutputPreview artifact={output} api={api} onClose={()=>setOutputId(null)}/>}</section>;
}

const SHARED=['decisions','results','outputs'];
function useSharedUpdates(snapshot,available,scope,selected,setSelected){
 const [state,setState]=useState({pod:null,baseline:null,observed:null}),[shown,setShown]=useState(new Map()),[pulse,setPulse]=useState(new Set());
 const signaled=useRef(new Map()),timer=useRef(),opened=useRef(null),latest=useRef({});
 useEffect(()=>{if(snapshot)setState(prev=>{
  if(prev.pod!==snapshot.pod.id){const current=sharedSignatures(snapshot);signaled.current=new Map();return {pod:snapshot.pod.id,baseline:sharedBaseline(current),observed:current};}
  return available?{...prev,observed:sharedSignatures(snapshot)}:prev;
 });},[snapshot,available]);
 const changes=useMemo(()=>state.baseline?sharedChanges(state.baseline,state.observed):new Map(),[state]);
 latest.current={changes,scope};
 useEffect(()=>{
  const fresh=new Set();
  for(const [key,change] of changes)if(signaled.current.get(key)!==change.fingerprint){signaled.current.set(key,change.fingerprint);if(scope==='all'||change.run_id===scope)fresh.add(change.category);}
  if(fresh.size){setPulse(fresh);clearTimeout(timer.current);timer.current=setTimeout(()=>setPulse(new Set()),1300);}
 },[changes]);
 useEffect(()=>()=>clearTimeout(timer.current),[]);
 const acknowledge=useCallback((category,within)=>setState(prev=>prev.baseline?{...prev,baseline:acknowledgeShared(prev.baseline,prev.observed,category,within)}:prev),[]);
 const visible=(change,category,within)=>change.category===category&&(within==='all'||change.run_id===within);
 const onOpen=useCallback(category=>{
  const {changes,scope}=latest.current,previous=opened.current;
  if(previous&&previous.category!==category)acknowledge(previous.category,previous.scope);
  setSelected('hub:'+category);
  if(!SHARED.includes(category)){opened.current=null;setShown(new Map());return;}
  setShown(prev=>{const next=new Map(previous?.category===category?prev:[]);for(const [key,change] of changes)if(visible(change,category,scope))next.set(key,change.status);return next;});
  opened.current={category,scope};acknowledge(category,scope);
 },[acknowledge,setSelected]);
 useEffect(()=>{const previous=opened.current;if(previous&&selected!=='hub:'+previous.category){acknowledge(previous.category,previous.scope);opened.current=null;setShown(new Map());}},[selected,acknowledge]);
 const updates=useMemo(()=>Object.fromEntries(SHARED.map(category=>[category,updateBadge(changes,category,scope)])),[changes,scope]);
 const category=selected?.startsWith('hub:')?selected.slice(4):null;
 const marks=useMemo(()=>{const next=new Map(shown);for(const [key,change] of changes)if(visible(change,category,scope))next.set(key,change.status);return next;},[shown,changes,category,scope]);
 const shared=useMemo(()=>({updates,pulse,onOpen}),[updates,pulse,onOpen]);
 return {shared,marks};
}
function App(){
 const api=useAPI(),{snapshot,connection,error,receivedAt}=useSnapshot(api),[scope,setScope]=useState('all'),[selected,setSelected]=useState(null),[showHistory,setShowHistory]=useState(false),[showResults,setShowResults]=useState(false),[outputId,setOutputId]=useState(null),[now,setNow]=useState(Date.now()),initialRun=useRef(false);
 useEffect(()=>startPolling({interval:1000,task:()=>Date.now(),onValue:setNow}),[]);
 useEffect(()=>{if(snapshot?.runs.length&&!initialRun.current){initialRun.current=true;setScope((snapshot.runs.find(run=>run.state==='running')||snapshot.runs[0]).id);}if(snapshot&&scope!=='all'&&!snapshot.runs.some(run=>run.id===scope)){setScope('all');setSelected(null);}},[snapshot,scope]);
 const chooseRun=id=>{setScope(id);setSelected(null);setOutputId(null);};
 const openOutput=file=>{setScope(file.run_id);setSelected(null);setShowResults(true);setOutputId(file.id);};
 useEffect(()=>{if(outputId&&showResults)document.querySelector('.results')?.scrollIntoView({behavior:reduced()?'instant':'smooth',block:'start'});},[outputId,showResults]);
 const observationAvailable=connection==='connected'&&snapshotFresh(snapshot,now);
 const {shared,marks}=useSharedUpdates(snapshot,observationAvailable,scope,selected,setSelected);
 const state=podState(snapshot,connection,now);
 const history=useMemo(()=>snapshot?[
  ...snapshot.events.map((event,index)=>({...event,key:'record-'+(event.seq??index)})),
  ...communicationHistory(snapshot).map(event=>({...event,key:'communication-'+communicationKey(event),communicationId:communicationKey(event),summary:`${snapshot.agents.find(agent=>agent.id===event.from_agent_id)?.name||event.from_agent_id} → ${snapshot.agents.find(agent=>agent.id===event.to_agent_id)?.name||event.to_agent_id} · ${communicationBasis(event)==='observed'?'local receipt':'reported handoff'}`})),
 ].sort((a,b)=>Date.parse(b.at)-Date.parse(a.at)):[],[snapshot]);
 const latest=history[0];
 const issues=[...(snapshot?.issues||[]),...(snapshot?.observer?.message?[snapshot.observer.message]:[]),...(snapshot?.communication_observer?.diagnostics||[])];
 return <div className="dashboard"><header className="topbar"><div className="mark" aria-hidden="true"><i/><i/><i/></div><span className="brand">Research Pods</span><span className="crumb">/ {snapshot?.pod.name||snapshot?.pod.id||'Local pod'}</span><span className={`pod-status ${state.state}`} role="status" aria-label="Pod status"><i aria-hidden="true"/>{state.label}</span><span className="local-tag">Local observer</span></header>
  {error&&<div className="connection-error" role="alert"><strong>Activity cannot currently be verified.</strong> {error} {receivedAt&&<span>Last successful update: {new Date(receivedAt).toLocaleTimeString()}.</span>}</div>}
  <section className="question"><div className="eyebrow">Research pod{snapshot?.pod.framework_version?' · '+snapshot.pod.framework_version:''}</div><h1>{snapshot?.pod.question||snapshot?.pod.name||'Setting up the research environment'}</h1><p>Agents, experiments, evidence and decisions in one place.</p></section>
  {snapshot?<><nav className="run-bar" aria-label="Runs in this pod"><button className="all-runs" aria-pressed={scope==='all'} onClick={()=>chooseRun('all')}>All runs <small>{snapshot.runs.length}</small></button>{snapshot.runs.map(run=><button key={run.id} className="run-choice" aria-pressed={scope===run.id} onClick={()=>chooseRun(run.id)}><span className="run-choice-top">{run.id}<small>{label(run.state)}</small></span><span className="run-choice-title">{run.title||run.id}</span></button>)}</nav>
  <Research api={api} onArtifact={id=>{const file=snapshot.artifacts.find(f=>f.id===id);if(file)openOutput(file);}}/><main className="main"><AgentGraph snapshot={snapshot} scope={scope} selected={selected} onSelect={setSelected} available={observationAvailable} now={now} shared={shared}/>{selected?.startsWith('hub:')?<WorkInspector snapshot={snapshot} scope={scope} section={selected.slice(4)} onClose={()=>setSelected(null)} onSelect={setSelected} onOutput={openOutput} marks={marks}/>:<Inspector api={api} now={now} observationAvailable={observationAvailable} snapshot={snapshot} selected={selected} onClose={()=>setSelected(null)} onRun={setScope} onSelect={setSelected}/>}</main>
  <details className="bottom-disclosure" data-section="history" open={showHistory} onToggle={event=>setShowHistory(event.currentTarget.open)}><summary><strong>Event history</strong><small>{latest?.summary||'Waiting for recorded activity'}</small></summary>{showHistory&&<History snapshot={snapshot} api={api} onSelect={setSelected}/>}</details>
  <details className="bottom-disclosure" data-section="results" open={showResults} onToggle={event=>setShowResults(event.currentTarget.open)}><summary><strong>Results &amp; outputs</strong><small>{scope==='all'?`${snapshot.runs.length} runs`:scope}</small></summary>{showResults&&<Results outputId={outputId} setOutputId={setOutputId} snapshot={snapshot} scope={scope} onRun={chooseRun} onSelect={setSelected} api={api}/>}</details>
  <footer className="observation"><span>Updated {time(snapshot.generated_at)}</span><span>Runtime observation, reported work and scientific acceptance are separate.</span>{issues.length>0&&<details><summary>{issues.length} observation notes</summary><ul>{issues.map((issue,index)=><li key={index}>{typeof issue==='string'?issue:issue.message||JSON.stringify(issue)}</li>)}</ul></details>}</footer></>:<div className="loading-state"><div className="avatar"><Bee/></div><h2>{connection==='connecting'?'Connecting to the pod…':'Waiting for a valid connection'}</h2><p>The dashboard will show recorded work as soon as the local observer responds.</p></div>}
 </div>;
}
createRoot(document.getElementById('root')).render(<ReactFlowProvider><App/></ReactFlowProvider>);
