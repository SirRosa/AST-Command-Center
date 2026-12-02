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
 const KEY="ccSelfAddressOwnerV1";
 const hex=(v,n)=>typeof v==="string"&&v.length===n&&/^[a-f0-9]+$/.test(v);
 const number=v=>Number.isSafeInteger(v)&&v>=0;
 const unknown=()=>({status:"UNKNOWN"});
 function binding(v){
  return v&&Object.keys(v).sort().join(",")===KEYS.join(",")
   &&["project","agent","generation","request_id"].every(k=>typeof v[k]==="string"&&ID.test(v[k]))
   &&hex(v.challenge,32)&&hex(v.manifest_digest,64);
 }
 const same=(a,b)=>binding(a)&&binding(b)&&KEYS.every(k=>a[k]===b[k]);
 async function hashRoute(url){
  const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(url));
  return Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,"0")).join("");
 }
 // One controller per MV3 worker. Register listeners synchronously on
 // import/worker startup. Session storage keeps only a bounded ownership
 // attempt (no raw address) across normal worker suspension, not browser
 // restart or extension reload. It is not a routing registry.
 function create(api,{now=Date.now,maxAge=900000}={}){
  if(!Number.isSafeInteger(maxAge)||maxAge<1000||maxAge>900000)throw Error("SELF_ADDRESS_BAD_TIMEOUT");
  let serialTail=Promise.resolve(),inFlight=null,closed=false,storageFailed=false;
  const listeners=[];
  const on=(event,callback)=>{event.addListener(callback);listeners.push([event,callback]);};
  const serial=fn=>{
   const job=serialTail.then(fn);
   serialTail=job.catch(()=>{});
   return job;
  };
  const read=async()=> (await api.storage.session.get(KEY))[KEY];
  const write=async value=>api.storage.session.set({[KEY]:value});
  function live(r){return r&&["ROOT","CANDIDATE"].includes(r.state);}
  function check(v){if(!v)throw Error("SELF_ADDRESS_UNKNOWN");}
  function fresh(r){return number(r.created)&&number(r.expires)&&r.created<=now()&&now()<r.expires
    &&r.expires-r.created<=900000;}
  function valid(r,attempt){return !closed&&!storageFailed&&!attempt.revoked&&fresh(r);}
  async function tab(r,url,attempt){
   check(valid(r,attempt)&&await api.permissions.contains(ORIGIN));
   const t=await api.tabs.get(r.tab_id);
   check(valid(r,attempt)&&t.id===r.tab_id&&t.windowId===r.window_id
     &&(!url||t.url===url)&&!t.pendingUrl&&t.active===false&&!t.pinned
     &&!t.discarded&&!t.incognito&&t.status==="complete");
   return t;
  }
  async function document(r,url,expected,attempt){
   check(valid(r,attempt));
   const target=expected?{tabId:r.tab_id,documentIds:[expected]}:{tabId:r.tab_id,frameIds:[0]};
   // Only the address of the exact authorized main document, not content.
   const rows=await api.scripting.executeScript({target,world:"ISOLATED",func:()=>location.href});
   check(valid(r,attempt)&&Array.isArray(rows)&&rows.length===1&&rows[0].frameId===0
     &&typeof rows[0].documentId==="string"&&DOC.test(rows[0].documentId)
     &&(!expected||rows[0].documentId===expected)&&rows[0].result===url);
   return rows[0].documentId;
  }
  function matches(r,ticket,owned){
   return r&&same(r.ticket,ticket)&&number(owned?.id)&&number(owned?.windowId)
      &&r.tab_id===owned.id&&r.window_id===owned.windowId;
  }
  async function lose(r){
   if(live(r))await write({...r,state:"LOST",route_digest:null});
  }
  function event(id,kind,url){
   // During a read/capture, an ownership-changing event vetoes the result
   // immediately, even before the asynchronous session write is completed.
   if(inFlight&&(id===null||inFlight.tab_id===id))inFlight.revoked=true;
   // Ignore unrelated events after checking only their browser tab ID.
   return serial(async()=>{
    const r=await read();
    if(!live(r)||(id!==null&&r.tab_id!==id))return;
    if(kind!=="url"||!fresh(r)||r.state!=="ROOT"||typeof url!=="string"||!ROUTE.test(url)){
     await lose(r);return;
    }
    // Exactly one initial same-document root -> canonical chat address.
    // The exact document is independently rechecked at capture. No raw
    // route survives in extension storage, and a second URL change vetoes.
    await write({...r,state:"CANDIDATE",route_digest:await hashRoute(url)});
   }).catch(()=>{storageFailed=true;if(inFlight)inFlight.revoked=true;});
  }
  on(api.permissions.onRemoved,()=>event(null,"lost"));
  on(api.tabs.onActivated,x=>event(x.tabId,"lost"));
  for(const k of ["onDetached","onAttached","onRemoved"])
   on(api.tabs[k],id=>event(id,"lost"));
  on(api.tabs.onReplaced,(added,removed)=>{void event(removed,"lost");void event(added,"lost");});
  on(api.tabs.onUpdated,(id,change)=>{
   if(change.pendingUrl||change.status==="loading"||change.pinned===true||change.discarded===true)
    return event(id,"lost");
   if(Object.hasOwn(change,"url"))return event(id,"url",change.url);
  });
  async function attempt(owned,fn,failure){
   if(closed||storageFailed||inFlight||!number(owned?.id)||!number(owned?.windowId))return failure;
   const a={tab_id:owned.id,revoked:false};inFlight=a;
   try{return await serial(()=>fn(a));}
   catch(_){return failure;}
   finally{if(inFlight===a)inFlight=null;}
  }
  return Object.freeze({
   // ownedTab MUST come from the trusted bootstrap creator, never active
   // tab lookup or a caller's claimed URL. Bootstrap may start only after
   // this has returned true; this code never creates or sends anything.
   async begin(ticket,ownedTab){
    if(!binding(ticket))return false;
    return attempt(ownedTab,async a=>{
     const prior=await read();
     if(prior)return false; // no replacement or uncertain replay
     const created=now();
     const r={ticket:{...ticket},tab_id:ownedTab.id,window_id:ownedTab.windowId,
       document_id:null,created,expires:created+maxAge,state:"ROOT",route_digest:null};
     try{
      await tab(r,ROOT,a);
      r.document_id=await document(r,ROOT,null,a);
      await tab(r,ROOT,a);
      check(valid(r,a));
      await write(r);
      if(!valid(r,a)){await lose(r);return false;}
      return true;
     }catch(_){return false;}
    },false);
   },
   // One attempt after the independently authorized bootstrap. The local
   // owner must additionally verify the exact completed bootstrap receipt.
   async capture(ticket,ownedTab){
    if(!binding(ticket))return unknown();
    return attempt(ownedTab,async a=>{
     const r=await read();
     if(!matches(r,ticket,ownedTab)||!live(r))return unknown();
     try{
      check(valid(r,a)&&r.state==="CANDIDATE"&&hex(r.route_digest,64)
        &&typeof r.document_id==="string"&&DOC.test(r.document_id));
      const first=await tab(r,null,a),route=first.url;
      check(typeof route==="string"&&ROUTE.test(route)&&await hashRoute(route)===r.route_digest);
      await document(r,route,r.document_id,a);
      const found=await api.tabs.query({url:[route]});
      check(valid(r,a)&&Array.isArray(found)&&found.length===1&&found[0].id===r.tab_id
        &&found[0].url===route&&!found[0].pendingUrl);
      await tab(r,route,a);
      await document(r,route,r.document_id,a);
      check(valid(r,a));
      // Consume before returning private proof. A failed/uncertain result
      // is never retried; crash reconciliation remains with the local owner.
      await write({...r,state:"CONSUMED",route_digest:null});
      check(valid(r,a));
      return {...ticket,status:"CANDIDATE",tab_id:r.tab_id,window_id:r.window_id,
        document_id:r.document_id,route,observed_at_ms:now()};
     }catch(_){await lose(r);return unknown();}
    },unknown());
   },
   // Explicit local owner settlement, not an automatic retry. A LOST
   // attempt must be independently reconciled; the owner's durable one-shot
   // bootstrap claim remains authoritative after removing ephemeral state.
   async retire(ticket,ownedTab){
    return attempt(ownedTab,async a=>{
     const r=await read();
     if(!matches(r,ticket,ownedTab)||!["CONSUMED","LOST"].includes(r.state)||a.revoked)return false;
     await api.storage.session.remove(KEY);
     return !a.revoked;
    },false);
   },
   // Test/worker shutdown only; no storage change or new ownership.
   close(){
    closed=true;
    if(inFlight)inFlight.revoked=true;
    for(const [e,f] of listeners.splice(0))e.removeListener(f);
   }
  });
 }
 return Object.freeze({create});
})();
if(typeof module!=="undefined")module.exports=SelfAddress;
