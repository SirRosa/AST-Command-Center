"use strict";
const {scopeFor}=require("./completion_scope.cjs");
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
 if(!obj(input)||!obj(input.event)||!obj(input.queue))return fail("INPUT_MISSING");
 const e=input.event,q=input.queue,bound=scopeFor(e.event_id);
 if(!bound?.next)return fail("EVENT_SCOPE");
 const {repo,project,prefix,current,next}=bound;
 const s={...current,next:next.id,release:next.eventFile,nextRecipient:next.recipient,nextType:next.type,nextDocument:next.document};
 if(!s||e.schema_version!==2||e.project_id!==project||e.task_id!=="AB"||e.sender!==s.sender||e.recipient!==s.recipient||e.type!==s.type||e.correlation_id!==e.event_id+"-turn"||e.release_turn!==(s.prior!==null)||e.release_correlation_id!==s.prior||e.requires_user!==false||!obj(e.document)||e.document.repository!==repo||e.document.path!==prefix+s.document||!sha(e.document.commit))return fail("EVENT_SCOPE");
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
 if(!exact(q.release.body,n)||!Number.isSafeInteger(q.release.seq)||q.release.seq<=q.event.claim_seq||!(s.nextType==="TURN_RELEASED"?["RECORDED"]:["QUEUED","DELIVERED"]).includes(q.release.state))return fail("RELEASE_NOT_RECORDED");
 if(q.agent.project!==project||q.agent.id!==s.recipient||q.agent.state!=="IDLE"||q.agent.correlation!==null||q.resourceLocks.some(l=>!obj(l)||l.project===project&&l.agent===s.recipient))return fail("AGENT_OR_RESOURCE_BUSY");
 // This is an evidence review result only. It never grants tab close or send.
 return {status:"EVIDENCE_CONSISTENT",reason:"PINNED_RECEIPT_RELEASE_AND_SNAPSHOT_MATCH",event_id:e.event_id,receipt_commit:receipt.observedCommit,release_commit:release.observedCommit};
}
module.exports={auditCompletion};
