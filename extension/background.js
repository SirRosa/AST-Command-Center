const API="http://127.0.0.1:8765";
let running=false;
async function api(path,body){
  const {token}=await chrome.storage.local.get("token");
  if(!token) throw Error("not paired");
  const res=await fetch(API+path,{method:body===undefined?"GET":"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body)});
  if(!res.ok)throw Error("local server rejected request");
  return res.json();
}
async function tick(){
  if(running)return;running=true;
  let job=null,invoked=false;
  try{
    const {enabled}=await chrome.storage.local.get("enabled");
    if(!enabled)return;
    const state=await api("/state");
    if(state.paused||state.mode==="manual")return;
    const targets=new Set(state.targets||[]);
    const available=(await chrome.tabs.query({})).filter(t=>targets.has(t.url)&&!t.active&&!t.discarded&&t.status==="complete").map(t=>t.url);
    if(!available.length)return;
    ({job}=await api("/claim",{available}));if(!job)return;
    const allowed=state.mode==="fixture"?/^http:\/\/127\.0\.0\.1:\d+\/fixture\/[a-z0-9-]+$/:/^https:\/\/chatgpt\.com\/c\/[a-f0-9-]{36}$/;
    if(!allowed.test(job.url))throw Error("invalid target");
    const tabs=(await chrome.tabs.query({})).filter(t=>t.url===job.url);
    // Existing registered tabs only; do not activate, focus, or create a live agent implicitly.
    if(tabs.length!==1||tabs[0].active||tabs[0].discarded||tabs[0].status!=="complete"){
      await api("/finish",{event_id:job.event_id,lease:job.lease,outcome:"NOT_SENT",reason:"TAB_NOT_READY"});job=null;return;
    }
    const tab=tabs[0];
    await chrome.scripting.executeScript({target:{tabId:tab.id},files:["transport.js"]});
    const check=await chrome.tabs.get(tab.id);
    const fresh=await api("/state");
    if(fresh.paused||(fresh.paused_projects||[]).includes(job.project)||check.active||check.url!==job.url||check.discarded){
      await api("/finish",{event_id:job.event_id,lease:job.lease,outcome:"NOT_SENT",reason:"TAB_NOT_READY"});job=null;return;
    }
    invoked=true;
    const result=await chrome.scripting.executeScript({target:{tabId:tab.id},func:async(url,prompt)=>({outcome:await globalThis.astDeliver(url,prompt),reason:globalThis.astTransportReason}),args:[job.url,job.prompt]});
    const report=result.length===1?result[0].result:null;
    const outcome=["SENT","NOT_SENT","UNCERTAIN"].includes(report?.outcome??report)?(report?.outcome??report):"UNCERTAIN";
    const reason=typeof report?.reason==="string"?report.reason:"TRANSPORT_RESULT";
    await api("/finish",{event_id:job.event_id,lease:job.lease,outcome,reason});job=null;
  }catch{
    if(job)try{await api("/finish",{event_id:job.event_id,lease:job.lease,outcome:invoked?"UNCERTAIN":"NOT_SENT",reason:invoked?"POST_INJECTION_ERROR":"PRE_INJECTION_ERROR"});}catch{}
  }finally{running=false;}
}
chrome.runtime.onInstalled.addListener(()=>chrome.alarms.create("dispatch",{periodInMinutes:0.5}));
chrome.runtime.onStartup.addListener(()=>chrome.alarms.create("dispatch",{periodInMinutes:0.5}));
chrome.alarms.onAlarm.addListener(a=>{if(a.name==="dispatch")void tick();});
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
  if(sender.id!==chrome.runtime.id)return;
  (async()=>{
    if(msg.type==="state")return api("/state");
    if(msg.type==="pause")return api("/pause",{paused:msg.paused});
    if(msg.type==="tick"){await tick();return {ok:true};}
    throw Error("unknown message");
  })().then(reply,()=>reply({error:"Local dispatcher unavailable or not paired."}));
  return true;
});
