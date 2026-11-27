export function startPolling({task,onValue,onError=()=>{},onPause=()=>{},interval,page=document,clock=globalThis}){
 let stopped=false,timer,controller,generation=0;
 const cancel=()=>{generation++;clock.clearTimeout(timer);controller?.abort();};
 async function poll(){
  if(stopped||page.hidden)return;
  const current=++generation;controller=new AbortController();
  try{const value=await task(controller.signal);if(current===generation&&!stopped)onValue(value);}
  catch(error){if(current===generation&&!stopped)onError(error);}
  finally{if(current===generation&&!stopped&&!page.hidden)timer=clock.setTimeout(poll,interval);}
 }
 function visibility(){cancel();onPause();if(!page.hidden)poll();}
 page.addEventListener('visibilitychange',visibility);
 if(page.hidden)onPause();else poll();
 return()=>{stopped=true;cancel();page.removeEventListener('visibilitychange',visibility);};
}
