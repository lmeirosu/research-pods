// Contract fixtures exercise rendering only. Real-pod validation is recorded separately.
import {createServer} from 'node:http';
import {readFile, mkdir} from 'node:fs/promises';
import {resolve, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {HUB,PACKET_TRIP_S} from '../src/model.js';
const modulePath=process.env.PLAYWRIGHT_MODULE||'playwright';
const {chromium}=await import(modulePath);
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..'),artifacts=process.env.DASHBOARD_QA_DIR||resolve(root,'qa');
await mkdir(artifacts,{recursive:true});
let sharedExtra={decisions:[],artifacts:[],summary:null,shuffle:false},visualScale={},stage='setup',failed=false,stale=false,reads=0,historyReads=0,historyCursor=1,historyFailures=0,communications=[],agentLimit=3,extraCount=0,reversed=false;
const native=(id,from,to,age=0)=>({id,at:new Date(Date.now()-age).toISOString(),from_agent_id:from,to_agent_id:to,kind:'message',source:'codex.local_collaboration',evidence_basis:'observed_local_message'});
// Layout-only fixture: a contact kept at a fixed age so structural checks have a line; timing checks use real timestamps.
const standing=(event,age)=>({...event,standing:age});
const runtime=state=>({state,freshness:'fresh',source:'browser-test-fixture',observed_at:new Date().toISOString()});
const order=list=>sharedExtra.shuffle?[...list].reverse():list;
const snapshot=()=>({schema_version:1,revision:stage==='setup'?1:2,history_revision:historyCursor,generated_at:new Date(Date.now()-(stale?60000:0)).toISOString(),pod:{id:'qa-pod',name:'Browser contract test',question:'Can each run retain its own evidence?',framework_version:'test'},status:{state:stage==='setup'?'setup':'active',label:stage==='setup'?'Setting up':'Active · 2 agents'},observer:{state:'connected',source:'test'},
 agents:stage==='setup'?[]:[{id:'methods',name:'Methods',role:'Question and measurement',runtime:runtime('active'),reported:{state:'working',assignment:'Reviewing the measurement',run_id:'r2',activity_id:'a2'}},{id:'builder',name:'Builder',runtime:runtime('active'),reported:{state:'working',assignment:'Running the second experiment',run_id:'r2',activity_id:'a2'}},{id:'checker',name:'Checker',runtime:runtime('idle'),reported:{state:'done',assignment:'Baseline checks saved',run_id:'r1',activity_id:'a1'}},...Array.from({length:extraCount},(_,i)=>({id:'peer-'+i,name:'Researcher '+(i+1),runtime:runtime('idle'),reported:{assignment:'Separate supporting check'}}))].slice(0,agentLimit).reduce((list,agent)=>reversed?[agent,...list]:[...list,agent],[]),
 runs:stage==='setup'?[]:order([{id:'r1',title:'Baseline',goal:'Establish the original baseline',state:'complete',summary:'Baseline result, with a limited scope.',decision:'Continue with the target contrast.'},{id:'r2',title:'Target experiment',goal:'Measure the target contrast separately',state:stage==='updated'?'complete':'running',summary:sharedExtra.summary||'Target result remains under review.',progress:{completed:stage==='updated'?8:3,total:8}}]),
 decisions:stage==='setup'?[]:order([{id:'d1',run_id:'r2',title:'Use the separate contrast',summary:'Keep target evidence separate.',agreed_by:['methods','builder'],evidence_ids:['f2']},{id:'d2',run_id:'r2',title:'Require a separate check',summary:'Check the target before acceptance.',agreed_by:['methods','checker'],evidence_ids:['f2']},...sharedExtra.decisions]),
 activities:stage==='setup'?[]:[{id:'a1',run_id:'r1',title:'Baseline analysis',kind:'analysis',state:'done',owner:'checker'},{id:'a2',run_id:'r2',title:'Target analysis',kind:'analysis',state:stage==='updated'?'done':'working',owner:'builder'},...(stage==='updated'?[{id:'a3',run_id:'r2',title:'Separate check',kind:'check',state:'done',owner:'checker'}]:[])],
 links:stage==='setup'?[]:[{id:'l1',run_id:'r1',source:'agent:checker',target:'activity:a1',kind:'assignment',label:'checked',updated_at:'2026-11-14T00:00:00Z'},{id:'l2',run_id:'r2',source:'agent:builder',target:'activity:a2',kind:'assignment',label:'runs',updated_at:'2026-11-14T00:00:00Z'}],
 artifacts:stage==='setup'?[]:order([{id:'f1',run_id:'r1',activity_id:'a1',path:'runs/r1/results.json',label:'Baseline result',state:'present',sha256:'abc',updated_at:'2026-11-14T00:00:00Z'},{id:'f2',run_id:'r2',activity_id:'a2',path:'runs/r2/results.json',label:'Target result',state:'present',sha256:'def',updated_at:'2026-11-14T00:00:00Z'},{id:'missing',run_id:'r2',activity_id:'a2',path:'runs/r2/report.md',label:'Missing report',state:'missing'},...sharedExtra.artifacts]),
 communications:communications.map(({standing:age,...event})=>age===undefined?event:{...event,at:new Date(Date.now()-age).toISOString()}),communication_observer:{state:'available',source:'browser-test-fixture',diagnostics:[]},
 events:[{seq:historyCursor,at:new Date().toISOString(),kind:'setup',summary:historyCursor===1?'Observer started during setup.':'A new recorded finding.'}],issues:[]});
const server=createServer(async(req,res)=>{
 try{
  if(req.url.startsWith('/api/')){
   assert.equal(req.headers.authorization,'Bearer contract-token');
   if(failed){res.writeHead(503,{'content-type':'application/json'});res.end(JSON.stringify({error:'Observer unavailable'}));return;}
   if(req.url.startsWith('/api/events')){historyReads++;if(historyFailures>0){historyFailures--;res.writeHead(503,{'content-type':'application/json'});res.end(JSON.stringify({error:'Temporary history failure'}));return;}const query=new URL(req.url,'http://localhost').searchParams,agentId=query.get('agent_id'),older=query.has('before');const events=agentId?[{seq:older?2:3,at:new Date(Date.now()-(older?60000:0)).toISOString(),kind:'agent',entity_id:agentId,agent_id:agentId,summary:agentId+(older?' original assignment':' earlier assignment')}]:snapshot().events;res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify({events,total:agentId?2:events.length,next_before:agentId&&!older?3:null}));return;}
   if(req.url==='/api/snapshot'){reads++;res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify(snapshot()));return;}
   if(req.url==='/api/research'){res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify({current:null,choice:null}));return;}
   if(req.url.includes('/api/artifacts/')){const id=req.url.split('/')[3],body=id==='f1'?'Baseline only':'<img src=x onerror="window.__unsafe=true">\nTarget only';if(req.url.endsWith('/download')){res.writeHead(200,{'content-type':'application/octet-stream','content-disposition':'attachment; filename="result.txt"'});res.end(body);return;}res.writeHead(200,{'content-type':'application/json'});res.end(JSON.stringify({id,path:'results.json',text:body,bytes:body.length,sha256:'abc',media_type:'text/plain',truncated:false}));return;}
   res.writeHead(404);res.end();return;
  }
  const name=req.url==='/'?'index.html':req.url.slice(1),path=resolve(root,'../src/research_pods/web/assets',name);if(!path.startsWith(resolve(root,'../src/research_pods/web/assets')+'/')){res.writeHead(403);res.end();return;}
  const body=await readFile(path);res.writeHead(200,{'content-type':name.endsWith('.js')?'text/javascript':name.endsWith('.css')?'text/css':'text/html','content-security-policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data: blob:"});res.end(body);
 }catch(error){console.error('browser-check test server:',error);if(res.headersSent){res.destroy();return;}res.writeHead(500,{'content-type':'text/plain; charset=utf-8','x-content-type-options':'nosniff'});res.end('Internal test server error');}
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const origin=`http://127.0.0.1:${server.address().port}`;
const browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
const page=await browser.newPage({viewport:{width:1060,height:1500}}),errors=[],external=[],warnings=[];
page.on('console',message=>{if(['warning','error'].includes(message.type()))warnings.push(message.text());});
const geometry=(from,to)=>page.evaluate(([from,to])=>{
 const rect=id=>{const n=document.querySelector(`.react-flow__node[data-id="agent:${id}"]`),[x,y]=n.style.transform.match(/-?[\d.]+/g).map(Number);return {x,y,width:n.offsetWidth,height:n.offsetHeight};};
 const gap=(p,r)=>Math.hypot(Math.max(r.x-p.x,0,p.x-r.x-r.width),Math.max(r.y-p.y,0,p.y-r.y-r.height)),mid=r=>({x:r.x+r.width/2,y:r.y+r.height/2}),far=(p,q)=>Math.hypot(p.x-q.x,p.y-q.y);
 const contact=[...document.querySelectorAll('.react-flow__edge .contact')].find(g=>g.dataset.from===from&&g.dataset.to===to);
 if(!contact)return null;
 const arrow=contact.querySelector('.contact-arrow'),line=contact.querySelector('.react-flow__edge-path'),n=arrow.getAttribute('d').match(/-?[\d.]+/g).map(Number);
 const tip={x:+arrow.dataset.tipX,y:+arrow.dataset.tipY},base={x:(n[2]+n[6])/2,y:(n[3]+n[7])/2},start=line.getPointAtLength(0),source=rect(from),target=rect(to);
 const zoom=Number(document.querySelector('.react-flow__viewport').style.transform.match(/scale\(([\d.]+)/)[1]),box=arrow.getBoundingClientRect();
 return {source,target,tipToTarget:gap(tip,target),tipToSource:gap(tip,source),startToSource:gap(start,source),startToTarget:gap(start,target),pointsInward:far(base,mid(target))>far(tip,mid(target)),
  arrowPx:Math.max(box.width,box.height),strokePx:parseFloat(getComputedStyle(line).strokeWidth)*zoom,dashed:getComputedStyle(line).strokeDasharray!=='none',particles:document.querySelectorAll('.message-particle').length};
},[from,to]);
const directed=(g,label)=>{assert(g,label+': edge missing');assert(g.tipToTarget<3&&g.tipToSource>40&&g.startToSource<3&&g.startToTarget>40&&g.pointsInward,label+': arrow must run from sender to recipient '+JSON.stringify(g));};
// Seek only the native SVG animation clock to verify geometric travel, not fake messages.
const sampleTravel=particle=>particle.evaluate(async group=>{
 while(group.getAttribute('visibility')==='hidden')await new Promise(r=>requestAnimationFrame(r));
 const motion=group.querySelector('animateMotion'),svg=motion.ownerSVGElement;
 const path=group.closest('.react-flow__edge').querySelector('.react-flow__edge-path');
 const start=motion.getStartTime(),length=path.getTotalLength(),duration=parseFloat(motion.getAttribute('dur'));
 svg.pauseAnimations();
 const sample=fraction=>{
  svg.setCurrentTime(start+duration*fraction);
  const point=new DOMPoint(0,0).matrixTransform(group.getCTM()).matrixTransform(path.getCTM().inverse());
  const expected=path.getPointAtLength(length*fraction),box=group.querySelector('.packet-dot').getBoundingClientRect();
  let progress=0,nearest=Infinity;for(let i=0;i<=400;i++){const p=path.getPointAtLength(length*i/400),d=Math.hypot(p.x-point.x,p.y-point.y);if(d<nearest){nearest=d;progress=i/400;}}
  return {x:point.x,y:point.y,progress,error:Math.hypot(point.x-expected.x,point.y-expected.y),px:Math.min(box.width,box.height)};
 };
 const first=sample(.1),second=sample(.6);svg.unpauseAnimations();
 return {first,second,duration,samePath:motion.getAttribute('path')===path.getAttribute('d')};
});
// Natural elapsed time only: animation frames and real waits, never SVG clock seeking.
const naturalTravel=selectors=>page.evaluate(async selectors=>{
 const groups=selectors.map(selector=>document.querySelector(selector));
 while(groups.some(g=>g.getAttribute('visibility')==='hidden'))await new Promise(r=>requestAnimationFrame(r));
 const start=performance.now(),frames=[];
 for(const offset of [0,200,500,900]){
  while(performance.now()-start<offset)await new Promise(r=>requestAnimationFrame(r));
  frames.push({hidden:document.hidden,pulse:document.querySelectorAll('.message-out').length>0,particles:groups.map(g=>{
   g.__tag??=Math.random().toString(36).slice(2);
   const motion=g.querySelector('animateMotion'),path=g.closest('.react-flow__edge').querySelector('.react-flow__edge-path'),length=path.getTotalLength(),r=g.getBoundingClientRect();
   const p=new DOMPoint(0,0).matrixTransform(g.getCTM()).matrixTransform(path.getCTM().inverse());
   let progress=0,best=Infinity;for(let i=0;i<=400;i++){const q=path.getPointAtLength(length*i/400),d=Math.hypot(q.x-p.x,q.y-p.y);if(d<best){best=d;progress=i/400;}}
   return {tag:g.__tag,began:motion.getStartTime(),visible:g.getAttribute('visibility')!=='hidden',rect:`${r.x.toFixed(1)},${r.y.toFixed(1)}`,progress};
  })});
 }
 return frames;
},selectors);
const naturallyMoving=(frames,label)=>{for(const i of frames[0].particles.keys()){
 const series=frames.map(f=>f.particles[i]),steps=series.slice(1).map((p,j)=>((p.progress-series[j].progress)%1+1)%1);
 assert(frames.every(f=>!f.hidden)&&new Set(series.map(p=>p.rect)).size>=3&&steps.filter(a=>a>.02&&a<.9).length>=2&&steps.reduce((a,b)=>a+b,0)>.2,label+': packet must advance along its path in natural time '+JSON.stringify(frames));
}};
const approaches=(travel,g,label)=>{
 assert(travel.samePath&&travel.first.error<3&&travel.second.error<3,label+JSON.stringify(travel));
 assert(Math.hypot(travel.second.x-travel.first.x,travel.second.y-travel.first.y)>20,label+': packet must move between frames');
 assert(travel.second.progress>travel.first.progress+.3,label+': packet must advance from the sender end toward the recipient end '+JSON.stringify({travel,g}));};
page.on('pageerror',error=>errors.push(error.message));page.on('request',req=>{if(!req.url().startsWith(origin)&&!req.url().startsWith('blob:'))external.push(req.url());});
try{
 await page.goto(origin+'/#token=contract-token');
 await page.getByText('The pod is being set up',{exact:true}).waitFor();
 assert.equal(new URL(page.url()).hash,'');
 assert.equal(await page.locator('.bottom-disclosure[open]').count(),0);
 await page.screenshot({path:resolve(artifacts,'setup.png'),fullPage:true});
 communications=[standing(native('initial','methods','builder'),9000),standing({...native('handoff','builder','checker'),source:'pod.reported_handoff',evidence_basis:'reported_handoff'},9500)];
 agentLimit=1;stage='running';await page.locator('[data-agent="methods"]').waitFor({timeout:10000});
 await page.waitForTimeout(250);
 agentLimit=3;await page.locator('[data-agent="builder"]').waitFor({timeout:10000});
 await page.waitForFunction(()=>{
  const graph=document.querySelector('.graph').getBoundingClientRect();
  const nodes=[...document.querySelectorAll('.bee-node')];
  return nodes.length===3&&nodes.every(node=>{const r=node.getBoundingClientRect();return r.left>=graph.left&&r.top>=graph.top&&r.right<=graph.right&&r.bottom<=graph.bottom;});
 },undefined,{timeout:5000});
 assert.equal(await page.locator('.bee-node').count(),3);
 assert.equal(await page.locator('.hub-tile i').count(),0);
 assert.equal(await page.locator('.honeycomb-background').count(),1);assert(await page.locator('.pod-cell').count()>4);assert.equal(await page.locator('.bee-frame').count(),0);
 assert.equal(await page.locator('.work-hub').count(),1);assert.equal(await page.locator('.pod-boundary').count(),1);
 await page.setViewportSize({width:1060,height:800});
 await page.evaluate(()=>{window.scrollTo(0,0);delete window.__graphSettle;});
 // Resizing may still be fitting the roster; isolate that from the wheel action.
 await page.waitForFunction(()=>{
  const graph=document.querySelector('.graph').getBoundingClientRect();
  const key=[graph.width,graph.height,document.querySelector('.react-flow__viewport').getAttribute('style')].join('|');
  const now=performance.now(),previous=window.__graphSettle;
  if(!previous||previous.key!==key){window.__graphSettle={key,since:now};return false;}
  return now-previous.since>=500;
 },undefined,{timeout:5000});
 const canvas=await page.locator('.graph').boundingBox();
 const canvasBefore=await page.locator('.react-flow__viewport').getAttribute('style');
 await page.mouse.move(canvas.x+10,canvas.y+15);
 await page.mouse.wheel(0,450);
 await page.waitForFunction(()=>window.scrollY>100,undefined,{timeout:3000});
 assert.equal(await page.locator('.react-flow__viewport').getAttribute('style'),canvasBefore,'Ordinary wheel scrolling must scroll the page, not pan/zoom the graph');
 await page.evaluate(()=>window.scrollTo(0,0));
 await page.setViewportSize({width:1060,height:1500});
 await page.screenshot({path:resolve(artifacts,'map-before-contacts.png'),fullPage:true});
 await page.waitForFunction(()=>document.querySelectorAll('.react-flow__edge').length===2,undefined,{timeout:8000});
 for(const count of [1,3]){
  agentLimit=count;
  await page.waitForFunction(expected=>document.querySelectorAll('.bee-node').length===expected,count,{timeout:8000});
  await page.waitForFunction(expected=>document.querySelectorAll('.react-flow__edge').length===expected,count===1?0:2,{timeout:8000});
 }
 assert.equal(await page.locator('animateMotion').count(),0);
 assert.equal(await page.locator('.bee-node.is-live').count(),2);
 const beeMotion=()=>page.locator('.bee-node .avatar .bee').evaluateAll(bees=>Object.fromEntries(bees.map(bee=>[bee.closest('.bee-node').dataset.agent,getComputedStyle(bee).animationName+'/'+getComputedStyle(bee).animationPlayState])));
 await page.waitForFunction(()=>document.querySelectorAll('.bee-node.is-moving').length===2,undefined,{timeout:3000});
 assert.deepEqual(await beeMotion(),{methods:'bee-waggle/running',builder:'bee-waggle/running',checker:'none/running'},'Only fresh runtime-active bees waggle; an idle bee stays still');
 assert(await page.locator('[data-agent=methods] .bee-status').evaluate(el=>getComputedStyle(el).borderColor!==getComputedStyle(document.querySelector('[data-agent=checker] .bee-status')).borderColor),'Runtime active has a static status cue');
 const textInCard=()=>page.locator('[data-agent=methods]').evaluate(card=>{const c=card.getBoundingClientRect();return [...card.querySelectorAll('.bee-name,.bee-status,.bee-task,.react-flow__handle')].map(el=>{const r=el.getBoundingClientRect();return [(r.x-c.x)/c.width,(r.y-c.y)/c.width].map(v=>+v.toFixed(3));});});
 const textBefore=await textInCard();
 const pose=()=>page.locator('[data-agent=methods] .avatar .bee').evaluate(el=>getComputedStyle(el).transform);const poses=[await pose()];for(const wait of [300,300,300]){await page.waitForTimeout(wait);poses.push(await pose());}
 assert(new Set(poses).size>=3,'The active bee visibly moves over time: '+JSON.stringify(poses));assert.deepEqual(await textInCard(),textBefore,'Card text, status and ports stay still within the card while the bee waggles');assert.equal(await page.locator('[data-agent=checker] .avatar .bee').evaluate(el=>getComputedStyle(el).transform),'matrix(1.1, 0, 0, 1.1, 0, 0)','An idle bee keeps its resting pose');
 await page.locator('[data-agent=methods] .bee-task').hover();assert.equal((await beeMotion()).methods,'bee-waggle/paused','Hovering a card pauses its bee for reading');await page.mouse.move(2,2);
 await page.setViewportSize({width:1060,height:300});await page.evaluate(()=>window.scrollTo(0,document.documentElement.scrollHeight));
 await page.waitForFunction(()=>document.querySelectorAll('.bee-node.is-moving').length===0,undefined,{timeout:3000});
 assert.equal(await page.locator('.bee-node.is-live').count(),2,'Offscreen cards keep their measured state but stop moving');
 await page.setViewportSize({width:1060,height:1500});await page.evaluate(()=>window.scrollTo(0,0));
 await page.waitForFunction(()=>document.querySelectorAll('.bee-node.is-moving').length===2,undefined,{timeout:3000});
 await page.locator('[data-agent=methods]').click();
 await page.getByLabel('Agent activity history').getByText('methods earlier assignment',{exact:true}).waitFor();
 assert.equal(await page.getByLabel('Agent activity history').getByText('builder earlier assignment',{exact:true}).count(),0);
 await page.getByLabel('Agent activity history').getByRole('button',{name:'Load earlier events'}).click();
 await page.getByLabel('Agent activity history').getByText('methods original assignment',{exact:true}).waitFor();
 const historyBefore=historyReads;
 await page.waitForTimeout(2300);
 assert.equal(historyReads,historyBefore,'Unchanged saved history must not refetch with runtime snapshots');
 await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'));});
 await page.waitForTimeout(150);
 const hiddenReads=reads,hiddenHistory=historyReads;
 await page.waitForTimeout(2300);
 assert.equal(reads,hiddenReads,'Hidden tabs must stop snapshot requests');assert.equal(historyReads,hiddenHistory);
 assert.equal(await page.locator('.bee-node.is-moving').count(),0,'A hidden page runs no bee animation');
 await page.evaluate(()=>{delete document.hidden;document.dispatchEvent(new Event('visibilitychange'));});
 await page.waitForFunction(()=>document.querySelectorAll('.bee-node.is-moving').length===2,undefined,{timeout:3000});
 await page.waitForFunction(()=>document.querySelector('[aria-label="Pod status"]').textContent.includes('Active'),undefined,{timeout:1500});
 assert(reads>hiddenReads,'Returning to a tab must refresh immediately');
 await page.getByRole('button',{name:'Close',exact:true}).click();
 await page.locator('.hub-tile.build').click();
 assert.match(await page.getByRole('complementary',{name:'Selected record'}).innerText(),/Target analysis/);
 await page.getByRole('button',{name:'Close',exact:true}).click();
 assert.equal(await page.locator('.bottom-disclosure[open]').count(),0);
 await page.locator('.hub-tile.goal').click();assert.match(await page.getByRole('complementary',{name:'Selected record'}).innerText(),/Measure the target contrast separately/);await page.getByRole('button',{name:'Close',exact:true}).click();
 assert.match(await page.locator('.hub-tile.decisions').innerText(),/2 agreed/);
 await page.locator('.hub-tile.decisions').click();
 assert.match(await page.getByRole('complementary',{name:'Selected record'}).innerText(),/Use the separate contrast/);assert.match(await page.getByRole('complementary',{name:'Selected record'}).innerText(),/Require a separate check/);assert.match(await page.getByRole('complementary',{name:'Selected record'}).innerText(),/Methods, Checker/);
 await page.getByRole('button',{name:'Close',exact:true}).click();
 historyFailures=1;
 await page.locator('[data-section=history]>summary').click();
 await page.getByText('History could not update: Temporary history failure',{exact:true}).waitFor();
 await page.getByLabel('Pod event history').getByText('Observer started during setup.',{exact:true}).waitFor({timeout:8000});
 historyCursor++;
 await page.getByLabel('Pod event history').getByText('A new recorded finding.',{exact:true}).waitFor({timeout:6000});
 await page.locator('[data-section=history]>summary').click();
 assert.equal(await page.locator('.bottom-disclosure[open]').count(),0);
 assert.match(await page.getByRole('status',{name:'Pod status'}).innerText(),/Active/);
 const crossings=await page.locator('.react-flow__edge-path').evaluateAll((paths,hub)=>paths.some(path=>Array.from({length:50},(_,i)=>path.getPointAtLength(path.getTotalLength()*i/49)).some(p=>Math.abs(p.x)<hub.width/2&&Math.abs(p.y)<hub.height/2)),HUB);
 assert.equal(crossings,false,'Communication paths must not pass through the shared-work hub');
 const aligned=await page.locator('.hub-tile').evaluateAll(tiles=>tiles.every(tile=>{
  const cell=document.querySelector(`.pod-cell[data-cell="${tile.dataset.cell}"]`),a=tile.getBoundingClientRect(),b=cell.getBoundingClientRect();
  return Math.abs(a.x-b.x)<1&&Math.abs(a.y-b.y)<1&&Math.abs(a.width-b.width)<1&&Math.abs(a.height-b.height)<1;
 }));assert(aligned,'Shared work must occupy actual cells of the pod grid');
 await page.screenshot({path:resolve(artifacts,'active.png'),fullPage:true});
 const before=await page.locator('.react-flow__node[data-id="agent:builder"]').getAttribute('style');
 await page.evaluate(()=>{window.__hiddenOnUpdate=false;window.__nodeObserver=new MutationObserver(()=>{if([...document.querySelectorAll('.react-flow__node-agent,.react-flow__node-hub')].some(n=>getComputedStyle(n).visibility==='hidden'))window.__hiddenOnUpdate=true;});window.__nodeObserver.observe(document.querySelector('.react-flow__nodes'),{attributes:true,subtree:true,attributeFilter:['style']});});
 communications.push(native('new-contact','builder','methods'));
 stage='updated';await page.waitForFunction(()=>document.querySelectorAll('animateMotion').length>0,undefined,{timeout:10000});
 assert.equal(await page.locator('[data-agent=builder].message-out').count(),1);
 assert.equal(await page.locator('[data-agent=methods].message-in').count(),1);
 const particle=page.locator('.message-particle[data-from="builder"][data-to="methods"]');
 assert.equal(await particle.count(),1);
 const onset=await naturalTravel(['.message-particle[data-from="builder"][data-to="methods"]']);
 naturallyMoving(onset,'single new contact');assert(onset.at(-1).pulse,'Natural motion must start before the new-event pulse ends '+JSON.stringify(onset));
 const travel=await sampleTravel(particle),forward=await geometry('builder','methods');
 directed(forward,'forward');approaches(travel,forward,'forward');
 visualScale.threeAgent={dotPx:+travel.first.px.toFixed(1),arrowPx:+forward.arrowPx.toFixed(1),strokePx:+forward.strokePx.toFixed(2)};assert(travel.duration===PACKET_TRIP_S&&travel.first.px>=6,'The communication dot keeps its normal size and trip time '+JSON.stringify(travel));
 assert(forward.strokePx>=1.2&&forward.strokePx<=2.5&&forward.arrowPx>=7&&forward.arrowPx<=14&&!forward.dashed,'Observed contact keeps a normal solid line with a modest readable arrow '+JSON.stringify(forward));
 await page.locator('.canvas-area').screenshot({path:resolve(artifacts,'message-direction.png')});
 await page.waitForFunction(()=>document.querySelectorAll('animateMotion').length===0,undefined,{timeout:10000});
 const reverseAt=Date.now();communications.push(native('reverse-contact','methods','builder'));
 await page.locator('.message-particle[data-from="methods"][data-to="builder"]').waitFor({timeout:5000});
 assert.equal(await page.locator('.message-particle[data-from="builder"][data-to="methods"]').count(),0);
 const reverse=await geometry('methods','builder');directed(reverse,'reverse');approaches(await sampleTravel(page.locator('.message-particle[data-from="methods"][data-to="builder"]')),reverse,'reverse');
 assert.equal(await geometry('builder','methods'),null,'The pair shows only its latest direction');
 await page.waitForFunction(()=>document.querySelectorAll('animateMotion').length===0,undefined,{timeout:10000});
 assert(Date.now()-reverseAt>=7500,'Motion must last for the 8 s recent-message window, not a brief flash');
 const settled=await geometry('methods','builder');directed(settled,'static after motion');assert.equal(settled.particles,0);
 const handoff=await geometry('builder','checker');directed(handoff,'reported handoff');assert(handoff.dashed,'Reported handoffs stay dashed');
 await page.waitForTimeout(1200);assert.equal(await page.locator('animateMotion').count(),0,'A static arrow must not restart its animation');
 await page.locator('.canvas-area').screenshot({path:resolve(artifacts,'static-arrows.png')});
 await page.locator('.react-flow__edge').first().focus();await page.keyboard.press('Enter');
 await page.getByRole('complementary',{name:'Selected record'}).waitFor();
 assert.match(await page.getByRole('complementary',{name:'Selected record'}).innerText(),/Timestamp|Evidence basis/i);
 assert.match(await page.getByRole('complementary',{name:'Selected record'}).innerText(),/Not attributed to a run/);
 await page.getByRole('button',{name:'Close',exact:true}).click();
 assert.equal(await page.locator('.bee-node').count(),3);
 assert.equal(await page.locator('.work-hub').count(),1);assert.equal(await page.locator('.pod-boundary').count(),1);
 assert.equal(await page.locator('.react-flow__node[data-id="agent:builder"]').getAttribute('style'),before);
 assert.equal(await page.evaluate(()=>{window.__nodeObserver.disconnect();return window.__hiddenOnUpdate;}),false,'Measured cards should stay visible during live updates');
 await page.locator('.hub-tile.outputs').click();
 await page.getByRole('complementary',{name:'Selected record'}).getByRole('button',{name:/Target result/}).click();
 await page.getByLabel('Output preview').waitFor();
 assert.match(await page.getByLabel('Output preview').innerText(),/<img/);
 assert.equal(await page.evaluate(()=>window.__unsafe),undefined);
 assert(await page.getByRole('button',{name:/Missing report/}).isDisabled());
 await page.getByRole('navigation',{name:'Runs in this pod'}).getByRole('button',{name:/r1/}).click();
 assert.equal(await page.locator('.bee-node').count(),3);
 assert.equal(await page.locator('.react-flow__edge').count(),2);
 assert.equal(await page.locator('.output-button').filter({hasText:'Target result'}).count(),0);
 await page.locator('.hub-tile.decisions').filter({hasText:'0 agreed'}).waitFor();
 assert.match(await page.locator('.hub-tile.decisions').innerText(),/0 agreed/);
 assert.match(await page.locator('.hub-tile.goal').innerText(),/Establish the original baseline/);
 assert.equal(await page.locator('animateMotion').count(),0);
 assert.equal(await page.locator('.output-preview').count(),0);
 assert.match(await page.getByRole('status',{name:'Pod status'}).innerText(),/Active/);
 await page.getByRole('button',{name:/Baseline result/}).click();
 await page.getByLabel('Output preview').waitFor();
 assert.match(await page.getByLabel('Output preview').innerText(),/Baseline only/);
 const downloadPromise=page.waitForEvent('download');await page.getByRole('button',{name:'Download',exact:true}).click();await downloadPromise;
 for(const width of [768,390,320]){await page.setViewportSize({width,height:1700});const size=await page.evaluate(()=>({client:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth}));assert(size.scroll<=size.client+1,JSON.stringify({width,size}));}
 await page.screenshot({path:resolve(artifacts,'mobile.png'),fullPage:true});
 await page.setViewportSize({width:1060,height:1500});
 // Explicit layout and accessibility fixtures, not real extra researchers.
 communications.push(standing({...native('theme-reported','builder','checker'),source:'pod.reported_handoff',evidence_basis:'reported_handoff'},5500),standing(native('theme-observed','methods','builder'),5500));
 await page.waitForFunction(()=>{const lines=[...document.querySelectorAll('.contact')];return lines.length===2&&lines.every(g=>g.style.opacity==='1');},undefined,{timeout:8000});
 for(const theme of ['light','dark']){
  await page.emulateMedia({colorScheme:theme});
  const lines=await page.locator('.contact').evaluateAll(groups=>{
   const lum=s=>s.match(/[\d.]+/g).slice(0,3).map(Number).map(n=>n/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
   const ratio=(a,b)=>{a=lum(a);b=lum(b);return (Math.max(a,b)+.05)/(Math.min(a,b)+.05)},cell=getComputedStyle(document.querySelector('.pod-cell')).fill;
   return groups.map(g=>({basis:g.classList[1],line:ratio(getComputedStyle(g.querySelector('.react-flow__edge-path')).stroke,cell),arrow:ratio(getComputedStyle(g.querySelector('.contact-arrow')).fill,cell),opacity:+g.style.opacity}));
  });
  assert(lines.length===2&&lines.every(l=>l.line>=3&&l.arrow>=3&&l.opacity>=.6),theme+' contact lines must contrast with the pod: '+JSON.stringify(lines));
  const minimum=await page.locator('.bee-node').evaluateAll(nodes=>{
   const lum=s=>s.match(/[\d.]+/g).slice(0,3).map(Number).map(n=>n/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
   const ratio=(a,b)=>{a=lum(a);b=lum(b);return (Math.max(a,b)+.05)/(Math.min(a,b)+.05)};
   return Math.min(...nodes.flatMap(node=>[...node.querySelectorAll('.bee-name,.bee-id,.bee-task,.hint-meta,.bee-status,.bee-scope')].map(el=>ratio(getComputedStyle(el).color,getComputedStyle(node).backgroundColor))));
  });
  assert(minimum>=4.5,theme+' card text contrast: '+minimum);
  const workColors=await page.locator('.hub-tile').evaluateAll(tiles=>{
   const lum=s=>s.match(/[\d.]+/g).slice(0,3).map(Number).map(n=>n/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
   const pod=getComputedStyle(document.querySelector('.pod-cell')).fill;
   return tiles.map(tile=>{const bg=getComputedStyle(tile.querySelector('polygon')).fill,fg=getComputedStyle(tile.querySelector('small')).color,a=lum(bg),b=lum(fg);return {distinct:bg!==pod,contrast:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)};});
  });assert(workColors.every(c=>c.distinct&&c.contrast>=4.5),JSON.stringify({theme,workColors}));
 }
 await page.emulateMedia({reducedMotion:'reduce',colorScheme:'dark'});
 assert.equal(await page.locator('.bee-node.is-live').first().evaluate(el=>getComputedStyle(el,'::after').animationName),'none');
 assert.equal(await page.locator('.bee-node.is-live .avatar .bee').first().evaluate(el=>getComputedStyle(el).animationName),'none');
 assert.equal(await page.locator('.bee-node.is-live').first().evaluate(el=>getComputedStyle(el,'::after').opacity),'0.45','Reduced motion keeps a static active ring');
 communications.push(native('reduced-motion-contact','builder','methods'));
 await page.locator('[data-agent=builder].message-out').waitFor({timeout:10000});
 assert.equal(await page.locator('animateMotion').count(),0);
 const still=await geometry('builder','methods');directed(still,'reduced motion');assert.equal(still.particles,0);
 await page.locator('.canvas-area').screenshot({path:resolve(artifacts,'dark-reduced-motion.png')});
 await page.emulateMedia({reducedMotion:'no-preference',colorScheme:'light'});
 extraCount=9;agentLimit=12;
 await page.locator('[data-agent=peer-8]').waitFor({timeout:10000});
 await page.getByRole('button',{name:'Center',exact:true}).click();
 await page.waitForFunction(()=>{
  const graph=document.querySelector('.graph').getBoundingClientRect(),cards=[...document.querySelectorAll('.bee-node,.work-hub')].map(n=>n.getBoundingClientRect());
  return cards.length===13&&cards.every((a,i)=>a.left>=graph.left&&a.right<=graph.right&&a.top>=graph.top&&a.bottom<=graph.bottom&&cards.slice(i+1).every(b=>a.right<=b.left||b.right<=a.left||a.bottom<=b.top||b.bottom<=a.top));
 },undefined,{timeout:6000});
 await page.locator('.canvas-area').screenshot({path:resolve(artifacts,'twelve-agent-layout.png')});
 extraCount=0;agentLimit=3;await page.waitForFunction(()=>document.querySelectorAll('.bee-node').length===3,undefined,{timeout:10000});
 extraCount=1;agentLimit=4;await page.locator('[data-agent=peer-0]').waitFor({timeout:10000});
 const flow=()=>page.evaluate(()=>Object.fromEntries([...document.querySelectorAll('.react-flow__node-agent')].map(n=>[n.dataset.id,n.style.transform])));
 const drag=async(id,dx,dy)=>{const header=page.locator(`[data-agent="${id}"] .bee-header`);await header.scrollIntoViewIfNeeded();const box=await header.boundingBox();await page.mouse.move(box.x+box.width/2,box.y+box.height/2);await page.mouse.down();await page.mouse.move(box.x+box.width/2+dx,box.y+box.height/2+dy,{steps:8});await page.mouse.up();};
 await page.getByRole('button',{name:'Center',exact:true}).click();await page.waitForTimeout(400);
 const ring=await flow();
 await drag('methods',-110,-45);await drag('peer-0',40,70);
 const dragged=await flow();
 assert(dragged['agent:methods']!==ring['agent:methods']&&dragged['agent:peer-0']!==ring['agent:peer-0'],'Cards must follow a user drag '+JSON.stringify({ring,dragged}));
 if(await page.getByRole('button',{name:'Close',exact:true}).count())await page.getByRole('button',{name:'Close',exact:true}).click();
 communications.push(native('join-contact','peer-2','peer-1'));
 extraCount=3;agentLimit=6;reversed=true;
 await page.locator('[data-agent=peer-2]').waitFor({timeout:10000});
 await page.waitForFunction(()=>document.querySelectorAll('.contact[data-from="peer-2"][data-to="peer-1"]').length===1,undefined,{timeout:8000});
 const joined=await flow();
 for(const id of Object.keys(dragged))assert.equal(joined[id],dragged[id],`Joining and reordering must not move ${id}`);
 const overlapFree=await page.evaluate(()=>{const r=[...document.querySelectorAll('.react-flow__node-agent,.react-flow__node-hub')].map(n=>{const [x,y]=n.style.transform.match(/-?[\d.]+/g).map(Number);return {id:n.dataset.id,x,y,w:n.offsetWidth,h:n.offsetHeight};});const apart=(a,b)=>a.x+a.w<=b.x||b.x+b.w<=a.x||a.y+a.h<=b.y||b.y+b.h<=a.y;return {ok:r.length===7&&r.filter(a=>['agent:peer-1','agent:peer-2'].includes(a.id)).every(a=>r.every(b=>a===b||apart(a,b)))&&r.every((a,i)=>r.slice(i+1).every(b=>apart(a,b))),r};});
 assert(overlapFree.ok,'Newcomers must not overlap existing cards or shared work '+JSON.stringify({overlapFree,ring,dragged}));
 naturallyMoving(await naturalTravel(['.message-particle[data-from="peer-2"][data-to="peer-1"]']),'new pair after a join');
 const arrival=await geometry('peer-2','peer-1');directed(arrival,'six-agent arrival');
 const arrivalTravel=await sampleTravel(page.locator('.message-particle[data-from="peer-2"][data-to="peer-1"]'));approaches(arrivalTravel,arrival,'six-agent arrival');
 visualScale.sixAgent={dotPx:+arrivalTravel.first.px.toFixed(1),arrowPx:+arrival.arrowPx.toFixed(1),strokePx:+arrival.strokePx.toFixed(2)};assert(arrivalTravel.first.px>=5&&arrival.arrowPx>=6&&arrival.strokePx>=1,'A new event must stay visible at the fitted six-agent scale '+JSON.stringify({arrivalTravel,arrival}));
 await page.locator('.canvas-area').screenshot({path:resolve(artifacts,'drag-then-join.png')});
 await page.locator('[data-agent=peer-2]').click();assert.match(await page.getByRole('complementary',{name:'Selected record'}).innerText(),/Researcher 3/);
 await page.getByRole('button',{name:'Close',exact:true}).click();
 await page.locator('[data-agent=methods]').click();assert.match(await page.getByRole('complementary',{name:'Selected record'}).innerText(),/Methods/);
 await page.getByRole('button',{name:'Close',exact:true}).click();
 await page.locator('.hub-tile.goal').click();assert.match(await page.getByRole('complementary',{name:'Selected record'}).innerText(),/Goal/);
 await page.getByRole('button',{name:'Close',exact:true}).click();
 communications.push({...native('pair-a','peer-0','peer-2'),source:'pod.reported_handoff',evidence_basis:'reported_handoff'},{...native('pair-b','peer-0','methods'),source:'pod.reported_handoff',evidence_basis:'reported_handoff'});
 const pair=['.message-particle[data-from="peer-0"][data-to="peer-2"]','.message-particle[data-from="peer-0"][data-to="methods"]'];
 await page.waitForFunction(selectors=>selectors.every(s=>document.querySelector(s)),pair,{timeout:5000});
 const pairOnset=await naturalTravel(pair);naturallyMoving(pairOnset,'simultaneous new contacts');assert(pairOnset.at(-1).pulse,'Simultaneous packets must move before the pulse ends '+JSON.stringify(pairOnset));
 const readsBefore=reads;while(reads===readsBefore)await new Promise(r=>setTimeout(r,50));await page.waitForTimeout(150);
 const afterPoll=await naturalTravel(pair);naturallyMoving(afterPoll,'simultaneous contacts after a poll');
 for(const i of [0,1])assert(afterPoll[0].particles[i].tag===pairOnset[0].particles[i].tag&&afterPoll[0].particles[i].began===pairOnset[0].particles[i].began,'A normal poll must not restart a packet '+JSON.stringify({pairOnset,afterPoll}));
 await page.waitForFunction(()=>!document.querySelector('.message-particle[data-from="peer-0"]'),undefined,{timeout:10000});
 reversed=false;extraCount=0;agentLimit=3;await page.waitForFunction(()=>document.querySelectorAll('.bee-node').length===3,undefined,{timeout:10000});
 const resizeErrors=[],frame=view=>view.evaluate(()=>{
  const box=r=>({left:r.left,right:r.right,top:r.top,bottom:r.bottom}),graph=document.querySelector('.graph').getBoundingClientRect();
  const [x,y,zoom]=document.querySelector('.react-flow__viewport').style.transform.match(/-?[\d.]+(e-?\d+)?/g).map(Number);
  return {width:innerWidth,graph:box(graph),view:{x,y,zoom},nodes:[...document.querySelectorAll('.react-flow__node')].map(n=>({id:n.dataset.id,...box(n.getBoundingClientRect())}))};
 });
 const fitted=()=>{
  const g=document.querySelector('.graph').getBoundingClientRect(),r=[...document.querySelectorAll('.react-flow__node')].map(n=>n.getBoundingClientRect());
  if(r.length!==5||g.left<0||g.right>innerWidth+1)return false;
  const left=Math.min(...r.map(b=>b.left)),right=Math.max(...r.map(b=>b.right)),top=Math.min(...r.map(b=>b.top)),bottom=Math.max(...r.map(b=>b.bottom));
  return left>=g.left-1&&right<=g.right+1&&top>=g.top-1&&bottom<=g.bottom+1&&Math.abs(left+right-g.left-g.right)<4&&Math.abs(top+bottom-g.top-g.bottom)<4;
 };
 const steady=async view=>{await view.evaluate(()=>{delete window.__viewSettle;});await view.waitForFunction(()=>{const key=[document.querySelector('.graph').getBoundingClientRect().width,document.querySelector('.react-flow__viewport').style.transform].join('|'),now=performance.now(),previous=window.__viewSettle;if(!previous||previous.key!==key){window.__viewSettle={key,since:now};return false;}return now-previous.since>=400;},undefined,{timeout:5000});};
 const center=f=>({x:((f.graph.right-f.graph.left)/2-f.view.x)/f.view.zoom,y:((f.graph.bottom-f.graph.top)/2-f.view.y)/f.view.zoom});
 const open=async size=>{const view=await browser.newPage({viewport:size});view.on('pageerror',error=>resizeErrors.push(error.message));await view.goto(origin+'/#token=contract-token');await view.locator('.bee-node').nth(2).waitFor({timeout:10000});await view.waitForFunction(fitted,undefined,{timeout:5000});await steady(view);return view;};
 const freshFit={};
 for(const size of [{width:1440,height:1000},{width:844,height:390}]){const view=await open(size);freshFit[size.width]=(await frame(view)).view;await view.close();}
 const resize=await open({width:390,height:844});freshFit[390]=(await frame(resize)).view;
 const settle=async(label,size)=>{
  if(size)await resize.setViewportSize(size);
  await resize.waitForFunction(fitted,undefined,{timeout:3000}).catch(async error=>{await resize.screenshot({path:resolve(artifacts,'resize-failure.png'),fullPage:true}).catch(()=>{});throw new Error(`${label}: graph not fitted inside its visible pane ${JSON.stringify(await frame(resize))}`,{cause:error});});
  await steady(resize);const {width,view}=await frame(resize),fresh=freshFit[width];
  assert(Math.abs(view.x-fresh.x)<1&&Math.abs(view.y-fresh.y)<1&&Math.abs(view.zoom-fresh.zoom)<1e-3,`${label}: resized view must match a fresh load at this size ${JSON.stringify({view,fresh})}`);
 };
 try{
  await settle('fresh 390px');
  await resize.setViewportSize({width:1440,height:1000});
  await resize.getByRole('button',{name:'Center',exact:true}).click();
  await settle('1440px after Center');
  await settle('1440px narrowed to 390px',{width:390,height:844});
  await resize.screenshot({path:resolve(artifacts,'resize-wide-to-narrow.png'),fullPage:true});
  await settle('390px widened to 1440px',{width:1440,height:1000});
  await settle('1440px narrowed to 390px again',{width:390,height:844});
  await settle('rotated to landscape',{width:844,height:390});
  await settle('rotated to portrait',{width:390,height:844});
  const fit=await frame(resize);
  await resize.getByRole('button',{name:'Zoom in'}).click();
  await resize.locator('.graph').scrollIntoViewIfNeeded();await steady(resize);
  const grab=await resize.evaluate(()=>{const g=document.querySelector('.graph').getBoundingClientRect();for(const [fx,fy] of [[.03,.03],[.97,.03],[.03,.9],[.97,.9]]){const x=g.left+g.width*fx,y=g.top+g.height*fy,hit=document.elementFromPoint(x,y);if(hit?.closest('.react-flow__pane')&&!hit.closest('.react-flow__node'))return {x,y};}return null;});
  assert(grab,'An empty pane point is needed to pan the graph like a user');
  await resize.mouse.move(grab.x,grab.y);await resize.mouse.down();await resize.mouse.move(grab.x+40,grab.y+25,{steps:6});await resize.mouse.up();await steady(resize);
  const manual=await frame(resize);
  assert(manual.view.zoom>fit.view.zoom*1.1&&Math.abs(center(manual).x-center(fit).x)>10,JSON.stringify({fit:fit.view,manual:manual.view}));
  const edgesBefore=await resize.locator('.react-flow__edge').count();
  communications.push(native('resize-contact','methods','checker'));
  await resize.waitForFunction(count=>document.querySelectorAll('.react-flow__edge').length>count,edgesBefore,{timeout:6000});
  await resize.waitForTimeout(2300);
  assert.deepEqual((await frame(resize)).view,manual.view,'Snapshot polling and evidence updates must keep the manual pan and zoom');
  for(const size of [{width:844,height:390},{width:390,height:844},{width:844,height:390}]){
   await resize.setViewportSize(size);await steady(resize);
   const after=await frame(resize);
   assert(after.width===size.width&&Math.abs(after.view.zoom-manual.view.zoom)<1e-6&&Math.abs(center(after).x-center(manual).x)<1&&Math.abs(center(after).y-center(manual).y)<1,'Resizing must keep the manual zoom and centered point '+JSON.stringify({manual:manual.view,after:after.view,size}));
   assert(after.nodes.some(n=>n.id.startsWith('agent:')&&n.right>after.graph.left&&n.left<after.graph.right&&n.bottom>after.graph.top&&n.top<after.graph.bottom));
  }
  await resize.screenshot({path:resolve(artifacts,'resize-manual-view.png'),fullPage:true});
  await resize.getByRole('button',{name:'Center',exact:true}).click();
  await settle('Center after manual view');
  await settle('1440px after Center restores fitting',{width:1440,height:1000});
  assert.deepEqual(resizeErrors,[]);
 }finally{await resize.close();}
 const view=await browser.newPage({viewport:{width:1060,height:1500}}),viewErrors=[];view.on('pageerror',error=>viewErrors.push(error.message));
 try{
  const polls=async n=>{const start=reads;while(reads<start+n)await new Promise(r=>setTimeout(r,50));await view.waitForTimeout(250);};
  const badges=()=>view.locator('.hub-update').allInnerTexts(),badge=cell=>view.locator(`.hub-tile.${cell} .hub-update`);
  const pulses=()=>view.evaluate(()=>window.__pulses.slice());
  const runBar=view.getByRole('navigation',{name:'Runs in this pod'}),panel=view.getByRole('complementary',{name:'Selected record'});
  await view.goto(origin+'/#token=contract-token');await view.locator('.hub-tile.decisions').waitFor({timeout:10000});
  await view.evaluate(()=>{window.__pulses=[];const live=new Set();new MutationObserver(()=>{for(const tile of document.querySelectorAll('.hub-tile')){const cell=tile.classList[3];if(tile.classList.contains('signal')){if(!live.has(cell)){live.add(cell);window.__pulses.push(cell);}}else live.delete(cell);}}).observe(document.querySelector('.react-flow__nodes'),{attributes:true,attributeFilter:['class'],subtree:true});});
  await polls(2);assert.deepEqual(await badges(),[],'Existing records must not be signaled on first load or identical polls');
  sharedExtra.shuffle=true;await polls(2);assert.deepEqual(await badges(),[],'Reordered records must not be signaled');
  await runBar.getByRole('button',{name:/r2/}).click();await polls(1);assert.deepEqual(await badges(),[],'Choosing a scope must not create signals');
  sharedExtra.decisions.push({id:'d3',run_id:'r2',title:'Report the bounded contrast',summary:'Report only the target contrast with its interval.',agreed_by:['methods','checker'],evidence_ids:['f2'],created_at:new Date().toISOString()});
  await badge('decisions').filter({hasText:'New'}).waitFor({timeout:6000});
  assert.equal(await view.locator('.hub-tile.decisions').getAttribute('data-update'),'1');assert.match(await view.locator('.hub-tile.decisions').getAttribute('title'),/New/);
  await polls(2);assert.deepEqual(await pulses(),['decisions'],'One bounded pulse per real addition; identical polls do not replay it');
  sharedExtra.summary='Target result revised after the separate check.';
  await badge('results').filter({hasText:'Updated'}).waitFor({timeout:6000});
  assert.deepEqual((await badges()).sort(),['New','Updated'],'Multiple categories keep separate signals');assert.equal(await badge('outputs').count(),0);
  await runBar.getByRole('button',{name:/r1/}).click();await polls(1);assert.deepEqual(await badges(),[],'Another run scope shows no signal for r2 records');
  await runBar.getByRole('button',{name:/All runs/}).click();await badge('decisions').waitFor({timeout:3000});assert.deepEqual((await badges()).sort(),['New','Updated']);
  assert.deepEqual(await pulses(),['decisions','results'],'Scope switches do not fabricate pulses');
  await view.locator('.hub-tile.decisions').focus();await view.keyboard.press('Enter');
  const first=panel.locator('.shared-record').first();
  assert.equal(await first.getAttribute('data-update'),'new');assert.match(await first.innerText(),/New[\s\S]*Report the bounded contrast[\s\S]*Report only the target contrast with its interval[\s\S]*Methods, Checker[\s\S]*Target result/);
  assert.equal(await badge('decisions').count(),0,'Opening the cell acknowledges what it shows');assert.equal(await badge('results').count(),1);
  const focused=await view.evaluate(()=>document.activeElement?.dataset.cell);
  sharedExtra.decisions.push({id:'d4',run_id:'r2',title:'Hold the population claim',summary:'Hold any population claim until a second sample.',agreed_by:['builder'],evidence_ids:['f2']});
  await panel.locator('.shared-record[data-update="new"]').nth(1).waitFor({timeout:6000});
  assert.match(await panel.innerText(),/Hold the population claim/);assert.equal(await badge('decisions').innerText(),'New','A change while the panel is open stays apparent');
  assert.equal(await view.evaluate(()=>document.activeElement?.dataset.cell),focused,'Updates must not move focus');assert.match(await panel.innerText(),/Decisions/);
  await panel.getByRole('button',{name:'Close',exact:true}).click();assert.equal(await badge('decisions').count(),0,'Closing acknowledges the records that were shown');
  await view.locator('.hub-tile.results').click();
  const result=panel.locator('.shared-record[data-update="updated"]');assert.match(await result.innerText(),/Updated[\s\S]*Target result revised after the separate check/);
  assert.equal(await panel.locator('.shared-record').first().getAttribute('data-update'),'updated','Changed records are listed first');
  await panel.getByRole('button',{name:'Close',exact:true}).click();assert.deepEqual(await badges(),[]);
  await view.emulateMedia({reducedMotion:'reduce'});
  sharedExtra.artifacts.push({id:'f4',run_id:'r2',activity_id:'a2',path:'runs/r2/interval.md',label:'Interval note',state:'present',sha256:'ghi'});
  await badge('outputs').filter({hasText:'New'}).waitFor({timeout:6000});
  assert.equal(await view.locator('.hub-tile.outputs polygon').evaluate(el=>getComputedStyle(el).animationName),'none','Reduced motion keeps only the static badge');
  await view.locator('.canvas-area').screenshot({path:resolve(artifacts,'shared-update-badge.png')});
  await view.locator('.hub-tile.outputs').click();assert.match(await panel.locator('.shared-record').first().innerText(),/New[\s\S]*Interval note/);
  await panel.getByRole('button',{name:'Close',exact:true}).click();await view.emulateMedia({reducedMotion:'no-preference'});
  const before=(await pulses()).length;stale=true;await view.getByRole('status',{name:'Pod status'}).filter({hasText:'Observation stale'}).waitFor({timeout:10000});
  sharedExtra.decisions.push({id:'d5',run_id:'r2',title:'Recorded while stale',summary:'Only shown once observation is current.',agreed_by:['methods'],evidence_ids:['f2']});
  await polls(2);assert.equal(await badge('decisions').count(),0,'A stale observation adds no signals');
  stale=false;await badge('decisions').filter({hasText:'New'}).waitFor({timeout:6000});
  assert.equal(await view.locator('.hub-tile.decisions').getAttribute('data-update'),'1','Recovery shows only the genuine change, not a replay');assert.equal((await pulses()).length,before+1);
  assert.deepEqual(viewErrors,[]);
 }finally{sharedExtra.shuffle=false;stale=false;await view.close();}
 await page.evaluate(()=>{window.__flashes=0;const node=document.querySelector('.react-flow__node[data-id="agent:checker"]');let on=false;window.__flashObserver=new MutationObserver(()=>{const out=!!node.querySelector('.message-out');if(out&&!on)window.__flashes++;on=out;});window.__flashObserver.observe(node,{attributes:true,subtree:true,attributeFilter:['class']});});
 const liveAt=Date.now(),liveReads=reads;
 communications=[native('live-cycle','checker','methods'),native('future','builder','methods',-60000),native('unknown-endpoint','builder','nobody'),{...native('unsupported','builder','checker'),evidence_basis:'assumed'}];
 const lineOf=()=>page.evaluate(()=>{const g=document.querySelector('.contact[data-from="checker"][data-to="methods"]');return g?{opacity:+g.style.opacity,edges:document.querySelectorAll('.react-flow__edge').length,dots:document.querySelectorAll('.message-particle').length}:null;});
 await page.locator('.contact[data-from="checker"][data-to="methods"]').waitFor({timeout:5000});
 const fresh=await lineOf();assert.deepEqual(fresh,{opacity:1,edges:1,dots:1},'Only the attributable, supported, non-future message is live: '+JSON.stringify(fresh));
 await page.locator('[data-section=history]>summary').click();
 await page.getByLabel('Pod event history').getByText('Checker → Methods · local receipt').first().waitFor({timeout:5000});
 await page.locator('[data-section=history]>summary').click();
 while(Date.now()-liveAt<9800)await page.waitForTimeout(100);
 const fading=await lineOf();assert(fading&&fading.opacity>0&&fading.opacity<1&&fading.dots===0,'After 8 s the dot stops and the line fades '+JSON.stringify(fading));
 await page.waitForFunction(()=>!document.querySelector('.contact[data-from="checker"][data-to="methods"]'),undefined,{timeout:5000});
 const gone=Date.now()-liveAt;assert(gone>=11500&&gone<=14500,'The line leaves the map about 12 s after its recorded time: '+gone);
 assert(reads-liveReads>=4,'Polls continued with the same records while the line aged out');
 assert.equal(await page.evaluate(()=>{window.__flashObserver.disconnect();return window.__flashes;}),1,'Repeated polls do not replay the message highlight');
 const expiredReads=reads;while(reads===expiredReads)await new Promise(r=>setTimeout(r,50));await page.waitForTimeout(200);
 assert.equal(await page.locator('.react-flow__edge').count(),0,'An expired message does not return on later polls');
 assert.match(await page.getByRole('status',{name:'Pod status'}).innerText(),/Active/);
 communications=[native('before-stale','methods','builder')];
 await page.waitForFunction(()=>document.querySelectorAll('.react-flow__edge').length===1,undefined,{timeout:10000});
 stale=true;await page.getByRole('status',{name:'Pod status'}).filter({hasText:'Observation stale'}).waitFor({timeout:10000});
 assert.equal(await page.locator('.bee-node.is-live,.bee-node.is-moving').count(),0,'Stale observations show no runtime activity');
 assert(await page.locator('.bee-status').evaluateAll(nodes=>nodes.every(node=>node.textContent.includes('unknown'))));
 assert.equal(await page.locator('.react-flow__edge').count(),0);
 assert.equal(await page.locator('animateMotion').count(),0);
 failed=true;await page.getByText('Activity cannot currently be verified.',{exact:true}).waitFor({timeout:10000});
 assert.match(await page.getByRole('status',{name:'Pod status'}).innerText(),/Disconnected/);
 assert(await page.locator('.bee-status').evaluateAll(nodes=>nodes.every(node=>node.textContent.includes('unknown'))));
 assert.equal(await page.locator('.react-flow__edge').count(),0);
 assert.equal(await page.locator('animateMotion').count(),0);
 assert.equal(await page.locator('.bee-node.is-live,.bee-node.is-moving,.message-out,.message-in').count(),0);
 assert.equal(await page.locator('.contact-arrow,.message-particle').count(),0);
 await page.screenshot({path:resolve(artifacts,'disconnected.png'),fullPage:true});
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);assert(reads>=3);
 console.log(JSON.stringify({passed:true,reads,historyReads,hiddenPollingChecked:true,directionalMotionChecked:true,resizeViewChecked:true,sharedUpdatesChecked:true,liveContactLifetimeChecked:true,activeBeeMotionChecked:true,backgroundPageScrollChecked:true,visualScale,errors,externalRequests:external,scope:'Browser contract fixtures, not scientific or real-agent validation'}));
}catch(error){console.error(error);console.error(JSON.stringify({reads,errors,warnings,contacts:communications.map(e=>({id:e.id,ageMs:Date.now()-Date.parse(e.at)})),edges:await page.locator('.react-flow__edge').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('data-id')))}));await page.screenshot({path:resolve(artifacts,'failure.png'),fullPage:true}).catch(()=>{});console.error(await page.locator('.graph').innerText().catch(()=>''));throw error;}finally{await browser.close();server.closeAllConnections();await new Promise(resolve=>server.close(resolve));}
