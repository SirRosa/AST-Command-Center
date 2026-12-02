"use strict";
const assert=require("node:assert/strict");
const {test}=require("node:test");
const {reviewCompletion}=require("./completion_review.cjs");
const repository="SirRosa/AST-Command-Center",project="CC-SAMEWINDOW-AB-V016",prefix="tests/cc-samewindow-ab-v016/";
// Synthetic data only. No actual Queue/Chrome or proof authentication.
function fixture(){
 const pin=(i)=>String(i).repeat(40);
 const event=(id,sender,recipient,type,doc,prev)=>({schema_version:2,project_id:project,task_id:"AB",event_id:id,correlation_id:id+"-turn",sender,recipient,type,created_at:"2026-12-01T18:00:00Z",document:{repository,commit:pin(doc[0]),path:prefix+doc[1]},release_turn:prev!==null,release_correlation_id:prev,requires_user:false});
 const e=event("v016-ab","A","B","TASK_ASSIGNED",[1,"task-b.md"],"v016-start-turn"),n=event("v016-ba","B","A","REPORT_READY",[4,"reply-b.md"],"v016-ab-turn");
 const receipt={project_id:project,task_id:"AB",event_id:e.event_id,correlation_id:e.correlation_id,sender:e.sender,recipient:e.recipient,document:e.document,receipt_source:"NEW_CHAT_INPUT",manual_relay:false,attempt:1};
 const files=[["task-b.md",null],["event-ab.json",e],["receipt-ab.json",receipt],["reply-b.md",null],["event-ba.json",n]];
 const records=files.map(([name,data],i)=>{const path=prefix+name,blob=pin(6),commit=pin(i+1);return {repository,requestedCommit:commit,observedCommit:commit,parents:[i?pin(i):pin(9)],changedFiles:[{path,status:"added",blob}],file:{path,blob,data}};});
 const snapshot={status:"SNAPSHOT_OBSERVED",snapshot:{paused:true,event:{body:JSON.parse(JSON.stringify(e)),state:"DELIVERED",lease:null,claim_seq:2},release:{body:JSON.parse(JSON.stringify(n)),state:"QUEUED",seq:3},agent:{project,id:"B",state:"IDLE",correlation:null},resourceLocks:[]}};
 return {chain:{event_id:e.event_id,records},snapshot};
}
const cases=[
 ["both audits join","DIAGNOSTIC_EVIDENCE_CONSISTENT",null],
 ["wrong ancestry fails before queue","CHAIN:CHAIN_ANCESTRY",x=>x.chain.records[2].parents[0]="9".repeat(40)],
 ["snapshot unavailable","SNAPSHOT:SNAPSHOT_NOT_OBSERVED",x=>x.snapshot={status:"REVIEW_REQUIRED"}],
 ["queue event document mismatch","QUEUE:DELIVERY_UNRECONCILED",x=>x.snapshot.snapshot.event.body.document.commit="9".repeat(40)],
 ["queue release mismatched","QUEUE:RELEASE_NOT_RECORDED",x=>x.snapshot.snapshot.release.body.release_correlation_id="v016-ba-turn"],
 ["queue is not paused","QUEUE:QUEUE_SNAPSHOT_MISSING",x=>x.snapshot.snapshot.paused=false],
 ["event remains uncertain","QUEUE:DELIVERY_UNRECONCILED",x=>x.snapshot.snapshot.event.state="UNCERTAIN"],
 ["agent still active","QUEUE:AGENT_OR_RESOURCE_BUSY",x=>x.snapshot.snapshot.agent.state="WORKING"],
 ["resource lock still active","QUEUE:AGENT_OR_RESOURCE_BUSY",x=>x.snapshot.snapshot.resourceLocks.push({project,agent:"B"})]
];
for(const [name,expected,mut] of cases)test(name,()=>{const f=fixture();if(mut)mut(f);const r=reviewCompletion(f.chain,f.snapshot);assert.equal(r.status==="DIAGNOSTIC_EVIDENCE_CONSISTENT"?r.status:r.stage+":"+r.reason,expected);assert.equal(Object.hasOwn(r,"authorized"),false);});

/* Future V017 scope: synthetic fixtures only, no claim of actual evidence. */
const dynamicFixture=()=>JSON.parse(JSON.stringify(fixture())
  .replaceAll("CC-SAMEWINDOW-AB-V016","CC-DYNAMIC-AB-V017")
  .replaceAll("tests/cc-samewindow-ab-v016/","tests/cc-dynamic-ab-v017/")
  .replaceAll("v016-","v017-"));
const dynamicCases=[
 ["V017 diagnostic consistency","DIAGNOSTIC_EVIDENCE_CONSISTENT",null],
 ["V017 event with V016 project","CHAIN:EVENT_PIN_OR_SCOPE",f=>f.chain.records[1].file.data.project_id="CC-SAMEWINDOW-AB-V016"],
 ["V017 receipt with V016 correlation","CHAIN:RECEIPT_SCOPE",f=>f.chain.records[2].file.data.correlation_id="v016-ab-turn"],
 ["V017 release with V016 prior","CHAIN:RELEASE_PIN_OR_SCOPE",f=>f.chain.records[4].file.data.release_correlation_id="v016-ab-turn"],
 ["V017 wrong document namespace","CHAIN:EVENT_PIN_OR_SCOPE",f=>f.chain.records[1].file.data.document.path="tests/cc-samewindow-ab-v016/task-b.md"],
 ["V017 cannot use V016 snapshot","QUEUE:DELIVERY_UNRECONCILED",f=>f.snapshot=fixture().snapshot],
 ["V017 nonfinal release must not be RECORDED","QUEUE:RELEASE_NOT_RECORDED",f=>f.snapshot.snapshot.release.state="RECORDED"],
 ["V017 no standalone final-event close","CHAIN:CHAIN_SCOPE",f=>f.chain.event_id="v017-finish"]
];
for(const [name,expected,mut] of dynamicCases)test(name,()=>{const f=dynamicFixture();if(mut)mut(f);const r=reviewCompletion(f.chain,f.snapshot);assert.equal(r.status==="DIAGNOSTIC_EVIDENCE_CONSISTENT"?r.status:r.stage+":"+r.reason,expected);assert.equal(Object.hasOwn(r,"authorized"),false);});
