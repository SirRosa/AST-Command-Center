# CC-D DEC-010 — FINAL_DEC009_VERIFY PASS_SCOPED

2026-12-01. Decision tasks/CC-DEC-010.md on main. Assigned integrated baseline 8f8dda2aba9558644bc7d338d047e9d49a9b54e6. Exact tested checkout 261e83acfa418e8a74c68f867e7f8675130a10f8. Windows GitHub-hosted CI only. No local slots, deployment, actual conversations, PWG changes, P01 repetition or real readiness probes.

## Verified CI

[Windows CI 46650900107](https://github.com/SirRosa/AST-Command-Center/actions/runs/46650900107), job 142654489187, attempt 1: SUCCESS. Exact checkout independently confirmed in actual job log; every suite on same integrated tree.

| Suite | Result |
|---|---|
| Core, Queue, panel, requests, monitor, recovery, resources, desktop fixture and scoped ACL | 163/163 PASS |
| Context telemetry | 29/29 PASS |
| Lifecycle, reporting and prior cross-component integration | 49/49 PASS |
| Generation ingress + managed surface tests | 22/22 PASS |
| Generation turns + new turn surface tests | 18/18 PASS (14 + 4) |
| Native Chrome operator forms | 1/1 PASS |
| Loopback HTTP and service worker with mock Chrome API | both PASS |
| Combined bridge and resume | 14/14 PASS |
| MV3 RPC/broker | 6/6 PASS |
| Synthetic readiness | 6/6 PASS |
| DEC-004 simulated readiness contract | 15/15 PASS |
| Actual isolated MV3 Chrome fixture | 6/6 PASS |
| Full MV3 task/resume/uncertainty and safety gates | 3/3 PASS |

332/332 counted tests plus two separate HTTP/worker scripts. All 314 previous regression tests pass. Chrome 158.0.8127.89, Chrome for Testing 158.0.8127.88. Existing bounded startup-only MV3 fixture navigation retry occurred once and recovered. No failed assertion, extra CI run, claim/send retry or production fix. Default MANUAL_ONLY and legacy --live rejection passed; fixture transport and uncertainty no-retry passed.

## New integration evidence

Added test_turn_surface_integration.py, using accepted disposable Git/Queue fixtures, real scoped CLI, operator and monitor APIs. Four explicit PASS results:
- test_explicit_turn_only_panel_monitor_restart_and_other_project: ordinary panel/monitor claim cannot reserve managed work, explicit fixture claim requires operator confirmation and loopback target, ordinary finish/reconcile cannot settle exact managed attempt. Early release admitted once, poll duplicates, restart preserves attempt and release and enters UNCERTAIN retaining locks. Explicit NOT_SENT reconciliation rejected with release; independent legacy project progresses; exact paused SENT reconciliation releases only bound resources. Exact replay deduplicated and wrong attempt rejected. No managed notices or resume promotion.
- test_revocation_after_early_release_exact_settlement_only: revoke closes gate and advances epoch, stale release replay denied, exact recorded release remains. Ordinary panel cannot finish. Conflicting NOT_SENT becomes UNCERTAIN retaining resources, exact paused SENT reconciliation settles, gate stays closed, no extra attempt or receipt.
- test_revocation_before_release_does_not_invent_release_or_unlock: close gate before release, late release rejected. Exact SENT leaves WORKING with retained resource and no release evidence; restart does not invent a release, reopen and unsupported reconciliation denied. This is a known unresolved lifecycle boundary, not a complete revocation/cutover implementation.
- test_explicit_attempt_does_not_upgrade_admission_only_or_legacy: explicit fixture claim cannot claim admission-only project or legacy event, turn opt-in is not implicit; legacy claim works without fixture attempt, explicit fixture finish cannot settle legacy event.

The 14 accepted turn tests additionally cover exact generation/route/task/correlation/lease/attempt, one-shot cancellation, wrong sender/generation/attempt, atomic rollback, claim race, and restart. Prior ingress/lifecycle/telemetry tests retain coverage of opt-in/no downgrade, direct ingest/poll and scoped grant boundaries, and managed cutover/resume denial.

## Scope and limitations

Permanent Windows workflow adds integration/cc-dec-009 trigger and both turn suites. All six accepted A2 files match exact blobs at 818418c3828990b5032302b4bec49acfbf192ab1. Panel, lifecycle, requests, base/scoped telemetry, monitor and transports unchanged from 58ec695f56448d7d133e42dfbfbbb1d2fe62cce7. No production source changes by D.

Static UI caveat for conductor: existing operator_panel.render is not mode-aware. Before explicit fixture reservation there is no active message and ordinary claim is denied. During an explicitly created synthetic DISPATCHING reservation, the generic panel can render the manual copy prompt and finish controls; backend finish/reconcile still reject without exact fixture attempt. No actual conversation or real route is involved, and no UI action/send was performed. Do not treat rendered controls as authorization. Recommend mode-aware read-only presentation of managed attempts before assisted deployment. No unilateral panel/core edits.

FIXTURE_TURN_BINDING remains separately explicit fixture-only, not real delivery. Claim checks approved recipient DB grant metadata, not real readiness or proof of current external policy expiry; scoped release revalidates current authorization. Receipt/attempt identity is not proof of actual conversation authorship. Closing/revoking before a matching release may leave WORKING/closed gate and retained locks; next A2 cutover slice owns resolution. Managed resume, cutover, real transport remain blocked. No older binary against managed DB, no production migration/downgrade or adversarial OS isolation. MANUAL_ONLY, real readiness UNKNOWN_BLOCKED, auto transport NOT_RUN.

Final delta against assigned integration baseline: permanent workflow, new cross-component tests, this report only. Final report-only commit skips redundant CI; tested code and workflow unchanged. Main not merged by D. Local slots UNUSED, no paired device processes, deployment NOT_RUN. FINAL_DEC009_VERIFY PASS_SCOPED; ready for conductor acceptance/merge subject to stated fixture-only scope. No further CC-D task pending.
