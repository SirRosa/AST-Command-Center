/* Synthetic Chrome API events only. No Chrome session/network/user data. */
"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {create}=require("./self_address.js");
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
