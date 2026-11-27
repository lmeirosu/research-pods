import React from 'react';

export function Lineage({data,onArtifact}){
 const sources=data.sources||[],findings=data.findings||[],directions=data.directions||[];
 if(!sources.length&&!findings.length&&directions.length<2)return null;
 return <details className="research-lineage"><summary>Question history and evidence</summary>
  <p>Each record keeps the question it addressed. A later question does not close its parent or change an earlier run.</p>
  <ol className="research-history">{directions.map(d=><li key={d.id}>
   <h3>{d.question}</h3><p className="research-scope">{d.id} · {d.question_key?`${d.question_key}, revision ${d.question_revision}`:'Legacy snapshot; no assigned question lineage'} · {d.author}</p>
   {d.parent_direction_id&&<p>{d.relation} of {d.parent_direction_id}: {d.trigger}</p>}
   {sources.filter(s=>s.direction_id===d.id).map(s=>{
    const health=data.source_health?.[s.id],source=s.source;
    return <div className="research-source" key={s.id}>
     <p><strong>{s.role}</strong> · {s.id} · {source.path||source.artifact_id}</p>
     <p>{health?.state||health?.status||'Current source health unavailable'}</p>
     {health?.shared_with?.length>0&&<p>Shared evidence with {health.shared_with.join(', ')}; not independent corroboration.</p>}
     {health?.timing&&health.timing!=='not_applicable'&&<p>Association timing: {health.timing.replaceAll('_',' ')}.</p>}
     {health?.limitations?.length>0&&<ul>{health.limitations.map((l,i)=><li key={i}>{l}</li>)}</ul>}
     <p className="research-scope">Association recorded {new Date(s.recorded_at).toLocaleString()}; this does not establish preregistration.</p>
     <details><summary>Source revision</summary><dl><dt>Expected SHA-256</dt><dd>{source.expected_sha256||'No pinned digest'}</dd><dt>Current SHA-256</dt><dd>{health?.actual_sha256||'Not available'}</dd><dt>Check basis</dt><dd>{health?.hash_basis||'Unavailable'}</dd></dl></details>
     {source.kind==='artifact'&&onArtifact&&<button onClick={()=>onArtifact(source.artifact_id)}>Inspect registered output</button>}
    </div>;
   })}
   {findings.filter(f=>f.direction_id===d.id).map(f=><article className="research-finding" key={f.id}>
    <h4>Recorded interpretation · {f.id}</h4><p>{f.claim}</p><p><strong>Rival:</strong> {f.rival}</p><p><strong>Limits:</strong> {f.limits}</p>
    <p className="research-scope">{f.status} · {f.author} · measurement {f.measurement_ids.join(', ')||'not available'} · observations {f.observation_ids.join(', ')||'not available'}{f.supersedes?` · corrects ${f.supersedes}`:''}</p>
    {f.missing_inputs.map((m,i)=><p key={i}>Missing {m.role}: {m.reason}</p>)}
    {data.finding_health?.[f.id]?.limitations?.map((l,i)=><p key={i}>{l}</p>)}
    {data.finding_health?.[f.id]?.superseded_by?.length>0&&<p>Later correction: {Array.isArray(data.finding_health[f.id].superseded_by)?data.finding_health[f.id].superseded_by.join(', '):data.finding_health[f.id].superseded_by}. This historical interpretation remains visible.</p>}
   </article>)}
  </li>)}</ol>
 </details>;
}
