"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
const {webcrypto,createHash}=require("node:crypto");
const digest=s=>createHash("sha256").update(s).digest("hex");
const worker=fs.readFileSync(path.join(__dirname,"worker.js"),"utf8");
const manifest=JSON.parse(fs.readFileSync(path.join(__dirname,"manifest.json"),"utf8"));
const A="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001";
const B="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002";
const C="https://chatgpt.com/c/00000000-0000-0000-0000-000000000003";
const config=[{id:"A",route:A},{id:"B",route:B}];
function tab(id,url,active=false,windowId=9,over={}){return {id,url,active,windowId,status:"complete",discarded:false,...over};}
function setup({allowed=true,tabs=[tab(1,A,true),tab(2,B),tab(3,C)],routes=config,prior,deny=false,reply=null,configOverride=null,temporary=false}={}){
 const state={allowed,tabs,queries:[],requests:0,badges:[],titles:[],snapshot:prior,rpc:[],alarm:null,now:1700000000000,temporaryCalls:0};
 const events={};
 const event=n=>({addListener:f=>events[n]=f});
 const chrome={
  alarms:{get:async n=>state.alarm,create:async(n,o)=>{state.alarm={name:n,...o};},clear:async()=>{state.alarm=null;},onAlarm:event("alarm")},
  permissions:{contains:async p=>{assert.deepEqual(JSON.parse(JSON.stringify(p)),{origins:["https://chatgpt.com/*"]});return state.allowed;},request:async()=>{state.requests++;if(!deny)state.allowed=true;return state.allowed;},onAdded:event("added"),onRemoved:event("revoked")},
  storage:{session:{get:async()=>({ccPassiveSnapshot:state.snapshot}),set:async o=>{state.snapshot=JSON.parse(JSON.stringify(o.ccPassiveSnapshot));}}},
  tabs:{query:async p=>{assert.ok(Array.isArray(p.url));state.queries.push([...p.url]);return state.tabs;},onCreated:event("created"),onRemoved:event("removed"),onReplaced:event("replaced"),onActivated:event("activated"),onAttached:event("attached"),onDetached:event("detached"),onUpdated:event("updated")},
  action:{setBadgeText:async o=>state.badges.push({...o}),setTitle:async o=>state.titles.push({...o}),onClicked:event("click")},
  runtime:{onInstalled:event("installed"),onStartup:event("startup")}
 };
 // No browser/network mutation APIs supplied; attempting to call one fails.
 const temporaryCycle=temporary?async()=>{state.temporaryCalls++;return "TEMP_FIXTURE";}:undefined;
 const CFG=configOverride||{endpoint:"http://127.0.0.1:12345",token:"t".repeat(32)};
 vm.runInNewContext(worker,{chrome,CC_PASSIVE_ROUTES:routes,CFG,temporaryCycle,importScripts:()=>{},console,crypto:webcrypto,TextEncoder,AbortSignal,Date:{now:()=>state.now},fetch:async(url,init)=>{
  assert.equal(url,"http://127.0.0.1:12345/passive-view");
  assert.equal(init.redirect,"error");assert.equal(init.method,"POST");
  const body=JSON.parse(init.body);state.rpc.push(body);
  if(!reply)throw Error("BROKER_UNAVAILABLE");
  return {ok:true,json:async()=>typeof reply==="function"?reply(body):reply};
 }});

 return {state,events};
}
const statuses=s=>Object.fromEntries(s.snapshot.agents.map(a=>[a.id,a.status]));
test("manifest has optional site access, loopback and storage; no injection",()=>{
 assert.equal(manifest.version,"0.1.7");
 assert.deepEqual(manifest.permissions,["storage","alarms","scripting"]);
 assert.deepEqual(manifest.optional_host_permissions,["https://chatgpt.com/*"]);
 assert.deepEqual(manifest.host_permissions,["http://127.0.0.1/*"]);assert.equal(manifest.content_scripts,undefined);
 assert.ok(!worker.includes("executeScript"));assert.ok(!worker.includes("tabs.update"));assert.ok(!worker.includes("setInterval"));assert.ok(!worker.includes("/claim"));assert.ok(!worker.includes("/finish"));
});
test("same window, inactive B recognized without per-tab clicks",async()=>{
 const {state:s,events:e}=setup();await e.installed();
 assert.deepEqual(s.queries,[[A,B],[A,B]]);assert.deepEqual(statuses(s),{A:"ACTIVE",B:"BACKGROUND"});
 assert.equal(s.snapshot.sameWindow,true);assert.equal(s.requests,0);
 assert.ok(s.badges.some(x=>x.tabId===2&&x.text==="B:BG"));assert.ok(!s.badges.some(x=>x.tabId===3));
 assert.ok(!JSON.stringify(s.snapshot).includes("https://"));
});
test("one explicit consent enables both tabs",async()=>{
 const {state:s,events:e}=setup({allowed:false});await e.installed();
 assert.equal(s.queries.length,0);assert.equal(s.snapshot.permission,false);
 await e.click();assert.equal(s.requests,1);assert.deepEqual(statuses(s),{A:"ACTIVE",B:"BACKGROUND"});
});
test("denied permission performs no query",async()=>{
 const {state:s,events:e}=setup({allowed:false,deny:true});await e.click();assert.equal(s.requests,1);assert.equal(s.queries.length,0);assert.deepEqual(statuses(s),{A:"NO_PERMISSION",B:"NO_PERMISSION"});
});
test("active tab switch updates states, no new grant",async()=>{
 const {state:s,events:e}=setup();await e.installed();s.tabs=[tab(1,A),tab(2,B,true)];await e.activated();
 assert.deepEqual(statuses(s),{A:"BACKGROUND",B:"ACTIVE"});assert.equal(s.requests,0);
});
test("different windows and missing route",async()=>{
 const {state:s,events:e}=setup({tabs:[tab(1,A,true,9),tab(2,B,true,10)]});await e.installed();assert.equal(s.snapshot.sameWindow,false);
 s.tabs=[tab(1,A,true,9)];await e.removed();assert.deepEqual(statuses(s),{A:"ACTIVE",B:"MISSING"});assert.ok(s.badges.some(x=>x.tabId===2&&x.text===""));
});
test("duplicates and discarded tab never reported ready",async()=>{
 const {state:s,events:e}=setup({tabs:[tab(1,A,true),tab(5,A),tab(2,B,false,9,{discarded:true})]});await e.installed();assert.deepEqual(statuses(s),{A:"DUPLICATE",B:"DISCARDED"});assert.equal(s.snapshot.sameWindow,false);
});
test("pending navigation and loading remain distinct",async()=>{
 const {state:s,events:e}=setup({tabs:[tab(1,A,true,9,{pendingUrl:C}),tab(2,B,false,9,{status:"loading"})]});await e.installed();assert.deepEqual(statuses(s),{A:"NAVIGATING",B:"LOADING"});
});
test("revocation clears known badge and prevents further query",async()=>{
 const {state:s,events:e}=setup();await e.installed();s.allowed=false;await e.revoked();assert.equal(s.queries.length,2);assert.equal(s.snapshot.permission,false);assert.equal(s.alarm,null);assert.ok(s.badges.some(x=>x.tabId===1&&x.text===""));assert.ok(s.badges.some(x=>x.tabId===2&&x.text===""));
});
test("route with query string or other exact URL rejected",async()=>{
 const {state:s,events:e}=setup({tabs:[tab(1,A+"?x=1",true),tab(2,B),tab(3,C)]});await e.installed();assert.deepEqual(statuses(s),{A:"MISSING",B:"BACKGROUND"});
});
test("empty, malformed, duplicate allowlists do not request permission",async()=>{
 for(const routes of [[],[{id:"A",route:"https://example.com/"}],[{id:"A",route:A},{id:"A",route:B}],[{id:"A",route:A},{id:"B",route:A}]]){
  const {state:s,events:e}=setup({routes});await e.click();assert.equal(s.requests,0);assert.equal(s.queries.length,0);
 }
});
test("worker restart clears stale badges and irrelevant title changes do nothing",async()=>{
 const {state:s,events:e}=setup({prior:{agents:[{id:"A",tabIds:[77]}]}});await e.startup();assert.ok(s.badges.some(x=>x.tabId===77&&x.text===""));const n=s.queries.length;await e.updated(3,{title:"unrelated"});assert.equal(s.queries.length,n);
});

const view=()=>({schema:1,paused:true,project_paused:false,agents:[{id:"A",route_sha256:digest(A),state:"IDLE",queued:1,blocked:0,uncertain:0},{id:"B",route_sha256:digest(B),state:"UNCERTAIN",queued:0,blocked:0,uncertain:1}]});
test("automatic sample and minute alarm; ordinary tab events cause no traffic",async()=>{
 const {state:s,events:e}=setup({reply:view()});
 await e.installed();assert.equal(s.rpc.length,1);assert.equal(s.alarm.periodInMinutes,1);assert.deepEqual(s.rpc[0],{schema:1,agents:[{id:"A",route_sha256:digest(A)},{id:"B",route_sha256:digest(B)}]});
 assert.equal(s.snapshot.queue.paused,true);assert.equal(s.snapshot.queue.agents[1].state,"UNCERTAIN");assert.equal(s.snapshot.queue.agents[0].queued,1);
 assert.ok(!JSON.stringify(s.snapshot).includes(digest(A)));assert.ok(!JSON.stringify(s.snapshot).includes("https://"));
 assert.ok(s.titles.some(x=>x.title.includes("Queue sample PAUSED")&&x.title.includes("B UNCERTAIN")));
 await e.activated();assert.equal(s.rpc.length,1);assert.equal(s.snapshot.queue.paused,true);
 await e.alarm({name:"unrelated"});assert.equal(s.rpc.length,1);
 s.now+=60000;await e.alarm({name:"cc-passive-local-view"});assert.equal(s.rpc.length,2);assert.equal(s.snapshot.queue.sampledAt,s.now);
});
test("mismatched Queue route, extra fields or READY are rejected",async()=>{
 for(const bad of [{...view(),extra:"x"},{...view(),agents:[{...view().agents[0],route_sha256:digest(C)},view().agents[1]]},{...view(),agents:[{...view().agents[0],state:"READY"},view().agents[1]]}]){
  const {state:s,events:e}=setup({reply:bad});await e.click();assert.equal(s.snapshot.queue,null);
 }
});
test("no Queue request after permission denial or with non-loopback config",async()=>{
 const denied=setup({allowed:false,deny:true,reply:view()});await denied.events.click();assert.equal(denied.state.rpc.length,0);
 const remote=setup({reply:view(),configOverride:{endpoint:"https://example.com",token:"t".repeat(32)}});await remote.events.click();assert.equal(remote.state.rpc.length,0);assert.equal(remote.state.snapshot.queue,null);
});

test("missing and duplicate routes suspend automatic local samples",async()=>{
 const {state:s,events:e}=setup({reply:view()});
 await e.installed();assert.equal(s.rpc.length,1);
 s.tabs=[tab(1,A,true)];await e.removed();assert.equal(s.alarm,null);assert.equal(s.snapshot.queue,undefined);
 await e.alarm({name:"cc-passive-local-view"});assert.equal(s.rpc.length,1);
 s.tabs=[tab(1,A,true),tab(2,B),tab(4,B)];await e.created();assert.equal(s.alarm,null);
 await e.alarm({name:"cc-passive-local-view"});assert.equal(s.rpc.length,1);
 s.tabs=[tab(1,A,true),tab(2,B)];await e.removed();assert.equal(s.alarm.periodInMinutes,1);
 await e.alarm({name:"cc-passive-local-view"});assert.equal(s.rpc.length,2);
});
test("sample expires, and tab change invalidates prior sample without RPC",async()=>{
 const {state:s,events:e}=setup({reply:view()});await e.installed();
 s.now+=76000;await e.activated();assert.equal(s.rpc.length,1);assert.equal(s.snapshot.queue,undefined);
 await e.alarm({name:"cc-passive-local-view"});assert.equal(s.rpc.length,2);
 s.tabs=[tab(1,A),tab(2,B,true)];await e.activated();assert.equal(s.rpc.length,2);assert.equal(s.snapshot.queue,undefined);
});
test("offline broker does not retry within a tick",async()=>{
 const {state:s,events:e}=setup();await e.installed();assert.equal(s.rpc.length,1);assert.equal(s.snapshot.queue,null);
 await e.activated();assert.equal(s.rpc.length,1);
 await e.alarm({name:"cc-passive-local-view"});assert.equal(s.rpc.length,2);
 s.allowed=false;await e.revoked();await e.alarm({name:"cc-passive-local-view"});assert.equal(s.rpc.length,2);assert.equal(s.alarm,null);
});

test("temporary pilot receives local alarm even when both registered tabs absent",async()=>{
 const {state:s,events:e}=setup({tabs:[],temporary:true});
 await e.installed();assert.equal(s.alarm.periodInMinutes,1);assert.equal(s.temporaryCalls,1);assert.deepEqual(statuses(s),{A:"MISSING",B:"MISSING"});
 await e.alarm({name:"cc-passive-local-view"});assert.equal(s.temporaryCalls,2);
 s.allowed=false;await e.revoked();await e.alarm({name:"cc-passive-local-view"});assert.equal(s.temporaryCalls,2);assert.equal(s.alarm,null);
});
