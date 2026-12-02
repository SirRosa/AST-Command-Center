/* CC-E exact-document candidate capture. No tab creation, send, history,
 * page content, private API, permission request, or automatic registration.
 * Import only from the trusted owner of an explicitly authorized bootstrap.
 * The finite V017 worker is not changed or enabled by this module. */
"use strict";
const SelfAddress = (() => {
 const ORIGIN={origins:["https://chatgpt.com/*"]};
 const ROOT="https://chatgpt.com/";
 const ROUTE=/^https:\/\/chatgpt\.com\/c\/[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
 const ID=/^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$/;
 const DOC=/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
 const KEYS=["agent","challenge","generation","manifest_digest","project","request_id"];
 const hex=(v,n)=>typeof v==="string"&&v.length===n&&/^[a-f0-9]+$/.test(v);
 const number=v=>Number.isSafeInteger(v)&&v>=0;
 const unknown=()=>({status:"UNKNOWN"});
 function binding(v){
  return v&&Object.keys(v).sort().join(",")===KEYS.join(",")
   &&["project","agent","generation","request_id"].every(k=>typeof v[k]==="string"&&ID.test(v[k]))
   &&hex(v.challenge,32)&&hex(v.manifest_digest,64);
 }
 // Browser-owned tabId/windowId MUST be the result of that owner's exact
 // creation, never a current-tab lookup or supplied by the conversation.
 async function begin(api,ticket,ownedTab,{now=Date.now,maxAge=120000}={}){
  if(!binding(ticket)||!ownedTab||!number(ownedTab.id)||!number(ownedTab.windowId)
    ||!Number.isSafeInteger(maxAge)||maxAge<1000||maxAge>120000)return null;
  const id=ownedTab.id,win=ownedTab.windowId,expires=now()+maxAge;
  let revoked=false,closed=false,documentId=null,candidate=null,started=false,taken=false;
  const listeners=[];
  const on=(event,callback)=>{event.addListener(callback);listeners.push([event,callback]);};
  const revoke=()=>{revoked=true;};
  const sameTab=x=>x===id;
  function close(){
   closed=true;
   for(const [e,f] of listeners.splice(0))e.removeListener(f);
  }
  function valid(){return !revoked&&!closed&&now()<expires;}
  function check(v){if(!v)throw Error("SELF_ADDRESS_UNKNOWN");}
  async function tab(url){
   check(valid()&&await api.permissions.contains(ORIGIN));
   const t=await api.tabs.get(id);
   check(valid()&&t.id===id&&t.windowId===win&&t.url===url&&!t.pendingUrl
     &&t.active===false&&!t.pinned&&!t.discarded&&!t.incognito&&t.status==="complete");
   return t;
  }
  async function document(url,expected){
   check(valid());
   const target=expected?{tabId:id,documentIds:[expected]}:{tabId:id,frameIds:[0]};
   // Only the current address of the exact authorized main document.
   // No text, DOM, storage, cookies, responses, or application internals.
   const rows=await api.scripting.executeScript({target,world:"ISOLATED",
      func:()=>location.href});
   check(valid()&&Array.isArray(rows)&&rows.length===1&&rows[0].frameId===0
     &&typeof rows[0].documentId==="string"&&DOC.test(rows[0].documentId)
     &&(!expected||rows[0].documentId===expected)&&rows[0].result===url);
   return rows[0].documentId;
  }
  try{
   on(api.permissions.onRemoved,()=>revoke());
   on(api.tabs.onActivated,x=>{if(sameTab(x.tabId))revoke();});
   for(const k of ["onDetached","onAttached","onRemoved"])
    on(api.tabs[k],x=>{if(sameTab(x))revoke();});
   on(api.tabs.onReplaced,(added,removed)=>{if(sameTab(added)||sameTab(removed))revoke();});
   on(api.tabs.onUpdated,(tabId,change)=>{
    if(!sameTab(tabId))return;
    if(change.pendingUrl||change.status==="loading"||change.pinned===true
      ||change.discarded===true){revoke();return;}
    if(Object.hasOwn(change,"url")){
     if(!started||typeof change.url!=="string"){revoke();return;}
     // Exactly one initial same-document root -> canonical chat address.
     // Any second URL transition (including back/forward) invalidates proof.
     if(candidate!==null||!ROUTE.test(change.url)){revoke();return;}
     candidate=change.url;
    }
   });
   await tab(ROOT);
   documentId=await document(ROOT,null);
   await tab(ROOT);
   check(valid());
   started=true;
  }catch(_){close();return null;}
  return Object.freeze({
   close,
   async capture(){
    if(taken||!valid()||!candidate){taken=true;close();return unknown();}
    taken=true;
    try{
     const route=candidate;
     await tab(route);
     await document(route,documentId);
     const matches=await api.tabs.query({url:[route]});
     check(valid()&&Array.isArray(matches)&&matches.length===1
       &&matches[0].id===id&&matches[0].url===route&&!matches[0].pendingUrl);
     await tab(route);
     await document(route,documentId);
     check(valid());
     // Private candidate for paired local owner only, never status/console.
     return {...ticket,status:"CANDIDATE",tab_id:id,window_id:win,
       document_id:documentId,route,observed_at_ms:now()};
    }catch(_){return unknown();}
    finally{close();}
   }
  });
 }
 return Object.freeze({begin});
})();
if(typeof module!=="undefined")module.exports=SelfAddress;
