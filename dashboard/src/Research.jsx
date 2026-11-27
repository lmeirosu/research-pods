import React,{useEffect,useState} from 'react';
import {startPolling} from './polling.js';
import {Reading} from './Reading.jsx';
import {Memory} from './Memory.jsx';
import {Audits} from './Audits.jsx';
import {Lineage} from './Lineage.jsx';

export function Research({api,onArtifact}){
 const [data,setData]=useState(null),[error,setError]=useState(null);
 useEffect(()=>startPolling({interval:5000,task:signal=>api('/api/research',{signal}),onValue:value=>{setData(value);setError(null);},onError:err=>setError(err.message)}),[api]);
 if(!data&&!error)return null;
 if(!data?.current&&!data?.memories?.length&&!error)return null;
 const current=data?.current,choice=data?.choice;
 return <section className="research" aria-label={current?"Research direction":"Research records"}>
  {error&&<p role="alert">Research record unavailable: {error}. Any retained view may be stale.</p>}
  {current&&<><div className="research-heading"><h2>{current.question}</h2><span>Recorded direction · {current.id}</span></div><p>{current.aim}</p>
  <p className="research-scope">Proposed by {current.author} · {new Date(current.recorded_at).toLocaleString()}</p>
  {current.note&&<p>{current.note}</p>}
  <p className="research-trigger"><strong>Why reconsider:</strong> {current.trigger}</p>
  {choice?<div className="research-choice"><h3>Chosen next step: {current.options.find(o=>o.id===choice.option_id)?.proposal}</h3><p>{choice.reason}</p><p><strong>Unresolved objection:</strong> {choice.dissent}</p><p><strong>Scope ({current.options.find(o=>o.id===choice.option_id)?.kind}):</strong> {current.options.find(o=>o.id===choice.option_id)?.scope}</p><p className="research-scope">Selected by {choice.author} · {new Date(choice.recorded_at).toLocaleString()}</p></div>:<p className="research-pending">Alternatives are open. No next step has been selected.</p>}
  <details><summary>Compare {current.options.length} research paths</summary><div className="research-options">{current.options.map(o=><article key={o.id}><h3>{o.proposal}</h3><dl><dt>Strongest rival</dt><dd>{o.rival}</dd><dt>Separating observation</dt><dd>{o.observation}</dd><dt>If favorable</dt><dd>{o.favorable}</dd><dt>If adverse</dt><dd>{o.adverse}</dd><dt>If ambiguous</dt><dd>{o.ambiguous}</dd><dt>Scope</dt><dd>{o.scope}</dd></dl></article>)}</div></details>
  </>}
  {data&&<>
  <Lineage data={data} onArtifact={onArtifact}/>
  <Audits data={data}/>
  <Memory data={data}/>
  <Reading data={data}/>
  <p className="research-scope">Research judgments recorded by sessions. Selection does not start a run or establish a finding.</p></>}
 </section>;
}
