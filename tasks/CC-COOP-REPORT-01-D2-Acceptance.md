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
