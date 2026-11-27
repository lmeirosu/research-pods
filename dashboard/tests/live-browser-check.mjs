// Read-only integration check against an already-running real pod. Never starts agents.
import {readFile,mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import assert from 'node:assert/strict';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const pod=process.env.LIVE_POD_PATH;if(!pod)throw new Error('Set LIVE_POD_PATH.');
const state=JSON.parse(await readFile(resolve(pod,'.pod/dashboard.json'),'utf8'));
const dir=process.env.DASHBOARD_QA_DIR;if(dir)await mkdir(dir,{recursive:true});
const browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
const page=await browser.newPage({viewport:{width:1060,height:1500}}),errors=[];
const inspectedOutputs=[];
let clockReplay=null;
page.on('pageerror',error=>errors.push(error.message));
try{
 await page.goto(state.url);
 await page.getByRole('navigation',{name:'Runs in this pod'}).waitFor({timeout:15000});
 await page.waitForTimeout(300);
 const data=await page.evaluate(async()=>{const response=await fetch('/api/snapshot',{headers:{Authorization:'Bearer '+sessionStorage.getItem('research-pods-token')}});return response.json();});
 assert.equal(new URL(page.url()).hash,'');
 assert.equal(await page.locator('.bottom-disclosure[open]').count(),0);
 assert.equal(await page.locator('.bee-node').count(),data.agents.length);
 assert.equal(await page.locator('.react-flow__node').count(),data.agents.length+2);
 assert.equal(await page.locator('.work-node,[data-activity]').count(),0);
 assert(!await page.getByRole('status',{name:'Pod status'}).innerText().then(text=>text.includes('Disconnected')));
 if(data.agents.length){await page.locator('.bee-node').first().click();assert(await page.getByRole('complementary',{name:'Selected record'}).isVisible());await page.getByLabel('Agent activity history').locator('li').first().waitFor();if(dir)await page.locator('.main').screenshot({path:resolve(dir,'agent-history.png')});await page.getByRole('button',{name:'Close',exact:true}).click();}
 await page.locator('[data-section=results]>summary').click();
 for(const run of data.runs){
  const output=data.artifacts.find(file=>file.run_id===run.id&&file.path.endsWith('/results.json')&&file.state==='present');
  if(!output)continue;
  await page.getByRole('navigation',{name:'Runs in this pod'}).locator('.run-choice').filter({hasText:run.id}).click();
  await page.locator('.output-button').filter({hasText:output.label||output.path}).click();
  await page.getByLabel('Output preview').waitFor();
  const rendered=JSON.parse(await page.getByLabel('Output preview').innerText());
  assert.deepEqual(rendered,JSON.parse(await readFile(resolve(pod,output.path),'utf8')));
  assert.match(await page.locator('.results-head').innerText(),new RegExp(run.id));
  inspectedOutputs.push(run.id);
  await page.getByRole('button',{name:'Close preview',exact:true}).click();
 }
 await page.locator('[data-section=history]>summary').click();
 const history=page.getByLabel('Pod event history');
 const initialEvents=await history.locator('li').count();
 if(await history.getByRole('button',{name:'Load earlier events'}).count()){await history.getByRole('button',{name:'Load earlier events'}).click();await page.waitForFunction(n=>document.querySelectorAll('[aria-label="Pod event history"] li').length>n,initialEvents);}
 const lastRun=inspectedOutputs.at(-1),agreements=(data.decisions||[]).filter(d=>d.run_id===lastRun);
 const decision=await page.locator('.hub-tile.decisions').innerText();assert(decision.includes(agreements.length+' agreed'));
 await page.locator('.hub-tile.goal').click();assert((await page.getByRole('complementary',{name:'Selected record'}).innerText()).includes(data.runs.find(r=>r.id===lastRun)?.goal||'No goal recorded'));await page.getByRole('button',{name:'Close',exact:true}).click();
 await page.locator('[data-section=history]>summary').click();await page.locator('[data-section=results]>summary').click();
 assert.equal(await page.locator('.bottom-disclosure[open]').count(),0);
 if(dir){await page.screenshot({path:resolve(dir,'real-pod.png'),fullPage:true});await page.locator('.canvas-area').screenshot({path:resolve(dir,'pod-map.png')});}
 // Isolated clock replay of this real snapshot: source event times stay unchanged.
 // Only generation time advances so expiry is tested independently of stale-server handling.
 const recentBefore=(data.communications||[]).filter(event=>{const age=Date.now()-Date.parse(event.at);return age>=0&&age<90000;}).length;
 const replayNow=Math.max(Date.now(),...(data.communications||[]).map(event=>Date.parse(event.at)).filter(Number.isFinite))+91000;
 let resolveReplay;const replaySeen=new Promise(resolve=>resolveReplay=resolve);
 await page.route('**/api/snapshot',async route=>{await route.fulfill({json:{...data,generated_at:new Date(replayNow).toISOString()}});resolveReplay();});
 await page.clock.setFixedTime(new Date(replayNow));
 await replaySeen;
 await page.waitForFunction(()=>document.querySelectorAll('.react-flow__edge').length===0&&!/stale|Disconnected/i.test(document.querySelector('[aria-label="Pod status"]').textContent),undefined,{timeout:10000});
 assert.equal(await page.locator('animateMotion').count(),0);
 assert(!/stale|Disconnected/i.test(await page.getByRole('status',{name:'Pod status'}).innerText()));
 clockReplay={scope:'Captured real snapshot with simulated current time; not a new live observation',recent_events_before:recentBefore,advanced_past_latest_event_seconds:91,edges_after:0,snapshot_generation_advanced:true,event_timestamps_unchanged:true};
 if(dir)await page.screenshot({path:resolve(dir,'real-snapshot-expired-replay.png'),fullPage:true});
 assert.deepEqual(errors,[]);
 const result={passed:true,pod_id:data.pod.id,agent_count:data.agents.length,runs:data.runs.map(run=>({id:run.id,state:run.state})),runtime:data.agents.map(agent=>({id:agent.id,state:agent.runtime?.state,source:agent.runtime?.source,freshness:agent.runtime?.freshness})),status:data.status,communication_observer:data.communication_observer?.state,communication_count:data.communications?.length||0,inspectedOutputs,agreed_decision_count:data.decisions?.length||0,goals:data.runs.map(r=>({id:r.id,goal:r.goal||null})),clockReplay,errors};
 if(dir)await writeFile(resolve(dir,'live-browser-results.json'),JSON.stringify(result,null,2)+'\n');
 console.log(JSON.stringify(result,null,2));
}finally{await browser.close();}
