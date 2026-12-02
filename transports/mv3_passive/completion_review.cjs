"use strict";
const {auditPinnedChain}=require("./completion_chain.cjs");
const {auditCompletion}=require("./completion_audit.cjs");

/* Join existing data-only audits. Both inputs must originate from trusted
 * readbacks. No controller endpoint, side effect or closure authorization. */
function reviewCompletion(chain, snapshotResult) {
  const fail=(stage,reason)=>({status:"REVIEW_REQUIRED",stage,reason});
  const pinned=auditPinnedChain(chain);
  if(pinned.status!=="PINNED_CHAIN_CONSISTENT")return fail("CHAIN",pinned.reason);
  if(snapshotResult?.status!=="SNAPSHOT_OBSERVED"||!snapshotResult.snapshot)return fail("SNAPSHOT","SNAPSHOT_NOT_OBSERVED");
  const [,event,receipt,,release]=chain.records;
  const proof=r=>({repository:r.repository,requestedCommit:r.requestedCommit,observedCommit:r.observedCommit,
    blob:r.file.blob,path:r.file.path,changedPaths:r.changedFiles.map(f=>f.path),data:r.file.data});
  const result=auditCompletion({event:event.file.data,receipt:proof(receipt),release:proof(release),queue:snapshotResult.snapshot});
  if(result.status!=="EVIDENCE_CONSISTENT")return fail("QUEUE",result.reason);
  if(result.event_id!==pinned.event_id||result.receipt_commit!==pinned.receipt_commit||result.release_commit!==pinned.release_commit)return fail("JOIN","PROOF_MISMATCH");
  return {status:"DIAGNOSTIC_EVIDENCE_CONSISTENT",event_id:pinned.event_id,
    event_commit:pinned.event_commit,receipt_commit:pinned.receipt_commit,release_commit:pinned.release_commit};
}
module.exports={reviewCompletion};
