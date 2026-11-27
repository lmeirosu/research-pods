import React from 'react';

export function Audits({data}){
 const requests=data.audits||[],results=data.audit_results||[];
 if(!requests.length)return null;
 return <details className="research-audits"><summary>Bounded evidence audits · {requests.length}</summary>
  <p>Answers apply to a named check. Reported inspection and source identity do not establish scientific validity.</p>
  {requests.map(a=><article className="research-finding" key={a.id}>
   <h3>{a.check}</h3><p className="research-scope">{a.id} · finding {a.finding_id} · requested by {a.author}</p>
   <p><strong>Bound:</strong> {a.bound}</p><p><strong>Outside scope:</strong> {a.exclusions}</p>
   <p>Requested sources: {a.source_ids.join(', ')}{a.revises_request_id?` · revises ${a.revises_request_id}`:''}</p>
   {data.audit_health?.[a.id]?.limitations?.map((l,i)=><p key={i}>{l}</p>)}
   {!results.some(r=>r.request_id===a.id)&&<p>No audit result recorded.</p>}
   {results.filter(r=>r.request_id===a.id).map(r=><section className="research-source" key={r.id}>
    <h4>{r.conclusion.replaceAll('_',' ')} · {r.coverage} coverage</h4><p>{r.answer}</p>
    <p><strong>Checked:</strong> {r.coverage_note}</p><p><strong>Limits:</strong> {r.limitations}</p>
    <p className="research-scope">{r.id} · {r.author} · {new Date(r.recorded_at).toLocaleString()}</p>
    {r.corrects_result_id&&<p>Corrects {r.corrects_result_id}: {r.correction_reason}</p>}
    {data.audit_result_health?.[r.id]?.corrected_by?.length>0&&<p>Later correction: {data.audit_result_health[r.id].corrected_by.join(', ')}. Earlier answer retained.</p>}
    {data.audit_result_health?.[r.id]?.limitations?.map((l,i)=><p key={i}>{l}</p>)}
    <details><summary>Inspection method and source revisions</summary>
     <p>{r.method}</p><p>Declared bound: {r.bound_status}.</p>
     <ul>{r.inspected_sources.map(s=><li key={s.source_id}>{s.source_id} · {s.mode} · reported digest {s.observed_sha256||'unavailable'}</li>)}</ul>
     <p>Report source: {r.report_source_id||'none'}{r.no_assessment_reason?` · ${r.no_assessment_reason}`:''}</p>
    </details>
   </section>)}
  </article>)}
 </details>;
}
