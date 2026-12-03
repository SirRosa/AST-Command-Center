# CC-READY-INITIAL-01 — A6 offline delivery / D2 handoff

Authority: DEC-008 on main c1d2c76db2a0ffa1a71477ab9d468c25ad8f6f93. Base ae1aa022f2c75677bda4ffa34afeba6fdb867b96, work/cc-a3-transport-poc. Exact tested candidate **ca48a658335dcfa7067d332985a1d3e24cd6c709**. DEC-007 independent acceptance 26a8b7398a6819f3ed2b896163fb782e6d6a27dc remains closed; no R1–R6/crash reexecution.

## Scope and implementation

Four added files only (compare base...candidate, ahead 1, behind 0):
- tests/fixtures/cc-ready-initial-01/initial_fixture.py d015811087d3068c609094f1ab522314609e2772
- tests/fixtures/cc-ready-initial-01/test_initial_fixture.py 6748c69c51ee8bd41cbb705878d29505137304b0
- tests/fixtures/cc-ready-initial-01/README.md 6b3ce94835467bbac622507226d391798de17ef7
- .github/workflows/cc-ready-initial-01.yml 9d29e34bd5be2a74afd13c4a254f367b528616db

Decision: sibling test-only directory, rather than adding files under the existing R workflow's glob, avoids triggering the accepted R1–R6 suite. InitialFixture subclasses unchanged DEC-007 Fixture and reuses its own fresh TemporaryDirectory, existing Queue, Clock and fixed Recorder. No second database or new runtime wiring. Ordinary Queue.claim, selector, budget, operator panel, VIS-01, previous fixtures and workflows remain unchanged. New focused workflow uses existing read-only contents and no persisted checkout credentials; no permission increase.

- Separate immutable InitialReport (report ID, exact project/recipient/registered fixture route, synthetic epoch, ready=True). Trusted synthetic bind_initial establishes current epoch independently of report; no prior event/task, GOTOWE or implied readiness from IDLE. Conservative first-ever history check rejects active/manual/previous assignment history including NOT_SENT. Managed/unbudgeted/resume and real routes not admitted. No bootstrap, initial chat creation, live binding or grants.
- First valid report fixes t0 in fixture SQLite for that epoch, aliases share it. Clock domain and high-water from DEC-007 retained; 15000 ms controlled threshold, no actual 15-second sleep; existing Queue retry_after predicate retains normal wall-clock behavior. Rotated epochs are retired, no revival. Conflicting immutable report ID fails closed. One consumed epoch even with another report ID, concurrent calls or same-DB reopen.
- Uses actual Queue._select_claim for targeted registered fixture route and ordinary predicates, then budget.reserve and original claim write ordering under the same BEGIN IMMEDIATE transaction as epoch consumption. Fresh reservation/lease, no transfer or fake previous turn. Existing budget.bind_fixture_claim records synthetic epoch/route on reservation; no platform observation. Resource lock and slot counts checked. In-memory recorder after commit; qualification is DISPATCHING, not delivery. Refusal/explicit denial consumes epoch without a new claim; uncertainty uses existing Queue.finish UNCERTAIN and holds slot/pauses, no replay. Unavailability without denial has no effect. No external operation or end-confirmation.
- Each test owns a fresh isolated fixture; mocked tripwires for poll, monitor, adapter observe/deliver, bridge, browser, socket.create_connection and confirm_end. Foreign Queue object substitution rejected before DB read. No production access even read/hash.

## Execution evidence

[Actions 47167235124](https://github.com/SirRosa/AST-Command-Center/actions/runs/47167235124), [job 144470553670](https://github.com/SirRosa/AST-Command-Center/actions/runs/47167235124/job/144470553670), completed SUCCESS, step Verify tested SHA and I1-I4 only. Raw log TESTED_SHA=ca48a658335dcfa7067d332985a1d3e24cd6c709 (17:51:58.6383010 UTC):
```
test_i1_initial_delay_and_slot (__main__.InitialReady01.test_i1_initial_delay_and_slot) ... ok
test_i2_replay_epoch_race_reopen (__main__.InitialReady01.test_i2_replay_epoch_race_reopen) ... ok
test_i3_identity_epoch_and_not_first (__main__.InitialReady01.test_i3_identity_epoch_and_not_first) ... ok
test_i4_gates_no_retry_isolation (__main__.InitialReady01.test_i4_gates_no_retry_isolation) ... ok
Ran 4 tests in 1.008s
OK
```

| Group | A6 result | Scope |
|---|---|---|
| I1 | PASS | No declaration, 0/14999/15000 ms, one fresh slot/lease and first eligible event, second queued; retry-ineligible earlier event skipped. |
| I2 | PASS | Same and second report ID of same epoch, preserved t0, two concurrent ticks (one QUALIFIED/one ALREADY_QUALIFIED), same database reopen, third alias cannot qualify; uncertain clock fails closed. |
| I3 | PASS | Missing/false/nonboolean readiness, wrong project/recipient/route/epoch/ID, conflicting ID, old GOTOWE type, retired or changed binding, prior ordinary SENT/NOT_SENT/in-flight assignment and active manual reservation: no new qualification. |
| I4 | PASS | Full 6 with 1/4/1, role cap, global cap, denial/unavailability, global/project pause, service limit, delivery cap, other resource owner and in-flight gate; unchanged existing rows; refused/uncertain terminal and alias no replay; isolation fence. |

No real network/send, host, production, VIS-01, deployment, new permissions, Work/Codex or PWG. Only repository operations and focused offline CI. No prior accepted suites repeated. No new fault injection claims or real delivery evidence.

## D2 independent acceptance

Review exact code SHA ca48a658 (not documentation-only report head) and independently run only:
```sh
PYTHONPATH="$PWD:$PWD/tests/fixtures/cc-ready-queue-01" python -B tests/fixtures/cc-ready-initial-01/test_initial_fixture.py -v
```
Fresh isolated checkout, controlled Clock, fixed Recorder, no network/production or older suites. Explicit unittest class prevents imported R helpers from rerunning. A6 4/4 PASS_SCOPED; independent D2 acceptance pending; final INITIAL_READY_OFFLINE_PASS_SCOPED only after D2. Handoff in GitHub, not direct chat delivery. DEC-003 and VIS-01 unchanged. No further invented package after this scope.
