/* Actual click handler, simulated Chrome activeTab and local RPC. No real chat. */
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm"),path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"worker.js"),"utf8");
const route="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001",other="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002";
const ticket="a".repeat(32),tab={id:1,active:true,url:route,status:"complete"};
function harness(changed=false){
 let clicked;const trace=[],badges=[];
 const listener={addListener(){}};
 const chrome={runtime:{onStartup:listener,onInstalled:listener},action:{onClicked:{addListener(fn){clicked=fn}},async setBadgeText(x){badges.push(x.text)},async setTitle(){}},tabs:{onRemoved:listener,async get(id){trace.push("tab:"+id);assert.equal(id,1);return {...tab,url:changed?other:route}}},alarms:{onAlarm:listener},storage:{session:{async get(){throw Error("capture must not read or alter grants")}}},scripting:{async executeScript(){throw Error("capture must not inspect page")}}};
 async function fetch(url,init){
  const p=url.slice("http://127.0.0.1:12345".length),d=JSON.parse(init.body);trace.push(p);
  assert.equal(p==="/capture_request"||p==="/capture",true);
  if(p==="/capture_request"){assert.equal(JSON.stringify(d),"{}");return {ok:true,async json(){return {capture:{ticket,project:"CC-FIXTURE",agent:"A3"}}}}}
  assert.deepEqual(d,{ticket,route});return {ok:true,async json(){return {accepted:true}}};
 }
 vm.runInContext(source,vm.createContext({importScripts(){},CFG:{endpoint:"http://127.0.0.1:12345",token:"fixture"},chrome,fetch,AbortSignal,TextEncoder}));
 return {trace,badges,run:()=>clicked(tab)};
}
(async()=>{
 let h=harness();await h.run();assert.deepEqual(h.trace,["/capture_request","tab:1","/capture"]);assert.deepEqual(h.badges,["BIND"]);
 h=harness(true);await h.run();assert.deepEqual(h.trace,["/capture_request","tab:1"]);assert.deepEqual(h.badges,["ERR"]);
 console.log("OPERATOR_SELECTED_ADDRESS_CAPTURE_ONLY_AND_CHANGED_TAB_REJECTED_PASS");
})().catch(e=>{console.error(e);process.exitCode=1});
