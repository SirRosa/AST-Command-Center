"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path"),{webcrypto,createHash}=require("node:crypto");
const source=["transport.js","temporary_tabs.js"].map(n=>fs.readFileSync(path.join(__dirname,n),"utf8")).join("\n");
const A="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001",B="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002";
const allow=[{id:"A",route:A},{id:"B",route:B}],origin={origins:["https://chatgpt.com/*"]};
const offer={project:"CC-SAMEWINDOW-AB-V016",recipient:"A",route:A,event_id:"v016-ba",correlation_id:"v016-ba-turn",nonce:"e".repeat(32)};
const prompt="Exact finite test",digest=createHash("sha256").update(prompt).digest("hex");
function harness(opts={}){
 const store=structuredClone(opts.store||{}),trace=[],tabs=new Map(),events={};let polls=0,created=0,closed=0,sent=0;
 const on=n=>({addListener:f=>events[n]=f});
 const t=(id,url,over={})=>({id,url,windowId:7,status:"complete",active:false,pinned:false,discarded:false,incognito:false,...over});
 if(opts.existing)tabs.set(4,t(4,A));
 const chrome={
  permissions:{contains:async()=>opts.permission!==false,onRemoved:on("revoked")},
  windows:{getAll:async()=>opts.windows||[{id:7,type:"normal",incognito:false}]},
  tabs:{
   query:async({url})=>[...tabs.values()].filter(x=>url.includes(x.url)||url.includes(x.pendingUrl)),
   get:async id=>{if(!tabs.has(id))throw Error("TAB_NOT_FOUND");return {...tabs.get(id)};},
   create:async v=>{trace.push("create");assert.equal(v.active,false);assert.equal(v.url,A);assert.equal(v.windowId,7);created++;const x=t(9,A,opts.badLoad?{url:"https://chatgpt.com/"}:{});tabs.set(9,x);return {...x};},
   remove:async id=>{trace.push("remove");assert.equal(id,9);closed++;tabs.delete(id);if(!opts.noRemovedEvent)events.removed(id,{windowId:opts.wrongRemovedWindow?8:7,isWindowClosing:!!opts.windowClosing});},
   onActivated:on("activated"),onDetached:on("detached"),onAttached:on("attached"),onReplaced:on("replaced"),onRemoved:on("removed"),onUpdated:on("updated")
  },
  storage:{session:{get:async()=>structuredClone(store),set:async v=>Object.assign(store,structuredClone(v))}},
  scripting:{executeScript:async ({target,args})=>{
   assert.equal(target.tabId,9);trace.push("inject:"+args[1]);
   if(args[1]==="deliver"){
    assert.deepEqual(Array.from(target.documentIds),["doc"]);assert.equal(args[2],prompt);sent++;
    return [{frameId:0,documentId:"doc",result:{status:opts.uncertain?"UNCERTAIN":"INPUT_ACTION_CONFIRMED",reason:opts.uncertain?"TEST_UNCERTAIN":"SEND_CLICK_RETURNED",compositionAttempted:true,sendInvoked:true,background:true}}];
   }
   return [{frameId:0,documentId:opts.docDrift?"other":"doc",result:{status:opts.busy?"NOT_SENT":"ARMABLE"}}];
  }}
 };
 const CFG={endpoint:"http://127.0.0.1:12345",token:"t".repeat(32)};
 const fetch=async(url,init)=>{
  const p=url.slice(CFG.endpoint.length),body=JSON.parse(init.body);trace.push(p);let v;
  if(p==="/temporary-offer")v=opts.offer||offer;
  else if(p==="/temporary-close")v=opts.proof||{};
  else if(p==="/temporary-closed"){assert.equal(body.event_id,offer.event_id);assert.equal(body.nonce,offer.nonce);v={accepted:!opts.closeNoAck};}
  else if(p==="/observe")v={accepted:true};
  else if(p==="/poll"){polls++;const {nonce,...core}=offer;v={request:polls===1?null:{...core,binding:body.binding,request_id:"a".repeat(32),prompt,prompt_sha256:digest,deadline:Date.now()+15000}};}
  else if(p==="/authorize")v={allowed:!opts.deny};
  else if(p==="/result")v={accepted:!opts.noAck};
  else throw Error("unexpected "+p);
  return {ok:true,json:async()=>v};
 };
 const ctx=vm.createContext({chrome,CFG,fetch,crypto:webcrypto,TextEncoder,AbortSignal,setTimeout:f=>f(),console});
 vm.runInContext(source+";this.run=temporaryCycle;this.revoke=rememberLost;",ctx);
 return {opts,store,trace,tabs,events,stats:()=>({created,closed,sent}),run:()=>ctx.run(allow,origin),revoke:id=>ctx.revoke(id)};
}
const proof=()=>({...offer,receipt_commit:"b".repeat(40),release_commit:"c".repeat(40)});
test("missing target opens one inactive tab, authorizes exact send, keeps it until receipt and release",async()=>{
 const h=harness();assert.equal(await h.run(),"TEMP_SENT_AWAITING_RECEIPT_RELEASE");assert.deepEqual(h.stats(),{created:1,closed:0,sent:1});
 assert.ok(h.trace.indexOf("/authorize")<h.trace.indexOf("inject:deliver"));assert.equal(h.store.ccTemporaryOwnerV017.state,"SENT");
 assert.equal(await h.run(),"TEMP_AWAITING_RELEASE");assert.equal(h.stats().closed,0);
 h.opts.proof=proof();assert.equal(await h.run(),"TEMP_CLOSED_CONFIRMED");
 assert.deepEqual(h.stats(),{created:1,closed:1,sent:1});assert.equal(h.store.ccTemporaryOwnerV017,null);
 assert.equal(await h.run(),"TEMP_PRIOR_ATTEMPT");assert.equal(h.stats().created,1);
});
test("existing tabs, ambiguous window, wrong offer and revoked permissions never create or send",async()=>{
 for(const opts of [{existing:true},{windows:[]},{windows:[{id:7,type:"normal",incognito:false},{id:8,type:"normal",incognito:false}]},{offer:{...offer,recipient:"B"}},{permission:false}]){
  const h=harness(opts);await h.run();assert.deepEqual(h.stats(),{created:0,closed:0,sent:0});
 }
});
test("uncertain send, missing acknowledgement, denied authorization, blocked composer leave tab and stop",async()=>{
 for(const opts of [{uncertain:true},{noAck:true},{deny:true},{busy:true},{badLoad:true}]){
  const h=harness(opts);assert.equal(await h.run(),"TEMP_STOPPED_KEEP_TAB");assert.equal(h.stats().closed,0);h.opts.proof=proof();
  assert.equal(await h.run(),"TEMP_BLOCKED_PRIOR_STATE");assert.equal(h.stats().created,1);
 }
});
test("matching receipt and release insufficient while generation busy",async()=>{
 const h=harness();await h.run();h.opts.proof=proof();h.opts.busy=true;
 assert.equal(await h.run(),"TEMP_CLOSE_WAIT_IDLE");assert.equal(h.stats().closed,0);
});
test("wrong completion proof, user activation, navigation, duplicate or changed document never close",async()=>{
 for(const kind of ["wrong","activated","navigated","duplicate","document","pinned","permission"]){
  const h=harness();await h.run();h.opts.proof=proof();
  if(kind==="wrong")h.opts.proof={...proof(),nonce:"0".repeat(32)};
  if(kind==="activated")await h.revoke(9);
  if(kind==="navigated")h.tabs.get(9).url=B;
  if(kind==="duplicate")h.tabs.set(10,{...h.tabs.get(9),id:10});
  if(kind==="document")h.opts.docDrift=true;
  if(kind==="pinned")h.tabs.get(9).pinned=true;
  if(kind==="permission")h.opts.permission=false;
  await h.run();assert.equal(h.stats().closed,0,kind);
 }
});
test("untracked or interrupted tab creation is never guessed or repeated",async()=>{
 const h=harness({store:{ccTemporaryOwnerV017:{...offer,state:"OPENING",tabId:null},ccTemporarySeenV017:{"v016-ba":offer.nonce}}});
 assert.equal(await h.run(),"TEMP_BLOCKED_PRIOR_STATE");assert.deepEqual(h.stats(),{created:0,closed:0,sent:0});
});

test("zero and identical proof pins cannot authorize closure",async()=>{
 for(const bad of [{receipt_commit:"0".repeat(40)},{release_commit:"b".repeat(40)}]){
  const h=harness();await h.run();h.opts.proof={...proof(),...bad};
  assert.equal(await h.run(),"TEMP_AWAITING_RELEASE");assert.equal(h.stats().closed,0);
 }
});
test("missing or wrong removal event retains blocking CLOSING state",async()=>{
 for(const opts of [{noRemovedEvent:true},{wrongRemovedWindow:true},{windowClosing:true}]){
  const h=harness(opts);await h.run();h.opts.proof=proof();
  assert.equal(await h.run(),"TEMP_CLOSE_UNVERIFIED");
  assert.equal(h.store.ccTemporaryOwnerV017.state,"CLOSING");
  assert.ok(!h.trace.includes("/temporary-closed"));
  assert.equal(await h.run(),"TEMP_BLOCKED_PRIOR_STATE");assert.equal(h.stats().created,1);
 }
});
test("unknown closure acknowledgement blocks next task",async()=>{
 const h=harness({closeNoAck:true});await h.run();h.opts.proof=proof();
 assert.equal(await h.run(),"TEMP_CLOSED_ACK_UNKNOWN");
 assert.equal(h.store.ccTemporaryOwnerV017.state,"CLOSED_PENDING_ACK");
 h.opts.offer={...offer,project:"CC-DYNAMIC-AB-V017",event_id:"v017-start",correlation_id:"v017-start-turn"};
 assert.equal(await h.run(),"TEMP_BLOCKED_PRIOR_STATE");assert.equal(h.stats().created,1);
});
