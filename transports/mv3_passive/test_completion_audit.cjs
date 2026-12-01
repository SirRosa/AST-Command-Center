"use strict";
const assert=require("node:assert/strict");
const {test}=require("node:test");
const {auditCompletion}=require("./completion_audit.cjs");
// Historical pinned GitHub records and a SYNTHETIC Queue snapshot, not runtime proof.
const p="tests/cc-samewindow-ab-v016/";
const fixture={
  "event": {
    "schema_version": 2,
    "project_id": "CC-SAMEWINDOW-AB-V016",
    "task_id": "AB",
    "event_id": "v016-ab",
    "correlation_id": "v016-ab-turn",
    "sender": "A",
    "recipient": "B",
    "type": "TASK_ASSIGNED",
    "created_at": "2026-12-01T18:05:03.903Z",
    "document": {
      "repository": "SirRosa/AST-Command-Center",
      "commit": "367de33fc01cd57013f84fbec4ec824b5c45d8f8",
      "path": "tests/cc-samewindow-ab-v016/task-b.md"
    },
    "release_turn": true,
    "release_correlation_id": "v016-start-turn",
    "requires_user": false
  },
  "receipt": {
    "repository": "SirRosa/AST-Command-Center",
    "requestedCommit": "f4f0e8c61b89269c7ff618e16d541eafcf6010f8",
    "observedCommit": "f4f0e8c61b89269c7ff618e16d541eafcf6010f8",
    "blob": "9169e897ed25802f779532b18172ae631fc39b9a",
    "path": "tests/cc-samewindow-ab-v016/receipt-ab.json",
    "changedPaths": [
      "tests/cc-samewindow-ab-v016/receipt-ab.json"
    ],
    "data": {
      "project_id": "CC-SAMEWINDOW-AB-V016",
      "task_id": "AB",
      "event_id": "v016-ab",
      "correlation_id": "v016-ab-turn",
      "sender": "A",
      "recipient": "B",
      "document": {
        "repository": "SirRosa/AST-Command-Center",
        "commit": "367de33fc01cd57013f84fbec4ec824b5c45d8f8",
        "path": "tests/cc-samewindow-ab-v016/task-b.md"
      },
      "receipt_source": "NEW_CHAT_INPUT",
      "manual_relay": false,
      "attempt": 1
    }
  },
  "release": {
    "repository": "SirRosa/AST-Command-Center",
    "requestedCommit": "baacdd3f38b0e2ba0afc073e673ecc87d48ae223",
    "observedCommit": "baacdd3f38b0e2ba0afc073e673ecc87d48ae223",
    "blob": "f1c83f88fca0195ba7fc687fb62f0c2700c474da",
    "path": "tests/cc-samewindow-ab-v016/event-ba.json",
    "changedPaths": [
      "tests/cc-samewindow-ab-v016/event-ba.json"
    ],
    "data": {
      "schema_version": 2,
      "project_id": "CC-SAMEWINDOW-AB-V016",
      "task_id": "AB",
      "event_id": "v016-ba",
      "correlation_id": "v016-ba-turn",
      "sender": "B",
      "recipient": "A",
      "type": "REPORT_READY",
      "created_at": "2026-12-01T18:07:11.011Z",
      "document": {
        "repository": "SirRosa/AST-Command-Center",
        "commit": "126b2fb288941b506505ea473942b01b0c16d567",
        "path": "tests/cc-samewindow-ab-v016/reply-b.md"
      },
      "release_turn": true,
      "release_correlation_id": "v016-ab-turn",
      "requires_user": false
    }
  },
  "queue": {
    "paused": true,
    "event": {
      "body": {
        "schema_version": 2,
        "project_id": "CC-SAMEWINDOW-AB-V016",
        "task_id": "AB",
        "event_id": "v016-ab",
        "correlation_id": "v016-ab-turn",
        "sender": "A",
        "recipient": "B",
        "type": "TASK_ASSIGNED",
        "created_at": "2026-12-01T18:05:03.903Z",
        "document": {
          "repository": "SirRosa/AST-Command-Center",
          "commit": "367de33fc01cd57013f84fbec4ec824b5c45d8f8",
          "path": "tests/cc-samewindow-ab-v016/task-b.md"
        },
        "release_turn": true,
        "release_correlation_id": "v016-start-turn",
        "requires_user": false
      },
      "state": "DELIVERED",
      "lease": null,
      "claim_seq": 10
    },
    "release": {
      "body": {
        "schema_version": 2,
        "project_id": "CC-SAMEWINDOW-AB-V016",
        "task_id": "AB",
        "event_id": "v016-ba",
        "correlation_id": "v016-ba-turn",
        "sender": "B",
        "recipient": "A",
        "type": "REPORT_READY",
        "created_at": "2026-12-01T18:07:11.011Z",
        "document": {
          "repository": "SirRosa/AST-Command-Center",
          "commit": "126b2fb288941b506505ea473942b01b0c16d567",
          "path": "tests/cc-samewindow-ab-v016/reply-b.md"
        },
        "release_turn": true,
        "release_correlation_id": "v016-ab-turn",
        "requires_user": false
      },
      "seq": 11,
      "state": "QUEUED"
    },
    "agent": {
      "project": "CC-SAMEWINDOW-AB-V016",
      "id": "B",
      "state": "IDLE",
      "correlation": null
    },
    "resourceLocks": []
  }
};
const clone=x=>JSON.parse(JSON.stringify(x));
const cases=[["matching pinned GitHub evidence plus synthetic Queue snapshot","EVIDENCE_CONSISTENT"],["nonexistent zero receipt pin","PINNED_FILES_UNVERIFIED"],["different observed commit","PINNED_FILES_UNVERIFIED"],["wrong repository","PINNED_FILES_UNVERIFIED"],["wrong file","PINNED_FILES_UNVERIFIED"],["commit did not change evidence file","PINNED_FILES_UNVERIFIED"],["same receipt and release commit","PINNED_FILES_UNVERIFIED"],["manual relay","RECEIPT_SCOPE"],["wrong document","RECEIPT_SCOPE"],["wrong release correlation","RELEASE_SCOPE"],["wrong next recipient","RELEASE_SCOPE"],["missing queue snapshot","QUEUE_SNAPSHOT_MISSING"],["queue open","QUEUE_SNAPSHOT_MISSING"],["unreconciled delivery","DELIVERY_UNRECONCILED"],["live lease","DELIVERY_UNRECONCILED"],["missing claim sequence","DELIVERY_UNRECONCILED"],["release before claim","RELEASE_NOT_RECORDED"],["unrecorded release","RELEASE_NOT_RECORDED"],["agent still working","AGENT_OR_RESOURCE_BUSY"],["resource lock retained","AGENT_OR_RESOURCE_BUSY"]];
const mutations=[null,
x=>{x.receipt.requestedCommit=x.receipt.observedCommit="0".repeat(40)},
x=>{x.receipt.observedCommit="d".repeat(40)},
x=>{x.release.repository="OTHER/REPO"},
x=>{x.receipt.path=p+"receipt-start.json"},
x=>{x.receipt.changedPaths=[]},
x=>{x.release.observedCommit=x.release.requestedCommit=x.receipt.observedCommit},
x=>{x.receipt.data.manual_relay=true},
x=>{x.receipt.data.document.commit="e".repeat(40)},
x=>{x.release.data.release_correlation_id="v016-ba-turn"},
x=>{x.release.data.recipient="B"},
x=>{delete x.queue.release},
x=>{x.queue.paused=false},
x=>{x.queue.event.state="UNCERTAIN"},
x=>{x.queue.event.lease="fixture"},
x=>{x.queue.event.claim_seq=null},
x=>{x.queue.release.seq=10},
x=>{x.queue.release.state="BLOCKED"},
x=>{x.queue.agent.state="WORKING"},
x=>{x.queue.resourceLocks=[{project:x.event.project_id,agent:"B"}]}];
for(let i=0;i<cases.length;i++)test(cases[i][0],()=>{const x=clone(fixture);if(mutations[i])mutations[i](x);const res=auditCompletion(x);assert.equal(res.status==="EVIDENCE_CONSISTENT"?res.status:res.reason,cases[i][1]);});
