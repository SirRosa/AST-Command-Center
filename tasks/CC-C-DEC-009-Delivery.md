# CC-C DEC-009 — MANUAL_SCOPED_PILOT P01

**Checkpoint: GITHUB_ADMISSION_PASS_SCOPED / OPERATOR_ACTION_REQUIRED.** Not final manual-pilot acceptance. Date 2026-12-01.

Assigned work branch work/cc-c-manual-pilot; accepted executable baseline 95027a87411987c09004650536a99d02297dc97c. Isolated host slot only, DESKTOP/UE/HEAVY_IO denied. No PWG, production, shared checkout, browser or chat access, automatic transport or inferred receipt.

## Immutable source and actual admission

- Unique project CC-DEC009-P01; dedicated source branch cc-pilot-dec009-p01, plain name compatible with existing v2 source validator. Restricted source prefix tests/cc-c-pilot/p01/events, initial exact allowlist p01-task. Source branch contains only two new synthetic files relative to baseline.
- Pinned task document commit 196ef5ba1f0331852c98871c3e03ec92bf1b8ceb, path tests/cc-c-pilot/p01/task.md.
- Exact event commit and current source head dfddbcf3d0b5219bc009e81c56a0a05e3d7b8a9b; p01-task, sender C, recipient W, TASK_ASSIGNED, task P01, correlation p01-turn1, no release. Verified ref, event JSON and two-file delta using GitHub.
- Admission probe tests/cc-c-pilot/admission_probe.py, commit 88272f7ff5c5b3a857843d2483de37f43d69c76b, exact blob ca01436b3ec19600bc99b44550c6afbd8eb652eb. Separate file from exact accepted code checkout; no changes to production code.

Actual paired Windows ReMCP: preflight session 17764 exit 0, Python 3.11.9, Git 2.56.0.windows.3, temp volume 37.03 GiB free, free RAM 19,738 MiB, no relevant conflicting process observed. Clean shallow checkout at baseline, exact probe Git blob verified; staging session 22008 exit 0. No user Git credentials used. Admission session 17352, probe OS PID 25536, exit 0, runtime 3766 ms. Actual GitHub HTTPS source fetch and exact immutable v2 event checks by unmodified agent_control CLI as separate subprocesses, not a local Git fixture or mocked origin/verification. Per-role random credentials supplied only through stdin; actual scoped policy, queue and source config. Loopback placeholder routes used exclusively for admission; no listener, no reservation, no SENT, no real conversation. Only the admission test was authorized/executable before operator designated real pilot chats.

Actual redacted ReMCP output:

```json
{"phase":"ADMISSION","source_head":"dfddbcf3d0b5219bc009e81c56a0a05e3d7b8a9b","document_commit":"196ef5ba1f0331852c98871c3e03ec92bf1b8ceb","accepted":"ACCEPTED","duplicate":"DUPLICATE","queue_state":"QUEUED","worker_scope":"PASS","manual_mode":true,"receipt":"NOT_RUN","route_kind":"PLACEHOLDER_ONLY"}
{"result":"PASS_GITHUB_ADMISSION_SCOPED","tested_code":"95027a87411987c09004650536a99d02297dc97c","event_commit":"dfddbcf3d0b5219bc009e81c56a0a05e3d7b8a9b","cleanup":"PASS","manual_delivery":"NOT_RUN","real_agent_usage":"NOT_RUN","real_readiness":"UNKNOWN","real_transport":"NOT_RUN","credentials_revoked":true,"listener_started":false}
```

Coordinator admission ACCEPTED then DUPLICATE; worker status sees one queued task, MANUAL_ONLY, paused, UNKNOWN readiness. Worker forbidden to assign that task. DB independently asserted exactly one QUEUED event, no lease, both agents IDLE, exact document commit and no release. Revocation checked via denied coordinator status, credentials removed, temporary admission root deleted.

## Independent cleanup

Session 26456 exit 0 confirmed admission-root count 0, probe PID absent, staging marker exact, staging root not reparse point, staging contained only own clean checkout/probe/marker. ReMCP delete_path removed only verified exact staging directory. Final session 14992 exit 0 confirmed StageExists=false, ProbePidPresent=false. No listener was ever created. No remaining credentials, database, checkout, process or unattended service. Isolated local slot RELEASED pending next explicitly bounded manual phase. No CI rerun (accepted production tree unchanged).

## Required operator action before actual conversation pilot

The operator alone must create/select two fresh disposable ChatGPT conversations, not existing PWG or other agents, for roles C and W. Bootstrap prompts (only initial acknowledgement; no work yet):

C: "Jesteś testowym agentem C projektu CC-DEC009-P01. Nie jesteś Dyrygentem żadnego projektu produkcyjnego. Odpowiedz tylko GOTOWY. Nie wykonuj zadań do ręcznego przekazania kolejnego polecenia."

W: "Jesteś testowym agentem W projektu CC-DEC009-P01. Nie wykonuj zadań PWG ani innych projektów. Odpowiedz tylko GOTOWY. Nie wykonuj zadań do ręcznego przekazania kolejnego polecenia."

Operator saves the two exact conversation URLs locally in %TEMP%/cc-dec009-p01-routes.txt (UTF-8; two lines C=<actual conversation URL>, W=<actual conversation URL>). No URL in chat response, GitHub or tool output; future scoped local reader validates two distinct exact ChatGPT conversation routes and emits only validity, never values. Operator confirms both are dedicated test conversations. No route file was created or read by CC-C in this phase.

After operator confirmation, CC-C recreates a fresh bounded isolated baseline checkout/database with actual operator-selected routes, no live telemetry generation assumption, no production or old grants. Reuses pinned task source and exact event (not a retry in the previously destroyed queue). Only manual readiness/receipt explicitly supplied by operator; no synthetic SENT in actual phase. Operator approves/relays the exact pinned task, confirms receipt before W runs. W then writes the synthetic report and immutable REPORT_READY event on dedicated branch using GitHub, submits it through actual scoped CLI with fresh provisioned grant, exact correlation p01-report1 and release p01-turn1. Verify worker release from actual manually confirmed task turn, report QUEUED; operator alone relays/acknowledges report to C. C checks pinned synthetic report. Record actual agent usage and receipt/release distinctly. Use bounded grants with expiration, no unattended listener; if operator step requires pause, revoke grants and leave only necessary bounded local state or clean up and document. Any uncertainty -> pause and do not resend. Explicitly record cleanup and revoke all credentials; remove only pilot data. Actual auto readiness/transport remain UNKNOWN_BLOCKED/NOT_RUN.

**Current status:** real GitHub admission PASS_SCOPED; actual agent usage, manual delivery/ACK/release NOT_RUN; manual pilot not accepted yet. No blocker in tested ingress. User action is indispensable for the real conversation roundtrip.
