/* Synthetic operational-control metadata only; never opens ChatGPT. */
const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm"), path=require("node:path");
if(process.platform!=="win32")throw Error("Windows only");
const source=fs.readFileSync(path.join(__dirname,"../../transports/chat_readiness_probe.js"),"utf8");
const url="https://chatgpt.com/c/00000000-0000-4000-8000-000000000001";
class Textarea {}
function control(extra={}){
 return {isConnected:true,hidden:false,disabled:false,readOnly:false,
  getClientRects:()=>[{}],getAttribute:()=>null,...extra,
  get textContent(){throw Error("content read denied")},get innerText(){throw Error("content read denied")},
  click(){throw Error("mutation denied")},focus(){throw Error("mutation denied")}};
}
function run({expected=url,location=url,state="complete",stop=[],editor=[control({isContentEditable:true})],send=[control()]}={}){
 const ctx={location:{href:location},document:{readyState:state,hidden:true,hasFocus:()=>false,
  querySelectorAll:s=>s.includes("stop-button")?stop:s.includes("prompt-textarea")?editor:send},
  getComputedStyle:()=>({visibility:"visible"}),HTMLTextAreaElement:Textarea,expected};
 return vm.runInNewContext("("+source+")(expected)",ctx);
}
const cases=[
 ["idle-like controls are not positive readiness",{}, "UNKNOWN","POSITIVE_READINESS_UNVERIFIED"],
 ["visible stop is negative readiness",{stop:[control()]}, "BUSY","STOP_VISIBLE"],
 ["hidden stop cannot prove ready",{stop:[control({hidden:true})]}, "UNKNOWN","POSITIVE_READINESS_UNVERIFIED"],
 ["duplicate editor remains unknown",{editor:[control(),control()]}, "UNKNOWN","POSITIVE_READINESS_UNVERIFIED"],
 ["navigation mismatch",{location:url+"?other"}, "UNKNOWN","URL_MISMATCH"],
 ["page incomplete",{state:"loading"}, "UNKNOWN","PAGE_NOT_READY"]
];
for(const [name,args,state,reason] of cases){
 const x=run(args);assert.equal(x.state,state,name);assert.equal(x.reason,reason,name);
 console.log("PASS",name);
}
console.log("6/6 synthetic readiness checks PASS (not real-chat readiness)");
