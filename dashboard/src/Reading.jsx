import React from 'react';

export function Reading({data}){
 const readings=data.readings||[];
 if(!readings.length)return null;
 return <details className="research-reading"><summary>Reading and research decisions · {readings.length}</summary>
  <p>What was read, what it bears on, and the decision it informed. Recorded access and consequences are attributed accounts.</p>
  {readings.map(r=><article className="research-finding" key={r.id}>
   <h3>{r.premise}</h3>
   <p><strong>{r.citation}</strong> · {r.version}</p>
   <p><strong>Reported access:</strong> {r.access.replaceAll('_',' ')}{r.locator?' · '+r.locator:''}</p>
   {r.access==='unavailable'&&<p>Access failed or was unavailable. This is not evidence against the source claim.</p>}
   <p><strong>Prior position:</strong> {r.prior_position}</p>
   {r.source_claim&&<p><strong>Source claim:</strong> {r.source_claim}</p>}
   <p><strong>Interpretation:</strong> {r.interpretation}</p>
   <p><strong>Limits:</strong> {r.limits}</p>
   <h4>{r.outcome==='change'?'Recorded change':r.outcome==='retain'?'Decision retained':'Still unresolved'}</h4>
   <p>{r.reason}</p>
   <p>Consequence: {r.consequence_ref?r.consequence_ref.kind+' '+r.consequence_ref.id:'none adopted'}{r.prior_ref?' · prior '+r.prior_ref.kind+' '+r.prior_ref.id:''}</p>
   <p className="research-scope">{r.id} · question {r.direction_id} · source {r.source_id||'not available'} · {r.author} · {new Date(r.recorded_at).toLocaleString()}</p>
   {r.supersedes&&<p>Revises reading {r.supersedes}; earlier account retained.</p>}
   {data.reading_health?.[r.id]?.superseded_by?.length>0&&<p>Later reading revision: {data.reading_health[r.id].superseded_by.join(', ')}.</p>}
   {data.reading_health?.[r.id]?.limitations?.map((l,i)=><p key={i}>{l}</p>)}
  </article>)}
 </details>;
}
