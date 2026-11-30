// Real Chrome DOM test on a synthetic, isolated local page. No ChatGPT or user profile.
const fs=require("node:fs");
const assert=require("node:assert/strict");
const [endpoint,base]=process.argv.slice(2);
const source=fs.readFileSync("extension/transport.js","utf8");
const ws=new WebSocket(endpoint);
const pending=new Map();let seq=0;
ws.onmessage=({data})=>{let m=JSON.parse(data);if(m.id&&pending.has(m.id)){let {resolve,reject}=pending.get(m.id);pending.delete(m.id);m.error?reject(Error(m.error.message)):resolve(m.result);}};
function send(method,params={},sessionId){return new Promise((resolve,reject)=>{let id=++seq;pending.set(id,{resolve,reject});ws.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}));setTimeout(()=>{if(pending.delete(id))reject(Error("CDP timeout "+method));},10000).unref();});}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function page(path,background){
 const {targetId}=await send("Target.createTarget",{url:base+path,background});
 const {sessionId}=await send("Target.attachToTarget",{targetId,flatten:true});
 for(let i=0;i<50;i++){if(await evaluate(sessionId,"document.readyState==='complete' && location.pathname==="+JSON.stringify(path)))break;await sleep(100);}
 return {targetId,sessionId};
}
async function evaluate(s,expression){const r=await send("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true},s);if(r.exceptionDetails)throw Error(r.exceptionDetails.text);return r.result.value;}
(async()=>{
 await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject;});
 const front=await page("/fixture/front",false);
 await send("Target.activateTarget",{targetId:front.targetId});
 const back=await page("/fixture/back",true);
 const f=front.sessionId,b=back.sessionId;
 const before=await evaluate(f,"document.visibilityState");
 const backgroundBefore=await evaluate(b,"document.visibilityState");
 assert.equal(before,"visible");
 assert.equal(backgroundBefore,"hidden");
 await evaluate(b,source);
 const message="POC test notification\nDruga linia\nThird line";
 let res=await evaluate(b,"astDeliver("+JSON.stringify(base+"/fixture/back")+","+JSON.stringify(message)+")");
 assert.equal(res,"SENT");
 assert.equal(await evaluate(b,"window.sent"),1);
 assert.equal(await evaluate(b,"window.lastPrompt"),message);
 assert.equal(await evaluate(f,"document.visibilityState"),"visible");
 assert.equal(await evaluate(b,"document.visibilityState"),"hidden");
 assert.equal(await evaluate(f,"window.sent"),0);
 assert.equal(await evaluate(b,"astDeliver("+JSON.stringify(base+"/fixture/back")+",'do not send')"),"NOT_SENT");
 assert.equal(await evaluate(b,"window.sent"),1);
 assert.equal(await evaluate(b,"globalThis.astTransportReason"),"BUSY");
 await evaluate(b,"resetFixture();document.querySelector('#prompt-textarea').textContent='human draft'");
 assert.equal(await evaluate(b,"astDeliver("+JSON.stringify(base+"/fixture/back")+",'do not overwrite')"),"NOT_SENT");
 assert.equal(await evaluate(b,"globalThis.astTransportReason"),"DRAFT_PRESENT");
 assert.equal(await evaluate(b,"document.querySelector('#prompt-textarea').textContent"),"human draft");
 assert.equal(await evaluate(b,"astDeliver("+JSON.stringify(base+"/fixture/front")+",'wrong destination')"),"NOT_SENT");
 assert.equal(await evaluate(b,"globalThis.astTransportReason"),"URL_MISMATCH");
 assert.equal(await evaluate(b,"astDeliver(\"https://chatgpt.com/c/00000000-0000-4000-8000-000000000001\",\"blocked\")"),"NOT_SENT");
 assert.equal(await evaluate(b,"globalThis.astTransportReason"),"URL_MISMATCH");
 console.log("PASS: real Chrome background-tab notification, foreground unchanged, busy/draft/wrong URL blocked.");
 await send("Browser.close").catch(()=>{});
 ws.close();
})().catch(e=>{console.error(e);ws.close();process.exitCode=1;});
