"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const path=require("node:path");
const worker=fs.readFileSync(path.join(__dirname,"worker.js"),"utf8");
const manifest=JSON.parse(fs.readFileSync(path.join(__dirname,"manifest.json"),"utf8"));
const A="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001";
const B="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002";
const C="https://chatgpt.com/c/00000000-0000-0000-0000-000000000003";
const config=[{id:"A",route:A},{id:"B",route:B}];
function tab(id,url,active=false,windowId=9,over={}){return {id,url,active,windowId,status:"complete",discarded:false,...over};}
function setup({allowed=true,tabs=[tab(1,A,true),tab(2,B),tab(3,C)],routes=config,prior,deny=false}={}){
 const state={allowed,tabs,queries:[],requests:0,badges:[],titles:[],snapshot:prior};
 const events={};
 const event=n=>({addListener:f=>events[n]=f});
 const chrome={
  permissions:{contains:async p=>{assert.deepEqual(JSON.parse(JSON.stringify(p)),{origins:["https://chatgpt.com/*"]});return state.allowed;},request:async()=>{state.requests++;if(!deny)state.allowed=true;return state.allowed;},onAdded:event("added"),onRemoved:event("revoked")},
  storage:{session:{get:async()=>({ccPassiveSnapshot:state.snapshot}),set:async o=>{state.snapshot=JSON.parse(JSON.stringify(o.ccPassiveSnapshot));}}},
  tabs:{query:async p=>{assert.ok(Array.isArray(p.url));state.queries.push([...p.url]);return state.tabs;},onCreated:event("created"),onRemoved:event("removed"),onReplaced:event("replaced"),onActivated:event("activated"),onAttached:event("attached"),onDetached:event("detached"),onUpdated:event("updated")},
  action:{setBadgeText:async o=>state.badges.push({...o}),setTitle:async o=>state.titles.push({...o}),onClicked:event("click")},
  runtime:{onInstalled:event("installed"),onStartup:event("startup")}
 };
 // No browser/network mutation APIs supplied; attempting to call one fails.
 vm.runInNewContext(worker,{chrome,CC_PASSIVE_ROUTES:routes,importScripts:()=>{},console,fetch:()=>{throw Error("NETWORK_FORBIDDEN");}});
 return {state,events};
}
const statuses=s=>Object.fromEntries(s.snapshot.agents.map(a=>[a.id,a.status]));
test("manifest has only optional site access and storage; no injection or broker",()=>{
 assert.equal(manifest.version,"0.1.3");
 assert.deepEqual(manifest.permissions,["storage"]);
 assert.deepEqual(manifest.optional_host_permissions,["https://chatgpt.com/*"]);
 assert.equal(manifest.host_permissions,undefined);assert.equal(manifest.content_scripts,undefined);
 assert.ok(!worker.includes("executeScript"));assert.ok(!worker.includes("fetch("));assert.ok(!worker.includes("tabs.update"));assert.ok(!worker.includes("setInterval"));
});
test("same window, inactive B recognized without per-tab clicks",async()=>{
 const {state:s,events:e}=setup();await e.installed();
 assert.deepEqual(s.queries,[[A,B]]);assert.deepEqual(statuses(s),{A:"ACTIVE",B:"BACKGROUND"});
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
 const {state:s,events:e}=setup();await e.installed();s.allowed=false;await e.revoked();assert.equal(s.queries.length,1);assert.equal(s.snapshot.permission,false);assert.ok(s.badges.some(x=>x.tabId===1&&x.text===""));assert.ok(s.badges.some(x=>x.tabId===2&&x.text===""));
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
