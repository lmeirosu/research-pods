import React,{useEffect,useRef,useState} from 'react';
import {historyItems} from './model.js';

const when=at=>Number.isFinite(Date.parse(at))?new Date(at).toLocaleString([], {month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'}):'Time unknown';
export function History({snapshot,api,agentId,onSelect}){
 const [page,setPage]=useState({events:[],total:0,next_before:null}),[error,setError]=useState(null),[busy,setBusy]=useState(false);
 const generation=useRef(0),olderRequest=useRef(null);
 useEffect(()=>{generation.current++;setPage({events:[],total:0,next_before:null});setError(null);setBusy(false);return()=>{generation.current++;olderRequest.current?.abort();};},[agentId]);
 useEffect(()=>{
  let controller,retry;
  function refresh(){
   clearTimeout(retry);
   controller?.abort();
   if(document.hidden)return;
   controller=new AbortController();const signal=controller.signal,query=agentId?'?agent_id='+encodeURIComponent(agentId):'';
   api('/api/events'+query,{signal}).then(next=>{if(signal.aborted)return;setError(null);setPage(previous=>{
   const events=[...new Map([...previous.events,...next.events].map(e=>[e.seq,e])).values()].sort((a,b)=>b.seq-a.seq);
   const overlaps=previous.events.some(old=>next.events.some(e=>old.seq===e.seq));
   return overlaps?{...next,events,next_before:previous.events.length?previous.next_before:next.next_before}:next;
   });}).catch(e=>{if(!signal.aborted){setError(e.message);retry=setTimeout(refresh,5000);}});
  }
  refresh();document.addEventListener('visibilitychange',refresh);
  return()=>{clearTimeout(retry);controller?.abort();document.removeEventListener('visibilitychange',refresh);};
 },[api,agentId,snapshot.history_revision??snapshot.revision]);
 async function more(){
  const current=generation.current,controller=new AbortController();olderRequest.current=controller;setBusy(true);
  const query=new URLSearchParams({before:page.next_before});if(agentId)query.set('agent_id',agentId);
  try{const next=await api('/api/events?'+query,{signal:controller.signal});if(current===generation.current){setPage(previous=>({...next,events:[...new Map([...previous.events,...next.events].map(e=>[e.seq,e])).values()]}));setError(null);}}
  catch(e){if(!controller.signal.aborted)setError(e.message);}finally{if(current===generation.current)setBusy(false);}
 }
 const items=historyItems(snapshot,page.events,agentId);
 return <section className="history-panel" aria-label={agentId?'Agent activity history':'Pod event history'}>
  <div className="history-heading"><h3>{agentId?'Activity history':'Event history'}</h3><span>{page.total} saved events</span></div>
  <p className="history-note">Saved work updates{agentId?' for this agent':' across all runs'}, newest first. Local message receipts cover the observer’s recent window; they are not a complete conversation archive.</p>
  {error&&<p className="error" role="alert">History could not update: {error}</p>}
  <ol className="history">{items.map(event=><li key={event.key}><time dateTime={event.at}>{when(event.at)}</time><div>{event.communicationId?<button onClick={()=>onSelect('communication:'+event.communicationId)}>{event.summary}</button>:<span>{event.summary||event.kind}</span>}<small>{event.kind}{event.agent_id?' · '+(snapshot.agents.find(a=>a.id===event.agent_id)?.name||event.agent_id):''}{event.run_id?' · '+event.run_id:''}</small></div></li>)}</ol>
  {!items.length&&!error&&<p className="detail-copy">No recorded events yet.</p>}
  {page.next_before&&<button className="history-more" disabled={busy} onClick={more}>{busy?'Loading…':'Load earlier events'}</button>}
 </section>;
}
