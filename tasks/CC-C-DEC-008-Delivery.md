# CC-C DEC-008 — ISOLATED_REMCP_SMOKE

**Result: PASS_SCOPED_FIXTURE / COMPLETE_RUNTIME_SCOPED.** Date 2026-12-01.
Branch work/cc-c-runtime-smoke; exact accepted baseline and executed checkout 1bb22c99f031d11cd3e7d8cdfaa9d21b82da2681; harness Git blob ce337ffaee59093649265fa3c0f7a88f4dd14411 (matches actual local bytes). One execution only. DEC-008 authorizes disposable local fixture; no shared checkout, desktop, UE, heavy I/O, PWG, real chat or deployment.

## Preconditions and checkout evidence

- ReMCP: one paired online Windows x64 device 3vPh0R14, runtime 0.2.277; advertised start_process/read_process_output/delete_path. Existing policy retained, no permission change. Python 3.11.9, Git 2.56.0.windows.3. Preflight process/session 28012 exit 0.
- Free temp-volume space 37.03 GiB, free RAM 16,554 MiB at preflight. Existing compiler processes and unrelated Python observed, left untouched. Repository size 430 KiB per GitHub metadata; narrow public shallow fetch, no UE/BUILD, no heavy I/O, no shared file/port usage or competing fixture. No browser/input/desktop action.
- Fresh unique staging directory, checked absent before creation and marked with baseline. Clean detached checkout obtained by depth-1 fetch of exact SHA from public repository, no credentials. Staging session 24532 exit 0. HEAD and clean status independently checked; tracked harness blob and actual file hash identical to accepted pin. No repair, source changes, or repeated run.

## Actual ReMCP run evidence

Executed accepted tests/cc-c-smoke/runtime_smoke.py with Windows Python 3.11, isolated mode, pinned checkout and explicit fixture authorization.

- ReMCP session PID 12144, harness OS PID 20120.
- START run_id 258ea32754f353f6; FIXTURE_PORT 49628 (loopback only).
- Final session exit 0, runtime 7969 ms; no remaining output. Final JSON safe fields from actual ReMCP result:

```json
{"checks":["PINNED_CLEAN_WINDOWS_CHECKOUT","LOCAL_GIT_FIXTURE","FIXTURE_PROVISIONED","SCOPED_STATUS","UNADOPTED_GENERATION_DENIED","MANUAL_QUEUE_FIXTURE","TELEMETRY_FIXTURE","SCOPE_STALE_ROUTE_REVOCATION_DENIED","REVOKED_STOPPED_CREDENTIALS_REMOVED","TEMP_ROOT_REMOVED"],"cleanup":"PASS","real_calibration":"NOT_RUN","real_readiness":"UNKNOWN","real_transport":"NOT_RUN","result":"PASS_SCOPED_FIXTURE","run_id":"258ea32754f353f6","tested_sha":"1bb22c99f031d11cd3e7d8cdfaa9d21b82da2681"}
```

All ten required checks present; report code 0 and pin match. Actual separate Python subprocesses used existing scoped agent CLI, credentials through stdin, real SQLite/panel HTTP, local fixture Git source, narrow local origin assertion stub and trusted fixture resolver. Two synthetic manual fixture outcomes only; NOT real chat delivery. Default resolver unadopted generation denied. Numeric declarations and scoped checkpoint history accepted, duplicate safe, stale route and revoked access denied. No real readiness, real transport, live grant provisioning, network GitHub ingress or real context calibration proved. Public checkout fetch was real; event admission test used local Git fixture, not GitHub service. No raw secrets, config, lease, private paths or URLs published.

## Independent cleanup

1. After smoke session exit, check session 18956 exit 0: fixture directory count 0, loopback port 49628 listener count 0, harness OS PID absent. Staging marker matches, root not reparse point, exactly own checkout and marker, checkout still clean.
2. Removed only this exact verified disposable staging directory through ReMCP delete_path; tool confirmed its two top-level entries deleted.
3. Independent final check session 14720 exit 0:
```json
{"StageExists":false,"FixtureCount":0,"ListenerCount":0,"SmokePidPresent":false}
```
No fixture credentials, database, checkout, listener or harness process remains. No unrelated process stopped. Local isolated slot RELEASED. DESKTOP, UE, HEAVY_IO UNUSED. Production and PWG UNTOUCHED.

## Status and next decision

ISOLATED_REMCP_SMOKE PASS_SCOPED_FIXTURE; ReMCP actual Windows execution PASS; scoped CLI/queue/telemetry smoke and cleanup PASS. No code change, CI not repeated (accepted D combined CI remains prior evidence). Actual ChatGPT readiness UNKNOWN_BLOCKED, auto transport NOT_RUN, actual handoff NOT_RUN, real calibration NOT_RUN, MANUAL_ONLY. Application-level grants on trusted shared Windows account, not OS-level security. No implementation blocker or local process remaining. Conductor may consider separately authorized manual scoped pilot; no implicit approval to deploy or access actual conversations. 
