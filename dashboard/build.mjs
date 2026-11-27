import {build} from 'esbuild';
import {mkdir, copyFile, readFile, readdir, writeFile, mkdtemp, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import {dirname, join} from 'node:path';
const root=dirname(fileURLToPath(import.meta.url));
const check=process.argv.includes('--check');
const destination=join(root,'../src/research_pods/web/assets');
const output=check?await mkdtemp(join(tmpdir(),'pod-bundle-check-')):destination;
try {
await mkdir(join(output,'assets'),{recursive:true});
await build({absWorkingDir:root,entryPoints:['src/main.jsx'],bundle:true,outfile:join(output,'assets/app.js'),format:'esm',minify:true,legalComments:'eof',target:['es2022'],define:{'process.env.NODE_ENV':'"production"'}});
await copyFile(join(root,'index.html'),join(output,'index.html'));
const notices=[],lock=JSON.parse(await readFile(join(root,'package-lock.json'),'utf8'));
for(const [location,entry] of Object.entries(lock.packages)){
 if(!location||entry.dev)continue;
 const directory=join(root,location),pkg=JSON.parse(await readFile(join(directory,'package.json'),'utf8'));
 const licenses=(await readdir(directory)).filter(name=>/^(licen[sc]e|copying)(\.|-|$)/i.test(name));
 if(!licenses.length)throw new Error(`Missing license notice for ${pkg.name}`);
 notices.push(`## ${pkg.name} ${pkg.version}\n\n${(await Promise.all(licenses.map(name=>readFile(join(directory,name),'utf8')))).join('\n')}`);
}
await writeFile(join(output,'THIRD-PARTY-LICENSES.txt'),notices.join('\n\n'));
if(check){
 for(const name of ['index.html','assets/app.js','assets/app.css','THIRD-PARTY-LICENSES.txt']){
  if(!(await readFile(join(output,name))).equals(await readFile(join(destination,name))))throw new Error(`Bundled ${name} is stale; run npm --prefix dashboard run build`);
 }
}
console.log(check?'Bundled dashboard matches source.':'Built local dashboard in src/research_pods/web/assets; no runtime Node.js or CDN dependency.');
} finally { if(check)await rm(output,{recursive:true,force:true}); }
