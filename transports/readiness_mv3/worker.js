/* Standalone DEC-004 reference. No host permissions, background polling after
 * a bounded operator-started run, HTTP, input mutation or dispatcher connection. */
importScripts("probe.js");
const CHAT=/^https:\/\/chatgpt\.com\/c\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const BOOLS=["hidden","focused","stopEnabled","editorEditable","sendEnabled"];
const COUNTS=["stopCount","editorCount","sendCount","primaryEditorCount","semanticEditorCount"];
const MAX_SAMPLES=60, PERIOD_MS=1000, MAX_MS=60000;
const terminal=new Set(["URL_MISMATCH","PAGE_NOT_READY","TARGET_UNAVAILABLE","TARGET_CHANGED","TAB_ID_CHANGED","TAB_URL_UNAVAILABLE","TAB_URL_CHANGED","TAB_DISCARDED","TAB_NAVIGATING","TAB_NOT_COMPLETE","DOCUMENT_CHANGED","INJECTION_UNAVAILABLE","MALFORMED_RESULT","MEASUREMENT_EXPIRED","SAMPLE_TIMEOUT"]);
let current=null;
function unavailable(reason) {return {state:"UNKNOWN",reason};}
function sanitize(raw) {
  if (!raw || typeof raw!=="object") return unavailable("MALFORMED_RESULT");
  if ((raw.reason==="URL_MISMATCH" || raw.reason==="PAGE_NOT_READY" || raw.reason==="MEASUREMENT_EXPIRED") &&
      raw.state==="UNKNOWN" && !raw.metadata) return unavailable(raw.reason);
  const m=raw.metadata;
  if (!m || typeof m!=="object" ||
      !BOOLS.every(k=>typeof m[k]==="boolean") ||
      !COUNTS.every(k=>Number.isInteger(m[k]) && m[k]>=0 && m[k]<=2))
    return unavailable("MALFORMED_RESULT");
  // Copy only known scalars; never store URL, raw DOM values or document ID.
  const metadata=Object.fromEntries([...BOOLS,...COUNTS].map(k=>[k,m[k]]));
  return {state:m.stopCount===1?"BUSY_CANDIDATE":"UNKNOWN",
    reason:m.stopCount===1?"STOP_VISIBLE":m.stopCount===2?"STOP_AMBIGUOUS":"POSITIVE_READINESS_UNVERIFIED",metadata};
}
function tabProblem(tab,ctx) {
  if(!tab || tab.id!==ctx.tabId)return "TAB_ID_CHANGED";
  if(typeof tab.url!=="string" || !tab.url)return "TAB_URL_UNAVAILABLE";
  if(tab.url!==ctx.url)return "TAB_URL_CHANGED";
  if(tab.discarded)return "TAB_DISCARDED";
  if(tab.pendingUrl)return "TAB_NAVIGATING";
  if(tab.status!=="complete")return "TAB_NOT_COMPLETE";
  return null;
}
const expired=ctx=>ctx.closed || Date.now()>=ctx.deadline;
async function observe(ctx, api=chrome) {
  if(expired(ctx))return unavailable("MEASUREMENT_EXPIRED");
  let tab;
  try {tab=await api.tabs.get(ctx.tabId);} catch (_) {return unavailable("TARGET_UNAVAILABLE");}
  if(expired(ctx))return unavailable("MEASUREMENT_EXPIRED");
  const before=tabProblem(tab,ctx);
  if(before)return unavailable(before);
  let replies;
  try {
    const target=ctx.documentId?{tabId:ctx.tabId,documentIds:[ctx.documentId]}:{tabId:ctx.tabId,frameIds:[0]};
    replies=await api.scripting.executeScript({target,func:inspectControls,args:[ctx.url,ctx.deadline],world:"ISOLATED",injectImmediately:true});
  } catch (_) {return unavailable(ctx.documentId?"DOCUMENT_CHANGED":"INJECTION_UNAVAILABLE");}
  if(expired(ctx))return unavailable("MEASUREMENT_EXPIRED");
  if (!Array.isArray(replies) || replies.length!==1 || replies[0].frameId!==0 ||
      typeof replies[0].documentId!=="string" || !replies[0].documentId)
    return unavailable("MALFORMED_RESULT");
  const reply=replies[0];
  if (ctx.documentId && reply.documentId!==ctx.documentId) return unavailable("DOCUMENT_CHANGED");
  let after;
  try {after=await api.tabs.get(ctx.tabId);} catch (_) {return unavailable("TARGET_UNAVAILABLE");}
  if(expired(ctx))return unavailable("MEASUREMENT_EXPIRED");
  const problem=tabProblem(after,ctx);
  if(problem)return unavailable(problem);
  ctx.documentId=reply.documentId; // volatile only
  const value=sanitize(reply.result);
  // tabs.get active is a tab-strip flag, separate from document visibility.
  if (value.metadata && typeof after.active==="boolean") value.metadata.activeTab=after.active;
  return value;
}
async function observeBounded(ctx, api=chrome) {
  const ms=Math.min(3000,ctx.deadline-Date.now());
  if(ms<=0)return unavailable("MEASUREMENT_EXPIRED");
  let timer;
  try {
    return await Promise.race([observe(ctx,api),new Promise(resolve=>{
      timer=setTimeout(()=>{ctx.closed=true;resolve(unavailable("SAMPLE_TIMEOUT"));},ms);
    })]);
  } finally {clearTimeout(timer);}
}
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function makeReport() {
  return {schema:2,scope:"ONE_OPERATOR_GRANTED_TAB",status:"RUNNING",ready:false,
    uniqueness:"UNVERIFIED_ACROSS_OTHER_TABS",samples:[]};
}
async function save(report) {await chrome.storage.session.set({report});}
async function run(tabId) {
  // Do not let another popup retarget a running measurement.
  if (current) return;
  const runState={stop:false};current=runState;
  const report=makeReport(), started=performance.now(), deadline=Date.now()+MAX_MS;
  try {
    await save(report);
    const tab=await chrome.tabs.get(tabId);
    if (!tab.active || !CHAT.test(tab.url||"") || tab.discarded || tab.pendingUrl || tab.status!=="complete") {
      report.samples.push({ms:0,...unavailable("TARGET_UNAVAILABLE")});
      report.status="STOPPED";
      return;
    }
    const ctx={tabId,url:tab.url,documentId:null,deadline,closed:false};
    runState.ctx=ctx;
    for(let i=0;i<MAX_SAMPLES && !runState.stop && performance.now()-started<MAX_MS;i++){
      const sample=await observeBounded(ctx);
      report.samples.push({ms:Math.round(performance.now()-started),...sample});
      await save(report);
      if (terminal.has(sample.reason)) {report.status="STOPPED";break;}
      if (!runState.stop && i+1<MAX_SAMPLES) await pause(PERIOD_MS);
    }
    if (report.status==="RUNNING") report.status=runState.stop?"STOPPED":"COMPLETE";
  } catch (_) {
    report.status="STOPPED";
    if(report.samples.length<MAX_SAMPLES) report.samples.push({ms:Math.round(performance.now()-started),...unavailable("TARGET_UNAVAILABLE")});
  } finally {
    if(runState.ctx)runState.ctx.closed=true;
    try{await save(report);}catch(_){}
    current=null;
  }
}
chrome.runtime.onMessage.addListener((message,sender,respond)=>{
  // Only the extension's own popup, never page/content script messages.
  if(sender.id!==chrome.runtime.id || sender.url!==chrome.runtime.getURL("popup.html")) return false;
  if(message?.type==="start" && Number.isInteger(message.tabId) && !current){
    void run(message.tabId);respond({ok:true});
  } else if(message?.type==="stop" && current){current.stop=true;if(current.ctx)current.ctx.closed=true;respond({ok:true});}
  else if(message?.type==="status"){respond({running:!!current});}
  else respond({ok:false});
  return false;
});
