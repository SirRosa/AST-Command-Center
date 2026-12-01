# CC-D DEC-005 — FINAL_DEC004_VERIFY PASS_SCOPED

2026-12-01. Decision: tasks/CC-DEC-005.md on main. Integration baseline d3d831497e3aabca7777039ec44f6815ff59f32c. Tested checkout 5be1510ac10f26606c1f45bc285106f233fc7ac9. Windows only, GitHub-hosted CI; no local slots, deployment, actual conversations, REF03 repetition or PWG changes.

## Verified evidence

[Windows CI 46625023310](https://github.com/SirRosa/AST-Command-Center/actions/runs/46625023310), job 142564349119, attempt 1: SUCCESS. Exact checkout independently confirmed in job log. All required suites completed on the same integrated tree.

| Suite | Result |
|---|---|
| Core, queue, panel, requests, monitor, recovery, resources, desktop fixture, agent control | 163/163 PASS (including 30/30 ACL) |
| Native operator panel Chrome form | 1/1 PASS |
| Real loopback HTTP and service worker with mock Chrome API | both PASS |
| Combined bridge and resume | 14/14 PASS |
| MV3 RPC/broker | 6/6 PASS |
| Existing synthetic readiness | 6/6 PASS |
| Independent DEC-004 readiness MV3 simulated contract | 15/15 PASS |
| Actual isolated MV3 Chrome fixture | 6/6 PASS |
| Full MV3 task/resume/uncertainty and safety gates | 3/3 PASS |

Total 214/214 counted tests plus two separate HTTP/worker scripts. Browser versions Chrome 158.0.8127.89 and Chrome for Testing 158.0.8127.88. Actual isolated Chrome panel clean/tracking forms and authorization pass. Agent CLI and panel share one operator queue, deduplicate immutable Git events, enforce scoped application ACL and redact private fields. Independent readiness MV3 tests enforce limited activeTab permissions, bounded sanitized metadata and UNKNOWN/BUSY_CANDIDATE only; no real conversation activation. Complete fixture task and local one-shot resume pass; uncertain receipt is not retried. MANUAL_ONLY default and legacy --live block pass. No claim of OS-level agent isolation, real service availability or autonomous transport.

## Integration delta and first failure

- Extended existing permanent .github/workflows/windows-regression.yml to include integration/cc-dec-004 push/PR triggers, test_agent_control, test_operator_panel_chrome and tests/cc-a2/test_readiness_mv3.cjs. Existing regression and explicit dispatch preserved, Windows only.
- First CI 46624388094 on 8673709aaebf107968be1f18c2bebdbec087657b: 163/163 including ACL, native Chrome panel, both HTTP/worker scripts and 8 bridge tests passed. Resume fixture setup failed before execution with PermissionError reading DevToolsActivePort (Windows file write-lock race); later steps skipped. Fixed only tests/cc-a2/test_transport.py: bounded retry of missing/temporarily locked/incomplete endpoint file before any test delivery. No change to real transport, readiness, lifecycle, ACL or panel. Full regression on corrected tree then succeeded.
- Final delta relative to assigned integration baseline: permanent workflow, test harness endpoint initialization, this report only. No production source changed by CC-D. Report-only final commit skips redundant CI, tested sources unchanged. Main not merged by CC-D.

## Remaining gates / handoff

FINAL_DEC004_VERIFY PASS_SCOPED, ready for conductor acceptance/merge. ReMCP runtime and provisioning NOT_RUN; diagnostic real readiness remains UNKNOWN_BLOCKED, actual automatic ChatGPT transport NOT_RUN. Local slots UNUSED, no local process started, no deployment. Existing scoped real-control reference and REF03 manual receipt accepted by conductor remain distinct from fixture results. No further CC-D task pending.
