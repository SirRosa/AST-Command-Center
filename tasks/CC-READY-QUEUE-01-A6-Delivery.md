# CC-READY-QUEUE-01 — A6 offline delivery / D2 handoff

Authority: DEC-007 on main 5fdaa1ce146ca320d264ad652e00e4a1263d98b4, contract tasks/CC-GitHub-Ready-Queue.md at d4215962c40481e09f67d44819b7e2c7f2b1050e. Base 9be433469e262ee547ac1a7fe06616810055bd4c. Branch work/cc-a3-transport-poc. Exact final implementation/test candidate **20d12bc1a305f0f4d536dd5133a2fa5f2c31ed8f**. Initial 1b06bd7b869fd095cdf972fd0415bd6c57d114c6 is superseded.

## Scope and design

Only four new files relative to base: tests/fixtures/cc-ready-queue-01/{ready_fixture.py,test_ready_fixture.py,README.md} and .github/workflows/cc-ready-queue-01.yml. No normal runtime, Queue implementation, budget, operator panel, VIS-01, previous test, or permissions change. Exact diff inspected. No additional public switch, database, broker, scheduler or production entry point. New workflow runs only focused test script with contents:read and persist-credentials:false.

- Fixture creates an owned fresh TemporaryDirectory and existing Queue, no caller-supplied DB path; constructor-only synthetic clock/recorder types. Reopen uses only owned path. No network, adapter, polling, browser or transport. Invalid foreign Queue rejected before DB access. Real application never imports the fixture module.
- Report matches exact synthetic project/recipient, previous delivered event, task/correlation/claim watermark, current WORKING agent and existing fixture-bound route/generation/reservation. No historical E1 promotion. Bootstrap, unbudgeted, managed and local-resume cases excluded in this checkpoint. The trusted fixture is the report source; no independent platform state inferred.
- Integer controlled milliseconds; first detection t0 persisted with report identity/digest and clock domain/high-water in the same fixture SQLite. At 14.999s no lease; at 15.000s revalidate gates. Repeated reads do not reset t0; conflict, unknown/backward clock, stale binding fail closed. Explicit denial consumes the declaration; unavailable operation without denial waits without effect. Refused outcome consumes declaration without claim, leaves old slot and task unchanged.
- The ordinary Queue.claim requires IDLE and no active reservation. New fixture-only transaction uses matching Queue order/scope, retry/project/resource/role/budget/cap/uncertainty and single-dispatch predicates, while transferring only the exact existing occupied reservation to the next task. Same reservation ID, same count, no interim additional slot, no release/end-confirmed marker, no fabricated end-turn. The fixture-only selection mirrors existing order/predicates rather than changing the production selector; it admits only the supported guarded WORKING case. Prior delivered event preserved. Owned resource locks follow new correlation; other owners untouched. Consumed report and new lease written atomically. In-memory recorder receives one synthetic qualification after commit, no real delivery. Normal qualification leaves DISPATCHING; uncertainty uses existing Queue.finish UNCERTAIN, holds reservation and pauses. A crash before recorder/uncertainty settlement leaves consumed durable lease and cannot retry automatically. No independent confirm_end or separate chat STOP.
- Prior O1–O5/A1–A6 and VIS-01 untouched, not re-executed. This does not reopen DEC-003 or establish live transport/autonomy.

## Exact execution

First run 47158666292 on 1b06bd7b: R1–R5 PASS, R6 ERROR sqlite3.OperationalError database is locked (nested test snapshot under BEGIN IMMEDIATE). Corrected R6 to read report row on existing transaction; tightened explicit denial, replay return distinction and coverage. Final [Actions 47158915448](https://github.com/SirRosa/AST-Command-Center/actions/runs/47158915448), job [144440569251](https://github.com/SirRosa/AST-Command-Center/actions/runs/47158915448/job/144440569251) COMPLETED SUCCESS. Actual log TESTED_SHA=20d12bc1a305f0f4d536dd5133a2fa5f2c31ed8f at 17:08:35.6659992 UTC, focused run:

```
test_r1_exact_delay_working ... ok
test_r2_idempotence_race_reopen ... ok
test_r3_identity_and_conflict ... ok
test_r4_no_explicit_ready ... ok
test_r5_gates_refusal_uncertainty ... ok
test_r6_atomic_accounting_isolation ... ok
Ran 6 tests in 1.172s
OK
```

| Group | A6 result | Scope |
|---|---|---|
| R1 | PASS | Exact 0/14.999/15.000s threshold, WORKING preceding delivered turn, no end confirmation, one first eligible task; skip earlier retry-blocked row. |
| R2 | PASS | Duplicate detection, concurrent ticks (one QUALIFIED, one ALREADY_QUALIFIED), same DB reopen, no second task, invalid clock domain and backward time fail closed. |
| R3 | PASS | Wrong project/recipient/event/task/correlation/claim sequence/generation/route, conflict and malformed reuse, changed binding and late generation mismatch. |
| R4 | PASS | No report, ODEBRANE, BLOKER, false/nonboolean readiness, invalid status/ID: no operations. |
| R5 | PASS | Unavailable/denied, global/project pause, service latch, other resource owner, delivery cap, lost slot, over-capacity, in-flight event and retry; unchanged queued tasks; refused/uncertain terminal and no replay. |
| R6 | PASS | Full 6 slots (1/4/1), same exact occupied slot, existing lock transfer, foreign reservation/agent/task and prior event unchanged; no independent end log or extra claim; normal Queue claim still refuses occupied agent, foreign fixture Queue rejected before access. |

No real time delay, local host, production read/hash, actual send, adapter/poll, VIS-01, E1, previous suites, install, deployment, permissions, Work/Codex or PWG. Test command only in Actions. This is scoped synthetic qualification, not evidence that a real conversation can accept a new message or of its end/receipt.

## D2 independent acceptance

Review exact code SHA 20d12bc1, not docs-only report head. Run only `PYTHONPATH="$PWD" python -B tests/fixtures/cc-ready-queue-01/test_ready_fixture.py -v` from fresh isolated checkout, with controlled clock and own TemporaryDirectory. Verify all six groups including no new runtime wiring, old slot preservation, no false end confirmation, conflict/no retry and exact route binding. Review deliberate constraints (guarded WORKING fixture only; no bootstrap or real integration). Do not rerun previous suites/E1/VIS-01. A6 6/6 PASS_SCOPED; independent D2 review pending; final READY_QUEUE_OFFLINE_PASS_SCOPED only after D2 acceptance. This is a repository handoff, not direct chat delivery.
