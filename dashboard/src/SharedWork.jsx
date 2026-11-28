import React from 'react';
import {useViewport} from '@xyflow/react';
import {CELL,GRID_OFFSET,HUB,WORK_CELLS,hexPoints,sharedWork} from './model.js';
const label=value=>String(value||'unknown').replaceAll('_',' ');
const points=(x=0,y=0)=>hexPoints(x,y).map(p=>p.join(',')).join(' ');
export function HoneycombBackground(){
 const {x,y,zoom}=useViewport(),w=CELL.width,h=CELL.radius*3;
 return <svg className="honeycomb-background" aria-hidden="true"><defs><pattern id="hive-grid" width={w} height={h} patternUnits="userSpaceOnUse" patternTransform={`translate(${x+GRID_OFFSET.x*zoom} ${y+GRID_OFFSET.y*zoom}) scale(${zoom})`}>
  {[[0,0],[w,0],[w/2,h/2],[0,h],[w,h]].map(([cx,cy],i)=><polygon key={i} points={points(cx,cy)}/>)}</pattern></defs><rect width="100%" height="100%" fill="url(#hive-grid)"/></svg>;
}
export function PodBoundary({data}){
 const members=new Set(data.cells.map(c=>`${c.q},${c.r}`));
 const neighbors=[[1,-1],[1,0],[0,1],[-1,1],[-1,0],[0,-1]];
 const border=data.cells.flatMap(c=>{
  const vertices=hexPoints(c.x,c.y);
  return neighbors.flatMap(([dq,dr],i)=>members.has(`${c.q+dq},${c.r+dr}`)?[]:[`M${vertices[i].join(',')}L${vertices[(i+1)%6].join(',')}`]);
 }).join(' ');
 return <svg className="pod-boundary" width={data.width} height={data.height} viewBox={`${data.x} ${data.y} ${data.width} ${data.height}`} aria-hidden="true">
  {data.cells.map(c=><polygon className="pod-cell" key={`${c.q},${c.r}`} data-cell={`${c.q},${c.r}`} points={points(c.x,c.y)}/>)}
  <path className="pod-perimeter" d={border}/>
 </svg>;
}
export function WorkHub({data}){
 const work=sharedWork(data.snapshot,data.scope),working=work.activities.filter(a=>['working','running','in_progress','active'].includes(a.state)).length;
 const content={goal:['Goal',work.runs.length===1?(work.runs[0].goal||'Not recorded'):`${work.runs.filter(r=>r.goal).length} run goals`],decisions:['Decisions',`${work.decisions.length} agreed`],build:['Build',`${working} working · ${work.activities.length} activities`],results:['Results',`${work.results.length} run summaries`],outputs:['Outputs',`${work.outputs.length} registered files`]};
 return <div className="work-hub" style={{width:HUB.width,height:HUB.height}}><div className="hub-heading"><span>Shared work</span><small>{data.scope==='all'?'All runs':data.scope}</small></div><div className="hub-tiles">{WORK_CELLS.map(cell=>{
  const [title,summary]=content[cell.id],update=data.updates?.[cell.id];
  return <button key={cell.id} data-cell={`${cell.q},${cell.r}`} data-update={update?.count} title={`${title}: ${summary}${update?' · '+update.label:''}`} className={'hub-tile nodrag nopan '+cell.id+(data.pulse?.has(cell.id)?' signal':'')} aria-pressed={data.selected==='hub:'+cell.id} style={{left:cell.x+HUB.width/2-CELL.width/2,top:cell.y+HUB.height/2-CELL.radius,width:CELL.width,height:CELL.radius*2}} onClick={()=>data.onOpen(cell.id)}>
   <svg viewBox={`${-CELL.width/2} ${-CELL.radius} ${CELL.width} ${CELL.radius*2}`} aria-hidden="true"><polygon points={points()}/></svg>
   {update&&<span className="hub-update">{update.label}</span>}<strong>{title}</strong><small>{summary}</small>
  </button>;
 })}</div></div>;
}
const UPDATE={new:'New',updated:'Updated'};
export function WorkInspector({snapshot,scope,section,onClose,onSelect,onOutput,marks=new Map()}){
 const work=sharedWork(snapshot,scope),status=(kind,id)=>marks.get(kind+':'+id);
 const marked=(kind,items,id=item=>item.id)=>[...items].sort((a,b)=>!!status(kind,id(b))-!!status(kind,id(a)));
 const badge=(kind,id)=>status(kind,id)&&<span className="record-update">{UPDATE[status(kind,id)]}</span>;
 return <aside className="inspector" aria-label="Selected record"><div className="inspector-head"><div><div className="eyebrow">Shared work · {scope==='all'?'all runs':scope}</div><h3>{section==='build'?'Build & activities':section[0].toUpperCase()+section.slice(1)}</h3></div><button className="text-button" onClick={onClose}>Close</button></div>
 {section==='goal'&&(work.runs.length?work.runs.map(run=><article className="shared-record" key={run.id}><small>{run.id}</small><h4>{run.title}</h4><p>{run.goal||'No goal recorded for this run yet.'}</p></article>):<p className="detail-copy">Select or register a run to inspect its goal.</p>)}
 {section==='decisions'&&<><p className="detail-copy">Recorded agreements, with the named participants and supporting records. Agreement does not by itself establish scientific validity.</p>{work.decisions.length?marked('decisions',work.decisions).map(decision=><article className="shared-record" key={decision.id} data-update={status('decisions',decision.id)}><small>{badge('decisions',decision.id)}{decision.run_id} · {decision.id}</small><h4>{decision.title}</h4><p>{decision.summary}</p><p className="agreement-by">Agreed by: {decision.agreed_by.map(id=>snapshot.agents.find(a=>a.id===id)?.name||id).join(', ')}</p>{decision.created_at&&<small>Recorded {new Date(decision.created_at).toLocaleString()}</small>}<div className="decision-evidence">{decision.evidence_ids.map(id=>{const file=snapshot.artifacts.find(a=>a.id===id);return file?<button key={id} disabled={file.state==='missing'} onClick={()=>onOutput(file)}>{file.label||id}<small>{label(file.state)}</small></button>:<span key={id}>Unavailable evidence: {id}</span>;})}</div></article>):<p className="detail-copy">No agreed decisions recorded for this run yet.</p>}</>}
 {section==='build'&&<><p className="detail-copy">All recorded activities, including methods, experiments and separate checks. These are reported work states.</p>{work.activities.map(a=><button className="shared-record" key={a.id} onClick={()=>onSelect('activity:'+a.id)}><small>{a.run_id} · {label(a.kind)}</small><strong>{a.title||a.id}</strong><span>{label(a.state)}{a.owner?' · '+a.owner:''}</span></button>)}{!work.activities.length&&<p className="detail-copy">No activities recorded yet.</p>}</>}
 {section==='results'&&(work.results.length?marked('results',work.results).map(run=><article className="shared-record" key={run.id} data-update={status('results',run.id)}><small>{badge('results',run.id)}{run.id} · {label(run.state)}</small><h4>{run.title}</h4><p>{run.summary}</p></article>):<p className="detail-copy">No run summaries recorded yet.</p>)}
 {section==='outputs'&&(work.outputs.length?marked('outputs',work.outputs).map(file=><button className="shared-record" key={file.id} data-update={status('outputs',file.id)} disabled={file.state==='missing'} onClick={()=>onOutput(file)}><small>{badge('outputs',file.id)}{file.run_id} · {label(file.state)}</small><strong>{file.label||file.id}</strong><span>{file.path}</span></button>):<p className="detail-copy">No files registered yet.</p>)}
 </aside>;
}
