# CC-D DEC-009 — FINAL_DEC008_VERIFY PASS_SCOPED

2026-12-01. Decision tasks/CC-DEC-009.md on main. Assigned integrated baseline 6310dfdf17e83c506d9c69a2c8f1abcd8658746e. Exact tested checkout b2fcc176f70f794e0e877fcee3b2368c5172c3c9. Windows GitHub-hosted CI only. No local slots, deployment, actual conversations, PWG changes, real readiness probes or real credential provisioning.

## Verified CI

[Windows CI 46637767039](https://github.com/SirRosa/AST-Command-Center/actions/runs/46637767039), job 142608689401, attempt 1: SUCCESS. Exact checkout independently confirmed in actual job log; every suite on same integrated tree.

| Suite | Result |
|---|---|
| Core, Queue, panel, requests, monitor, recovery, resources, desktop fixture and scoped ACL | 163/163 PASS |
| Context telemetry | 29/29 PASS |
| Lifecycle, reporting and previous cross-component integration | 49/49 PASS |
| Generation ingress + new managed surface tests | 22/22 PASS (18 + 4) |
| Native Chrome operator forms | 1/1 PASS |
| Loopback HTTP and service worker with mock Chrome API | both PASS |
| Combined bridge and resume | 14/14 PASS |
| MV3 RPC/broker | 6/6 PASS |
| Synthetic readiness | 6/6 PASS |
| DEC-004 simulated readiness contract | 15/15 PASS |
| Actual isolated MV3 Chrome fixture | 6/6 PASS |
| Full MV3 task/resume/uncertainty and safety gates | 3/3 PASS |

314/314 counted tests plus two separate HTTP/worker scripts. Chrome 158.0.8127.89, Chrome for Testing 158.0.8127.88. Default MANUAL_ONLY and legacy --live rejection passed; fixture delivery/resume and uncertain no-retry passed. Actual readiness remains UNKNOWN_BLOCKED.

## Managed fence integration evidence

Added test_ingress_surface_integration.py, using existing accepted disposable Git/Queue/lifecycle fixtures, real scoped CLI, operator and monitor surfaces. Four explicit PASS results:
- test_panel_monitor_poll_and_notices_other_project_progress: panel polling read-only discovery then exact scoped admission then duplicate; affirmative panel claim rejected, no active reservation/message copy, no target/notice, default monitor MANUAL_ONLY, even positive synthetic readiness cannot claim/send managed event, actual same-Queue legacy other-project dispatch progresses via fixture monitor; managed event and immutable receipt preserved. The monitor may still observe managed logical targets before core claim refuses; no managed delivery authorization. Panel may display logical queued/IDLE metadata; not proof of readiness or permission to send. No audible notice or actual chat.
- test_managed_telemetry_and_resume_gate_survives_restart: actual legacy default resolver checkpoint succeeds before opt-in; explicit telemetry permissions do not bypass managed guard after opt-in/restart; scoped send/status allowed, status MANUAL_ONLY/UNKNOWN, telemetry and resume operations denied, existing telemetry snapshot/history unchanged. Closed gate cannot downgrade, missing gi_projects metadata retains persistent managed marker and blocks raw ingestion/status/claim/notices/targets. No managed resume promotion.
- test_panel_finish_reconcile_and_recovery_cannot_override_fence: deliberate inconsistent synthetic DB rows, affirmative panel finish/reconcile and recovery cannot authorize unsupported managed effect; rows preserved, no notices. Not production fault injection.
- test_valid_successor_bootstrap_cannot_start_managed_handoff: actual valid pinned bootstrap/checkpoint after settled legacy turn; explicit opt-in blocks prepare at central lifecycle boundary, original route/generation/history and pause preserved.

18 ingress unit/integration tests cover exact pin/receipt/dedup/rollback, grant/epoch/revocation, polling/direct/legacy/scoped ingress, release and resume denial, finish/reconcile/recovery, legacy project compatibility and one-way mode. All 292 previous regression tests pass. No unsupported managed handoff or delivery enabled.

## Scope / initial failure and correction

Permanent Windows workflow adds integration/cc-dec-008 trigger and both ingress suites; old suites preserved. All seven files of accepted A2 19e7943e72db596b241338dab202f34e7e7e371c match exact Git blobs. Panel, monitor, base telemetry, telemetry reporting and transports identical to prior accepted main 95027a87411987c09004650536a99d02297dc97c.

Initial run 46636779855, job 142605241977, SHA fe67fd6aa5b11d0c76d5be114326ab7aa7de8e5f: core 163, base telemetry 29, lifecycle/reporting 49, ingress 22, native panel 1 and HTTP/worker all passed. BridgeBrowserTests setup failed before its tests with fixture page unavailable; six resume tests passed, later stages skipped. Fixed only tests/cc-a2/test_transport.py Browser.add: explicit blank target, bounded wait for complete blank, navigation to exact allowed loopback fixtures, at most three attempts only for observed ERR_ABORTED startup error; no claim/send retries or relaxed transport guards. Final full CI passed; existing MV3 startup-only retry occurred twice across two separate fixture initializations and recovered. No production source changed by D. Final delta from baseline: permanent workflow, new cross-component tests, test-only bridge harness fix, report. Final report-only commit skips redundant CI; tested code/workflow unchanged. Main not merged by D.

## Boundaries / handoff

FINAL_DEC008_VERIFY PASS_SCOPED; ready for conductor acceptance/merge. FIXTURE_ADMISSION_ONLY is opt-in and one-way; managed release, turn binding, dispatch, resume and cutover remain BLOCKED by design. Receipt proves current authorized admission of pinned event, not which conversation actually authored shared-account Git document. No old binary use against managed DB, no production migration/downgrade, no adversarial OS isolation. Real handoff/readiness/automatic transport/calibration NOT_RUN or UNKNOWN_BLOCKED as appropriate. Separate pilot remains CC-C scope. Local slots UNUSED, no paired device processes, deployment NOT_RUN. No further CC-D task pending.
