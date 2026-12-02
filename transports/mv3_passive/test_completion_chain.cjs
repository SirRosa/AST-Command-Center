"use strict";
const assert=require("node:assert/strict");
const {test}=require("node:test");
const {auditPinnedChain}=require("./completion_chain.cjs");
// Actual immutable GitHub metadata/readbacks captured during A4; no live Queue or browser.
const fixtures={
  "v016-start": {
    "event_id": "v016-start",
    "records": [
      {
        "repository": "SirRosa/AST-Command-Center",
        "requestedCommit": "ddfbe71183555f8144c1fedb257e115bbd2638e3",
        "observedCommit": "ddfbe71183555f8144c1fedb257e115bbd2638e3",
        "parents": [
          "3d2599a5a790683258c69a0d0c65ade67c13fccf"
        ],
        "changedFiles": [
          {
            "path": "tests/cc-samewindow-ab-v016/contract.md",
            "status": "added",
            "blob": "09418463d5ce0ce57a64e46f9ef4de1779d699f6"
          }
        ],
        "file": {
          "path": "tests/cc-samewindow-ab-v016/contract.md",
          "blob": "09418463d5ce0ce57a64e46f9ef4de1779d699f6"
        }
      },
      {
        "repository": "SirRosa/AST-Command-Center",
        "requestedCommit": "98a976e6106473d3bf6181a100c696b397af21be",
        "observedCommit": "98a976e6106473d3bf6181a100c696b397af21be",
        "parents": [
          "ddfbe71183555f8144c1fedb257e115bbd2638e3"
        ],
        "changedFiles": [
          {
            "path": "tests/cc-samewindow-ab-v016/event-start.json",
            "status": "added",
            "blob": "9ef643d52343b2f66dda85cb76f2b32e4e71c623"
          }
        ],
        "file": {
          "path": "tests/cc-samewindow-ab-v016/event-start.json",
          "blob": "9ef643d52343b2f66dda85cb76f2b32e4e71c623",
          "data": {
            "schema_version": 2,
            "project_id": "CC-SAMEWINDOW-AB-V016",
            "task_id": "AB",
            "event_id": "v016-start",
            "correlation_id": "v016-start-turn",
            "sender": "CONTROL",
            "recipient": "A",
            "type": "TASK_ASSIGNED",
            "created_at": "2026-12-01T18:04:00.805Z",
            "document": {
              "repository": "SirRosa/AST-Command-Center",
              "commit": "ddfbe71183555f8144c1fedb257e115bbd2638e3",
              "path": "tests/cc-samewindow-ab-v016/contract.md"
            },
            "release_turn": false,
            "release_correlation_id": null,
            "requires_user": false
          }
        }
      },
      {
        "repository": "SirRosa/AST-Command-Center",
        "requestedCommit": "8002e0971a59e81ce77eaa832c1eee2bf0db1b8e",
        "observedCommit": "8002e0971a59e81ce77eaa832c1eee2bf0db1b8e",
        "parents": [
          "98a976e6106473d3bf6181a100c696b397af21be"
        ],
        "changedFiles": [
          {
            "path": "tests/cc-samewindow-ab-v016/receipt-start.json",
            "status": "added",
            "blob": "2af94c0936fedcc6eaef22ad45cdbd0a05699ecd"
          }
        ],
        "file": {
          "path": "tests/cc-samewindow-ab-v016/receipt-start.json",
          "blob": "2af94c0936fedcc6eaef22ad45cdbd0a05699ecd",
          "data": {
            "project_id": "CC-SAMEWINDOW-AB-V016",
            "task_id": "AB",
            "event_id": "v016-start",
            "correlation_id": "v016-start-turn",
            "sender": "CONTROL",
            "recipient": "A",
            "document": {
              "repository": "SirRosa/AST-Command-Center",
              "commit": "ddfbe71183555f8144c1fedb257e115bbd2638e3",
              "path": "tests/cc-samewindow-ab-v016/contract.md"
            },
            "receipt_source": "NEW_CHAT_INPUT",
            "manual_relay": false,
            "attempt": 1
          }
        }
      },
      {
        "repository": "SirRosa/AST-Command-Center",
        "requestedCommit": "367de33fc01cd57013f84fbec4ec824b5c45d8f8",
        "observedCommit": "367de33fc01cd57013f84fbec4ec824b5c45d8f8",
        "parents": [
          "8002e0971a59e81ce77eaa832c1eee2bf0db1b8e"
        ],
        "changedFiles": [
          {
            "path": "tests/cc-samewindow-ab-v016/task-b.md",
            "status": "added",
            "blob": "6b638e24af55266734886e8d86b694d72dc9f69c"
          }
        ],
        "file": {
          "path": "tests/cc-samewindow-ab-v016/task-b.md",
          "blob": "6b638e24af55266734886e8d86b694d72dc9f69c"
        }
      },
      {
        "repository": "SirRosa/AST-Command-Center",
        "requestedCommit": "a3743e48f83d5c73131b9510414ea1690cc57be1",
        "observedCommit": "a3743e48f83d5c73131b9510414ea1690cc57be1",
        "parents": [
          "367de33fc01cd57013f84fbec4ec824b5c45d8f8"
        ],
        "changedFiles": [
          {
            "path": "tests/cc-samewindow-ab-v016/event-ab.json",
            "status": "added",
            "blob": "d1199e0eb31f4d395bcdec605c6011a48ab20d1e"
          }
        ],
        "file": {
          "path": "tests/cc-samewindow-ab-v016/event-ab.json",
          "blob": "d1199e0eb31f4d395bcdec605c6011a48ab20d1e",
          "data": {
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
          }
        }
      }
    ]
  },
  "v016-ab": {
    "event_id": "v016-ab",
    "records": [
      {
        "repository": "SirRosa/AST-Command-Center",
        "requestedCommit": "367de33fc01cd57013f84fbec4ec824b5c45d8f8",
        "observedCommit": "367de33fc01cd57013f84fbec4ec824b5c45d8f8",
        "parents": [
          "8002e0971a59e81ce77eaa832c1eee2bf0db1b8e"
        ],
        "changedFiles": [
          {
            "path": "tests/cc-samewindow-ab-v016/task-b.md",
            "status": "added",
            "blob": "6b638e24af55266734886e8d86b694d72dc9f69c"
          }
        ],
        "file": {
          "path": "tests/cc-samewindow-ab-v016/task-b.md",
          "blob": "6b638e24af55266734886e8d86b694d72dc9f69c"
        }
      },
      {
        "repository": "SirRosa/AST-Command-Center",
        "requestedCommit": "a3743e48f83d5c73131b9510414ea1690cc57be1",
        "observedCommit": "a3743e48f83d5c73131b9510414ea1690cc57be1",
        "parents": [
          "367de33fc01cd57013f84fbec4ec824b5c45d8f8"
        ],
        "changedFiles": [
          {
            "path": "tests/cc-samewindow-ab-v016/event-ab.json",
            "status": "added",
            "blob": "d1199e0eb31f4d395bcdec605c6011a48ab20d1e"
          }
        ],
        "file": {
          "path": "tests/cc-samewindow-ab-v016/event-ab.json",
          "blob": "d1199e0eb31f4d395bcdec605c6011a48ab20d1e",
          "data": {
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
          }
        }
      },
      {
        "repository": "SirRosa/AST-Command-Center",
        "requestedCommit": "f4f0e8c61b89269c7ff618e16d541eafcf6010f8",
        "observedCommit": "f4f0e8c61b89269c7ff618e16d541eafcf6010f8",
        "parents": [
          "a3743e48f83d5c73131b9510414ea1690cc57be1"
        ],
        "changedFiles": [
          {
            "path": "tests/cc-samewindow-ab-v016/receipt-ab.json",
            "status": "added",
            "blob": "9169e897ed25802f779532b18172ae631fc39b9a"
          }
        ],
        "file": {
          "path": "tests/cc-samewindow-ab-v016/receipt-ab.json",
          "blob": "9169e897ed25802f779532b18172ae631fc39b9a",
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
        }
      },
      {
        "repository": "SirRosa/AST-Command-Center",
        "requestedCommit": "126b2fb288941b506505ea473942b01b0c16d567",
        "observedCommit": "126b2fb288941b506505ea473942b01b0c16d567",
        "parents": [
          "f4f0e8c61b89269c7ff618e16d541eafcf6010f8"
        ],
        "changedFiles": [
          {
            "path": "tests/cc-samewindow-ab-v016/reply-b.md",
            "status": "added",
            "blob": "b34f8c557946d4244c6bf40996dfea15fdd6d14b"
          }
        ],
        "file": {
          "path": "tests/cc-samewindow-ab-v016/reply-b.md",
          "blob": "b34f8c557946d4244c6bf40996dfea15fdd6d14b"
        }
      },
      {
        "repository": "SirRosa/AST-Command-Center",
        "requestedCommit": "baacdd3f38b0e2ba0afc073e673ecc87d48ae223",
        "observedCommit": "baacdd3f38b0e2ba0afc073e673ecc87d48ae223",
        "parents": [
          "126b2fb288941b506505ea473942b01b0c16d567"
        ],
        "changedFiles": [
          {
            "path": "tests/cc-samewindow-ab-v016/event-ba.json",
            "status": "added",
            "blob": "f1c83f88fca0195ba7fc687fb62f0c2700c474da"
          }
        ],
        "file": {
          "path": "tests/cc-samewindow-ab-v016/event-ba.json",
          "blob": "f1c83f88fca0195ba7fc687fb62f0c2700c474da",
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
        }
      }
    ]
  }
};
function cases(fixtures) {
 const copy=x=>JSON.parse(JSON.stringify(x));
 const cases=[
 ["observed start chain","PINNED_CHAIN_CONSISTENT",null,"v016-start"],
 ["observed ab chain","PINNED_CHAIN_CONSISTENT",null],
 ["empty chain","CHAIN_SCOPE",x=>x.records=[]],
 ["unknown event","CHAIN_SCOPE",x=>x.event_id="v017-start"],
 ["wrong event chain","PINNED_ADDITION_UNVERIFIED",x=>x.event_id="v016-ba"],
 ["unverified hash","PINNED_ADDITION_UNVERIFIED",x=>x.records[2].observedCommit="0".repeat(40)],
 ["fabricated zero blob","PINNED_ADDITION_UNVERIFIED",x=>{x.records[2].file.blob=x.records[2].changedFiles[0].blob="0".repeat(40)}],
 ["wrong repository","PINNED_ADDITION_UNVERIFIED",x=>x.records[2].repository="Other/repo"],
 ["extra file in commit","PINNED_ADDITION_UNVERIFIED",x=>x.records[2].changedFiles.push({path:"unrelated",status:"added",blob:"a".repeat(40)})],
 ["modified instead of new receipt","PINNED_ADDITION_UNVERIFIED",x=>x.records[2].changedFiles[0].status="modified"],
 ["blob readback mismatch","PINNED_ADDITION_UNVERIFIED",x=>x.records[2].file.blob="d".repeat(40)],
 ["wrong receipt file","PINNED_ADDITION_UNVERIFIED",x=>x.records[2].file.path="unrelated.json"],
 ["merge ambiguity","PINNED_ADDITION_UNVERIFIED",x=>x.records[2].parents.push("a".repeat(40))],
 ["unrelated receipt ancestry","CHAIN_ANCESTRY",x=>x.records[2].parents[0]="a".repeat(40)],
 ["unrelated release ancestry","CHAIN_ANCESTRY",x=>x.records[4].parents[0]="a".repeat(40)],
 ["event points to wrong document","EVENT_PIN_OR_SCOPE",x=>x.records[1].file.data.document.commit="a".repeat(40)],
 ["event releases wrong previous turn","EVENT_PIN_OR_SCOPE",x=>x.records[1].file.data.release_correlation_id="v016-ab-turn"],
 ["event has extra field","EVENT_PIN_OR_SCOPE",x=>x.records[1].file.data.extra=true],
 ["receipt is manually relayed","RECEIPT_SCOPE",x=>x.records[2].file.data.manual_relay=true],
 ["wrong receipt correlation","RECEIPT_SCOPE",x=>x.records[2].file.data.correlation_id="v016-ba-turn"],
 ["release refers to wrong next document","RELEASE_PIN_OR_SCOPE",x=>x.records[4].file.data.document.commit="a".repeat(40)],
 ["release ends next turn instead of prior","RELEASE_PIN_OR_SCOPE",x=>x.records[4].file.data.release_correlation_id="v016-ba-turn"],
 ["release requests user decision","RELEASE_PIN_OR_SCOPE",x=>x.records[4].file.data.requires_user=true],
 ["release wrong role","RELEASE_PIN_OR_SCOPE",x=>x.records[4].file.data.sender="A"]
 ];
 return cases.map(([name,expected,mut,which])=>{const input=copy(fixtures[which||"v016-ab"]);if(mut)mut(input);return {name,expected,input};});
}
for(const {name,expected,input} of cases(fixtures))test(name,()=>{const r=auditPinnedChain(input);assert.equal(r.status==="PINNED_CHAIN_CONSISTENT"?r.status:r.reason,expected);});
