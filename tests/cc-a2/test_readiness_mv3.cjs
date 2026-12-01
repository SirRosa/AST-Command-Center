/* New DEC-004 scope only. Windows Node tests; simulated browser controls/API,
 * not a real ChatGPT observation and not a repeat of the MV3 transport fixture. */
const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm"), path=require("node:path");
if(process.platform!=="win32")throw Error("Windows only");
const root=path.resolve(__dirname,"../../transports/readiness_mv3");
const source=name=>fs.readFileSync(path.join(root,name),"utf8");
const manifest=JSON.parse(source("manifest.json"));
const tests=[];
function test(name,fn){tests.push([name,fn]);}
const url="https://chatgpt.com/c/00000000-0000-4000-8000-000000000001";
class Textarea{}
function control(extra={}){
 return {isConnected:true,hidden:false,disabled:false,readOnly:false,isContentEditable:true,
  getClientRects:()=>[{}],getAttribute:()=>null,...extra,
  get value(){throw Error("draft access");},get textContent(){throw Error("content read");},
  get innerText(){throw Error("content read");},get innerHTML(){throw Error("content read");},
  click(){throw Error("mutation");},focus(){throw Error("mutation");}};
}
let injection=[], listener, saved=null, lookup=[];
const api={runtime:{id:"test-extension",getURL:p=>"chrome-extension://test-extension/"+p,
 onMessage:{addListener:fn=>{listener=fn;}}},
 storage:{session:{set:async x=>{saved=JSON.parse(JSON.stringify(x.report));}}},
 tabs:{get:async id=>{lookup.push(id);return tab;}},
 scripting:{executeScript:async args=>{injection.push(args);return replies;}}};
let tab={id:17,url,active:true,status:"complete",discarded:false},replies;
const cx={console,chrome:api,importScripts:()=>{},setTimeout,clearTimeout,performance,Date,HTMLTextAreaElement:Textarea};
vm.createContext(cx);vm.runInContext(source("probe.js"),cx);vm.runInContext(source("worker.js"),cx);
const invoke=(fn,...args)=>vm.runInContext(fn,cx)(...args);
function probe({expected=url,location=url,state="complete",stop=[],editor=[control()],semantic=[],send=[control()],hidden=false,deadline=Date.now()+60000}={}){
 cx.location={href:location};
 cx.document={readyState:state,hidden,hasFocus:()=>!hidden,
   querySelectorAll:s=>s.includes("stop-button")?stop:s==="#prompt-textarea"?editor:s.includes("composer-input")?semantic:send,
   get body(){throw Error("body read denied");}};
 cx.getComputedStyle=()=>({visibility:"visible"});
 return invoke("inspectControls",expected,deadline);
}
const fresh=()=>({tabId:17,url,documentId:null,deadline:Date.now()+60000,closed:false});
const result=()=>({frameId:0,documentId:"opaque-document",result:probe()});
function reset(){tab={id:17,url,active:true,status:"complete",discarded:false};replies=[result()];injection=[];lookup=[];}
test("manifest: activeTab only, no broad host, content scripts, debugger, or tabs permission",()=>{
 assert.deepEqual(manifest.permissions,["activeTab","scripting","storage"]);
 for(const key of ["host_permissions","optional_host_permissions","content_scripts","externally_connectable"])assert.equal(manifest[key],undefined);
});
test("idle-like controls are UNKNOWN; no contents or draft read",()=>{
 const x=probe();assert.equal(x.state,"UNKNOWN");assert.equal(x.metadata.editorEditable,true);
});
test("editor selector fallback, deduplication and ambiguity remain UNKNOWN",()=>{
 const e=control(), f=control();
 for(const [editor,semantic,n] of [[[],[e],1],[[e],[e],1],[[e],[f],2],[[control({hidden:true})],[],0]]){
  const x=probe({editor,semantic});assert.equal(x.metadata.editorCount,n);
  assert.equal(x.metadata.editorEditable,n===1);assert.equal(x.state,"UNKNOWN");
 }
});
test("one visible stop is only a negative candidate",()=>{
 const x=probe({stop:[control()]});assert.equal(x.state,"BUSY_CANDIDATE");
 assert.equal(x.metadata.stopCount,1);
});
test("ambiguous stop and hidden stop are UNKNOWN",()=>{
 assert.equal(probe({stop:[control(),control()]}).reason,"STOP_AMBIGUOUS");
 assert.equal(probe({stop:[control({hidden:true})]}).state,"UNKNOWN");
});
test("wrong exact URL, incomplete page, expired measurement stop before controls",()=>{
 assert.equal(probe({location:url+"?x"}).reason,"URL_MISMATCH");
 assert.equal(probe({state:"loading"}).reason,"PAGE_NOT_READY");
 assert.equal(probe({deadline:Date.now()-1}).reason,"MEASUREMENT_EXPIRED");
});
test("sanitize drops arbitrary raw values and never trusts claimed READY",()=>{
 const x=probe();x.state="READY";x.secret="must-not-copy";x.metadata.url=url;
 const y=invoke("sanitize",x);assert.equal(y.state,"UNKNOWN");
 assert.ok(!JSON.stringify(y).includes(url)&&!JSON.stringify(y).includes("must-not-copy"));
 assert.equal(invoke("sanitize",{metadata:{}}).reason,"MALFORMED_RESULT");
});
test("initial observation binds opaque document and exact main frame",async()=>{
 reset();const ctx=fresh();const x=await invoke("observe",ctx,api);
 assert.equal(x.state,"UNKNOWN");assert.equal(ctx.documentId,"opaque-document");
 assert.deepEqual(Array.from(injection[0].target.frameIds),[0]);assert.equal(injection[0].target.tabId,17);
 assert.equal(injection[0].world,"ISOLATED");
 assert.deepEqual(lookup,[17,17]);
});
test("inactive selected tab remains same document; hidden is measured separately",async()=>{
 reset();const ctx=fresh();ctx.documentId="opaque-document";tab.active=false;
 replies=[{frameId:0,documentId:"opaque-document",result:probe({hidden:true,stop:[control()]})}];
 const x=await invoke("observe",ctx,api);assert.equal(x.state,"BUSY_CANDIDATE");
 assert.equal(x.metadata.hidden,true);assert.equal(x.metadata.activeTab,false);
 assert.equal(injection[0].target.documentIds[0],"opaque-document");
});
test("changed URL/discard/loading denied before injection",async()=>{
 for(const [patch,reason] of [[{url:undefined},"TAB_URL_UNAVAILABLE"],[{url:url+"x"},"TAB_URL_CHANGED"],[{discarded:true},"TAB_DISCARDED"],[{status:"loading"},"TAB_NOT_COMPLETE"],[{pendingUrl:url+"x"},"TAB_NAVIGATING"],[{id:18},"TAB_ID_CHANGED"]]){
  reset();Object.assign(tab,patch);assert.equal((await invoke("observe",fresh(),api)).reason,reason);assert.equal(injection.length,0);
 }
});
test("document replacement or frame ambiguity denied",async()=>{
 reset();const ctx=fresh();ctx.documentId="old";
 assert.equal((await invoke("observe",ctx,api)).reason,"DOCUMENT_CHANGED");
 reset();replies=[result(),result()];assert.equal((await invoke("observe",fresh(),api)).reason,"MALFORMED_RESULT");
});
test("permission loss and route change after injection fail closed",async()=>{
 reset();const denied={...api,scripting:{executeScript:async()=>{throw Error("denied")}}};
 assert.equal((await invoke("observe",fresh(),denied)).reason,"INJECTION_UNAVAILABLE");
 reset();const move={...api,scripting:{executeScript:async()=>{tab.url=url+"x";return replies;}}};
 assert.equal((await invoke("observe",fresh(),move)).reason,"TAB_URL_CHANGED");
});
test("closed measurement prevents injection",async()=>{
 reset();const ctx=fresh();ctx.closed=true;
 assert.equal((await invoke("observe",ctx,api)).reason,"MEASUREMENT_EXPIRED");
 assert.equal(injection.length,0);
});
test("page cannot request extension capture",()=>{
 let response;
 assert.equal(listener({type:"start",tabId:17},{id:"test-extension",url},r=>response=r),false);
 assert.equal(response,undefined);
});
test("wrong active target finishes with sanitized result, no injection",async()=>{
 reset();tab.url="https://example.com";await invoke("run",17);
 assert.equal(saved.status,"STOPPED");assert.equal(saved.ready,false);
 assert.equal(saved.samples[0].reason,"TARGET_UNAVAILABLE");assert.equal(injection.length,0);
 assert.ok(!JSON.stringify(saved).includes("example.com"));
});
(async()=>{for(const [name,fn] of tests){await fn();console.log("PASS",name);}
console.log(tests.length+"/"+tests.length+" DEC-004 simulated contract checks PASS (not real-chat readiness)");})().catch(e=>{console.error(e);process.exitCode=1;});
