import {chromium} from '../dashboard/node_modules/playwright/index.mjs';
import {mkdir,writeFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const [url,output]=process.argv.slice(2);await mkdir(output,{recursive:true});
const browser=await chromium.launch({headless:true,...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{})});
const errors=[];
try{
 for(const [name,width,height] of [['desktop',1280,1000],['mobile',390,844]]){
  const page=await browser.newPage();page.on('pageerror',e=>errors.push(e.message));
  await page.setViewportSize({width,height});await page.goto(url);
  const panel=page.getByRole('region',{name:'Research direction'});await panel.waitFor();
  await panel.getByText('Chosen next step:',{exact:false}).waitFor();
  const summary=panel.locator('summary').first();await summary.focus();await page.keyboard.press('Enter');
  await panel.getByText('Strongest rival',{exact:true}).first().waitFor();
  const lineage=panel.locator('.research-lineage');await lineage.locator(':scope > summary').focus();await page.keyboard.press('Enter');
  await lineage.getByText('Recorded interpretation · f1',{exact:true}).waitFor();
  assert.match(await lineage.innerText(),/Authored arithmetic/);
  assert(await lineage.getByRole('button',{name:'Inspect registered output'}).count()>=1);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await lineage.locator(':scope > summary').click();
  const audits=panel.locator('.research-audits');await audits.locator(':scope > summary').click();
  await audits.getByText('supported within scope · complete coverage',{exact:true}).waitFor();
  assert.match(await audits.innerText(),/Error mechanism and practical adequacy/);
  await audits.getByText('Inspection method and source revisions',{exact:true}).click();
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await audits.locator(':scope > summary').click();
  const memory=panel.locator('.research-memory');await memory.locator(':scope > summary').click();
  await memory.getByText('Scientific positions',{exact:true}).waitFor();
  await memory.getByText('Operational experience',{exact:true}).waitFor();
  assert.match(await memory.innerText(),/historical execution/);
  assert.match(await memory.innerText(),/target-context requirement remains unmet/);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await memory.locator(':scope > summary').click();
  const reading=panel.locator('.research-reading');await reading.locator(':scope > summary').click();
  await reading.getByText('Recorded change',{exact:true}).waitFor();
  assert.match(await reading.innerText(),/selected sections/);
  assert.match(await reading.innerText(),/not a measured belief update/);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await panel.screenshot({path:output+'/'+name+'.png'});
  if(name==='desktop'){
   await lineage.locator(':scope > summary').click();
   await lineage.getByRole('button',{name:'Inspect registered output'}).first().click();
   await page.getByLabel('Output preview').waitFor();
   assert.match(await page.getByLabel('Output preview').innerText(),/criterion_met/);
   // A browser-only fault tests stale presentation; the preserved pod is unchanged.
   await page.route('**/api/research',route=>route.fulfill({status:400,contentType:'application/json',body:JSON.stringify({error:'Invalid research ledger (test fault)'})}));
   await panel.getByRole('alert').waitFor({timeout:10000});
   assert.match(await panel.getByRole('alert').innerText(),/retained view may be stale/);
   assert(await panel.getByText('Chosen next step:',{exact:false}).isVisible());
   await page.screenshot({path:output+'/read-failure.png',fullPage:true});
  }
  await page.close();
  if(name==='desktop'){
   const standalone=await browser.newPage();
   await standalone.route('**/api/research',async route=>{
    const response=await route.fetch(),data=await response.json();
    const m={...data.memories.find(r=>r.kind==='operational'),basis_refs:[],missing_basis:['Browser fixture: historical receipt not staged.']};
    delete m.direction_id;
    await route.fulfill({response,json:{...data,current:null,choice:null,directions:[],sources:[],findings:[],audits:[],audit_results:[],readings:[],memories:[m],memory_health:{}}});
   });
   await standalone.goto(url);
   const records=standalone.getByRole('region',{name:'Research records'});
   await records.locator('.research-memory > summary').click();
   await records.getByText('Operational experience',{exact:true}).waitFor();
   assert.match(await records.innerText(),/No scientific memory recorded/);
   await standalone.close();
  }
 }
 assert.deepEqual(errors,[]);await writeFile(output+'/result.json',JSON.stringify({status:'passed',views:['desktop','mobile'],errors},null,2));
}finally{await browser.close();}
