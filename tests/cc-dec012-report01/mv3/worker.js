/* T03 only. No ChatGPT host permission, tab activation, output access or retry. */
importScripts("config.js");
const ALARM="report01-one-shot", ARM_MS=600000;
const direction={sr:{sender:"S",recipient:"R"},rs:{sender:"R",recipient:"S"}}[CFG.direction];
const PROJECT="CC-DEC012-REPORT-01";
const REPORT_SHA="5fbb91684467fa8c44ba59ab2374054fd6060502", REPORT_BODY="ROUNDTRIP PASS_SCOPED; TARGET_BINDING PASS_SCOPED; ACK both directions and nonce hashes verified; reverse OS foreground 60 samples, 0 changes. D2 reverse acceptance and Queue wiring pending. MANUAL_ONLY; autonomous readiness UNKNOWN_BLOCKED. PWG undisturbed.";
const validBinding=()=>!!direction&&CFG.project===PROJECT&&CFG.recipient===direction.recipient&&/^[a-f0-9]{40}$/.test(CFG.contract);
function requestMatches(a){
 return validBinding()&&a?.project===CFG.project&&a.direction===CFG.direction&&a.recipient===CFG.recipient&&a.contract===CFG.contract&&/^[a-f0-9]{32}$/.test(a.nonce)&&/^[a-f0-9]{64}$/.test(a.digest)&&/^[a-f0-9]{40}$/.test(a.intent)&&Number.isFinite(a.deadline)&&/^[a-f0-9]{40}$/.test(a.message_commit)&&/^[a-f0-9]{64}$/.test(a.message_sha256)&&typeof a.body==="string"&&a.body.length>0&&a.body.length<=600&&a.body===a.body.trim()&&!/[\x00-\x1f\x7f]/.test(a.body)&&!/(https?:\/\/|Bearer |token=)/i.test(a.body)&&(CFG.direction!=="sr"||(a.message_commit===REPORT_SHA&&a.body===REPORT_BODY));
}
function formatChallenge(a){
 if(!requestMatches(a))throw Error("INVALID_REQUEST");
 const d=CFG.direction;
 return ["AST Command Center | CC-DEC012-REPORT-01 | P01","event_id=report01-"+d+"-message; correlation_id=report01-"+d+"-turn; sender="+direction.sender+"; recipient="+direction.recipient,"contract_sha="+CFG.contract,"message_commit="+a.message_commit,"nonce="+a.nonce,"body="+a.body,d==="sr"?"CC-3: This is A3's actual report. Read tasks/CC-A3-DEC-012-ReportExchange.md at contract_sha and the report at message_commit. Follow receiver protocol, publish your own reply and end the turn; send it personally only after A3 READY_REPORT_REPLY and exact operator grant. Do not fetch sender proof before your own receipt.":"CC-A3: This is CC-3's actual reply. Follow the pinned report exchange receiver protocol. Verify and publish your own receipt and ACK, then end turn. Do not fetch sender proof before your own receipt."].join("\n");
}
let busy=false;
const own=()=>chrome.storage.session.get("report01").then(x=>x.report01);
async function badge(text,title){await chrome.action.setBadgeText({text});await chrome.action.setTitle({title});}
async function stop(state,reason){await chrome.alarms.clear(ALARM);await chrome.storage.session.set({report01:{...state,closed:true,reason}});await badge("STOP",reason);}
function check(tab,state){return validBinding()&&tab?.id===state.tabId&&state.project===CFG.project&&state.recipient===CFG.recipient&&state.direction===CFG.direction&&tab.url===CFG.url&&!tab.pendingUrl&&!tab.discarded&&tab.status==="complete";}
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
  if(prev?.consumed||prev?.closed||prev&&Date.now()<prev.until){await badge("LOCK","REPORT01 already armed or consumed");return;}
  if(!validBinding()||!Number.isInteger(tab.id)||!tab.active||tab.url!==CFG.url||tab.discarded||tab.pendingUrl||tab.status!=="complete"){await badge("ERR","Wrong target or unavailable tab");return;}
  const state={tabId:tab.id,project:CFG.project,recipient:CFG.recipient,direction:CFG.direction,until:Date.now()+ARM_MS,consumed:false};
  const p=await inject(state,"arm");
  if(p.result?.status!=="ARMABLE"){await badge("ERR",p.result?.reason||"Preflight failed");return;}
  state.doc=p.doc;
  if(!check(await chrome.tabs.get(state.tabId),state))throw Error("TARGET_CHANGED");
  await chrome.storage.session.set({report01:state});
  await chrome.alarms.create(ALARM,{delayInMinutes:0.5,periodInMinutes:0.5});
  await badge("ARM","REPORT01 armed: leave receiver inactive, do not type or send");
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
  try{req=await rpc("/take",{project:s.project,recipient:s.recipient,direction:s.direction});}catch(_){return;} // no command/effect; bounded arm only
  if(!req.request)return;
  taken=true;
  s={...s,consumed:true};
  await chrome.storage.session.set({report01:s});await chrome.alarms.clear(ALARM);
  const a=req.request;
  if(!requestMatches(a)||Date.now()>=Math.min(s.until,a.deadline))throw Error("INVALID_REQUEST");
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(a.nonce))),b=>b.toString(16).padStart(2,"0")).join("");
  if(hash!==a.digest)throw Error("NONCE_DIGEST_MISMATCH");
  const mh=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(a.body))),b=>b.toString(16).padStart(2,"0")).join("");
  if(mh!==a.message_sha256)throw Error("MESSAGE_DIGEST_MISMATCH");
  const fresh=await chrome.tabs.get(s.tabId);
  if(!check(fresh,s)||(fresh.active&&(await chrome.windows.get(fresh.windowId)).focused))throw Error("TARGET_OR_FOREGROUND_CHANGED");
  const prompt=formatChallenge(a);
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
  if(s)await stop(s,"REPORT01_STOPPED");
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
 let foregroundSeen=false;
 const watchForeground=()=>{if(!bg())foregroundSeen=true;};
 const stateProblem=()=>{
  if(Date.now()>=deadline)return "DEADLINE_EXPIRED";
  if(location.href!==url)return "ROUTE_CHANGED";
  if(document.readyState!=="complete")return "DOCUMENT_NOT_COMPLETE";
  if(named(stop).length)return "STOP_CONTROL_PRESENT";
  if(phase!=="arm"&&(!bg()||foregroundSeen))return "FOREGROUND_OBSERVED";
  return null;
 };
 const find=()=>{
  const editors=named('#prompt-textarea,[data-testid="composer-input"],[data-testid="prompt-textarea"],form [contenteditable="true"][role="textbox"],form textarea').filter(e=>e.isContentEditable||e instanceof HTMLTextAreaElement);
  if(editors.length!==1)return null;
  const e=editors[0],form=e.closest("form");
  if(!form||!enabled(e)||e.readOnly)return null;
  return {e,form};
 };
 // READBACK_BEGIN: serialize only supported plain-text structures, never layout whitespace.
 function logicalDraftText(e){
  const lf=s=>s.replace(/\r\n?/g,"\n");
  if(e instanceof HTMLTextAreaElement)return lf(e.value);
  const inline=n=>{
   if(n.nodeType===Node.TEXT_NODE)return n.nodeValue;
   if(n.nodeType===Node.ELEMENT_NODE&&n.tagName==="BR"&&!n.hidden)return "\n";
   throw Error("DRAFT_MARKUP_UNSUPPORTED");
  };
  const block=n=>{
   if(n.hidden)throw Error("DRAFT_MARKUP_UNSUPPORTED");
   const children=[...n.childNodes];
   if(children.length===1&&children[0].nodeType===Node.ELEMENT_NODE&&children[0].tagName==="BR"&&!children[0].hidden)return "";
   return children.map(inline).join("");
  };
  const lines=[];let run=null;
  for(const n of e.childNodes){
   if(n.nodeType===Node.ELEMENT_NODE&&(n.tagName==="P"||n.tagName==="DIV")){
    if(run!==null){lines.push(run);run=null;}
    lines.push(block(n));
   }else run=(run??"")+inline(n);
  }
  if(run!==null)lines.push(run);
  return lf(lines.join("\n"));
 }
 // READBACK_END
 const empty=e=>!String(e instanceof HTMLTextAreaElement?e.value:e.textContent).trim()&&!e.querySelector("img,video,iframe,[contenteditable=false]");
 const readbackProblem=(e,form)=>{
  const state=stateProblem();
  if(state)return "POST_"+state;
  const current=find();
  if(!current)return "POST_COMPOSER_UNAVAILABLE";
  if(current.e!==e)return "POST_EDITOR_CHANGED";
  if(current.form!==form)return "POST_FORM_CHANGED";
  try{return logicalDraftText(e)===prompt?null:"DRAFT_TEXT_MISMATCH";}
  catch(_){return "DRAFT_MARKUP_UNSUPPORTED";}
 };
 if(phase==="deliver"){
  document.addEventListener("visibilitychange",watchForeground);
  window.addEventListener("focus",watchForeground);
 }
 try{
  const before=stateProblem();
  if(before)return result("NOT_SENT","PRE_"+before);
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
   const beforeCompose=stateProblem();
   if(beforeCompose)return result("NOT_SENT","PRE_COMPOSE_"+beforeCompose);
   attempted=true;
   if(!document.execCommand("insertText",false,prompt))return result("UNCERTAIN","INSERT_TEXT_REJECTED");
  }
  // One composition, bounded readback only: never insert or click twice.
  let issue=null,buttons=[];
  for(let i=0;i<3;i++){
   await new Promise(resolve=>setTimeout(resolve,150));
   issue=readbackProblem(e,form);
   if(issue&&issue!=="DRAFT_TEXT_MISMATCH")return result("UNCERTAIN",issue);
   if(!issue){
    buttons=[...form.querySelectorAll(send)].filter(b=>visible(b)&&enabled(b));
    if(buttons.length>1)return result("UNCERTAIN","SEND_AMBIGUOUS");
    if(buttons.length===1)break;
    issue="SEND_NOT_ENABLED";
   }
  }
  if(issue)return result("UNCERTAIN",issue);
  issue=readbackProblem(e,form);
  if(issue)return result("UNCERTAIN",issue);
  const freshButtons=[...form.querySelectorAll(send)].filter(b=>visible(b)&&enabled(b));
  if(freshButtons.length!==1||freshButtons[0]!==buttons[0])return result("UNCERTAIN","SEND_CONTROL_CHANGED");
  sent=true;freshButtons[0].click();
  const backgroundOK=bg()&&!foregroundSeen;
  return result(backgroundOK?"INPUT_ACTION_CONFIRMED":"UNCERTAIN",backgroundOK?"SEND_CLICK_RETURNED":"FOREGROUND_OBSERVED_AFTER_CLICK");
 }catch(_){return result(attempted||sent?"UNCERTAIN":"NOT_SENT","CONTROL_OPERATION_FAILED");}
 finally{
  if(phase==="deliver"){
   document.removeEventListener("visibilitychange",watchForeground);
   window.removeEventListener("focus",watchForeground);
  }
 }
}
