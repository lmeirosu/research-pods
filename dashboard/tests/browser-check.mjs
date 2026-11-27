// Contract fixtures exercise rendering only. Real-pod validation is recorded separately.
import {createServer} from 'node:http';
import {readFile, mkdir} from 'node:fs/promises';
import {resolve, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {HUB} from '../src/model.js';
const modulePath=process.env.PLAYWRIGHT_MODULE||'playwright';
const {chromium}=await import(modulePath);
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..'),artifacts=process.env.DASHBOARD_QA_DIR||resolve(root,'qa');
await mkdir(artifacts,{recursive:true});
let stage='setup',failed=false,stale=false,reads=0,historyReads=0,historyCursor=1,historyFailures=0,communications=[],agentLimit=3,extraCount=0;
const native=(id,from,to,age=0)=>({id,at:new Date(Date.now()-age).toISOString(),from_agent_id:from,to_agent_id:to,kind:'message',source:'codex.local_collaboration',evidence_basis:'observed_local_message'});
const runtime=state=>({state,freshness:'fresh',source:'browser-test-fixture',observed_at:new Date().toISOString()});
const snapshot=()=>({schema_version:1,revision:stage==='setup'?1:2,history_revision:historyCursor,generated_at:new Date(Date.now()-(stale?60000:0)).toISOString(),pod:{id:'qa-pod',name:'Browser contract test',question:'Can each run retain its own evidence?',framework_version:'test'},status:{state:stage==='setup'?'setup':'active',label:stage==='setup'?'Setting up':'Active · 2 agents'},observer:{state:'connected',source:'test'},
 agents:stage==='setup'?[]:[{id:'methods',name:'Methods',role:'Question and measurement',runtime:runtime('active'),reported:{state:'working',assignment:'Reviewing the measurement',run_id:'r2',activity_id:'a2'}},{id:'builder',name:'Builder',runtime:runtime('active'),reported:{state:'working',assignment:'Running the second experiment',run_id:'r2',activity_id:'a2'}},{id:'checker',name:'Checker',runtime:runtime('idle'),reported:{state:'done',assignment:'Baseline checks saved',run_id:'r1',activity_id:'a1'}},...Array.from({length:extraCount},(_,i)=>({id:'peer-'+i,name:'Researcher '+(i+1),runtime:runtime('idle'),reported:{assignment:'Separate supporting check'}}))].slice(0,agentLimit),
 runs:stage==='setup'?[]:[{id:'r1',title:'Baseline',goal:'Establish the original baseline',state:'complete',summary:'Baseline result, with a limited scope.',decision:'Continue with the target contrast.'},{id:'r2',title:'Target experiment',goal:'Measure the target contrast separately',state:stage==='updated'?'complete':'running',summary:'Target result remains under review.',progress:{completed:stage==='updated'?8:3,total:8}}],
 decisions:stage==='setup'?[]:[{id:'d1',run_id:'r2',title:'Use the separate contrast',summary:'Keep target evidence separate.',agreed_by:['methods','builder'],evidence_ids:['f2']},{id:'d2',run_id:'r2',title:'Require a separate check',summary:'Check the target before acceptance.',agreed_by:['methods','checker'],evidence_ids:['f2']}],
 activities:stage==='setup'?[]:[{id:'a1',run_id:'r1',title:'Baseline analysis',kind:'analysis',state:'done',owner:'checker'},{id:'a2',run_id:'r2',title:'Target analysis',kind:'analysis',state:stage==='updated'?'done':'working',owner:'builder'},...(stage==='updated'?[{id:'a3',run_id:'r2',title:'Separate check',kind:'check',state:'done',owner:'checker'}]:[])],
 links:stage==='setup'?[]:[{id:'l1',run_id:'r1',source:'agent:checker',target:'activity:a1',kind:'assignment',label:'checked',updated_at:'2026-11-14T00:00:00Z'},{id:'l2',run_id:'r2',source:'agent:builder',target:'activity:a2',kind:'assignment',label:'runs',updated_at:'2026-11-14T00:00:00Z'}],
 artifacts:stage==='setup'?[]:[{id:'f1',run_id:'r1',activity_id:'a1',path:'runs/r1/results.json',label:'Baseline result',state:'present',sha256:'abc',updated_at:'2026-11-14T00:00:00Z'},{id:'f2',run_id:'r2',activity_id:'a2',path:'runs/r2/results.json',label:'Target result',state:'present',sha256:'def',updated_at:'2026-11-14T00:00:00Z'},{id:'missing',run_id:'r2',activity_id:'a2',path:'runs/r2/report.md',label:'Missing report',state:'missing'}],
 communications,communication_observer:{state:'available',source:'browser-test-fixture',diagnostics:[]},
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
 }catch(error){res.writeHead(500);res.end(String(error));}
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const origin=`http://127.0.0.1:${server.address().port}`;
const browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
const page=await browser.newPage({viewport:{width:1060,height:1500}}),errors=[],external=[],warnings=[];
page.on('console',message=>{if(['warning','error'].includes(message.type()))warnings.push(message.text());});
page.on('pageerror',error=>errors.push(error.message));page.on('request',req=>{if(!req.url().startsWith(origin)&&!req.url().startsWith('blob:'))external.push(req.url());});
try{
 await page.goto(origin+'/#token=contract-token');
 await page.getByText('The pod is being set up',{exact:true}).waitFor();
 assert.equal(new URL(page.url()).hash,'');
 assert.equal(await page.locator('.bottom-disclosure[open]').count(),0);
 await page.screenshot({path:resolve(artifacts,'setup.png'),fullPage:true});
 communications=[native('initial','methods','builder',15000),{...native('handoff','builder','checker',20000),source:'pod.reported_handoff',evidence_basis:'reported_handoff'}];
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
 await page.evaluate(()=>{delete document.hidden;document.dispatchEvent(new Event('visibilitychange'));});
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
 // Seek only the native SVG animation clock to verify geometric travel, not fake messages.
 const travel=await particle.evaluate(group=>{
  const motion=group.querySelector('animateMotion'),svg=motion.ownerSVGElement;
  const path=group.closest('.react-flow__edge').querySelector('.react-flow__edge-path');
  const start=motion.getStartTime(),length=path.getTotalLength();
  svg.pauseAnimations();
  const sample=fraction=>{
   svg.setCurrentTime(start+1.1*fraction);
   const point=new DOMPoint(0,0).matrixTransform(group.getCTM()).matrixTransform(path.getCTM().inverse());
   const expected=path.getPointAtLength(length*fraction);
   return {x:point.x,y:point.y,error:Math.hypot(point.x-expected.x,point.y-expected.y)};
  };
  const first=sample(.1),second=sample(.6);svg.unpauseAnimations();
  return {first,second,samePath:motion.getAttribute('path')===path.getAttribute('d')};
 });
 assert(travel.samePath);assert(travel.first.error<3&&travel.second.error<3,JSON.stringify(travel));
 assert(Math.hypot(travel.second.x-travel.first.x,travel.second.y-travel.first.y)>20);
 await page.locator('.canvas-area').screenshot({path:resolve(artifacts,'message-direction.png')});
 await page.waitForFunction(()=>document.querySelectorAll('animateMotion').length===0,undefined,{timeout:10000});
 communications.push(native('reverse-contact','methods','builder'));
 await page.locator('.message-particle[data-from="methods"][data-to="builder"]').waitFor({timeout:5000});
 assert.equal(await page.locator('.message-particle[data-from="builder"][data-to="methods"]').count(),0);
 await page.waitForFunction(()=>document.querySelectorAll('animateMotion').length===0,undefined,{timeout:10000});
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
 for(const theme of ['light','dark']){
  await page.emulateMedia({colorScheme:theme});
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
 communications.push(native('reduced-motion-contact','builder','methods'));
 await page.locator('[data-agent=builder].message-out').waitFor({timeout:10000});
 assert.equal(await page.locator('animateMotion').count(),0);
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
 communications=[native('nearly-expired','methods','builder',87000)];
 await page.waitForFunction(()=>document.querySelectorAll('.react-flow__edge').length===1,undefined,{timeout:10000});
 await page.waitForFunction(()=>document.querySelectorAll('.react-flow__edge').length===0,undefined,{timeout:7000});
 assert.match(await page.getByRole('status',{name:'Pod status'}).innerText(),/Active/);
 communications=[native('before-stale','methods','builder')];
 await page.waitForFunction(()=>document.querySelectorAll('.react-flow__edge').length===1,undefined,{timeout:10000});
 stale=true;await page.getByRole('status',{name:'Pod status'}).filter({hasText:'Observation stale'}).waitFor({timeout:10000});
 assert(await page.locator('.bee-status').evaluateAll(nodes=>nodes.every(node=>node.textContent.includes('unknown'))));
 assert.equal(await page.locator('.react-flow__edge').count(),0);
 assert.equal(await page.locator('animateMotion').count(),0);
 failed=true;await page.getByText('Activity cannot currently be verified.',{exact:true}).waitFor({timeout:10000});
 assert.match(await page.getByRole('status',{name:'Pod status'}).innerText(),/Disconnected/);
 assert(await page.locator('.bee-status').evaluateAll(nodes=>nodes.every(node=>node.textContent.includes('unknown'))));
 assert.equal(await page.locator('.react-flow__edge').count(),0);
 assert.equal(await page.locator('animateMotion').count(),0);
 assert.equal(await page.locator('.bee-node.is-live,.message-out,.message-in').count(),0);
 await page.screenshot({path:resolve(artifacts,'disconnected.png'),fullPage:true});
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);assert(reads>=3);
 console.log(JSON.stringify({passed:true,reads,historyReads,hiddenPollingChecked:true,directionalMotionChecked:true,resizeViewChecked:true,backgroundPageScrollChecked:true,errors,externalRequests:external,scope:'Browser contract fixtures, not scientific or real-agent validation'}));
}catch(error){console.error(error);console.error(JSON.stringify({reads,errors,warnings,contacts:communications.map(e=>({id:e.id,ageMs:Date.now()-Date.parse(e.at)})),edges:await page.locator('.react-flow__edge').evaluateAll(nodes=>nodes.map(n=>n.getAttribute('data-id')))}));await page.screenshot({path:resolve(artifacts,'failure.png'),fullPage:true}).catch(()=>{});console.error(await page.locator('.graph').innerText().catch(()=>''));throw error;}finally{await browser.close();server.closeAllConnections();await new Promise(resolve=>server.close(resolve));}
