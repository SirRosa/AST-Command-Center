/* Fixture-only MV3 worker. No CDP, eval, tab activation or private endpoints. */
importScripts("config.js", "fixture.js");
const local = /^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}\/fixture\/[a-z0-9-]+$/;
const registered = new Map(CONFIG.targets.map(t => [t.url, t]));
let running = false;
const expired = r => Date.now() >= r.deadline;
const reject = a => a.action === "observe"
  ? {state:"UNKNOWN",reason:"TAB_NOT_READY"}
  : {outcome:"NOT_SENT",reason:"STATE_CHANGED"};
const uncertain = () => ({outcome:"UNCERTAIN",reason:"TRANSPORT_ERROR"});
async function rpc(path, body) {
  const res = await fetch(CONFIG.endpoint + path, {
    method:"POST", headers:{"Authorization":"Bearer "+CONFIG.token,
      "Content-Type":"application/json"}, body:JSON.stringify(body),
    cache:"no-store", signal:AbortSignal.timeout(2000)
  });
  if (!res.ok) throw Error("fixture broker error");
  return res.json();
}
async function resolve(url) {
  const matches = (await chrome.tabs.query({})).filter(t => t.url === url);
  if (matches.length !== 1) return null;
  const t = matches[0];
  return !t.active && !t.discarded && t.status === "complete" && !t.pendingUrl ? t : null;
}
async function execute(r) {
  const a = r.args, target = registered.get(a.url);
  if (!target || !local.test(a.url) || target.project !== a.project ||
      target.agent !== a.agent || expired(r) || !["observe","deliver"].includes(a.action))
    return reject(a);
  let invoked = false;
  try {
    const t = await resolve(a.url);
    if (!t || expired(r)) return reject(a);
    const check = await resolve(a.url);
    if (!check || check.id !== t.id || expired(r)) return reject(a);
    let injection = {tabId:t.id,frameIds:[0]}, args = {...a,rpcDeadline:r.deadline};
    if (a.action === "deliver") {
      // The adapter compares opaque generations. Bind the generation to the
      // exact browser document too, so reload or tab replacement cannot alias it.
      const boundary = a.instance.indexOf(":");
      if (boundary < 1 || boundary > 128 || boundary === a.instance.length-1) return reject(a);
      const documentId = a.instance.slice(0,boundary);
      injection = {tabId:t.id,documentIds:[documentId]};
      args.instance=a.instance.slice(boundary+1);
    }
    invoked = true;
    const replies=await chrome.scripting.executeScript({
      target:injection,func:runFixture,args:[args],world:"ISOLATED"
    });
    if (replies.length!==1 || replies[0].frameId!==0 || !replies[0].documentId)
      return a.action==="deliver"?uncertain():reject(a);
    const result=replies[0].result;
    const after=await resolve(a.url);
    if (!after || after.id!==t.id || expired(r))
      return a.action==="deliver"?uncertain():reject(a);
    if (a.action==="observe" && result?.state==="READY")
      return {...result,instance:replies[0].documentId+":"+result.instance};
    if (a.action==="deliver" && replies[0].documentId!==injection.documentIds[0])
      return uncertain();
    return result;
  } catch (_) {
    return invoked && a.action==="deliver"?uncertain():reject(a);
  }
}
async function loop() {
  if (running) return;
  running=true;
  try {
    // One RPC is taken once. A failed result POST is never retried as an effect.
    // The alarm is a wakeup only, not a second dispatcher.
    while (true) {
      let response;
      try { response=await rpc("/take",{}); }
      catch (_) { break; }
      if (!response.request) continue;
      const r=response.request;
      let value;
      try { value=await execute(r); }
      catch (_) { value=uncertain(); }
      try { await rpc("/result",{id:r.id,value}); }
      catch (_) { break; }
    }
  } finally { running=false; }
}
chrome.runtime.onInstalled.addListener(()=>{chrome.alarms.create("cc-a2-fixture",{periodInMinutes:0.5});void loop();});
chrome.runtime.onStartup.addListener(()=>void loop());
chrome.alarms.onAlarm.addListener(a=>{if(a.name==="cc-a2-fixture")void loop();});
void loop();
