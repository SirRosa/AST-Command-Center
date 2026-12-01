/* 0.1.7: Chrome tab metadata plus explicit, bounded local test transport.
 * No content scripts, remote API, or conversation output collection.
 * One user gesture requests optional origin access; no per-tab BIND.
 * Read exactly locally registered routes, never infer agent readiness. */
"use strict";
importScripts("routes.js","config.js","transport.js","temporary_tabs.js");
const ORIGIN={origins:["https://chatgpt.com/*"]};
const ROUTE=/^https:\/\/chatgpt\.com\/c\/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;
const LABEL=/^[A-Z][A-Z0-9]{0,7}$/;
const KEY="ccPassiveSnapshot", ALARM="cc-passive-local-view", SAMPLE_TTL=75000;
const DEFAULT="CC passive: click once to allow site access; no sending";
let running=null,dirty=false,queueRequested=false;
function validRoutes(value){
 if(!Array.isArray(value)||value.length<1||value.length>16)return [];
 if(value.some(x=>!x||typeof x!=="object"||Object.keys(x).sort().join(",")!=="id,route"||!LABEL.test(x.id)||!ROUTE.test(x.route)))return [];
 if(new Set(value.map(x=>x.id)).size!==value.length||new Set(value.map(x=>x.route)).size!==value.length)return [];
 return value.map(x=>({id:x.id,route:x.route}));
}
const routes=validRoutes(CC_PASSIVE_ROUTES);
function inventory(tabs){
 const groups=routes.map(({id,route})=>{
  const exact=tabs.filter(t=>t.url===route&&Number.isInteger(t.id)&&t.id>=0&&Number.isInteger(t.windowId)&&t.windowId>=0);
  const seen=new Set(exact.map(t=>t.id));
  const status=exact.length===0?"MISSING":exact.length!==1||seen.size!==1?"DUPLICATE":exact[0].pendingUrl?"NAVIGATING":exact[0].discarded?"DISCARDED":exact[0].status!=="complete"?"LOADING":exact[0].active===true?"ACTIVE":"BACKGROUND";
  return {id,status,tabIds:[...seen],windowIds:[...new Set(exact.map(t=>t.windowId))]};
 });
 const present=groups.filter(g=>g.tabIds.length===1&&g.status!=="DUPLICATE");
 const sameWindow=present.length===groups.length&&groups.length>1&&new Set(present.flatMap(g=>g.windowIds)).size===1;
 return {permission:true,agents:groups,sameWindow};
}
async function badge(tabId,text,title){
 try{
  const args=tabId===null?{}:{tabId};
  await chrome.action.setBadgeText({...args,text});
  await chrome.action.setTitle({...args,title});
 }catch(_){/* tab may have closed; no page interaction */}
}
async function priorIds(){
 try{
  const prev=(await chrome.storage.session.get(KEY))[KEY];
  if(!Array.isArray(prev?.agents))return [];
  return [...new Set(prev.agents.flatMap(x=>Array.isArray(x.tabIds)?x.tabIds:[]).filter(n=>Number.isInteger(n)&&n>=0))];
 }catch(_){return [];}
}
async function publish(snapshot,globalText,title){
 const old=await priorIds();
 const current=snapshot.agents.flatMap(a=>a.tabIds);
 for(const id of old)if(!current.includes(id))await badge(id,"",DEFAULT);
 await chrome.storage.session.set({[KEY]:snapshot});
 await badge(null,globalText,title);
 const codes={ACTIVE:"ON",BACKGROUND:"BG",DUPLICATE:"DP",NAVIGATING:"NV",DISCARDED:"DS",LOADING:"LD",MISSING:"--"};
 for(const a of snapshot.agents){
  for(const id of a.tabIds)await badge(id,(a.id.slice(0,1)+":"+codes[a.status]),title);
 }
}
function blank(permission,status){
 return {permission,agents:routes.map(x=>({id:x.id,status,tabIds:[],windowIds:[]})),sameWindow:false};
}
// Read-only bounded sample; the only network destination is the paired
// loopback broker. One alarm per minute when exact registered tabs exist.
const QUEUE_STATES=new Set(["IDLE","WORKING","DISPATCHING","UNCERTAIN"]);
const HASH=/^[a-f0-9]{64}$/;
async function queueSample(){
 const endpoint=typeof CFG==="object"?CFG.endpoint:"";
 const token=typeof CFG==="object"?CFG.token:"";
 if(typeof endpoint!=="string"||!/^http:\/\/127\.0\.0\.1:[0-9]{4,5}$/.test(endpoint)||typeof token!=="string"||!/^[A-Za-z0-9_-]{32,100}$/.test(token))return null;
 const port=Number(endpoint.slice(endpoint.lastIndexOf(":")+1));
 if(port<1024||port>65535)return null;
 try{
  const agents=await Promise.all(routes.map(async x=>({id:x.id,route_sha256:Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(x.route))),b=>b.toString(16).padStart(2,"0")).join("")})));
  const response=await fetch(endpoint+"/passive-view",{method:"POST",headers:{"Authorization":"Bearer "+token,"Content-Type":"application/json"},body:JSON.stringify({schema:1,agents}),cache:"no-store",redirect:"error",signal:AbortSignal.timeout(2500)});
  if(!response.ok)return null;
  const v=await response.json();
  if(!v||Object.keys(v).sort().join(",")!=="agents,paused,project_paused,schema"||v.schema!==1||typeof v.paused!=="boolean"||typeof v.project_paused!=="boolean"||!Array.isArray(v.agents)||v.agents.length!==routes.length)return null;
  const expected=new Map(agents.map(x=>[x.id,x.route_sha256]));
  for(const a of v.agents){
   if(!a||Object.keys(a).sort().join(",")!=="blocked,id,queued,route_sha256,state,uncertain"||!expected.has(a.id)||!HASH.test(a.route_sha256)||a.route_sha256!==expected.get(a.id)||!QUEUE_STATES.has(a.state)||!["queued","blocked","uncertain"].every(k=>Number.isSafeInteger(a[k])&&a[k]>=0))return null;
   expected.delete(a.id);
  }
  if(expected.size)return null;
  return {sampledAt:Date.now(),paused:v.paused,projectPaused:v.project_paused,agents:v.agents.map(({id,state,queued,blocked,uncertain})=>({id,state,queued,blocked,uncertain}))};
 }catch(_){return null;}
}
async function samplingAlarm(enabled){
 if(!enabled){await chrome.alarms.clear(ALARM);return;}
 const old=await chrome.alarms.get(ALARM);
 if(!old||old.periodInMinutes!==1)await chrome.alarms.create(ALARM,{delayInMinutes:1,periodInMinutes:1});
}
const eligible=state=>state.permission===true&&state.agents.length===routes.length&&routes.length>0&&state.agents.every(a=>a.tabIds.length===1&&["ACTIVE","BACKGROUND"].includes(a.status));
const browserKey=state=>JSON.stringify({permission:state?.permission,agents:state?.agents,sameWindow:state?.sameWindow});
async function refresh(sampleQueue=false){
 if(!routes.length){await samplingAlarm(false);await publish(blank(false,"UNCONFIGURED"),"CFG","CC passive: no valid local route configuration");return;}
 try{
  if(!await chrome.permissions.contains(ORIGIN)){await samplingAlarm(false);await publish(blank(false,"NO_PERMISSION"),"OFF",DEFAULT);return;}
  // Exact URL match patterns plus exact equality again in inventory.
  // Never query all tabs or persist raw URL/title/page content.
  const tabs=await chrome.tabs.query({url:routes.map(x=>x.route)});
  if(!await chrome.permissions.contains(ORIGIN)){await samplingAlarm(false);await publish(blank(false,"NO_PERMISSION"),"OFF",DEFAULT);return;}
  const state=inventory(tabs);
  const allowed=eligible(state);
  // A missing registered tab is expected in the explicitly scoped temporary
  // tab pilot. Local alarm traffic does not open a tab without a broker offer.
  const temporaryEnabled=typeof temporaryCycle==="function"&&routes.length===2&&routes.map(x=>x.id).sort().join(",")==="A,B";
  await samplingAlarm(allowed||temporaryEnabled);
  // Only install/startup/consent or the minute alarm requests a local sample.
  // Ordinary tab events never cause broker traffic. Samples are discarded
  // on browser identity/state change, permission loss, expiry or RPC failure.
  if((allowed||temporaryEnabled)&&sampleQueue){
   state.queue=await queueSample();
   if(!await chrome.permissions.contains(ORIGIN)){await samplingAlarm(false);await publish(blank(false,"NO_PERMISSION"),"OFF",DEFAULT);return;}
   const fresh=inventory(await chrome.tabs.query({url:routes.map(x=>x.route)}));
   if(browserKey(fresh)!==browserKey(state)){
    await samplingAlarm(eligible(fresh)||temporaryEnabled);
    return await publish(fresh,"?","CC passive: tab set changed during Queue sample; no send");
   }
  }else if(allowed){
   const prev=(await chrome.storage.session.get(KEY))[KEY];
   const q=prev?.queue,age=q?Date.now()-q.sampledAt:Infinity;
   if(browserKey(prev)===browserKey(state)&&Number.isFinite(age)&&age>=0&&age<=SAMPLE_TTL)state.queue=q;
  }
  const count=state.agents.filter(a=>a.tabIds.length===1&&a.status!=="DUPLICATE").length;
  // A read-only server and a one-shot transport server are mutually
  // exclusive. Only the latter returns an explicit scoped target offer.
  // Never send based on inventory or Queue IDLE.
  if(sampleQueue&&state.queue===null){
   if(temporaryEnabled)state.transport=await temporaryCycle(routes,ORIGIN);
   if(!state.transport&&allowed&&typeof boundedTransport==="function")state.transport=await boundedTransport(state,routes,ORIGIN);
  }
  const q=state.queue;
  const title="CC passive: "+state.agents.map(a=>a.id+" "+a.status).join("; ")+(state.sameWindow?"; same window":"")+(q?"; Queue sample "+(q.paused||q.projectPaused?"PAUSED":"OPEN")+"; "+q.agents.map(a=>a.id+" "+a.state+" q="+a.queued+" blocked="+a.blocked+" uncertain="+a.uncertain).join("; "):allowed?(sampleQueue?"; local Queue unavailable":"; local Queue awaiting sample"):"; local Queue suspended")+(state.transport?"; transport "+state.transport:"; no send");
  await publish(state,String(count)+"/"+routes.length,title);
 }catch(_){
  await samplingAlarm(false).catch(()=>{});
  await publish(blank(false,"UNKNOWN"),"ERR","CC passive: metadata unavailable; no action");
 }
}
function schedule(sampleQueue=false){
 dirty=true;queueRequested ||= sampleQueue===true;
 if(running)return running;
 running=(async()=>{
  while(dirty){dirty=false;const sample=queueRequested;queueRequested=false;await refresh(sample);}
 })().catch(()=>{}).finally(()=>{running=null;if(dirty)void schedule();});
 return running;
}
// Request only from an explicit click. Chrome may show an origin-wide
// permission dialog; the code uses the locally allowlisted exact URLs only.
chrome.action.onClicked.addListener(()=>{
 if(!routes.length){void schedule();return;}
 // No await before request: preserve the genuine user gesture.
 return chrome.permissions.request(ORIGIN).then(()=>schedule(true),()=>schedule());
});
chrome.runtime.onInstalled.addListener(()=>schedule(true));
chrome.runtime.onStartup.addListener(()=>schedule(true));
chrome.permissions.onAdded.addListener(()=>schedule(true));
chrome.alarms.onAlarm.addListener(a=>{if(a.name===ALARM)return schedule(true);});
chrome.permissions.onRemoved.addListener(()=>schedule());
chrome.tabs.onCreated.addListener(()=>schedule());
chrome.tabs.onRemoved.addListener(()=>schedule());
chrome.tabs.onReplaced.addListener(()=>schedule());
chrome.tabs.onActivated.addListener(()=>schedule());
chrome.tabs.onAttached.addListener(()=>schedule());
chrome.tabs.onDetached.addListener(()=>schedule());
chrome.tabs.onUpdated.addListener((_id,change)=>{
 if(["url","pendingUrl","status","discarded"].some(k=>Object.prototype.hasOwnProperty.call(change,k)))return schedule();
});
