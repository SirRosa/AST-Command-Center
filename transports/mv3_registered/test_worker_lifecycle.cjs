/* Actual registered worker orchestration, simulated Chrome UI and RPC only.
 * Never connects to ChatGPT or an actual browser. */
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path"),{webcrypto,createHash}=require("node:crypto");
const source=fs.readFileSync(path.join(__dirname,"worker.js"),"utf8");
const now=Date.now(),route="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001",other="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002";
const grant={tabId:1,doc:"fixture-document",route,binding:"a".repeat(32),until:now+60000,lastRequest:null};
const unrelated={...grant,tabId:2,route:other,binding:"b".repeat(32),doc:"other-document"};
const endpoint="http://127.0.0.1:12345";
const prompt="Exact Queue fixture\nSecond line";
function command(id="c".repeat(32)){return {route,binding:grant.binding,request_id:id,project:"P",recipient:"R",event_id:"event",correlation_id:"turn",prompt,prompt_sha256:createHash("sha256").update(prompt).digest("hex"),deadline:now+30000}}
function harness(opts={}){
 const store={grants:structuredClone([grant,unrelated])},trace=[],sent=[],observed=[];
 let alarm,request=command();
 const listener={addListener(){}};
 const chrome={
  runtime:{onStartup:listener,onInstalled:listener},
  action:{onClicked:listener,async setBadgeText(){},async setTitle(){}},
  tabs:{onRemoved:listener,async get(id){trace.push("tab:"+id);assert.equal(id,1);if(opts.postCheckError&&sent.length)throw Error("fixture tab unavailable after action");return {id,url:route,status:"complete",active:!!opts.foreground,windowId:5}}},
  windows:{async get(){return {focused:true}}},
  scripting:{async executeScript({target,args}){
   assert.equal(target.tabId,1);assert.deepEqual(Array.from(target.documentIds),[grant.doc]);
   assert.equal(args[0],route);trace.push("inject:"+args[1]);
   if(args[1]==="inspect"){
    assert.equal(args[2],"");return [{frameId:0,documentId:grant.doc,result:{status:"STRUCTURE_ONLY",nodes:[],truncated:false,readback:"NOT_REQUESTED"}}];
   }
   if(args[1]==="deliver"){
    assert.equal(args[2],prompt);if(opts.injectError)throw Error("fixture injection failed");sent.push(args[2]);
    return [{frameId:0,documentId:grant.doc,result:{status:"INPUT_ACTION_CONFIRMED",reason:"SEND_CLICK_RETURNED",compositionAttempted:true,sendInvoked:true,background:true}}];
   }
   return [{frameId:0,documentId:grant.doc,result:{status:opts.blocked?"NOT_SENT":"ARMABLE",reason:opts.blocked?"PRE_STOP_CONTROL_PRESENT":"OPERATOR_SCOPED_PREFLIGHT"}}];
  }},
  storage:{session:{async get(){return structuredClone(store)},async set(v){Object.assign(store,structuredClone(v))}}},
  alarms:{onAlarm:{addListener(fn){alarm=fn}},async clear(){},async create(){}}
 };
 async function fetch(url,init){
  assert.ok(url.startsWith(endpoint));const p=url.slice(endpoint.length),body=JSON.parse(init.body);trace.push("rpc:"+p);
  if(opts.offline)throw Error("fixture broker absent");
  let reply;
  if(p==="/target")reply={route:opts.target??route,...(opts.inspect?{mode:"draft_structure"}:{})};
  else if(p==="/inspect"){assert.equal(body.route,route);assert.equal(body.binding,grant.binding);opts.inspection=body.inspection;reply={accepted:true}}
  else if(p==="/observe"){observed.push(body.reason);reply={accepted:true}}
  else if(p==="/poll"){assert.equal(body.binding,grant.binding);reply={request}}
  else if(p==="/authorize"){assert.equal(body.request_id,request.request_id);reply={allowed:!opts.deny}}
  else if(p==="/result"){assert.equal(body.request_id,request.request_id);reply={accepted:!opts.noAck};opts.result=body.result}
  else throw Error("unexpected "+p);
  return {ok:true,async json(){return reply}};
 }
 const ctx=vm.createContext({Date:{now:()=>now},TextEncoder,AbortSignal,crypto:webcrypto,CFG:{endpoint,token:"fixture-only"},importScripts(){},chrome,fetch});
 vm.runInContext(source,ctx);
 return {store,trace,sent,observed,opts,async tick(){await alarm({name:"cc-registered-poll"})},setRequest(x){request=x}};
}
(async()=>{
 let h=harness();await h.tick();
 assert.deepEqual(h.sent,[prompt]);assert.ok(h.trace.indexOf("rpc:/authorize")<h.trace.indexOf("inject:deliver"));
 assert.equal(h.trace.filter(x=>x==="rpc:/authorize").length,1);assert.equal(h.opts.result.status,"INPUT_ACTION_CONFIRMED");
 assert.equal(h.store.grants.find(g=>g.tabId===1).lastRequest,"c".repeat(32));
 h.setRequest(command("d".repeat(32)));await h.tick();assert.equal(h.sent.length,2);
 h.setRequest(command("d".repeat(32)));await h.tick();assert.equal(h.sent.length,2);assert.equal(h.opts.result.status,"NOT_SENT");
 console.log("WORKER_REUSES_GRANT_FOR_DISTINCT_EVENTS_AND_REJECTS_REPLAY_PASS");
 h=harness({deny:true});await h.tick();assert.equal(h.sent.length,0);assert.equal(h.opts.result.reason,"QUEUE_AUTHORIZATION_DENIED");
 h=harness({noAck:true});await h.tick();assert.equal(h.sent.length,1);assert.equal(h.store.grants.some(g=>g.tabId===1),false);assert.ok(h.observed.includes("RESULT_UNACKNOWLEDGED"));
 h=harness({postCheckError:true});await h.tick();assert.equal(h.sent.length,1);assert.equal(h.opts.result.reason,"POST_ACTION_TAB_CHECK_FAILED");assert.equal(h.opts.result.sendInvoked,true);assert.equal(h.opts.result.status,"UNCERTAIN");assert.equal(h.store.grants.some(g=>g.tabId===1),false);
 h=harness({injectError:true});await h.tick();assert.equal(h.sent.length,0);assert.equal(h.opts.result.reason,"DELIVERY_INJECTION_UNVERIFIED");assert.equal(h.opts.result.sendInvoked,null);
 console.log("WORKER_AUTH_DENIAL_AND_UNACKNOWLEDGED_RESULT_REVOKE_PASS");
 console.log("WORKER_POST_ACTION_FLAGS_PRESERVED_AND_INJECTION_FAILURE_DIAGNOSED_PASS");
 h=harness({target:"https://chatgpt.com/c/00000000-0000-0000-0000-000000000003"});await h.tick();assert.ok(h.observed.includes("NO_GRANTED_TARGET"));assert.ok(!h.trace.some(x=>x.startsWith("tab:")||x.startsWith("inject:")));
 h=harness({foreground:true});await h.tick();assert.ok(h.observed.includes("TARGET_FOREGROUND"));assert.ok(!h.trace.some(x=>x.startsWith("inject:")));
 h=harness({blocked:true});await h.tick();assert.ok(h.observed.includes("PREFLIGHT_BLOCKED"));assert.ok(!h.trace.includes("rpc:/poll"));
 h=harness({offline:true});await h.tick();assert.deepEqual(h.trace,["rpc:/target"]);assert.equal(h.sent.length,0);
 h=harness({inspect:true,blocked:true});await h.tick();assert.equal(h.sent.length,0);assert.equal(h.opts.inspection.status,"STRUCTURE_ONLY");assert.ok(!h.trace.includes("rpc:/poll")&&!h.trace.includes("rpc:/authorize")&&!h.trace.includes("inject:deliver"));
 console.log("WORKER_DIAGNOSTIC_ONLY_NO_TAKE_OR_SEND_PASS");
 console.log("WORKER_TARGET_ONLY_AND_ADVISORY_NO_TAKE_DIAGNOSTICS_PASS");
})().catch(err=>{console.error(err);process.exitCode=1});
