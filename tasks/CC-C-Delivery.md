# CC-C — PARTIAL_OFFLINE_VERIFIED / resume promotion decision required

Branch: work/cc-c-scripts. Baseline: 0ca9fb5ed175875fcfc04d47c51434f462afc74a. Tested code commit: 1b84fc031410604c0ec58491900b0e06d4aefe08. Tested tree including temporary CI: ca9f9d31dada222befc4cb33fd8191841bf28b7d.

## Delivery
- send_message.py: ACCEPTED/DUPLICATE/REJECTED JSON; uses existing Queue.ingest with shared configured-source validation, immutable full Git commit/path, source ancestry, event/document blob, allowlist, sender/recipient/project/event/turn correlation. Explicit ingress requires v2. No arbitrary prompt, no claimed delivery. Global/project pause and busy target still enforced by Queue.claim. Concurrent poll and explicit fetch no longer share FETCH_HEAD; the normal SQLite deduplication remains authoritative.
- resume_agent.py reserve/status/cancel: PASS_SCOPED for durable, one-shot **intent registration**. A v2 releasing CHECKPOINT_READY without requires_user, matching confirmed earlier delivered turn and task, is mandatory. Reuses ordinary checkpoint notification and stores local metadata (cc_resume_intents, same SQLite, unique project/agent/release_id and checkpoint). No second delivery queue or scheduler, no secrets. 900-second TTL from registration, duplicate does not extend it. Status revalidates route, state, expiry, subsequent relevant activity and pending inbound. Explicit cancellation/tombstone handles manual resume, handoff, service limit, completion, waiting or block and survives restart. Invalidated intent cannot be recreated for the same turn. Invalid resume can still independently register an otherwise valid checkpoint; invalid correlation/task is rejected before explicit release. Existing polling rules remain intact.
- No changes to public GitHub event schema v2, panel, adapter or monitor. Intents remain PENDING_APPROVAL, never claimable. IDLE is not READY. External manual resume or service limit without an explicit trusted signal cannot be observed by this component; do not activate by assumption. A manually initiated/untracked turn has no acknowledged queue correlation and cannot be reserved.

## CLI (placeholder values)
```text
python send_message.py --project P --sender W --recipient C --event-id cp --correlation-id report1 --release-correlation-id turn1 --repository owner/repo --commit FULL_EVENT_COMMIT_SHA --path events/cp.json
python resume_agent.py reserve --project P --sender W --recipient C --event-id cp --correlation-id report1 --release-correlation-id turn1 --repository owner/repo --commit FULL_EVENT_COMMIT_SHA --path events/cp.json
python resume_agent.py status --project P --agent W --release-correlation-id turn1
python resume_agent.py cancel --project P --agent W --release-correlation-id turn1 --reason MANUAL_RESUME
```
Both use existing home/config.json/queue.sqlite3 (optional --home before arguments). ACCEPTED means admitted, not SENT; REJECTED exits 2, accepted/duplicate exits 0. For reserve inspect resume_state even on DUPLICATE; it may be invalidated.

## GitHub Actions evidence
- Run [46609528522](https://github.com/SirRosa/AST-Command-Center/actions/runs/46609528522), overall FAILURE due to pre-existing Windows-specific WAV test on Linux; both syntax steps PASS.
- Windows job 142510862012: 61/61 PASS (23 new CC-C + 38 regression).
- Linux job 142510862256: 60/61 PASS (23/23 new CC-C + 37/38 regression); sole failure test_recovery.RecoveryTests.test_voice_file_mock_no_audio. Existing play_notices only accepts drive-letter paths; Linux fixture uses /tmp. Verified play_notices body byte-identical to baseline and test unchanged. No baseline runtime rerun; not in CC-C scope to fix.
- Fixtures: real temporary Git/SQLite, remote URL check substituted only for local fixture, real ancestry/blob/fetch; no live ChatGPT, host, user data or production. Test counts do not imply real delivery. Temporary branch-specific CI workflow created to run the matrix and removed from delivery tree; evidence retained in Actions.
- No paired/local host slot used, no PWG change, no main write. Cloud sandbox network fetch unavailable, so verification performed by GitHub Actions. No active local processes.

## Required conductor decision before resume promotion
Approve or amend internal representation: preserve v2; use metadata attached to checkpoint (no second delivery queue). Atomically promote a valid intent at most once to an internal queue event with deterministic ID, new correlation and fixed checkpoint-based prompt. At promotion/claim verify TTL, route generation, global/project pause, priority of ordinary task/decision, checkpoint/turn, cancellation and fresh independent READY; revalidate before dispatch. Ordinary queue claim/finish/reconcile remains sole dispatcher. If UNCERTAIN, never automatically retry. Require trusted signal or operator cancellation for manual activity, handoff, terminal/waiting status and service limits; absent signal => UNKNOWN, no delivery. Define cancellation and promotion transaction/monitor contract with CC-D. Only after explicit contract approval implement promotion and fixture one-shot delivery. Actual live is separately NOT_RUN.

Current status: send ingress COMPLETE_OFFLINE_SCOPED; resume registration PASS_SCOPED, promotion BLOCKED_PENDING_CONTRACT_APPROVAL; transport/live NOT_RUN. Integration awaits conductor.
