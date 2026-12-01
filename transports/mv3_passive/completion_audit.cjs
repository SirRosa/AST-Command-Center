"use strict";
/* Data-only evidence review; no browser, network, Queue mutation, or authorization. */
function auditCompletion(input) {
 const fail=reason=>({status:"REVIEW_REQUIRED",reason});
 const sha=x=>typeof x==="string"&&/^[a-f0-9]{40}$/.test(x)&&!/^[0]+$/.test(x);
 const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
 const exact=(a,b)=>{
  if(a===b)return true;
  if(!obj(a)||!obj(b))return false;
  const keys=Object.keys(a).sort(),other=Object.keys(b).sort();
  return keys.length===other.length&&keys.every((k,i)=>k===other[i]&&exact(a[k],b[k]));
 };
 const repo="SirRosa/AST-Command-Center",project="CC-SAMEWINDOW-AB-V016",prefix="tests/cc-samewindow-ab-v016/";
 const scope={
  "v016-start":{sender:"CONTROL",recipient:"A",type:"TASK_ASSIGNED",document:"contract.md",receipt:"receipt-start.json",next:"v016-ab",release:"event-ab.json",nextRecipient:"B",nextType:"TASK_ASSIGNED",nextDocument:"task-b.md"},
  "v016-ab":{sender:"A",recipient:"B",type:"TASK_ASSIGNED",document:"task-b.md",receipt:"receipt-ab.json",next:"v016-ba",release:"event-ba.json",nextRecipient:"A",nextType:"REPORT_READY",nextDocument:"reply-b.md"},
  "v016-ba":{sender:"B",recipient:"A",type:"REPORT_READY",document:"reply-b.md",receipt:"receipt-ba.json",next:"v016-finish",release:"event-finish.json",nextRecipient:"CONTROL",nextType:"TURN_RELEASED",nextDocument:"final-a.md"}
 };
 if(!obj(input)||!obj(input.event)||!obj(input.queue))return fail("INPUT_MISSING");
 const e=input.event,q=input.queue,s=Object.hasOwn(scope,e.event_id)?scope[e.event_id]:null;
 if(!s||e.schema_version!==2||e.project_id!==project||e.task_id!=="AB"||e.sender!==s.sender||e.recipient!==s.recipient||e.type!==s.type||e.correlation_id!==e.event_id+"-turn"||e.requires_user!==false||!obj(e.document)||e.document.repository!==repo||e.document.path!==prefix+s.document||!sha(e.document.commit))return fail("EVENT_SCOPE");
 // The caller must independently retrieve these records from the trusted
 // repository API at the requested immutable commit, not from an agent claim.
 // This checker validates the supplied observations, not remote authenticity.
 function fileOk(x,path){
  return obj(x)&&x.repository===repo&&sha(x.requestedCommit)&&x.requestedCommit===x.observedCommit&&sha(x.blob)&&x.path===prefix+path&&Array.isArray(x.changedPaths)&&x.changedPaths.includes(x.path)&&obj(x.data);
 }
 const receipt=input.receipt,release=input.release;
 if(!fileOk(receipt,s.receipt)||!fileOk(release,s.release)||receipt.observedCommit===release.observedCommit)return fail("PINNED_FILES_UNVERIFIED");
 const want={project_id:project,task_id:"AB",event_id:e.event_id,correlation_id:e.correlation_id,sender:e.sender,recipient:e.recipient,document:e.document,receipt_source:"NEW_CHAT_INPUT",manual_relay:false,attempt:1};
 if(!exact(receipt.data,want))return fail("RECEIPT_SCOPE");
 const n=release.data;
 if(n.schema_version!==2||n.project_id!==project||n.task_id!=="AB"||n.event_id!==s.next||n.correlation_id!==s.next+"-turn"||n.sender!==s.recipient||n.recipient!==s.nextRecipient||n.type!==s.nextType||n.release_turn!==true||n.release_correlation_id!==e.correlation_id||n.requires_user!==false||!obj(n.document)||n.document.repository!==repo||n.document.path!==prefix+s.nextDocument||!sha(n.document.commit))return fail("RELEASE_SCOPE");
 if(q.paused!==true||!obj(q.event)||!obj(q.release)||!obj(q.agent)||!Array.isArray(q.resourceLocks))return fail("QUEUE_SNAPSHOT_MISSING");
 if(!exact(q.event.body,e)||q.event.state!=="DELIVERED"||q.event.lease!==null||!Number.isSafeInteger(q.event.claim_seq)||q.event.claim_seq<=0)return fail("DELIVERY_UNRECONCILED");
 if(!exact(q.release.body,n)||!Number.isSafeInteger(q.release.seq)||q.release.seq<=q.event.claim_seq||!["QUEUED","DELIVERED","RECORDED"].includes(q.release.state))return fail("RELEASE_NOT_RECORDED");
 if(q.agent.project!==project||q.agent.id!==s.recipient||q.agent.state!=="IDLE"||q.agent.correlation!==null||q.resourceLocks.some(l=>!obj(l)||l.project===project&&l.agent===s.recipient))return fail("AGENT_OR_RESOURCE_BUSY");
 // This is an evidence review result only. It never grants tab close or send.
 return {status:"EVIDENCE_CONSISTENT",reason:"PINNED_RECEIPT_RELEASE_AND_SNAPSHOT_MATCH",event_id:e.event_id,receipt_commit:receipt.observedCommit,release_commit:release.observedCommit};
}
module.exports={auditCompletion};
