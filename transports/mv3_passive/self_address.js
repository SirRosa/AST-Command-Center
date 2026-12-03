/* CC-E exact-document candidate capture. No tab creation, send, history,
 * page content, private API, permission request, or automatic registration.
 * Import only from the trusted owner of an explicitly authorized bootstrap.
 * The finite V017 worker is not changed or enabled by this module.
 * createOwner() is the internal shared-worker seam. No message listener,
 * localhost endpoint, grant issuance, or bootstrap sender is provided. */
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
 async function hashText(value){
  const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value));
  return Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,"0")).join("");
 }
 const hashRoute=hashText;
 const CORRELATION=/^cc-initial-[a-f0-9]{64}$/;
 const SOURCE_KEYS=["correlation_id","document_id","expires_at_ms","grant_current",
  "input_action_confirmed","input_request_id","no_draft","observed_at_ms","owner_verified",
  "phase","prompt_sha256","receipt_verified","service_unrestricted","tab_id","ticket",
  "turn_inactive","window_id"].sort();
 const TERMINAL_PHASES=new Set(["REGISTERED","RECONCILED_NO_EFFECT"]);
 const PROOF_FLAGS=["grant_current","input_action_confirmed","no_draft","owner_verified",
  "receipt_verified","service_unrestricted","turn_inactive"];
 function sourceProof(v,phase,ticket,owned,correlation,now){
  return v&&Object.keys(v).sort().join(",")===SOURCE_KEYS.join(",")&&v.phase===phase
   &&same(v.ticket,ticket)&&v.correlation_id===correlation&&CORRELATION.test(correlation)
   &&v.tab_id===owned.id&&v.window_id===owned.windowId
   &&number(v.observed_at_ms)&&number(v.expires_at_ms)
   &&v.observed_at_ms<=now&&now-v.observed_at_ms<=5000&&now<v.expires_at_ms
   &&v.expires_at_ms-v.observed_at_ms<=900000
   &&PROOF_FLAGS.every(k=>typeof v[k]==="boolean")
   &&v.owner_verified===true
   &&(TERMINAL_PHASES.has(phase)||v.grant_current===true&&v.service_unrestricted===true)
   &&(phase==="RESERVED"?v.document_id===null&&v.input_request_id===null&&v.prompt_sha256===null:
      (typeof v.document_id==="string"&&DOC.test(v.document_id)
       &&(hex(v.input_request_id,32)&&hex(v.prompt_sha256,64)
          ||phase==="RECONCILED_NO_EFFECT"&&v.input_request_id===null&&v.prompt_sha256===null)))
   &&(["COMPLETED","REGISTERED"].includes(phase)?
       v.input_action_confirmed&&v.receipt_verified&&v.turn_inactive&&v.no_draft:
       !v.input_action_confirmed&&!v.receipt_verified
       &&(phase!=="RECONCILED_NO_EFFECT"||v.turn_inactive&&v.no_draft));
 }
 // One controller per MV3 worker. Register listeners synchronously on
 // import/worker startup. Session storage keeps only a bounded ownership
 // attempt (no raw address) across normal worker suspension, not browser
 // restart or extension reload. It is not a routing registry.
 function controller(api,{now=Date.now,maxAge=900000}={},readOwner=null){
  const ownerMode=typeof readOwner==="function";
  if(!Number.isSafeInteger(maxAge)||maxAge<1000||maxAge>900000)throw Error("SELF_ADDRESS_BAD_TIMEOUT");
  let serialTail=Promise.resolve(),inFlight=null,closed=false,storageFailed=false;
  const listeners=[];
  const on=(event,callback)=>{event.addListener(callback);listeners.push([event,callback]);};
  const serial=fn=>{
   const job=serialTail.then(fn);
   serialTail=job.catch(()=>{});
   return job;
  };
  function storageError(error){storageFailed=true;if(inFlight)inFlight.revoked=true;throw error;}
  const read=async()=> (await api.storage.session.get(KEY).catch(storageError))[KEY];
  const write=async value=>api.storage.session.set({[KEY]:value}).catch(storageError);
  const remove=async()=>api.storage.session.remove(KEY).catch(storageError);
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
   return r&&Boolean(r.owner_mode)===ownerMode&&same(r.ticket,ticket)&&number(owned?.id)&&number(owned?.windowId)
      &&r.tab_id===owned.id&&r.window_id===owned.windowId;
  }
  async function proof(r,phase,attempt){
   // Terminal cleanup has no external effect. It may settle expired session
   // ownership only with fresh, exact independent durable reconciliation.
   const eligible=()=>TERMINAL_PHASES.has(phase)?!closed&&!storageFailed&&!attempt.revoked:valid(r,attempt);
   check(ownerMode&&eligible());
   // Source is an internal, trusted worker/paired-owner function supplied by
   // A5. It must read current independent ownership/reservation/receipt
   // evidence; phase strings or booleans from agent JSON are not a source.
   const abort=new AbortController();let timer;
   let v;
   try{
    v=await Promise.race([Promise.resolve().then(()=>readOwner(Object.freeze({...r.ticket}),phase,abort.signal)),
       new Promise((_,reject)=>{timer=setTimeout(()=>{abort.abort();reject(Error("SELF_ADDRESS_SOURCE_TIMEOUT"));},2500);})]);
   }finally{clearTimeout(timer);}
   check(eligible()&&sourceProof(v,phase,r.ticket,
    {id:r.tab_id,windowId:r.window_id},r.correlation_id,now()));
   if(phase!=="RESERVED"){
    check(v.document_id===r.document_id);
    if(r.input)check(v.input_request_id===r.input.request_id&&v.prompt_sha256===r.input.prompt_sha256);
    else if(phase==="RECONCILED_NO_EFFECT")check(v.input_request_id===null&&v.prompt_sha256===null);
   }
   return v;
  }
  function privateBinding(r,status){
   return {...r.ticket,status,correlation_id:r.correlation_id,tab_id:r.tab_id,
     window_id:r.window_id,document_id:r.document_id};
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
    if(!live(r)||Boolean(r.owner_mode)!==ownerMode||(id!==null&&r.tab_id!==id))return;
    if(kind!=="url"||!fresh(r)||r.state!=="ROOT"||(r.owner_mode&&!r.input)
       ||typeof url!=="string"||!ROUTE.test(url)){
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
   // this has returned true (legacy fixture) or DOCUMENT_BOUND (owner path);
   // the latter still requires claimInput and the owner's effect-time check.
   // This code never creates or sends anything.
   async begin(ticket,ownedTab){
    const failure=ownerMode?unknown():false;
    if(!binding(ticket))return failure;
    // Snapshot arguments before any asynchronous boundary.
    ticket={...ticket};ownedTab={id:ownedTab?.id,windowId:ownedTab?.windowId};
    return attempt(ownedTab,async a=>{
     const prior=await read();
     if(prior)return failure; // no replacement or uncertain replay
     const created=now();
     const r={ticket:{...ticket},tab_id:ownedTab.id,window_id:ownedTab.windowId,
       document_id:null,created,expires:created+maxAge,state:"ROOT",route_digest:null,
       owner_mode:ownerMode,input:null,correlation_id:ownerMode?"cc-initial-"+await hashText(ticket.request_id):null};
     try{
      if(ownerMode)await proof(r,"RESERVED",a);
      await tab(r,ROOT,a);
      r.document_id=await document(r,ROOT,null,a);
      await tab(r,ROOT,a);
      if(ownerMode)await proof(r,"RESERVED",a);
      check(valid(r,a)&&await api.permissions.contains(ORIGIN)&&valid(r,a));
      await write(r);
      if(!valid(r,a)){await lose(r);return failure;}
      return ownerMode?privateBinding(r,"DOCUMENT_BOUND"):true;
     }catch(_){return failure;}
    },failure);
   },
   // Only the owner-bound path can claim an input document. This consumes
   // the exact input attempt BEFORE any caller may act. It is not a send
   // or a readiness/Queue authorization. Owner must recheck its actual
   // authorization and use the exact documentIds target at effect time.
   async claimInput(ticket,ownedTab){
    if(!ownerMode||!binding(ticket))return unknown();
    ticket={...ticket};ownedTab={id:ownedTab?.id,windowId:ownedTab?.windowId};
    return attempt(ownedTab,async a=>{
     const r=await read();
     if(!matches(r,ticket,ownedTab)||r.state!=="ROOT"||r.input)return unknown();
     let current=r;
     try{
      const p=await proof(r,"INPUT_AUTHORIZED",a);
      await tab(r,ROOT,a);await document(r,ROOT,r.document_id,a);
      const q=await proof(r,"INPUT_AUTHORIZED",a);
      check(p.input_request_id===q.input_request_id&&p.prompt_sha256===q.prompt_sha256);
      const next={...r,input:{request_id:q.input_request_id,prompt_sha256:q.prompt_sha256}};
      current=next;await write(next);
      await proof(next,"INPUT_AUTHORIZED",a);
      check(valid(next,a)&&await api.permissions.contains(ORIGIN)&&valid(next,a));
      return {...privateBinding(next,"INPUT_BOUND"),input_request_id:next.input.request_id,
       prompt_sha256:next.input.prompt_sha256};
     }catch(_){await lose(current);return unknown();}
    },unknown());
   },
   // One attempt after the independently authorized bootstrap. The local
   // owner must additionally verify the exact completed bootstrap receipt.
   async capture(ticket,ownedTab){
    if(!binding(ticket))return unknown();
    ticket={...ticket};ownedTab={id:ownedTab?.id,windowId:ownedTab?.windowId};
    return attempt(ownedTab,async a=>{
     const r=await read();
     if(!matches(r,ticket,ownedTab)||!live(r))return unknown();
     try{
      check(valid(r,a)&&r.state==="CANDIDATE"&&(!ownerMode||r.input)&&hex(r.route_digest,64)
        &&typeof r.document_id==="string"&&DOC.test(r.document_id));
      if(ownerMode)await proof(r,"COMPLETED",a);
      const first=await tab(r,null,a),route=first.url;
      check(typeof route==="string"&&ROUTE.test(route)&&await hashRoute(route)===r.route_digest);
      await document(r,route,r.document_id,a);
      const found=await api.tabs.query({url:[route]});
      check(valid(r,a)&&Array.isArray(found)&&found.length===1&&found[0].id===r.tab_id
        &&found[0].url===route&&!found[0].pendingUrl);
      await tab(r,route,a);
      await document(r,route,r.document_id,a);
      if(ownerMode)await proof(r,"COMPLETED",a);
      check(valid(r,a)&&await api.permissions.contains(ORIGIN)&&valid(r,a));
      // Consume before returning private proof. A failed/uncertain result
      // is never retried; crash reconciliation remains with the local owner.
      await write({...r,state:"CONSUMED",route_digest:null});
      if(ownerMode)await proof(r,"COMPLETED",a);
      check(valid(r,a)&&await api.permissions.contains(ORIGIN)&&valid(r,a));
      return {...ticket,status:"CANDIDATE",tab_id:r.tab_id,window_id:r.window_id,
        document_id:r.document_id,route,observed_at_ms:now()};
     }catch(_){await lose(r);return unknown();}
    },unknown());
   },
   // Explicit local owner settlement, not an automatic retry. A LOST
   // attempt must be independently reconciled; the owner's durable one-shot
   // bootstrap claim remains authoritative after removing ephemeral state.
   async retire(ticket,ownedTab){
    if(!binding(ticket))return false;
    ticket={...ticket};ownedTab={id:ownedTab?.id,windowId:ownedTab?.windowId};
    return attempt(ownedTab,async a=>{
     const r=await read();
     if(!matches(r,ticket,ownedTab)||a.revoked)return false;
     if(ownerMode){
      // REGISTERED: exact existing Queue generation/receipt was settled.
      // RECONCILED_NO_EFFECT: independent durable no-effect cancellation.
      // This only clears the browser record; same request remains tombstoned
      // by the existing Queue, which the source must verify before any begin.
      if(r.state==="CONSUMED"&&r.input){
       await proof(r,"REGISTERED",a);
      }else if(r.state==="LOST"||(live(r)&&!fresh(r))){
       await proof(r,"RECONCILED_NO_EFFECT",a);
      }else return false;
     }else if(!["CONSUMED","LOST"].includes(r.state))return false;
     await remove();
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
 // Existing isolated candidate-only fixture surface is unchanged. The
 // owner-aware controller is not constructed without a supplied trusted
 // source. Neither constructor is exposed via runtime.onMessage.
 const create=(api,options)=>controller(api,options);
 function createOwner(api,{readOwner,now=Date.now,maxAge=900000}={}){
  if(typeof readOwner!=="function")return null;
  return controller(api,{now,maxAge},readOwner);
 }
 return Object.freeze({create,createOwner});
})();
if(typeof module!=="undefined")module.exports=SelfAddress;
