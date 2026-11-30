// Exercise background.js as-is against the real fixture HTTP server.
// Chrome API calls are simulated; no browser, network origin or user profile is accessed.
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const [base,token,target]=process.argv.slice(2);
let active=true, injections=0, submissions=0, enabled=true, forceLive=false;
const callbacks={};
const hook=name=>({addListener:f=>callbacks[name]=f});
const fakeChrome={
 storage:{local:{get:async k=>k==="token"?{token}:{enabled}}},
 tabs:{
  query:async()=>[{id:1,url:target,active,discarded:false,status:"complete"},{id:2,url:"http://127.0.0.1/fixture/other",active:!active,status:"complete"}],
  get:async id=>({id,url:target,active,discarded:false,status:"complete"})
 },
 scripting:{executeScript:async args=>{
  assert.equal(args.target.tabId,1);
  assert.equal(active,false);
  if(args.files){assert.deepEqual(Array.from(args.files),["transport.js"]);injections++;return [];}
  assert.equal(args.args[0],target);assert.match(args.args[1],/AST Command Center/);submissions++;return [{result:"SENT"}];
 }},
 runtime:{id:"fixture",onInstalled:hook("installed"),onStartup:hook("startup"),onMessage:hook("message")},
 alarms:{create:()=>{},onAlarm:hook("alarm")}
};
const context=vm.createContext({chrome:fakeChrome,fetch:(url,opts)=>{
 assert.ok(url.startsWith("http://127.0.0.1:8765/"));
 return fetch(base+url.slice("http://127.0.0.1:8765".length),opts).then(async r=>{if(forceLive&&url.endsWith("/state")){const state=await r.json();return {ok:true,json:async()=>({...state,mode:"live"})};}return r;});
}});
vm.runInContext(fs.readFileSync("extension/background.js","utf8"),context);
async function tick(){await vm.runInContext("tick()",context);}
async function state(){const r=await fetch(base+"/state",{headers:{Authorization:"Bearer "+token}});return r.json();}
(async()=>{
 await tick();assert.equal(submissions,0); // paused
 const r=await fetch(base+"/pause",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:'{"paused":false}'});assert.equal(r.status,200);
 await tick();assert.equal(submissions,0); // active target
 active=false;enabled=false;await tick();assert.equal(submissions,0);
 enabled=true;forceLive=true;await tick();assert.equal(injections,0);assert.equal(submissions,0);forceLive=false;await tick();assert.equal(injections,1);assert.equal(submissions,1);
 await tick();assert.equal(submissions,1);assert.equal((await state()).events[0].state,"DELIVERED");
 console.log("PASS: actual service-worker logic + HTTP + SQLite; active tab, disabled state, pause and duplicate blocked (mock Chrome API).");
})().catch(e=>{console.error(e);process.exitCode=1;});
