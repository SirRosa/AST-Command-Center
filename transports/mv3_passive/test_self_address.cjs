/* Synthetic Chrome API events only. No Chrome session/network/user data. */
"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {create,createOwner}=require("./self_address.js");
const {createHash}=require("node:crypto");
const ROOT="https://chatgpt.com/";
const ROUTE="https://chatgpt.com/c/00000000-0000-0000-0000-000000000101";
const OTHER="https://chatgpt.com/c/00000000-0000-0000-0000-000000000102";
const DOC="00000000-0000-0000-0000-000000000103";
const TICKET={project:"P",agent:"A",generation:"g1",request_id:"r1",
  challenge:"a".repeat(32),manifest_digest:"b".repeat(64)};
const OWNED={id:17,windowId:2};
const clone=v=>v===undefined?undefined:structuredClone(v);
function evt(){
 const listeners=new Set();
 return {addListener:f=>listeners.add(f),removeListener:f=>listeners.delete(f),
  emit:async(...a)=>{await Promise.all([...listeners].map(f=>f(...a)));}};
}
function fixture(){
 const s={now:10000,granted:true,doc:DOC,duplicate:false,data:{},queries:[],targets:[],
  tab:{...OWNED,url:ROOT,active:false,pinned:false,discarded:false,incognito:false,status:"complete"}};
 const events=Object.fromEntries(["onActivated","onDetached","onAttached","onRemoved",
  "onReplaced","onUpdated"].map(k=>[k,evt()]));
 const api={permissions:{contains:async()=>s.granted,onRemoved:evt()},
  storage:{session:{get:async k=>({[k]:clone(s.data[k])}),
   set:async v=>{Object.assign(s.data,clone(v));},remove:async k=>{delete s.data[k];}}},
  tabs:{...events,get:async id=>{assert.equal(id,OWNED.id);return clone(s.tab);},
   query:async filter=>{s.queries.push(filter);assert.deepEqual(filter,{url:[s.tab.url]});
    return s.duplicate?[clone(s.tab),{...s.tab,id:99}]:[clone(s.tab)];}},
  scripting:{executeScript:async args=>{
   s.targets.push(args.target);assert.equal(args.target.tabId,OWNED.id);
   if(args.target.documentIds&&args.target.documentIds[0]!==s.doc)throw Error("missing document");
   return [{frameId:0,documentId:s.doc,result:s.tab.url}];}}};
 return {s,api,controller:()=>create(api,{now:()=>s.now}),
  navigate:async(url)=>{s.tab.url=url;await api.tabs.onUpdated.emit(OWNED.id,{url});}};
}
async function ready(f){
 const c=f.controller();
 assert.equal(await c.begin(TICKET,OWNED),true);
 await f.navigate(ROUTE);
 return c;
}
test("exact same document survives normal worker restart and consumes once",async()=>{
 const f=fixture(),first=await ready(f);
 assert.ok(!JSON.stringify(f.s.data).includes(ROUTE));
 first.close();
 const c=f.controller();
 const v=await c.capture(TICKET,OWNED);
 assert.equal(v.status,"CANDIDATE");assert.equal(v.route,ROUTE);assert.equal(v.document_id,DOC);
 assert.equal(v.challenge,TICKET.challenge);
 assert.ok(f.s.targets.slice(1).every(t=>t.documentIds?.[0]===DOC));
 assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});
 assert.equal(await c.begin(TICKET,OWNED),false);
 assert.equal(await c.retire(TICKET,OWNED),true);
 c.close();
});
test("no origin grant, non-root or wrong foreground tab cannot bind",async()=>{
 for(const bad of [{granted:false},{url:ROUTE},{active:true},{windowId:3}]){
  const f=fixture();
  if("granted" in bad)f.s.granted=bad.granted;
  else Object.assign(f.s.tab,bad);
  const c=f.controller();assert.equal(await c.begin(TICKET,OWNED),false);c.close();
 }
});
test("wrong ticket or exact tab cannot take candidate",async()=>{
 const f=fixture(),c=await ready(f);
 for(const [t,o] of [[{...TICKET,generation:"g2"},OWNED],
   [{...TICKET,challenge:"c".repeat(32)},OWNED],[TICKET,{...OWNED,id:18}]]){
  assert.deepEqual(await c.capture(t,o),{status:"UNKNOWN"});
 }
 assert.equal((await c.capture(TICKET,OWNED)).status,"CANDIDATE");c.close();
});
test("second navigation, full loading, document swap and duplicate fail closed",async()=>{
 for(const cause of ["second","loading","document","duplicate"]){
  const f=fixture(),c=await ready(f);
  if(cause==="second")await f.navigate(OTHER);
  if(cause==="loading")await f.api.tabs.onUpdated.emit(OWNED.id,{status:"loading"});
  if(cause==="document")f.s.doc="00000000-0000-0000-0000-000000000199";
  if(cause==="duplicate")f.s.duplicate=true;
  assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});
  assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});c.close();
 }
});
test("revoked permission, close, replacement or activation survives worker restart",async()=>{
 for(const cause of ["permission","close","replace","active"]){
  const f=fixture(),c=await ready(f);
  if(cause==="permission"){f.s.granted=false;await f.api.permissions.onRemoved.emit({});}
  if(cause==="close")await f.api.tabs.onRemoved.emit(OWNED.id,{});
  if(cause==="replace")await f.api.tabs.onReplaced.emit(99,OWNED.id);
  if(cause==="active")await f.api.tabs.onActivated.emit({tabId:OWNED.id});
  // Replacement listener queues two operations; capture serializes after them.
  assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});
  c.close();const next=f.controller();
  assert.deepEqual(await next.capture(TICKET,OWNED),{status:"UNKNOWN"});
  assert.equal(await next.begin(TICKET,OWNED),false);next.close();
 }
});
test("missing transition, expired or browser restart has no fallback",async()=>{
 for(const cause of ["missing","expired","restart"]){
  const f=fixture(),c=f.controller();assert.equal(await c.begin(TICKET,OWNED),true);
  if(cause!=="missing")await f.navigate(ROUTE);
  if(cause==="expired")f.s.now+=900001;
  if(cause==="restart")f.s.data={};
  assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});c.close();
 }
});
test("unrelated tabs cannot become own candidate",async()=>{
 const f=fixture(),c=f.controller();assert.equal(await c.begin(TICKET,OWNED),true);
 await f.api.tabs.onUpdated.emit(99,{url:OTHER});
 await f.navigate(ROUTE);
 await f.api.tabs.onActivated.emit({tabId:99});
 assert.equal((await c.capture(TICKET,OWNED)).status,"CANDIDATE");
 assert.equal(f.s.queries.length,1);c.close();
});
test("navigation during exact-document read vetoes candidate",async()=>{
 const f=fixture(),c=await ready(f);
 const original=f.api.scripting.executeScript;
 f.api.scripting.executeScript=async args=>{
  const result=await original(args);
  // Fire but do not await the serialized event from within capture.
  void f.api.tabs.onUpdated.emit(OWNED.id,{url:OTHER});return result;
 };
 assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});c.close();
});


// The owner is a synthetic fixture for the existing runtime source contract.
// Its record is independently established here and never echoes requested
// ticket/phase fields. No live bootstrap or native completion is simulated
// as actual service evidence.
const CORR="cc-initial-"+createHash("sha256").update(TICKET.request_id,"utf8").digest("hex");
const REQUEST="d".repeat(32),PROMPT="e".repeat(64);
function ownerFixture(){
 const f=fixture();
 let record=null;
 let reads=[];
 function phase(name,changes={}){
  const done=["COMPLETED","REGISTERED"].includes(name);
  const input=name!=="RESERVED"&&name!=="RECONCILED_NO_EFFECT";
  record={ticket:clone(TICKET),phase:name,correlation_id:CORR,tab_id:OWNED.id,window_id:OWNED.windowId,
   document_id:name==="RESERVED"?null:DOC,input_request_id:input?REQUEST:null,prompt_sha256:input?PROMPT:null,
   observed_at_ms:f.s.now,expires_at_ms:f.s.now+30000,owner_verified:true,grant_current:true,
   input_action_confirmed:done,receipt_verified:done,turn_inactive:done||name==="RECONCILED_NO_EFFECT",
   service_unrestricted:true,no_draft:done||name==="RECONCILED_NO_EFFECT",...changes};
 }
 phase("RESERVED");
 const readOwner=async (ticket,requested,signal)=>{
  reads.push({ticket:clone(ticket),requested,aborted:signal.aborted});
  return clone(record);
 };
 const make=(reader=readOwner)=>createOwner(f.api,{readOwner:reader,now:()=>f.s.now});
 return {...f,phase,reads,readOwner,make,get record(){return record;}};
}
async function ownerBegin(f,c=f.make()){
 const b=await c.begin(TICKET,OWNED);
 assert.deepEqual(b,{...TICKET,status:"DOCUMENT_BOUND",correlation_id:CORR,tab_id:OWNED.id,
  window_id:OWNED.windowId,document_id:DOC});
 assert.ok(!JSON.stringify(b).includes(ROOT));
 return c;
}
async function ownerClaim(f,c){
 f.phase("INPUT_AUTHORIZED");
 const b=await c.claimInput(TICKET,OWNED);
 assert.equal(b.status,"INPUT_BOUND");
 assert.equal(b.document_id,DOC);assert.equal(b.correlation_id,CORR);
 assert.equal(b.input_request_id,REQUEST);assert.equal(b.prompt_sha256,PROMPT);
 return b;
}
test("owner seam remains unavailable without an installed source",async()=>{
 const f=fixture();
 assert.equal(createOwner(f.api),null);
 assert.equal(createOwner(f.api,{readOwner:null}),null);
 assert.equal(f.s.targets.length,0);
 const owner=ownerFixture(),c=owner.make(async()=>null);
 assert.deepEqual(await c.begin(TICKET,OWNED),{status:"UNKNOWN"});
 assert.equal(owner.s.targets.length,0);
 c.close();
});
test("owner pins exact reservation, tab, ticket and current grant before document read",async()=>{
 for(const bad of [{correlation_id:"cc-initial-"+"f".repeat(64)},{tab_id:99},{window_id:7},
   {ticket:{...TICKET,generation:"g2"}},{grant_current:false},{owner_verified:false},
   {service_unrestricted:false},{observed_at_ms:0},{expires_at_ms:10000}]){
  const f=ownerFixture();f.phase("RESERVED",bad);
  const c=f.make();
  assert.deepEqual(await c.begin(TICKET,OWNED),{status:"UNKNOWN"});
  assert.equal(f.s.targets.length,0);
  c.close();
 }
});
test("owner bootstrap binds and consumes exact input across worker restart, then captures privately",async()=>{
 const f=ownerFixture(),first=await ownerBegin(f);
 await ownerClaim(f,first);
 assert.deepEqual(await first.claimInput(TICKET,OWNED),{status:"UNKNOWN"});
 first.close();
 const c=f.make();
 assert.deepEqual(await c.claimInput(TICKET,OWNED),{status:"UNKNOWN"});
 await f.navigate(ROUTE);
 f.phase("COMPLETED");
 const v=await c.capture(TICKET,OWNED);
 assert.deepEqual(v,{...TICKET,status:"CANDIDATE",tab_id:OWNED.id,window_id:OWNED.windowId,
  document_id:DOC,route:ROUTE,observed_at_ms:f.s.now});
 assert.ok(!JSON.stringify(f.s.data).includes(ROUTE));
 assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});
 assert.equal(await c.retire(TICKET,OWNED),false);
 f.phase("REGISTERED");
 assert.equal(await c.retire(TICKET,OWNED),true);
 assert.deepEqual(await c.begin(TICKET,OWNED),{status:"UNKNOWN"});
 c.close();
});
test("input claim requires exact independently authorized document and attempt",async()=>{
 for(const bad of [{document_id:"00000000-0000-0000-0000-000000000199"},
   {input_request_id:null},{prompt_sha256:"bad"},{correlation_id:"cc-initial-"+"f".repeat(64)},
   {grant_current:false},{input_action_confirmed:true}]){
  const f=ownerFixture(),c=await ownerBegin(f);
  f.phase("INPUT_AUTHORIZED",bad);
  assert.deepEqual(await c.claimInput(TICKET,OWNED),{status:"UNKNOWN"});
  f.phase("INPUT_AUTHORIZED");
  assert.deepEqual(await c.claimInput(TICKET,OWNED),{status:"UNKNOWN"});
  c.close();
 }
});
test("navigation before claimed input does not establish owner identity",async()=>{
 const f=ownerFixture(),c=await ownerBegin(f);
 await f.navigate(ROUTE);
 f.phase("COMPLETED");
 assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});
 assert.equal(await c.retire(TICKET,OWNED),false);
 f.phase("RECONCILED_NO_EFFECT");
 assert.equal(await c.retire(TICKET,OWNED),true);
 assert.deepEqual(await c.begin(TICKET,OWNED),{status:"UNKNOWN"});
 c.close();
});
test("click, receipt or grant alone cannot establish completed owner capture",async()=>{
 for(const bad of [{receipt_verified:false},{turn_inactive:false},{no_draft:false},
   {input_action_confirmed:false},{grant_current:false},{service_unrestricted:false},
   {input_request_id:"f".repeat(32)},{prompt_sha256:"f".repeat(64)},
   {document_id:"00000000-0000-0000-0000-000000000199"},
   {ticket:{...TICKET,challenge:"f".repeat(32)}}]){
  const f=ownerFixture(),c=await ownerBegin(f);
  await ownerClaim(f,c);await f.navigate(ROUTE);
  f.phase("COMPLETED",bad);
  assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});
  f.phase("COMPLETED");
  assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});
  c.close();
 }
});
test("source authorization loss while capture is in progress stops the result",async()=>{
 const f=ownerFixture();let calls=0;
 const c=f.make(async(t,p,signal)=>{
  const v=await f.readOwner(t,p,signal);
  if(p==="COMPLETED"&&++calls===2)return {...v,grant_current:false};
  return v;
 });
 await ownerBegin(f,c);await ownerClaim(f,c);await f.navigate(ROUTE);f.phase("COMPLETED");
 assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});
 assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});
 c.close();
});
test("owner-only record cannot be captured or replaced via legacy fixture controller",async()=>{
 const f=ownerFixture(),first=await ownerBegin(f);
 await ownerClaim(f,first);await f.navigate(ROUTE);first.close();
 const legacy=f.controller();
 assert.deepEqual(await legacy.capture(TICKET,OWNED),{status:"UNKNOWN"});
 assert.equal(await legacy.begin(TICKET,OWNED),false);
 assert.equal(await legacy.retire(TICKET,OWNED),false);legacy.close();
 f.phase("COMPLETED");
 const c=f.make();
 assert.equal((await c.capture(TICKET,OWNED)).status,"CANDIDATE");c.close();
});
test("exact terminal settlement can retire expired browser record without new action",async()=>{
 const f=ownerFixture(),c=await ownerBegin(f);
 await ownerClaim(f,c);await f.navigate(ROUTE);f.phase("COMPLETED");
 assert.equal((await c.capture(TICKET,OWNED)).status,"CANDIDATE");
 f.s.now+=900001;
 f.phase("REGISTERED",{grant_current:false,service_unrestricted:false});
 assert.equal(await c.retire(TICKET,OWNED),true);
 assert.deepEqual(await c.begin(TICKET,OWNED),{status:"UNKNOWN"});
 c.close();
});
test("claim fails closed on session write failure and cannot reattempt in same worker",async()=>{
 const f=ownerFixture(),c=await ownerBegin(f);
 f.phase("INPUT_AUTHORIZED");
 f.api.storage.session.set=async()=>{throw Error("storage failed");};
 assert.deepEqual(await c.claimInput(TICKET,OWNED),{status:"UNKNOWN"});
 assert.deepEqual(await c.claimInput(TICKET,OWNED),{status:"UNKNOWN"});
 assert.deepEqual(await c.capture(TICKET,OWNED),{status:"UNKNOWN"});c.close();
});
test("concurrent claim only returns one exact input binding",async()=>{
 const f=ownerFixture(),c=await ownerBegin(f);
 f.phase("INPUT_AUTHORIZED");
 const results=await Promise.all([c.claimInput(TICKET,OWNED),c.claimInput(TICKET,OWNED)]);
 assert.deepEqual(results.map(x=>x.status).sort(),["INPUT_BOUND","UNKNOWN"]);
 c.close();
});

test("expired unclaimed owner record requires explicit durable no-effect retirement",async()=>{
 const f=ownerFixture(),c=await ownerBegin(f);
 f.s.now+=900001;
 f.phase("RESERVED");
 assert.equal(await c.retire(TICKET,OWNED),false);
 f.phase("RECONCILED_NO_EFFECT",{grant_current:false});
 assert.equal(await c.retire(TICKET,OWNED),true);
 assert.deepEqual(await c.begin(TICKET,OWNED),{status:"UNKNOWN"});
 c.close();
});
test("hung owner source is aborted and cannot read browser document",async()=>{
 const f=ownerFixture();let aborted=false;
 const c=f.make((ticket,phase,signal)=>new Promise(resolve=>{
  signal.addEventListener("abort",()=>{aborted=true;resolve(null);},{once:true});
 }));
 assert.deepEqual(await c.begin(TICKET,OWNED),{status:"UNKNOWN"});
 assert.equal(aborted,true);assert.equal(f.s.targets.length,0);
 c.close();
});
