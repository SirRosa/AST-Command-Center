/* 0.1.6: bounded one-shot transport, only explicit isolated local A/B test.
 * No auto-admission, reading response history, private API, navigation,
 * focus switch, retries after effects, or arbitrary DOM instructions.
 * Reuses the tested v0.1.2 composer/readback operation. */
const TEST_PROJECT="CC-SAMEWINDOW-AB-V016";
const TEST_EVENTS=Object.freeze({
 "v016-start":{recipient:"A",correlation:"v016-start-turn"},
 "v016-ab":{recipient:"B",correlation:"v016-ab-turn"},
 "v016-ba":{recipient:"A",correlation:"v016-ba-turn"}
});
const TEST_LEDGER="ccScopedTestLedgerV016";
const validHex=(v,n)=>typeof v==="string"&&v.length===n&&/^[a-f0-9]+$/.test(v);
async function testRpc(path,body){
 if(typeof CFG!=="object"||typeof CFG.endpoint!=="string"||!/^http:\/\/127\.0\.0\.1:[0-9]{4,5}$/.test(CFG.endpoint)||typeof CFG.token!=="string"||!/^[A-Za-z0-9_-]{32,100}$/.test(CFG.token))throw Error("BAD_CONFIG");
 const port=Number(CFG.endpoint.slice(CFG.endpoint.lastIndexOf(":")+1));
 if(port<1024||port>65535)throw Error("BAD_CONFIG");
 const r=await fetch(CFG.endpoint+path,{method:"POST",headers:{"Authorization":"Bearer "+CFG.token,"Content-Type":"application/json"},body:JSON.stringify(body),cache:"no-store",redirect:"error",signal:AbortSignal.timeout(2500)});
 if(!r.ok)throw Error("BROKER_REJECTED");
 return r.json();
}
async function boundedTransport(snapshot,allowlist,origin,temporary=null){
 // Scope is a finite test, exactly two explicitly registered private routes.
 if((!temporary&&!snapshot.sameWindow)||allowlist.length!==2||allowlist.map(x=>x.id).sort().join(",")!=="A,B")return null;
 let offer;
 try{offer=temporary?temporary.offer:await testRpc("/test-target",{});}catch(_){return null;}
 const project=temporary?temporary.offer.project:TEST_PROJECT,events=temporary?DYNAMIC_EVENTS:TEST_EVENTS;
 if(!offer||Object.keys(offer).sort().join(",")!=="correlation_id,event_id,project,recipient,route"||offer.project!==project||!Object.hasOwn(events,offer.event_id))return "OFFER_REJECTED";
 const spec=events[offer.event_id];
 if((temporary&&spec.project!==offer.project)||spec.recipient!==offer.recipient||spec.correlation!==offer.correlation_id||allowlist.find(x=>x.id===offer.recipient)?.route!==offer.route)return "OFFER_REJECTED";
 const entry=temporary?temporary.entry:snapshot.agents.find(x=>x.id===offer.recipient);
 const observe=async reason=>{try{await testRpc("/observe",{route:offer.route,reason});}catch(_){}};
 if(entry?.status!=="BACKGROUND"||entry.tabIds.length!==1){await observe("TARGET_FOREGROUND");return "WAIT_BACKGROUND";}
 const tabId=entry.tabIds[0], windowId=entry.windowIds[0];
 let ledger;
 try{ledger=(await chrome.storage.session.get(TEST_LEDGER))[TEST_LEDGER]||{};}catch(_){return "LEDGER_UNAVAILABLE";}
 if(ledger.stop||Object.hasOwn(ledger,offer.event_id))return "STOP_PRIOR_ATTEMPT";
 // Recheck exact uniqueness across all windows, normal host grant,
 // non-active status and identical window on every effect boundary.
 async function check(){
  if(!await chrome.permissions.contains(origin))throw Error("PERMISSION_LOST");
  if(temporary){await temporary.check();return;}
  const tabs=await chrome.tabs.query({url:allowlist.map(x=>x.route)});
  for(const a of allowlist){
   const exact=tabs.filter(t=>t.url===a.route);
   const prior=snapshot.agents.find(x=>x.id===a.id);
   if(exact.length!==1||exact[0].id!==prior?.tabIds[0]||exact[0].windowId!==windowId||exact[0].discarded||exact[0].pendingUrl||exact[0].status!=="complete")throw Error("TARGET_CHANGED");
   if(a.id===offer.recipient&&(exact[0].id!==tabId||exact[0].active!==false))throw Error("TARGET_FOREGROUND");
  }
 }
 let doc;
 async function inject(phase,prompt="",deadline=Date.now()+10000){
  await check();
  const target=doc?{tabId,documentIds:[doc]}:{tabId,frameIds:[0]};
  const a=await chrome.scripting.executeScript({target,func:operate,args:[offer.route,phase,prompt,deadline],world:"ISOLATED"});
  if(a.length!==1||a[0].frameId!==0||typeof a[0].documentId!=="string"||!a[0].documentId||doc&&doc!==a[0].documentId)throw Error("DOCUMENT_CHANGED");
  doc=a[0].documentId;
  if(temporary)await temporary.bind(doc);
  return a[0].result;
 }
 try{
  const pre=await inject("background");
  if(pre?.status!=="ARMABLE"){
   await observe("PREFLIGHT_BLOCKED");
   // A service/UI alert or ambiguous precondition stops the whole finite
   // chain until explicit review. No automatic re-offer of this event.
   ledger.stop=true;await chrome.storage.session.set({[TEST_LEDGER]:ledger});
   return "PREFLIGHT_BLOCKED";
  }
 }catch(_){await observe("DOCUMENT_CHANGED");return "DOCUMENT_UNAVAILABLE";}
 const binding=crypto.randomUUID().replace(/-/g,"");
 let a;
 try{
  // Exactly one initial binding and at most one follow-up poll to allow
  // the existing Queue owner to create its claim. No remote page polling.
  a=(await testRpc("/poll",{binding,route:offer.route})).request;
  if(!a){await new Promise(r=>setTimeout(r,750));a=(await testRpc("/poll",{binding,route:offer.route})).request;}
  if(!a)return "NO_COMMAND";
 }catch(_){return "BROKER_UNAVAILABLE";}
 const req={binding,request_id:a.request_id};
 let result={status:"NOT_SENT",reason:"REQUEST_REJECTED",compositionAttempted:false,sendInvoked:false,background:null}, attempted=false;
 try{
  if(a.binding!==binding||a.route!==offer.route||a.project!==offer.project||a.recipient!==offer.recipient||a.event_id!==offer.event_id||a.correlation_id!==offer.correlation_id||!validHex(a.request_id,32)||!validHex(a.prompt_sha256,64)||typeof a.prompt!=="string"||!a.prompt||new TextEncoder().encode(a.prompt).length>8192||!Number.isFinite(a.deadline)||a.deadline<=Date.now()||a.deadline>Date.now()+26000)throw Error("INVALID_COMMAND");
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(a.prompt))),b=>b.toString(16).padStart(2,"0")).join("");
  if(hash!==a.prompt_sha256)throw Error("PROMPT_HASH_MISMATCH");
  // Record before authorization, so an acknowledged or uncertain attempt
  // is never silently repeated after a service-worker restart.
  ledger[offer.event_id]=a.request_id;
  await chrome.storage.session.set({[TEST_LEDGER]:ledger});
  const pre=await inject("background","",a.deadline);
  if(pre?.status!=="ARMABLE"||Date.now()>=a.deadline)throw Error("PREFLIGHT_CHANGED");
  const auth=await testRpc("/authorize",req);
  if(auth.allowed!==true)result.reason="QUEUE_AUTHORIZATION_DENIED";
  else{
   attempted=true;
   result=await inject("deliver",a.prompt,a.deadline);
   if(!result||!["INPUT_ACTION_CONFIRMED","NOT_SENT","UNCERTAIN"].includes(result.status)||typeof result.reason!=="string")throw Error("BAD_RESULT");
   await check();
  }
 }catch(_){
  result=attempted?{status:"UNCERTAIN",reason:"DELIVERY_UNVERIFIED",compositionAttempted:null,sendInvoked:null,background:null}:{status:"NOT_SENT",reason:"PRECONDITION_FAILED",compositionAttempted:false,sendInvoked:false,background:null};
 }
 let ack=false;
 try{ack=(await testRpc("/result",{...req,result})).accepted===true;}catch(_){}
 if(!ack||result.status!=="INPUT_ACTION_CONFIRMED"){
  ledger.stop=true;await chrome.storage.session.set({[TEST_LEDGER]:ledger});
  return ack?result.status:"STOP_UNACKNOWLEDGED";
 }
 if(temporary)await temporary.sent(req.request_id,doc);
 return "INPUT_ACTION_CONFIRMED";
}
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
  // Do not manipulate a page showing a visible error/alert or a known
  // temporary-access dialog. Read only whether the alert region is occupied;
  // never retrieve, persist, or return the contents of an alert.
  if(named('[role="alertdialog"]').length||named('[role="alert"],[aria-live="assertive"]').some(e=>String(e.textContent||"").trim().length>0))return "SERVICE_OR_UI_ALERT_PRESENT";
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
