/* 0.1.3 passive preview: Chrome tab metadata only.
 * No content scripts, DOM, network calls, broker, generation polling or send.
 * One user gesture requests optional origin access; no per-tab BIND.
 * Read exactly locally registered routes, never infer agent readiness. */
"use strict";
importScripts("routes.js");
const ORIGIN={origins:["https://chatgpt.com/*"]};
const ROUTE=/^https:\/\/chatgpt\.com\/c\/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;
const LABEL=/^[A-Z][A-Z0-9]{0,7}$/;
const KEY="ccPassiveSnapshot";
const DEFAULT="CC passive: click once to allow site access; no sending";
let running=null,dirty=false;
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
async function refresh(){
 if(!routes.length){await publish(blank(false,"UNCONFIGURED"),"CFG","CC passive: no valid local route configuration");return;}
 try{
  if(!await chrome.permissions.contains(ORIGIN)){await publish(blank(false,"NO_PERMISSION"),"OFF",DEFAULT);return;}
  // Exact URL match patterns plus exact equality again in inventory.
  // Never query all tabs or persist raw URL/title/page content.
  const tabs=await chrome.tabs.query({url:routes.map(x=>x.route)});
  if(!await chrome.permissions.contains(ORIGIN)){await publish(blank(false,"NO_PERMISSION"),"OFF",DEFAULT);return;}
  const state=inventory(tabs);
  const count=state.agents.filter(a=>a.tabIds.length===1&&a.status!=="DUPLICATE").length;
  const title="CC passive (metadata only): "+state.agents.map(a=>a.id+" "+a.status).join("; ")+(state.sameWindow?"; same window":"")+"; no send";
  await publish(state,String(count)+"/"+routes.length,title);
 }catch(_){
  await publish(blank(false,"UNKNOWN"),"ERR","CC passive: metadata unavailable; no action");
 }
}
function schedule(){
 dirty=true;
 if(running)return running;
 running=(async()=>{
  while(dirty){dirty=false;await refresh();}
 })().catch(()=>{}).finally(()=>{running=null;if(dirty)void schedule();});
 return running;
}
// Request only from an explicit click. Chrome may show an origin-wide
// permission dialog; the code uses the locally allowlisted exact URLs only.
chrome.action.onClicked.addListener(()=>{
 if(!routes.length){void schedule();return;}
 // No await before request: preserve the genuine user gesture.
 return chrome.permissions.request(ORIGIN).then(()=>schedule(),()=>schedule());
});
chrome.runtime.onInstalled.addListener(()=>schedule());
chrome.runtime.onStartup.addListener(()=>schedule());
chrome.permissions.onAdded.addListener(()=>schedule());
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
