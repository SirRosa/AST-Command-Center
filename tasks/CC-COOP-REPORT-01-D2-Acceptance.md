# CC-COOP-REPORT-01 — D2 independent PREP/READY qualification
2026-12-03. DEC-010 bea6dc82cea823356877f20bcc18ef53086cb25e. Stage QUALIFICATION_ONLY. **GO_MANUAL_ONCE — single scoped cooperative pilot slot reserved; actual relay NOT_RUN.** No second task and no automatic transport. Ordinary manual relay by Clementine, conditional on actual permitted ordinary UI, exact recipient and overall six-turn coordination at effect; no alternate route or retry after uncertainty/denial.

## Exact pins
- Pilot branch test/cc-coop-report-01 based on 5cc798dfaea0ea74f96b8ab1684fcfc97264d997. Binding card f9c9b77bb9b046b53c1976ee41af68192c9f761d, blob 3ff2b2052bb2b6de4cb3fad5ecaca08261115b06; registry e0146648b94a0749cbdf2e8598aa1e02ce7cacc3, blob 2cdc6a9d619d02362817785041b8b4643071f1bb. Exact supplied private address digest independently recomputed SHA-256 UTF-8, match. Actual mapping retained in private conversation based on Clementine confirmation, not direct platform observation.
- Pilot CC-COOP-REPORT-01, epoch COOP-0312-P01, recipient CC-E1, binding_ref binding-f5c2b1f1b9db7e1ccb224c7ea21dac65, folder pilot/cc-coop-report-01/status/CC-E1/, task COOP-E1-0312-P01, correlation COOP-E1-0312-P01-T1.
- Actual E1 commit 55a70c25abb8baeae1502dc2c81ee1a76111c8b9; exact file pilot/cc-coop-report-01/status/CC-E1/READY-CC-E1-COOP-0312-P01-7B9C2E.json, blob 679e06fedb23d6c57ba54028b29a4393554f1199. Registry→READY compare ahead 1, behind 0, only that added file. Exact declaration_id READY-CC-E1-COOP-0312-P01-7B9C2E, recipient/binding/epoch match, status READY, ready=true, previous_task_id=null. Task/correlation are derived from pinned registry, not claimed by READY as prior assignment or receipt. Read back registry and card unchanged on READY pin. Main DEC-010 unchanged at observation.
- Pilot slot: D2 owns the one designated DEC-010 slot. First and sole qualification; verified pilot HEAD still exact READY, no other assignment or delivery records on this branch, D2 branch still prior accepted 04799cb18a226195e4bc87159403d5ec67a96ab2 before writing this card. No effect previously initiated by D2, no additional slot allocated. This is scoped logical pilot capacity, not a read of production Queue or measurement of all active conversations. Clementine must retain the global cap and confirm actual ordinary UI/recipient at manual effect. No slot transfer or production write.

## First verified observation and 15-second gate
D2 first successful full verification of READY (including exact compare, binding and private digest) followed by local monotonic timestamp; this is conservative observation time, not commit timestamp. Same Python monotonic clock/session, no simulated advance or reset:
- t0 UTC 2026-12-03T18:37:17.919379+00:00; monotonic_ns 543143732993.
- threshold recheck UTC 2026-12-03T18:37:46.846917+00:00; elapsed_ns 28927369431 = 28.927369431 s, >=15 s.
- No task relay, challenge release, new queue/lease or effect in the interval. Read-only GitHub contract/HEAD checks during interval. Challenge generated only after elapsed check. Final precommit check: pilot HEAD still exact READY, D2 HEAD still prior base; no prior qualification recorded. Repeated read did not reset t0.

## One-time challenge pin, before any relay
```json
{
  "pilot": "CC-COOP-REPORT-01",
  "task_id": "COOP-E1-0312-P01",
  "correlation": "COOP-E1-0312-P01-T1",
  "declaration_id": "READY-CC-E1-COOP-0312-P01-7B9C2E",
  "recipient": "CC-E1",
  "epoch": "COOP-0312-P01",
  "binding_ref": "binding-f5c2b1f1b9db7e1ccb224c7ea21dac65",
  "ready_commit": "55a70c25abb8baeae1502dc2c81ee1a76111c8b9",
  "registry_commit": "e0146648b94a0749cbdf2e8598aa1e02ce7cacc3",
  "challenge_sha256": "b03b0b9a1c542cd629c6b116fae6f519ed7a13e948022bf56d3b59204f3a24d1",
  "challenge_encoding": "UTF-8 exact challenge text, no BOM or trailing newline",
  "route": "MANUAL_RELAY",
  "qualified_count": 1,
  "max_assignments": 1,
  "relay_attempts": 0,
  "delivery_status": "NOT_RUN"
}
```
Fresh one-time challenge from local cryptographic random generation; only hash in repository before effect. Text retained only in private handoff to Clementine after this pin is read back. Clementine selects only exact confirmed existing CC-E1, normal authorized manual interface, one new message with exact task/correlation and challenge; no automatic sending or separate STOP, no relay to another target or repeated attempt. E1 sole writer of own append-only status: after actual receipt ODEBRANE with binding/epoch/task/correlation/hash, then separate result.txt containing exactly received challenge bytes (no added newline), then GOTOWE with pinned exact result and explicit ready. No second assignment even if ready=true. If manual operation unavailable/denied/uncertain, stop and retain actual status, no retry. D2 has not executed a relay or written status on behalf of E1.

P1 confirmed cooperative binding, P2 READY and elapsed gate verified; actual relay/receipt/result/GOTOWE and final P3/P4 pending. No claim independent platform input, cryptographic conversation identity or per-folder ACL. AUTOMATED_DELIVERY_NOT_RUN / CURRENT_ROUTE_NOT_ESTABLISHED; DEC-003 unchanged. No production read/Queue, scheduler, polling, host, deployment, access change, private endpoint, Work/Codex or other test. Only independent GitHub read and one scoped qualification checkpoint.


## Final independent acceptance — P1–P4, one reported actual MANUAL_RELAY
2026-12-03. **REPORTING_COOPERATIVE_GITHUB_PASS_SCOPED / P1–P4 4/4 PASS / PILOT_SLOT_CLOSED_REPORT_ONLY.** DEC-010 bea6dc82cea823356877f20bcc18ef53086cb25e. Qualification pin 71385dc44729463bf986a94475b199669649857f (report blob 4d73c1d72c8a60231d500963a0bf50154adeecb8); this final review supersedes its pre-relay NOT_RUN status only for the reported manual delivery and completed cooperative reporting. No change to decision, registry, pilot branch or underlying Queue.

### P1 — pinned cooperative binding and isolated folder: PASS
Independently read exact registry, confirmation card and all four status/result files. Recomputed SHA-256 of exact privately supplied address as UTF-8 and verified registry digest match; no private address or conversation/message identifier copied here. Mapping is explicitly cooperative, based on previously supplied private confirmation, not independent platform identity measurement. Registry and confirmation card match pilot, epoch, logical recipient, binding_ref, folder, task/correlation and decision; registry pins card commit and exact blob. Both files retained unchanged at final pilot HEAD.

Actual GitHub comparison from 5cc798dfaea0ea74f96b8ab1684fcfc97264d997 to final 5ed344bdf3a44296ae13bd0b88f8b533d763d813: ahead 6, behind 0, precisely six added files, no modifications/deletions: binding-confirmation.json, registry.json, and the four E1 folder files READY, ODEBRANE, result.txt, GOTOWE. All six pinned blobs remain unchanged at final HEAD. No other recipient folder or extra assignment commit observed. Folder is a cooperative protocol boundary, not a per-folder ACL.

### P2 — READY and elapsed time before sole relay: PASS
Exact registry e0146648b94a0749cbdf2e8598aa1e02ce7cacc3 (blob 2cdc6a9d619d02362817785041b8b4643071f1bb), timestamp 18:30:20Z. READY 55a70c25abb8baeae1502dc2c81ee1a76111c8b9 (blob 679e06fedb23d6c57ba54028b29a4393554f1199), timestamp 18:32:50Z. READY file is sole added path in recipient folder, declaration READY-CC-E1-COOP-0312-P01-7B9C2E, exact binding/recipient/epoch, status READY, ready=true, previous_task_id=null. Registry supplies expected first task and correlation, not a fabricated previous task.
- Read existing D2 first verified observation t0 18:37:17.919379Z and recorded same-clock elapsed gate 28.927369431 s at 18:37:46.846917Z. This is preserved qualification evidence, not a new monotonic measurement in this turn.
- Qualification 71385dc44729463bf986a94475b199669649857f GitHub timestamp 18:38:45Z. Contains exactly one qualified slot, max_assignments=1, zero prior relay attempts, hash-only challenge pin and selected MANUAL_RELAY route.
- User explicitly confirms one actual ordinary Chrome message to existing CC-E1 at 18:43:59.420Z after reading qualification; this is the manual sender's attestation, not D2 platform observation. Private message ID remains only in private conversation. Independently computed interval from exact recorded t0 to attested relay: 401.500621 s; qualification commit timestamp to relay: 314.420 s. Both exceed required gate; receipt commit later than relay. No evidence of earlier/second qualification or relay in pilot history, and sender confirms one. Global active conversation count was not independently measured, and the slot here is only the one scoped logical pilot slot.

### P3 — actual ordered E1 commits and challenge match: PASS
All timestamps below UTC on 2026-12-03, directly read GitHub commit metadata, not trusted as independent proof of platform input. Every adjacent pair registry→READY→ODEBRANE→result→GOTOWE independently compared: ahead 1, behind 0, exactly one expected added file (no changed/deleted file). This establishes ancestry and append-only order for the pinned chain. Commit/record identity is cooperative under the shared GitHub writer model.

| Stage | Exact commit | GitHub time | Blob |
|---|---|---|---|
| READY | 55a70c25abb8baeae1502dc2c81ee1a76111c8b9 | 18:32:50Z | 679e06fedb23d6c57ba54028b29a4393554f1199 |
| ODEBRANE | 0d118219869ba36bc97ee5929e1b6b1072a21ed7 | 18:44:39Z | 7b0dff2d06b188f15efdc00c508e74027ac420da |
| result.txt | 12be181d1c0a925463608f2ce2268a480a6969fd | 18:44:53Z | 797bc3a626e89949187fe1c78c46395c427571c1 |
| GOTOWE | 5ed344bdf3a44296ae13bd0b88f8b533d763d813 | 18:45:07Z | 723b278dc70f487fe090d66550a688cd44f00c2e |

Exact ODEBRANE has unique receipt_id, status, binding_ref, epoch, logical recipient, task COOP-E1-0312-P01, correlation COOP-E1-0312-P01-T1, pinned challenge_sha256 and route MANUAL_RELAY. GOTOWE has distinct declaration_id and same exact task/binding/epoch/recipient/correlation, result_commit and result_path to the exact earlier result.txt, exact blob SHA and exact GitHub URL to that pinned result; ready=false. Both are separate actual records, not D2-authored simulations.

Result bytes fetched directly from result commit in base64, independently decoded in memory and hashed (not copied into report): length 41 bytes, no BOM, no trailing CR/LF. SHA-256 **b03b0b9a1c542cd629c6b116fae6f519ed7a13e948022bf56d3b59204f3a24d1** equals qualification's pre-relay pin and receipt hash; computed Git blob SHA-1 over exact blob header + bytes **797bc3a626e89949187fe1c78c46395c427571c1** equals GitHub and GOTOWE pin. Actual result blob at final HEAD unchanged. This establishes exact challenged content returned after attested single manual relay. It does not establish an independent platform-level input witness, separate signer or automation.

### P4 — in-memory exact-pilot matching review: PASS
D2 read final pinned JSON records directly and evaluated an ephemeral exact-pilot matching predicate on copies of those actual records, with in-memory seen-ID map and counts; required path, identity/binding/epoch, expected declaration/receipt ID, task/correlation for post-relay reports, statuses, challenge hash/route, exact result pin/path/blob/link and Boolean ready. This is a review predicate for these immutable pins, not a deployed parser, scheduler or Queue test. Actual ancestry and hash independently checked above.
22/22 expected outcomes observed:
- ACCEPT (3): exact READY, exact ODEBRANE, exact GOTOWE.
- NO_OP (4): duplicate READY, duplicate ODEBRANE, duplicate GOTOWE, identical READY after completion.
- REJECT (13): foreign folder, wrong recipient, old declaration ID, old epoch, wrong binding, wrong task, wrong correlation, wrong hash, wrong route, wrong result commit, wrong result blob, foreign result path, new declaration after completion.
- REJECT_CONFLICT (1): same terminal declaration ID with altered ready=true.
- NO_SECOND_RELEASE (1): even hypothetical valid ready=true would leave already-consumed one-assignment limit closed.
Final in-memory counts qualified=1, receipts=1, completed=1. No negative record written anywhere in GitHub; no simulated sender/recipient message, additional task, external effect or replay. No production Queue, old offline tests, historical E1 replay or actual second operation. P4 demonstrates exact-pilot matching/deduplication and one-assignment review limit, not a tested production implementation.

### Closure and limits
P1 PASS, P2 PASS, P3 PASS, P4 PASS. **REPORTING_COOPERATIVE_GITHUB_PASS_SCOPED.** Manual relay attested by sender once; independent GitHub review of report chain and exact result digest PASS. Qualified=1/1, attested MANUAL_RELAY=1, completed cooperative assignment=1, second release=0, slot CLOSED_REPORT_ONLY. No actual Queue/lease/slot operation or modification. No new task even if future declaration claims ready=true. Pilot branch HEAD verified at 5ed344bdf3a44296ae13bd0b88f8b533d763d813 immediately before report write; no writes to that branch in this turn. No actual browser/UI observation, no private history retrieval or independent platform input measurement, no independent measurement of global active turns. User's manual sender attestation is the delivery source. AUTOMATED_DELIVERY_NOT_RUN / CURRENT_ROUTE_NOT_ESTABLISHED remains separate, DEC-003 CLOSED_NO_GO unchanged, VISUAL_NOT_RUN unchanged. No production access even read, no transport, Queue, deployment, permissions, Work/Codex or PWG. No private address/ID or challenge plaintext copied into this report. Only own D2 report updated. FINAL_DELIVERY.
