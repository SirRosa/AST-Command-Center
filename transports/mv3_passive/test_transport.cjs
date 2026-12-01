"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm"), path=require("node:path"), {webcrypto,createHash}=require("node:crypto");
const source=fs.readFileSync(path.join(__dirname,"transport.js"),"utf8");
const A="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001",B="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002";
const allowed=[{id:"A",route:A},{id:"B",route:B}],origin={origins:["https://chatgpt.com/*"]};
const snapshot={sameWindow:true,agents:[{id:"A",status:"BACKGROUND",tabIds:[1],windowIds:[7]},{id:"B",status:"BACKGROUND",tabIds:[2],windowIds:[7]}]};
const offer={project:"CC-SAMEWINDOW-AB-V016",recipient:"A",route:A,event_id:"v016-start",correlation_id:"v016-start-turn"};
const prompt="Exact finite A/B fixture", digest=createHash("sha256").update(prompt).digest("hex");
function harness(opts={}){
 const store=structuredClone(opts.store||{}),trace=[],sent=[],observed=[];
 let poll=0,checked=0;
 const chrome={
  permissions:{contains:async()=>opts.permission!==false},
  tabs:{query:async()=>{checked++;return [{id:1,url:A,windowId:7,status:"complete",active:opts.foreground===true||(opts.drift===true&&checked>1)}, {id:2,url:B,windowId:opts.separate?8:7,status:"complete",active:false}]}},
  storage:{session:{get:async()=>structuredClone(store),set:async x=>Object.assign(store,structuredClone(x))}},
  scripting:{executeScript:async ({target,args})=>{
   assert.equal(target.tabId,1);
   trace.push("inject:"+args[1]);
   if(args[1]==="deliver"){
    assert.deepEqual(Array.from(target.documentIds),["doc"]);
    assert.equal(args[2],prompt);sent.push(args[2]);
    return [{frameId:0,documentId:"doc",result:{status:"INPUT_ACTION_CONFIRMED",reason:"SEND_CLICK_RETURNED",compositionAttempted:true,sendInvoked:true,background:true}}];
   }
   return [{frameId:0,documentId:"doc",result:{status:opts.blocked?"NOT_SENT":"ARMABLE"}}];
  }}
 };
 const CFG={endpoint:"http://127.0.0.1:12345",token:"t".repeat(32)};
 const fetch=async(url,init)=>{
  assert.ok(url.startsWith(CFG.endpoint+"/"));assert.equal(init.redirect,"error");
  const p=url.slice(CFG.endpoint.length),body=JSON.parse(init.body);trace.push(p);
  let result;
  if(p==="/test-target")result=opts.offer||offer;
  else if(p==="/observe"){observed.push(body.reason);result={accepted:true};}
  else if(p==="/poll"){poll++;result={request:poll===1?null:{...offer,binding:body.binding,request_id:"a".repeat(32),prompt,prompt_sha256:opts.badHash?"0".repeat(64):digest,deadline:Date.now()+15000}};}
  else if(p==="/authorize"){assert.ok(store.ccScopedTestLedgerV016?.["v016-start"]);result={allowed:!opts.deny};}
  else if(p==="/result"){opts.result=body.result;result={accepted:!opts.noAck};}
  else throw Error("unexpected "+p);
  return {ok:true,json:async()=>result};
 };
 const ctx=vm.createContext({chrome,CFG,fetch,crypto:webcrypto,TextEncoder,AbortSignal,setTimeout:f=>f(),console});
 vm.runInContext(source+";this.run=boundedTransport;",ctx);
 return {store,trace,sent,observed,run:(s=snapshot)=>ctx.run(s,allowed,origin),opts};
}
test("finite exact background send after Queue authorization, no duplicate",async()=>{
 const h=harness();assert.equal(await h.run(),"INPUT_ACTION_CONFIRMED");
 assert.deepEqual(h.sent,[prompt]);assert.ok(h.trace.indexOf("/authorize")<h.trace.indexOf("inject:deliver"));
 assert.equal(h.trace.filter(x=>x==="/poll").length,2);
 assert.equal(await h.run(),"STOP_PRIOR_ATTEMPT");assert.equal(h.sent.length,1);
});
test("wrong project/event/route or different window cannot inject",async()=>{
 for(const bad of [{...offer,project:"OTHER"},{...offer,event_id:"unexpected"},{...offer,route:B}]){
  const h=harness({offer:bad});assert.equal(await h.run(),"OFFER_REJECTED");assert.ok(!h.trace.some(x=>x.startsWith("inject")));
 }
 const h=harness({separate:true});assert.equal(await h.run(),"DOCUMENT_UNAVAILABLE");assert.equal(h.sent.length,0);
 const x=harness();assert.equal(await x.run({...snapshot,sameWindow:false}),null);assert.equal(x.trace.length,0);
});
test("alert, permission loss, foreground and document change fail closed",async()=>{
 for(const opts of [{blocked:true},{permission:false},{foreground:true},{drift:true}]){
  const h=harness(opts);await h.run();assert.equal(h.sent.length,0);
  assert.ok(!h.trace.includes("/authorize"));
 }
});
test("authorization denial, invalid prompt hash, missing acknowledgement stop further test",async()=>{
 for(const opts of [{deny:true},{badHash:true},{noAck:true}]){
  const h=harness(opts);await h.run();assert.equal(h.sent.length,opts.noAck?1:0);
  assert.equal(h.store.ccScopedTestLedgerV016.stop,true);assert.equal(await h.run(),"STOP_PRIOR_ATTEMPT");
 }
});
