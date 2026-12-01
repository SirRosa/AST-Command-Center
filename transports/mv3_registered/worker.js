/* Installed once. Explicit activeTab grants only, per-document session binding.
 * No tabs enumeration, history/output reads, private endpoints or physical input. */
importScripts("config.js");
const ALARM="cc-registered-poll", GRANT_MS=2*60*60*1000, MAX_GRANTS=50;
const ROUTE=/^https:\/\/chatgpt\.com\/c\/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;
const HEX=/^[a-f0-9]{32}$/, HASH=/^[a-f0-9]{64}$/, ID=/^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$/;
let busy=false;
const matchesText=(v,re)=>typeof v==="string"&&re.test(v);
const validGrant=g=>g&&Number.isInteger(g.tabId)&&g.tabId>=0&&typeof g.doc==="string"&&g.doc.length>0&&matchesText(g.route,ROUTE)&&matchesText(g.binding,HEX)&&Number.isFinite(g.until)&&g.until>Date.now();
const match=(a,g)=>a&&a.binding===g.binding&&a.route===g.route&&matchesText(a.request_id,HEX)&&[a.project,a.recipient,a.event_id,a.correlation_id].every(v=>matchesText(v,ID))&&typeof a.prompt==="string"&&a.prompt.length>0&&new TextEncoder().encode(a.prompt).length<=8192&&matchesText(a.prompt_sha256,HASH)&&Number.isFinite(a.deadline)&&a.deadline>Date.now()&&a.deadline<=g.until;
async function getGrants(){return (await chrome.storage.session.get("grants")).grants||[];}
async function save(gs){await chrome.storage.session.set({grants:gs});if(gs.length)await chrome.alarms.create(ALARM,{delayInMinutes:0.5,periodInMinutes:0.5});else await chrome.alarms.clear(ALARM);}
async function badge(tabId,text,title){try{await chrome.action.setBadgeText({tabId,text});await chrome.action.setTitle({tabId,title});}catch(_){}}
async function rpc(path,body){
 const res=await fetch(CFG.endpoint+path,{method:"POST",headers:{"Authorization":"Bearer "+CFG.token,"Content-Type":"application/json"},body:JSON.stringify(body),cache:"no-store",signal:AbortSignal.timeout(4000)});
 if(!res.ok)throw Error("BROKER_REJECTED");
 return res.json();
}
// Advisory only: never claim READY based on a diagnostic.
async function observe(route,reason){try{await rpc("/observe",{route,reason});}catch(_){}}
function tabMatches(t,g){return t?.id===g.tabId&&t.url===g.route&&!t.discarded&&!t.pendingUrl&&t.status==="complete";}
async function inject(g,phase,prompt="",deadline=g.until){
 const target=g.doc?{tabId:g.tabId,documentIds:[g.doc]}:{tabId:g.tabId,frameIds:[0]};
 const a=await chrome.scripting.executeScript({target,func:operate,args:[g.route,phase,prompt,deadline],world:"ISOLATED"});
 if(a.length!==1||a[0].frameId!==0||!a[0].documentId||(g.doc&&g.doc!==a[0].documentId))throw Error("DOCUMENT_CHANGED");
 return {doc:a[0].documentId,result:a[0].result};
}
// Capture is a separate, explicit local enrollment request. Never send or
// admit a chat from a captured URL; the caller must verify logical identity.
async function tryCapture(tab){
 if(!Number.isInteger(tab.id)||!tab.active||!matchesText(tab.url,ROUTE)||tab.discarded||tab.pendingUrl||tab.status!=="complete")return false;
 let offer;
 try{offer=(await rpc("/capture_request",{})).capture;}catch(_){return false;}
 if(!offer)return false;
 try{
  if(!matchesText(offer.ticket,HEX)||!matchesText(offer.project,ID)||!matchesText(offer.agent,ID))throw Error("INVALID_CAPTURE_OFFER");
  const fresh=await chrome.tabs.get(tab.id);
  if(!fresh.active||!tabMatches(fresh,{tabId:tab.id,route:tab.url}))throw Error("CAPTURE_TARGET_CHANGED");
  const answer=await rpc("/capture",{ticket:offer.ticket,route:tab.url});
  if(answer.accepted!==true)throw Error("CAPTURE_NOT_ACKNOWLEDGED");
  await badge(tab.id,"BIND","Address captured for "+offer.project+"/"+offer.agent+"; identity confirmation required; no send");
 }catch(_){await badge(tab.id,"ERR","Address capture rejected; no registration or send");}
 return true;
}
function selectedGrant(gs,route){
 const matches=gs.filter(g=>validGrant(g)&&g.route===route);
 return matches.length===1?matches[0]:null;
}
async function ensureAlarm(){const gs=(await getGrants()).filter(validGrant);await save(gs);}
chrome.runtime.onStartup.addListener(()=>void ensureAlarm());
chrome.runtime.onInstalled.addListener(()=>void ensureAlarm());
chrome.action.onClicked.addListener(async tab=>{
 if(busy){await badge(tab.id,"BUSY","Command Center operation in progress");return;}busy=true;
 try{
  if(await tryCapture(tab))return;
  let gs=(await getGrants()).filter(validGrant);
  const old=gs.find(g=>g.tabId===tab.id);
  if(old){await save(gs.filter(g=>g.tabId!==tab.id));await badge(tab.id,"OFF","Grant removed; click to grant again");return;}
  if(!Number.isInteger(tab.id)||!tab.active||!ROUTE.test(tab.url||"")||tab.discarded||tab.pendingUrl||tab.status!=="complete"){await badge(tab.id,"ERR","Exact conversation unavailable");return;}
  // A removed tab may have closed while a command was in flight. Inspect only
  // a previously granted duplicate, not unrelated tabs.
  const prior=gs.find(g=>g.route===tab.url);
  if(prior){
   let existing;
   try{existing=await chrome.tabs.get(prior.tabId);}catch(_){}
   if(tabMatches(existing,prior)){await badge(tab.id,"ERR","Duplicate granted route; revoke old grant first");return;}
   gs=gs.filter(g=>g.binding!==prior.binding);await save(gs);
  }
  if(gs.length>=MAX_GRANTS){await badge(tab.id,"ERR","Grant limit; revoke an old grant first");return;}
  const g={tabId:tab.id,route:tab.url,binding:crypto.randomUUID().replace(/-/g,""),until:Date.now()+GRANT_MS,lastRequest:null};
  // Binding grants only document identity, not readiness or permission to send.
  // Active generation, drafts and foreground are checked independently at dispatch.
  const p=await inject(g,"bind");if(p.result?.status!=="BOUND"){await badge(tab.id,"ERR",p.result?.reason||"DOCUMENT_BIND_FAILED");return;}
  g.doc=p.doc;if(!tabMatches(await chrome.tabs.get(tab.id),g))throw Error("TARGET_CHANGED");
  gs.push(g);await save(gs);await badge(tab.id,"BIND","Document grant stored; not READY. Exact Queue and background preflight still required. Click to revoke.");
 }catch(_){await badge(tab.id,"ERR","DOCUMENT_BIND_OR_PERMISSION_FAILED");}finally{busy=false;}
});
chrome.tabs.onRemoved.addListener(async id=>{
 // Only local granted tab bindings. No discovery.
 if(busy)return;busy=true;
 try{const gs=await getGrants();if(gs.some(g=>g.tabId===id))await save(gs.filter(g=>g.tabId!==id));}finally{busy=false;}
});
chrome.alarms.onAlarm.addListener(async alarm=>{
 if(alarm.name!==ALARM||busy)return;busy=true;
 try{
  let gs=(await getGrants()).filter(validGrant);
  await chrome.storage.session.set({grants:gs});
  if(!gs.length){await chrome.alarms.clear(ALARM);return;}
  // One authenticated localhost query; do not touch any chat when broker absent.
  let target,diagnostic=false,expectedHash="";
  try{const offer=await rpc("/target",{});target=offer.route;diagnostic=offer.mode==="draft_structure";expectedHash=diagnostic&&matchesText(offer.expected_sha256,HASH)?offer.expected_sha256:"";}catch(_){return;}
  if(typeof target!=="string"||!ROUTE.test(target))return;
  const selected=selectedGrant(gs,target);
  if(!selected){await observe(target,"NO_GRANTED_TARGET");return;}
  for(const g of [selected]){
   const revoke=async reason=>{gs=gs.filter(x=>x.binding!==g.binding);await chrome.storage.session.set({grants:gs});await badge(g.tabId,"STOP",reason);};
   if(!validGrant(g)){await revoke("Grant expired");await observe(target,"TARGET_UNAVAILABLE");continue;}
   let t;
   try{
    t=await chrome.tabs.get(g.tabId);
    if(!tabMatches(t,g)){await revoke("Target changed or permission lost");await observe(target,"TARGET_UNAVAILABLE");continue;}
    if(t.active&&(await chrome.windows.get(t.windowId)).focused){await observe(target,"TARGET_FOREGROUND");continue;}
   }catch(_){await revoke("Target unavailable");await observe(target,"TARGET_UNAVAILABLE");continue;}
   if(diagnostic){
    // Separate no-effect path: an existing draft is the subject of inspection,
    // not authorization to modify or send it. Never poll, claim or authorize.
    try{
     const p=await inject(g,"inspect",expectedHash,Date.now()+10000);
     const ack=await rpc("/inspect",{route:target,binding:g.binding,inspection:p.result});
     if(ack.accepted!==true)throw Error("INSPECT_REJECTED");
     await badge(g.tabId,"DIAG","Draft structure observed only; no action");
    }catch(_){await badge(g.tabId,"ERR","DRAFT_STRUCTURE_INSPECTION_FAILED");}
    continue;
   }
   try{const p=await inject(g,"background");if(p.result?.status!=="ARMABLE"){await badge(g.tabId,"WAIT",p.result?.reason||"Preflight unavailable");await observe(target,"PREFLIGHT_BLOCKED");continue;}}
   catch(_){await revoke("Document changed or injection unavailable");await observe(target,"DOCUMENT_CHANGED");continue;}
   let a;
   try{a=(await rpc("/poll",{binding:g.binding,route:g.route})).request;}
   catch(_){await badge(g.tabId,"ARM","Grant retained; local broker absent or not accepting this route");await observe(target,"POLL_REJECTED");continue;}
   if(!a){await badge(g.tabId,"ARM","Granted; no authorized command");continue;}
   const req={binding:g.binding,request_id:a.request_id};
   let result={status:"NOT_SENT",reason:"REQUEST_REJECTED",compositionAttempted:false,sendInvoked:false,background:null}, attempted=false, stage="COMMAND_VALIDATION";
   try{
    if(!match(a,g)||a.request_id===g.lastRequest)throw Error("INVALID_OR_REPLAYED_COMMAND");
    stage="SESSION_PERSIST";
    // Durable within the browser session before any authorization or composition.
    g.lastRequest=a.request_id;
    await chrome.storage.session.set({grants:gs});
    stage="PROMPT_HASH";
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(a.prompt))),b=>b.toString(16).padStart(2,"0")).join("");
    if(digest!==a.prompt_sha256)throw Error("PROMPT_DIGEST_MISMATCH");
    stage="TARGET_CHECK";
    const fresh=await chrome.tabs.get(g.tabId);
    if(!tabMatches(fresh,g)||(fresh.active&&(await chrome.windows.get(fresh.windowId)).focused)||Date.now()>=a.deadline)throw Error("TARGET_OR_FOREGROUND_CHANGED");
    stage="PREFLIGHT_CHECK";
    const pre=await inject(g,"background","",a.deadline);
    if(pre.result?.status!=="ARMABLE")throw Error("PREFLIGHT_CHANGED");
    // Existing Queue claim authorization callback, exactly once before effect.
    stage="QUEUE_AUTHORIZATION";
    const auth=await rpc("/authorize",req);
    if(auth.allowed!==true){result.reason="QUEUE_AUTHORIZATION_DENIED";}
    else{
     stage="DELIVERY_INJECTION";
     attempted=true;
     result=(await inject(g,"deliver",a.prompt,a.deadline)).result;
     if(!result||!["INPUT_ACTION_CONFIRMED","NOT_SENT","UNCERTAIN"].includes(result.status)||typeof result.reason!=="string")throw Error("INVALID_ACTION_RESULT");
     stage="POST_ACTION_TAB_CHECK";
     const after=await chrome.tabs.get(g.tabId);
     if(!tabMatches(after,g)||(after.active&&(await chrome.windows.get(after.windowId)).focused)){
      result.status="UNCERTAIN";result.reason="POST_ACTION_TARGET_OR_FOREGROUND_CHANGED";
     }
    }
   }catch(_){
    if(attempted){
     if(stage==="POST_ACTION_TAB_CHECK"&&result&&typeof result.compositionAttempted==="boolean"&&typeof result.sendInvoked==="boolean"){
      result={...result,status:"UNCERTAIN",reason:"POST_ACTION_TAB_CHECK_FAILED"};
     }else result={status:"UNCERTAIN",reason:"DELIVERY_INJECTION_UNVERIFIED",compositionAttempted:null,sendInvoked:null,background:null};
    }else result.reason="PRE_"+stage+"_FAILED";
   }
   let acknowledged=false;
   try{acknowledged=(await rpc("/result",{...req,result})).accepted===true;}catch(_){}
   // An ambiguous result acknowledgement is a reconciliation boundary, even
   // if the local click returned. Never retain the grant for another effect.
   if(!acknowledged){
    await revoke("Result acknowledgement unavailable; reconcile before granting again");
    await observe(target,"RESULT_UNACKNOWLEDGED");
    continue;
   }
   await badge(g.tabId,result.status==="INPUT_ACTION_CONFIRMED"?"DONE":"STOP",result.reason);
   // No automatic reissue. A fresh event must pass an independent Queue claim.
   // Uncertain drafts/actions revoke the grant; never clear a draft automatically.
   if(result.status==="UNCERTAIN"||result.compositionAttempted===true&&result.status!=="INPUT_ACTION_CONFIRMED")await revoke(result.reason+"; reconcile before granting again");
  }
  await chrome.storage.session.set({grants:gs});
  if(!gs.length)await chrome.alarms.clear(ALARM);
 }finally{busy=false;}
});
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
  if(phase==="bind")return null;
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
 // READBACK_BEGIN: exact text, including transparent editor-generated link marks.
 function logicalDraftText(e){
  const lf=s=>s.replace(/\r\n?/g,"\n");
  if(e instanceof HTMLTextAreaElement)return lf(e.value);
  const unsupported=code=>{throw Error("DRAFT_MARKUP_UNSUPPORTED_"+code);};
  const permitted=n=>{
   if(n.hidden||n.getAttribute("contenteditable")==="false"||n.getAttribute("aria-hidden")==="true"||n.hasAttribute("inert"))unsupported("HIDDEN_OR_NONEDITABLE");
   const style=getComputedStyle(n);
   if(style.display==="none"||style.visibility!=="visible"||style.opacity==="0")unsupported("HIDDEN_OR_NONEDITABLE");
   return style;
  };
  // Narrow candidate for the actual P04 empty aria-hidden icon subtree.
  // Only ignore it adjacent to an exact pinned URL; no embedded controls,
  // links, external resources, nonempty text, or arbitrary hidden elements.
  const pinnedURL=/^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/blob\/[a-f0-9]{40}\/[A-Za-z0-9_./%&-]+$/;
  function emptyLinkDecoration(n){
   if(n.tagName!=="SPAN"||n.getAttribute("aria-hidden")!=="true"||n.getAttribute("contenteditable")!=="false"||n.textContent!==""||n.hidden||n.hasAttribute("inert"))return false;
   const parent=n.parentElement;
   if(!parent||parent.tagName!=="SPAN"||parent.lastChild!==n||!pinnedURL.test(parent.textContent))return false;
   const kids=Array.from(n.children),empty=x=>x.textContent===""&&Array.from(x.childNodes).every(c=>c.nodeType===Node.ELEMENT_NODE||(c.nodeType===Node.TEXT_NODE&&c.nodeValue===""));
   if(!empty(n)||kids.length!==2||kids.some(x=>x.tagName!=="SPAN"||!empty(x)))return false;
   const [wrap,tail]=kids;
   if(wrap.getAttribute("contenteditable")!=="false"||wrap.children.length!==1||tail.childNodes.length!==0)return false;
   const svg=wrap.children[0];
   if(svg.localName!=="svg"||svg.namespaceURI!=="http://www.w3.org/2000/svg"||!empty(svg)||svg.children.length!==1)return false;
   const path=svg.children[0];
   if(path.localName!=="path"||path.namespaceURI!==svg.namespaceURI||path.childNodes.length!==0||!path.hasAttribute("d"))return false;
   // Fixed icon-only structure; do not allow any resource-bearing or
   // interactive attributes or attachment metadata. SVG style can be
   // normal editor decoration, but never URL-valued attributes.
   for(const node of [n,wrap,tail,svg,path]){
    if(Array.from(node.attributes).some(a=>!/^(class|style|aria-hidden|contenteditable|width|height|viewbox|fill|stroke|stroke-width|stroke-linecap|stroke-linejoin|d|focusable|xmlns|data-testid)$/i.test(a.name)||/url\s*\(/i.test(a.value)))return false;
    if(node.hasAttribute("data-testid")||node.hasAttribute("tabindex")||node.hasAttribute("href")||node.hasAttribute("src")||node.hasAttribute("role")||node.hasAttribute("title"))return false;
   }
   return true;
  }
  const inline=(n,depth=0)=>{
   if(depth>12)unsupported("DEPTH");
   if(n.nodeType===Node.TEXT_NODE)return n.nodeValue;
   if(n.nodeType!==Node.ELEMENT_NODE)unsupported("NODE_TYPE");
   if(emptyLinkDecoration(n))return "";
   const style=permitted(n);
   if(n.tagName==="BR")return "\n";
   if(n.tagName==="A"){
    if(style.display!=="inline"||n.querySelector("a,br,img,video,iframe,[contenteditable=false]"))unsupported("LINK_STRUCTURE");
    const content=[...n.childNodes].map(x=>inline(x,depth+1)).join("");
    // Queue prompts contain literal immutable GitHub document URLs. Do not
    // accept a deceptive label, different destination, or arbitrary link.
    const href=n.getAttribute("href");
    if(content!==href||!/^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/blob\/[a-f0-9]{40}\/[A-Za-z0-9_./%&-]+$/.test(content))unsupported("LINK_TARGET");
    return content;
   }
   if(n.tagName==="SPAN"){
    if(style.display!=="inline"&&style.display!=="contents")unsupported("SPAN_LAYOUT");
    return [...n.childNodes].map(x=>inline(x,depth+1)).join("");
   }
   unsupported(["B","STRONG","EM","I","CODE","PRE","UL","OL","LI","IMG","P","DIV"].includes(n.tagName)?n.tagName:"OTHER_TAG");
  };
  const block=n=>{
   permitted(n);
   const children=[...n.childNodes];
   if(children.length===1&&children[0].nodeType===Node.ELEMENT_NODE&&children[0].tagName==="BR"){
    permitted(children[0]);return "";
   }
   return children.map(x=>inline(x)).join("");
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
  catch(error){const reason=error?.message;return typeof reason==="string"&&/^DRAFT_MARKUP_UNSUPPORTED_[A-Z_]{1,40}$/.test(reason)?reason:"DRAFT_MARKUP_UNSUPPORTED";}
 };
 // Only tag categories and fixed boolean markers. No raw text, CSS,
 // links, class names, attributes, outerHTML, or other chat output.
 async function inspectDraft(){
  const blank=status=>({status,nodes:[],truncated:false,readback:"NOT_AVAILABLE"});
  if(stateProblem())return blank("PRECONDITION_FAILED");
  const c=find();if(!c)return blank("COMPOSER_UNAVAILABLE");
  const tags=new Set(["P","DIV","SPAN","A","BR","B","STRONG","EM","I","CODE","PRE","UL","OL","LI","IMG","VIDEO","IFRAME"]);
  const tag=n=>n.namespaceURI==="http://www.w3.org/2000/svg"&&["svg","path"].includes(n.localName)?n.localName.toUpperCase():tags.has(n.tagName)?n.tagName:"OTHER";
  const nodes=[];let truncated=false;
  function walk(parent,depth){
   for(const n of parent.children){
    if(nodes.length>=64||depth>12){truncated=true;return;}
    const style=getComputedStyle(n),flags=[];
    if(n.hidden)flags.push("HIDDEN_ATTR");
    if(n.getAttribute("contenteditable")==="false")flags.push("NONEDITABLE_ATTR");
    if(n.getAttribute("aria-hidden")==="true")flags.push("ARIA_HIDDEN");
    if(n.hasAttribute("inert"))flags.push("INERT");
    if(style.display==="none")flags.push("DISPLAY_NONE");
    if(style.visibility!=="visible")flags.push("VISIBILITY_HIDDEN");
    if(style.opacity==="0")flags.push("OPACITY_ZERO");
    if(n.tagName==="BR"&&n.classList.contains("ProseMirror-trailingBreak"))flags.push("TRAILING_BREAK");
    if(n.tagName==="IMG"&&n.classList.contains("ProseMirror-separator"))flags.push("PM_SEPARATOR");
    if(n.textContent==="")flags.push("EMPTY_TEXT");
    if(n.childNodes.length===0)flags.push("LEAF");
    if(n===parent.lastElementChild)flags.push("LAST_CHILD");
    nodes.push({tag:tag(n),parent:parent===c.e?"ROOT":tag(parent),flags,depth});
    walk(n,depth+1);
   }
  }
  walk(c.e,1);
  if(stateProblem())return blank("PRECONDITION_FAILED");
  let readback="NOT_REQUESTED";
  if(/^[a-f0-9]{64}$/.test(prompt)){
   try{
    const value=logicalDraftText(c.e);
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(value))),b=>b.toString(16).padStart(2,"0")).join("");
    readback=digest===prompt?"MATCH":"MISMATCH";
   }catch(_){readback="UNSUPPORTED";}
  }
  if(stateProblem())return blank("PRECONDITION_FAILED");
  return {status:"STRUCTURE_ONLY",nodes,truncated,readback};
 }
 if(phase==="inspect")return inspectDraft();
 if(phase==="deliver"){
  document.addEventListener("visibilitychange",watchForeground);
  window.addEventListener("focus",watchForeground);
 }
 try{
  const before=stateProblem();
  if(before)return result("NOT_SENT","PRE_"+before);
  // No composer inspection for an explicit document-only grant.
  if(phase==="bind")return result("BOUND","DOCUMENT_IDENTITY_ONLY");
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
