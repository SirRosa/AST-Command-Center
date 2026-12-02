"use strict";
/* Data-only evidence chain review. Observations MUST originate from independent
 * GitHub commit and file readbacks at exact pins. This does not fetch, grant
 * permission, operate a browser, alter Queue state, or authorize closure.
 * Narrow V016 scope: one added file per commit; no assumption of generality.
 */
function auditPinnedChain(input) {
  const fail=reason=>({status:"REVIEW_REQUIRED",reason});
  const repo="SirRosa/AST-Command-Center",project="CC-SAMEWINDOW-AB-V016",prefix="tests/cc-samewindow-ab-v016/";
  const scopes={
    "v016-start":["CONTROL","A","TASK_ASSIGNED",null,"contract.md","event-start.json","receipt-start.json","v016-ab","B","TASK_ASSIGNED","task-b.md","event-ab.json"],
    "v016-ab":["A","B","TASK_ASSIGNED","v016-start-turn","task-b.md","event-ab.json","receipt-ab.json","v016-ba","A","REPORT_READY","reply-b.md","event-ba.json"],
    "v016-ba":["B","A","REPORT_READY","v016-ab-turn","reply-b.md","event-ba.json","receipt-ba.json","v016-finish","CONTROL","TURN_RELEASED","final-a.md","event-finish.json"]
  };
  const sha=x=>typeof x==="string"&&/^[a-f0-9]{40}$/.test(x)&&!/^0+$/.test(x);
  const object=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
  const exact=(a,b)=>{
    if(a===b)return true;
    if(!object(a)||!object(b))return false;
    const ka=Object.keys(a).sort(),kb=Object.keys(b).sort();
    return ka.length===kb.length&&ka.every((k,i)=>k===kb[i]&&exact(a[k],b[k]));
  };
  if(!object(input)||!Object.hasOwn(scopes,input.event_id)||!Array.isArray(input.records)||input.records.length!==5)return fail("CHAIN_SCOPE");
  const [sender,recipient,type,prior,docPath,eventPath,receiptPath,next,nextRecipient,nextType,nextDocPath,nextEventPath]=scopes[input.event_id];
  const names=[docPath,eventPath,receiptPath,nextDocPath,nextEventPath].map(p=>prefix+p);
  const records=input.records;
  for(let i=0;i<records.length;i++){
    const r=records[i],p=names[i];
    if(!object(r)||r.repository!==repo||!sha(r.requestedCommit)||r.observedCommit!==r.requestedCommit||
      !Array.isArray(r.parents)||r.parents.length!==1||!sha(r.parents[0])||
      !Array.isArray(r.changedFiles)||r.changedFiles.length!==1||
      !object(r.changedFiles[0])||r.changedFiles[0].path!==p||r.changedFiles[0].status!=="added"||!sha(r.changedFiles[0].blob)||
      !object(r.file)||r.file.path!==p||r.file.blob!==r.changedFiles[0].blob)return fail("PINNED_ADDITION_UNVERIFIED");
    if(i>0&&r.parents[0]!==records[i-1].observedCommit)return fail("CHAIN_ANCESTRY");
  }
  if(new Set(records.map(r=>r.observedCommit)).size!==5)return fail("CHAIN_DUPLICATE_COMMIT");
  const [doc,event,receipt,nextDoc,release]=records;
  const eventKeys=["schema_version","project_id","task_id","event_id","correlation_id","sender","recipient","type","created_at","document","release_turn","release_correlation_id","requires_user"].sort().join(",");
  const validEvent=(e,id,s,r,t,prev,d,p)=>{
    return object(e)&&Object.keys(e).sort().join(",")===eventKeys&&e.schema_version===2&&e.project_id===project&&e.task_id==="AB"&&e.event_id===id&&e.correlation_id===id+"-turn"&&e.sender===s&&e.recipient===r&&e.type===t&&typeof e.created_at==="string"&&Number.isFinite(Date.parse(e.created_at))&&e.release_turn===(prev!==null)&&e.release_correlation_id===prev&&e.requires_user===false&&exact(e.document,{repository:repo,commit:d.observedCommit,path:prefix+p});
  };
  const e=event.file.data,n=release.file.data;
  if(!validEvent(e,input.event_id,sender,recipient,type,prior,doc,docPath))return fail("EVENT_PIN_OR_SCOPE");
  const want={project_id:project,task_id:"AB",event_id:e.event_id,correlation_id:e.correlation_id,sender:e.sender,recipient:e.recipient,document:e.document,receipt_source:"NEW_CHAT_INPUT",manual_relay:false,attempt:1};
  if(!exact(receipt.file.data,want))return fail("RECEIPT_SCOPE");
  if(!validEvent(n,next,recipient,nextRecipient,nextType,e.correlation_id,nextDoc,nextDocPath))return fail("RELEASE_PIN_OR_SCOPE");
  return {status:"PINNED_CHAIN_CONSISTENT",event_id:e.event_id,event_commit:event.observedCommit,receipt_commit:receipt.observedCommit,release_commit:release.observedCommit};
}
module.exports={auditPinnedChain};
