# CC-C DEC-006 — TELEMETRY_REPORTING

## Scope and implementation

Baseline 82d314f935cbd53394225a85b5f3608ce9548f4f. Independent scoped extension of agent_control.py (DEC-004); new telemetry_reporting.py and test_telemetry_reporting.py. No changes to context_telemetry.py, Queue, lifecycle, panel, adapter, permanent CI or PWG. No new dispatcher, queue, listener, chat history/response reader, export retrieval, private endpoint, LLM or automatic handoff. No local host/slot used.

Four new actions in the existing operator-provisioned grant actions list; all opt-in, no implicit upgrade of old grants:

| Action | Authorized scope |
|---|---|
| telemetry-report | Own current generation, cumulative AGENT_REPORT numbers only. |
| telemetry-checkpoint | Own current generation, atomic numeric report plus explicitly labelled checkpoint; includes report permission for this combined operation only. |
| telemetry-status | Own current generation; coordinator with this action may read a registered agent in the same project. |
| telemetry-history | Paged checkpoints of current generation, same read scope. |

Actor/project derive from the existing credential, not CLI arguments. Credential stays on stdin using the DEC-004 provisioned file. Coordinator cannot write another agent's counts or label their checkpoint, and a worker cannot read another agent. No --project/--sender/--generation/--source/--assessor or arbitrary checkpoint-ID override. Agent declarations are always AGENT_REPORT/DECLARED; labels are attributed to AGENT (including self-report by coordinator). No claimed dispatcher/Git verified/observed telemetry or operator confirmation. Creating the actual local checkpoint increments the existing instrumentation's local checkpoint-record count, not a forged observation. Reports do not change pause, queue state, routing, lifecycle, readiness, service limits or ownership. Existing grants and existing CLI operations are preserved.

## Resolver and transaction contract for CC-A2 / integration

Expected lifecycle-owned Python function:
```python
resolve_generation(connection, project, agent, route_digest) -> str | None
```
Return the one currently active logical generation for the exact registered project/agent/current route digest, or None/"UNKNOWN". Read only; use the caller's existing sqlite3.Connection in its already-open transaction, do not open another database or connection, commit, rollback, mutate or inspect a chat. Current URL is read locally from Queue.agents only to compute the existing route_digest; raw URL is never passed to the resolver or returned. The resolver is not selectable through CLI. The default imports chat_lifecycle.resolve_generation; missing import/incompatible signature, exception, unknown/invalid generation, missing telemetry generation, actor role mismatch or changed binding deny the action. The scope test uses an injected Python resolver fixture, not a parallel persistent registry. Integration must check the actual CC-A2 signature and invariants; no live activation implied.

Trusted operator/lifecycle owner must initialize the accepted Telemetry schema in the **same existing operator-queue.sqlite3** and register the resolved generation with role/metadata before enabling telemetry grants. No automatic registration/schema creation by an agent. The existing base Telemetry constructor executes DDL, so it is deliberately not called inside an open Queue transaction. TransactionTelemetry reuses the accepted base methods on the already-held authenticated connection without opening/committing its own. BEGIN IMMEDIATE serializes telemetry report, checkpoint, current route and same-DB lifecycle reads. The grant, actor route digest and generation are rechecked before operation and immediately before commit/read response; coordinator peer binding also rechecked. A failure rolls back both report and checkpoint. A changed route invalidates old route-bound grant; lifecycle must not reuse old route digest for a different conversation generation. Old generation rows remain intact; CLI intentionally exposes only currently resolved generation. Historical cross-generation UI is a later trusted panel function.

Policy is a separate operator-owned file. Revocation/expiry checked at transaction entry and immediately before commit, not atomically coupled to filesystem replacement. Operator changes must be coordinated as in DEC-004; no claim of cross-database/filesystem atomicity. Same-DB resolver and trusted policy provisioning are necessary for the stated transaction guarantee. The code cannot protect against arbitrary code running under the shared trusted Windows account, or a malicious trusted resolver violating its contract. No OS adversarial isolation claimed.

## Agent workflow (Windows/ReMCP)

One-time trusted operator provisions existing credentials, schema and generation; explicitly add only needed new action names to each grant. See tasks/CC-C-DEC-004-Delivery.md for credential bootstrap. When a real authorized lifecycle resolver is available, agents may run these through ReMCP start_process with the authorized device and CMD input redirection to their credential file. No manual operator clicks per report. Replace placeholders with actual authorized local file paths, and numbers with known measurements. These examples are synthetic; do not enter invented metrics into production.

```bat
py -3.11 "<checkout>\agent_control.py" telemetry-status < "<credential-file>"
py -3.11 "<checkout>\agent_control.py" telemetry-report --sequence 1 --metric input_chars=1200:PARTIAL --metric tool_calls=7:PARTIAL --metric assistant_messages=UNKNOWN < "<credential-file>"
py -3.11 "<checkout>\agent_control.py" telemetry-checkpoint --sequence 2 --reason TIME_CHECKPOINT --metric input_chars=1800:PARTIAL --metric tool_calls=9:PARTIAL < "<credential-file>"
py -3.11 "<checkout>\agent_control.py" telemetry-history --limit 10 < "<credential-file>"
py -3.11 "<checkout>\agent_control.py" telemetry-status --agent W < "<coordinator-credential-file>"
```

All counts are cumulative for the current generation, not delta since last checkpoint. Sequence is nonnegative integer increasing per generation (start at 1 recommended). Status returns last_report_sequence (null if none); use next sequence for new report; retry exactly the same arguments/sequence if uncertain. No arbitrary free text, URLs, raw tool result, secrets or percentage field. Accepted metric names: the 16 REPORT_METRICS of context_telemetry, excluding github_events and github_checkpoint_events. Format --metric name=integer:PARTIAL or name=integer:FULL_GENERATION, or name=UNKNOWN. FULL_GENERATION requires actual coverage of the specific metric from start of generation through report; not context-window coverage. Missing metrics become UNKNOWN, explicit zero is valid only when known, and no known metrics is a valid all-UNKNOWN report/checkpoint. Do not copy conversation history, estimate missing statistics as measured, or claim complete GitHub operations from shared account activity. Character counts use the same Unicode code-point convention as DEC-005; tool durations are summed observed milliseconds, sizes are bytes. Existing separate source values never merged.

At checkpoint, report any available cumulative numbers using telemetry-checkpoint, with --reason IN_PROGRESS/TASK_COMPLETE/TIME_CHECKPOINT/CONTEXT_RISK/LOST_CONTEXT/SERVICE_LIMIT/OTHER and optional --assessment UNKNOWN (default)/NORMAL_OBSERVED/CONTEXT_RISK_CONFIRMED. Last label only for actual observed context risk/loss, not a numeric threshold, 15-minute limit or service limit. The base validates consistency. This checkpoint is telemetry metadata only, **not** release_turn, event submission, completion of work, approval, handoff, or transport. Normal GitHub checkpoint/release protocol still applies separately. Checkpoint ID is derived from project/agent/generation/sequence, not agent text. Report and checkpoint commit together. An existing exact report may be upgraded to a checkpoint while still latest; an exact checkpoint retry returns DUPLICATE even after later reports; conflicting label/metrics or newly creating a checkpoint from a stale report are rejected. No mutation on failed combined operation.

Status returns bounded typed fields for current generation (logical IDs, role/model/mode/work code, last report sequence, allowlisted metrics/source/quality/coverage). History limit 1..50 (default 20), newest first, --before next_before for pagination; returns only logical ID, seq, reason/assessment/assessor and numeric snapshot. Git pointers, URL, lease, raw body, config, policy and exceptions excluded. No context usage number: always UNKNOWN. Identifier fields are trusted logical codes, not secrets; as with base, do not encode personal data or tokens as logical IDs. Result JSON: ACCEPTED/DUPLICATE/FOUND exit 0; REJECTED exit 2. Generic errors are redacted. No actual ReMCP invocation/provisioning or real calibration in this assignment.

## Verification

Windows-only CI run 46627479500, job 142572895851, exact code/test SHA f9d5533ed2f3834864d8a3d585324703676b4432. Syntax passed; final test outcome pending at checkpoint. New tests 25, existing affected suites test_agent_control (30) and test_context_telemetry (29). No repeated Chrome/transport tests or Linux. Integration owner adds test_telemetry_reporting to permanent Windows regression after accepting actual resolver contract. No active local processes.
