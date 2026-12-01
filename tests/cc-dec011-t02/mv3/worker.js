/* T02 only. No ChatGPT host permission, tab activation, output access or retry. */
importScripts("config.js");
const ALARM="t02-one-shot", ARM_MS=600000;
let busy=false;
const own=()=>chrome.storage.session.get("t02").then(x=>x.t02);
async function badge(text,title){await chrome.action.setBadgeText({text});await chrome.action.setTitle({title});}
async function stop(state,reason){await chrome.alarms.clear(ALARM);await chrome.storage.session.set({t02:{...state,closed:true,reason}});await badge("STOP",reason);}
function check(tab,state){return tab?.id===state.tabId && tab.url===CFG.url && !tab.pendingUrl && !tab.discarded && tab.status==="complete";}
async function inject(state,phase,msg="",deadline=state.until){
 const target=state.doc?{tabId:state.tabId,documentIds:[state.doc]}:{tabId:state.tabId,frameIds:[0]};
 const a=await chrome.scripting.executeScript({target,func:operate,args:[CFG.url,phase,msg,deadline],world:"ISOLATED"});
 if(a.length!==1||a[0].frameId!==0||!a[0].documentId||(state.doc&&state.doc!==a[0].documentId))throw Error("DOCUMENT_CHANGED");
 return {doc:a[0].documentId,result:a[0].result};
}
async function rpc(path,body){
 const res=await fetch(CFG.endpoint+path,{method:"POST",headers:{"Authorization":"Bearer "+CFG.token,"Content-Type":"application/json"},body:JSON.stringify(body),cache:"no-store",signal:AbortSignal.timeout(4000)});
 if(!res.ok)throw Error("LOCAL_RPC_FAILED");
 return res.json();
}
chrome.action.onClicked.addListener(async tab=>{
 if(busy)return;busy=true;
 try{
  const prev=await own();
  if(prev?.consumed||prev?.closed||prev&&Date.now()<prev.until){await badge("LOCK","T02 already armed or consumed");return;}
  if(!Number.isInteger(tab.id)||!tab.active||tab.url!==CFG.url||tab.discarded||tab.pendingUrl||tab.status!=="complete"){await badge("ERR","Wrong target or unavailable tab");return;}
  const state={tabId:tab.id,until:Date.now()+ARM_MS,consumed:false};
  const p=await inject(state,"arm");
  if(p.result?.status!=="ARMABLE"){await badge("ERR",p.result?.reason||"Preflight failed");return;}
  state.doc=p.doc;
  if(!check(await chrome.tabs.get(state.tabId),state))throw Error("TARGET_CHANGED");
  await chrome.storage.session.set({t02:state});
  await chrome.alarms.create(ALARM,{delayInMinutes:0.5,periodInMinutes:0.5});
  await badge("ARM","T02 armed: leave receiver inactive, do not type or send");
 }catch(_){await badge("ERR","Arm failed");}finally{busy=false;}
});
chrome.alarms.onAlarm.addListener(async alarm=>{
 if(alarm.name!==ALARM||busy)return;busy=true;
 let s=null,taken=false;
 try{
  s=await own();if(!s||s.closed||s.consumed){await chrome.alarms.clear(ALARM);return;}
  if(Date.now()>=s.until){await stop(s,"ARM_EXPIRED");return;}
  const tab=await chrome.tabs.get(s.tabId);
  if(!check(tab,s)){await stop(s,"TARGET_CHANGED");return;}
  const win=await chrome.windows.get(tab.windowId);
  if(tab.active&&win.focused)return;
  const p=await inject(s,"background");
  if(p.result?.status!=="ARMABLE"){await stop(s,p.result?.reason||"BACKGROUND_UNAVAILABLE");return;}
  let req;
  try{req=await rpc("/take",{});}catch(_){return;} // no command/effect; bounded arm only
  if(!req.request)return;
  taken=true;
  s={...s,consumed:true};
  await chrome.storage.session.set({t02:s});await chrome.alarms.clear(ALARM);
  const a=req.request;
  if(a.project!=="CC-DEC011-T02"||a.contract!==CFG.contract||!/^[a-f0-9]{32}$/.test(a.nonce)||!/^[a-f0-9]{64}$/.test(a.digest)||!/^[a-f0-9]{40}$/.test(a.intent)||!Number.isFinite(a.deadline)||Date.now()>=Math.min(s.until,a.deadline))throw Error("INVALID_REQUEST");
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(a.nonce))),b=>b.toString(16).padStart(2,"0")).join("");
  if(hash!==a.digest)throw Error("NONCE_DIGEST_MISMATCH");
  const fresh=await chrome.tabs.get(s.tabId);
  if(!check(fresh,s)||(fresh.active&&(await chrome.windows.get(fresh.windowId)).focused))throw Error("TARGET_OR_FOREGROUND_CHANGED");
  const prompt=["AST Command Center | CC-DEC011-T02 | T02","event_id=t02-sr-challenge; correlation_id=t02-sr-turn; sender=S; recipient=R","contract_sha="+CFG.contract,"nonce="+a.nonce,"Compute the pinned result for this direction and publish your own receiver proof and ACK event using the pinned contract. Do not fetch sender proof or any other challenge source. End this turn after verification; no retry or unsolicited reciprocal send."].join("\n");
  const x=await inject(s,"deliver",prompt,Math.min(s.until,a.deadline));
  const result=x.result;
  const after=await chrome.tabs.get(s.tabId);
  if(!check(after,s)||(after.active&&(await chrome.windows.get(after.windowId)).focused)){
   result.status="UNCERTAIN";result.reason="POST_ACTION_TARGET_OR_FOREGROUND_CHANGED";
  }
  await rpc("/result",{result});
  await badge(result.status==="INPUT_ACTION_CONFIRMED"?"DONE":"STOP",result.reason);
 }catch(_){
  if(taken){try{await rpc("/result",{result:{status:"UNCERTAIN",reason:"COMMAND_TAKEN_RESULT_UNVERIFIED",compositionAttempted:null,sendInvoked:null,background:null}});}catch(_){}}
  if(s)await stop(s,"T02_STOPPED");
 }finally{busy=false;}
});
/* Self-contained isolated-world operation; only target composer and named controls. */
async function operate(url,phase,prompt,deadline){
 let attempted=false,sent=false;
 const bg=()=>document.hidden&&!document.hasFocus();
 const result=(status,reason)=>({status,reason,compositionAttempted:attempted,sendInvoked:sent,background:bg()});
 const visible=e=>e?.isConnected&&!e.hidden&&e.getClientRects().length>0&&getComputedStyle(e).visibility==="visible";
 const enabled=e=>!e.disabled&&e.getAttribute("aria-disabled")!=="true";
 const named=s=>[...document.querySelectorAll(s)].filter(visible);
 const stop='button[data-testid="stop-button"],button[aria-label="Stop generating"],button[aria-label="Zatrzymaj"],button[aria-label="Zatrzymaj generowanie"]';
 const send='button[data-testid="send-button"],button[aria-label="Send"],button[aria-label="Send prompt"],button[aria-label="Wyślij"],button[aria-label="Wyślij zapytanie"]';
 const normalize=x=>String(x).replace(/\r/g,"").replace(/\n+$/,"");
 const safe=()=>Date.now()<deadline&&location.href===url&&document.readyState==="complete"&&!named(stop).length&&(phase==="arm"||bg());
 const find=()=>{
  const editors=named('#prompt-textarea,[data-testid="composer-input"],[data-testid="prompt-textarea"],form [contenteditable="true"][role="textbox"],form textarea').filter(e=>e.isContentEditable||e instanceof HTMLTextAreaElement);
  if(editors.length!==1)return null;
  const e=editors[0],form=e.closest("form");
  if(!form||!enabled(e)||e.readOnly)return null;
  return {e,form};
 };
 const draft=e=>e instanceof HTMLTextAreaElement?e.value:e.innerText;
 const empty=e=>!String(e instanceof HTMLTextAreaElement?e.value:e.textContent).trim()&&!e.querySelector("img,video,iframe,[contenteditable=false]");
 try{
  if(!safe())return result("NOT_SENT","ROUTE_BUSY_DEADLINE_OR_FOREGROUND");
  const c=find();
  if(!c||!empty(c.e)||[...c.form.querySelectorAll(send)].some(e=>visible(e)&&enabled(e)))return result("NOT_SENT","COMPOSER_NOT_UNIQUE_EMPTY_OR_ATTACHMENT");
  if(phase!=="deliver")return result("ARMABLE","OPERATOR_SCOPED_PREFLIGHT");
  const {e,form}=c;
  if(e instanceof HTMLTextAreaElement){
   attempted=true;
   Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,"value").set.call(e,prompt);
   e.dispatchEvent(new InputEvent("input",{bubbles:true,inputType:"insertText",data:prompt}));
  }else{
   const sel=document.getSelection();if(!sel)return result("NOT_SENT","SELECTION_UNAVAILABLE");
   const range=document.createRange();range.selectNodeContents(e);range.collapse(false);
   sel.removeAllRanges();sel.addRange(range);
   if(!safe())return result("NOT_SENT","FOREGROUND_OR_STATE_CHANGED_BEFORE_COMPOSE");
   attempted=true;
   if(!document.execCommand("insertText",false,prompt))return result("UNCERTAIN","INSERT_TEXT_REJECTED");
  }
  await new Promise(resolve=>setTimeout(resolve,150));
  const current=find();
  if(!safe()||current?.e!==e||current?.form!==form||normalize(draft(e))!==normalize(prompt))return result("UNCERTAIN","DRAFT_OR_TARGET_UNVERIFIED");
  const buttons=[...form.querySelectorAll(send)].filter(b=>visible(b)&&enabled(b));
  if(buttons.length!==1)return result("UNCERTAIN","SEND_NOT_UNIQUE_ENABLED");
  if(!safe()||normalize(draft(e))!==normalize(prompt))return result("UNCERTAIN","PRE_SEND_CHANGED");
  sent=true;buttons[0].click();
  return result(bg()?"INPUT_ACTION_CONFIRMED":"UNCERTAIN",bg()?"SEND_CLICK_RETURNED":"FOREGROUND_CHANGED_AFTER_CLICK");
 }catch(_){return result(attempted||sent?"UNCERTAIN":"NOT_SENT","CONTROL_OPERATION_FAILED");}
}
