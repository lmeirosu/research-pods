import React from 'react';

export function Memory({data}){
 const records=data.memories||[];
 if(!records.length)return null;
 return <details className="research-memory"><summary>Research memory · {records.length}</summary>
  <p>Saved positions and historical operating experience. Neither is current verification or permission to act.</p>
  {['scientific','operational'].map(kind=><section key={kind}>
   <h3>{kind==='scientific'?'Scientific positions':'Operational experience'}</h3>
   {records.filter(m=>m.kind===kind).length===0&&<p>No {kind} memory recorded.</p>}
   {records.filter(m=>m.kind===kind).map(m=>{const health=data.memory_health?.[m.id];return <article className="research-finding" key={m.id}>
    <h4>{m.statement}</h4><p><strong>Applies to:</strong> {m.context}</p>
    <p><strong>Uncertainty:</strong> {m.uncertainty}</p><p><strong>Revise when:</strong> {m.revise_when}</p>
    <p className="research-scope">{m.id} · {m.author} · {m.direction_id||'No specific question'} · recorded {new Date(m.recorded_at).toLocaleString()}</p>
    <p>Basis: {m.basis_refs.map(r=>`${r.kind} ${r.id}`).join(', ')||'No evidence reference'}</p>
    {m.missing_basis.map((gap,i)=><p key={i}>Missing basis: {gap}</p>)}
    {m.relations.map((r,i)=><p key={i}>{r.kind} {r.memory_id}: {r.reason}</p>)}
    {health?.contradicted_by?.length>0&&<p>Contradicted by {health.contradicted_by.join(', ')}; disagreement remains open.</p>}
    {health?.superseded_by?.length>0&&<p>Revised by {health.superseded_by.join(', ')}; this historical position remains visible.</p>}
    {health?.shared_with?.length>0&&<p>Shares evidence with {health.shared_with.join(', ')}; not independent corroboration.</p>}
    {health?.limitations?.map((l,i)=><p key={i}>{l}</p>)}
   </article>;})}
  </section>)}
 </details>;
}
