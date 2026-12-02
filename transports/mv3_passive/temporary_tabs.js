/* 0.1.7 finite temporary-tab pilot, exact local A/B routes only.
 * One explicit authenticated offer, one owned tab, no browser restart,
 * no user-tab adoption, no remote output collection, no retry after effects.
 * Chrome session storage is deliberately not restored across browser restart. */
const DYNAMIC_PROJECT="CC-DYNAMIC-AB-V017";
const DYNAMIC_EVENTS=Object.freeze({
 "v017-start":{project:DYNAMIC_PROJECT,recipient:"A",correlation:"v017-start-turn"},
 "v017-ab":{project:DYNAMIC_PROJECT,recipient:"B",correlation:"v017-ab-turn"},
 "v017-ba":{project:DYNAMIC_PROJECT,recipient:"A",correlation:"v017-ba-turn"},
 "v016-ba":{project:"CC-SAMEWINDOW-AB-V016",recipient:"A",correlation:"v016-ba-turn"}
});
const TEMP_KEY="ccTemporaryOwnerV017", LOST_KEY="ccTemporaryLostV017", SEEN_KEY="ccTemporarySeenV017";
const lostInMemory=new Set();
const hex40=x=>typeof x==="string"&&/^[a-f0-9]{40}$/.test(x)&&!/^0+$/.test(x);
let pendingRemoval=null;
// Chrome documents both the removal promise and the native event, but does
// not promise their relative delivery order. Keep the same one-shot removal
// and exact event evidence; allow a brief bounded wait for the late event.
function recordNativeRemoval(removal,id,info){
 if(!removal||id!==removal.tabId||info?.windowId!==removal.windowId||info.isWindowClosing!==false)return false;
 removal.confirmed=true;
 removal.notify?.();
 return true;
}
function waitNativeRemoval(removal,timeoutMs=2000){
 if(removal.confirmed)return Promise.resolve(true);
 return new Promise(resolve=>{
  const timer=setTimeout(()=>{removal.notify=null;resolve(false);},timeoutMs);
  removal.notify=()=>{clearTimeout(timer);removal.notify=null;resolve(true);};
 });
}
async function tempRead(k){return (await chrome.storage.session.get(k))[k];}
async function tempWrite(k,v){await chrome.storage.session.set({[k]:v});}
function dynamicOffer(o,allowlist){
 if(!o||Object.keys(o).sort().join(",")!=="correlation_id,event_id,nonce,project,recipient,route"||!validHex(o.nonce,32)||!Object.hasOwn(DYNAMIC_EVENTS,o.event_id))return false;
 const s=DYNAMIC_EVENTS[o.event_id];
 return s.project===o.project&&s.recipient===o.recipient&&s.correlation===o.correlation_id&&allowlist.find(x=>x.id===o.recipient)?.route===o.route;
}
function coreOffer(o){const {nonce,...rest}=o;return rest;}
function sameOwner(a,b){return a&&b&&["project","recipient","event_id","correlation_id","route","nonce","tabId","windowId","documentId","request_id"].every(k=>a[k]===b[k]);}
async function rememberLost(tabId){
 // Revoke in memory immediately; persist separately so a racing ownership
 // update cannot erase this revocation.
 lostInMemory.add(tabId);
 try{
  const owner=await tempRead(TEMP_KEY);
  if(owner?.tabId===tabId)await tempWrite(LOST_KEY,{tabId,nonce:owner.nonce});
 }catch(_){}
}
function registerTemporaryListeners(){
 chrome.permissions.onRemoved.addListener(()=>{
  void (async()=>{try{const owner=await tempRead(TEMP_KEY);if(Number.isInteger(owner?.tabId)&&!await chrome.permissions.contains({origins:["https://chatgpt.com/*"]}))await rememberLost(owner.tabId);}catch(_){}})();
 });
 chrome.tabs.onActivated.addListener(x=>{void rememberLost(x.tabId);});
 chrome.tabs.onDetached.addListener(id=>{void rememberLost(id);});
 chrome.tabs.onAttached.addListener(id=>{void rememberLost(id);});
 chrome.tabs.onReplaced.addListener((_added,removed)=>{void rememberLost(removed);});
 chrome.tabs.onRemoved.addListener((id,info)=>{
  recordNativeRemoval(pendingRemoval,id,info);
  void rememberLost(id);
 });
 chrome.tabs.onUpdated.addListener((id,change)=>{
  if(Object.hasOwn(change,"pinned")&&change.pinned===true){void rememberLost(id);return;}
  if(Object.hasOwn(change,"url")){
   void (async()=>{try{const owner=await tempRead(TEMP_KEY);if(owner?.tabId===id&&change.url!==owner.route)await rememberLost(id);}catch(_){}})();
  }
 });
}
async function exactOwner(owner,origin){
 if(!await chrome.permissions.contains(origin))throw Error("PERMISSION_LOST");
 const stored=await tempRead(TEMP_KEY),lost=await tempRead(LOST_KEY);
 if(!sameOwner(stored,owner)||lostInMemory.has(owner.tabId)||lost?.nonce===owner.nonce&&lost.tabId===owner.tabId)throw Error("OWNERSHIP_LOST");
 const t=await chrome.tabs.get(owner.tabId);
 if(t.id!==owner.tabId||t.windowId!==owner.windowId||t.url!==owner.route||t.pendingUrl||t.active!==false||t.pinned||t.discarded||t.incognito||t.status!=="complete")throw Error("TAB_CHANGED");
 const matches=(await chrome.tabs.query({url:[owner.route]})).filter(x=>x.url===owner.route||x.pendingUrl===owner.route);
 if(matches.length!==1||matches[0].id!==owner.tabId)throw Error("DUPLICATE_OR_MISSING");
 return t;
}
async function ownedReady(owner,origin){
 const until=Date.now()+15000;
 // Poll browser metadata only while the single initial navigation loads.
 // No reload, navigation retry, or page traffic from this loop.
 for(let i=0;i<60&&Date.now()<until;i++){
  if(!await chrome.permissions.contains(origin)||lostInMemory.has(owner.tabId))return false;
  const t=await chrome.tabs.get(owner.tabId);
  if(t.id!==owner.tabId||t.windowId!==owner.windowId||t.active!==false||t.pinned||t.discarded||t.incognito)return false;
  if(t.url===owner.route&&!t.pendingUrl&&t.status==="complete"){await exactOwner(owner,origin);return true;}
  if(t.pendingUrl&&t.pendingUrl!==owner.route||t.url&&t.url!==owner.route&&t.url!=="about:blank"&&t.url!=="")return false;
  await new Promise(resolve=>setTimeout(resolve,250));
 }
 return false;
}
// The pilot starts each hop with neither registered conversation open.
// A pre-existing tab is user-owned, never adopted or closed.
function registeredTabPresent(tabs,allowlist){
 const wanted=new Set(allowlist.map(x=>x.route));
 return tabs.some(t=>wanted.has(t.url)||wanted.has(t.pendingUrl));
}
async function openTemporary(o,allowlist,origin){
 if(!dynamicOffer(o,allowlist)||!await chrome.permissions.contains(origin))return "TEMP_OFFER_REJECTED";
 const seen=await tempRead(SEEN_KEY)||{};
 if(Object.hasOwn(seen,o.event_id)||await tempRead(TEMP_KEY))return "TEMP_PRIOR_ATTEMPT";
 // Never adopt or duplicate a pre-existing user tab.
 const patterns=allowlist.map(x=>x.route);
 const existing=await chrome.tabs.query({url:patterns});
 if(registeredTabPresent(existing,allowlist))return "TEMP_EXISTING_TAB_NO_ACTION";
 const windows=(await chrome.windows.getAll({windowTypes:["normal"]})).filter(x=>x.type==="normal"&&x.incognito===false&&Number.isInteger(x.id));
 if(windows.length!==1)return "TEMP_WINDOW_AMBIGUOUS";
 let owner={...o,windowId:windows[0].id,tabId:null,documentId:null,state:"OPENING",request_id:null};
 // Consume before create. A worker restart after create but before recording
 // its ID may leave a tab open, but must never recreate or guess ownership.
 seen[o.event_id]=o.nonce;
 await tempWrite(SEEN_KEY,seen);await tempWrite(TEMP_KEY,owner);
 try{
  if(!await chrome.permissions.contains(origin))throw Error("PERMISSION_LOST");
  const check=await chrome.tabs.query({url:patterns});
  if(registeredTabPresent(check,allowlist))throw Error("ROUTE_BECAME_PRESENT");
  const tab=await chrome.tabs.create({windowId:owner.windowId,url:o.route,active:false});
  if(!Number.isInteger(tab.id)||tab.windowId!==owner.windowId)throw Error("CREATE_UNVERIFIED");
  owner={...owner,tabId:tab.id,state:"OPENED"};await tempWrite(TEMP_KEY,owner);
  if(!await ownedReady(owner,origin))throw Error("LOAD_UNVERIFIED");
  const ctx={
   offer:coreOffer(o),
   entry:{id:o.recipient,status:"BACKGROUND",tabIds:[owner.tabId],windowIds:[owner.windowId]},
   check:()=>exactOwner(owner,origin),
   bind:async doc=>{
    if(owner.documentId&&owner.documentId!==doc)throw Error("DOCUMENT_CHANGED");
    if(!owner.documentId){owner={...owner,documentId:doc};await tempWrite(TEMP_KEY,owner);}
   },
   sent:async (request,doc)=>{
    if(!validHex(request,32)||doc!==owner.documentId)throw Error("SEND_EVIDENCE_MISMATCH");
    await exactOwner(owner,origin);
    owner={...owner,state:"SENT",request_id:request};await tempWrite(TEMP_KEY,owner);
   }
  };
  const outcome=await boundedTransport(null,allowlist,origin,ctx);
  if(outcome!=="INPUT_ACTION_CONFIRMED"||owner.state!=="SENT")throw Error("SEND_NOT_CONFIRMED");
  return "TEMP_SENT_AWAITING_RECEIPT_RELEASE";
 }catch(_){
  // A partially opened tab, possible draft or uncertain send stays open.
  // Never close or retry a task when state is ambiguous.
  owner={...owner,state:"STOPPED"};await tempWrite(TEMP_KEY,owner);
  return "TEMP_STOPPED_KEEP_TAB";
 }
}
function validCloseProof(p,owner){
 return p&&Object.keys(p).sort().join(",")==="correlation_id,event_id,nonce,project,receipt_commit,recipient,release_commit,route"&&
 p.project===owner.project&&p.recipient===owner.recipient&&p.event_id===owner.event_id&&p.correlation_id===owner.correlation_id&&p.route===owner.route&&p.nonce===owner.nonce&&hex40(p.receipt_commit)&&hex40(p.release_commit)&&p.receipt_commit!==p.release_commit;
}
async function closeTemporary(owner,proof,origin,allowlist){
 if(owner?.state!=="SENT"||!owner.documentId||!validHex(owner.request_id,32)||!validCloseProof(proof,owner))return "TEMP_CLOSE_PROOF_REJECTED";
 let removalRequested=false;
 try{
  await exactOwner(owner,origin);
  // A verified independent receipt plus the matching release is necessary
  // but insufficient: generation may still be active. Read only the
  // composer/stop-control preflight, never assistant output.
  for(let i=0;i<2;i++){
   await exactOwner(owner,origin);
   const v=await chrome.scripting.executeScript({target:{tabId:owner.tabId,documentIds:[owner.documentId]},func:operate,args:[owner.route,"background","",Date.now()+5000],world:"ISOLATED"});
   if(v.length!==1||v[0].documentId!==owner.documentId||v[0].frameId!==0||v[0].result?.status!=="ARMABLE")return "TEMP_CLOSE_WAIT_IDLE";
   if(i===0)await new Promise(r=>setTimeout(r,500));
  }
  await exactOwner(owner,origin);
  await tempWrite(TEMP_KEY,{...owner,state:"CLOSING"});
  await exactOwner(owner,origin);
  // Require both a resolved removal request and the corresponding native
  // removal event. An arbitrary tabs.get exception is not closure evidence.
  // CLOSING persists if the worker dies or evidence is incomplete.
  pendingRemoval={tabId:owner.tabId,windowId:owner.windowId,confirmed:false};
  removalRequested=true;
  await chrome.tabs.remove(owner.tabId);
  if(!await waitNativeRemoval(pendingRemoval))return "TEMP_CLOSE_UNVERIFIED";
  await tempWrite(TEMP_KEY,{...owner,state:"CLOSED_PENDING_ACK"});
  // Native removal proves only our own tab was removed. Do not claim a
  // completed temporary cycle if another registered tab is now present.
  // Leave the blocking tombstone and never touch the other tab.
  if(registeredTabPresent(await chrome.tabs.query({url:allowlist.map(x=>x.route)}),allowlist))
   return "TEMP_CLOSE_SCOPE_CHANGED";
 }catch(_){return removalRequested?"TEMP_CLOSE_UNVERIFIED":"TEMP_CLOSE_BLOCKED_KEEP_TAB";}
 finally{pendingRemoval=null;}
 // Ownership stays as a blocking tombstone until explicit broker ACK.
 // Unknown ACK is never a reason to admit another task.
 try{
  const a=await testRpc("/temporary-closed",{event_id:owner.event_id,nonce:owner.nonce});
  if(a?.accepted!==true)return "TEMP_CLOSED_ACK_UNKNOWN";
  await tempWrite(TEMP_KEY,null);
  return "TEMP_CLOSED_CONFIRMED";
 }catch(_){return "TEMP_CLOSED_ACK_UNKNOWN";}
}
async function temporaryCycle(allowlist,origin){
 if(allowlist.length!==2||allowlist.map(x=>x.id).sort().join(",")!=="A,B"||!await chrome.permissions.contains(origin))return null;
 const owner=await tempRead(TEMP_KEY);
 if(owner){
  if(owner.state!=="SENT")return "TEMP_BLOCKED_PRIOR_STATE";
  let proof;try{proof=await testRpc("/temporary-close",{});}catch(_){return "TEMP_AWAITING_RELEASE";}
  if(!validCloseProof(proof,owner))return "TEMP_AWAITING_RELEASE";
  return closeTemporary(owner,proof,origin,allowlist);
 }
 let offer;try{offer=await testRpc("/temporary-offer",{});}catch(_){return null;}
 if(!dynamicOffer(offer,allowlist))return null;
 return openTemporary(offer,allowlist,origin);
}
registerTemporaryListeners();
