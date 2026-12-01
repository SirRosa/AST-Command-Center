# CC-C DEC-005 — CONTEXT_TELEMETRY_BASE

## Scope and design

Baseline e95800dc1dc4e78cac266fbb5023e9275bc700a3. Independent trusted local numeric-only API; no modifications to accepted DEC-004 code, README, queue, panel, adapter or permanent CI. Windows only. No local host or slot acquired, no PWG access or actual data accessed.

The module context_telemetry.py provides SQLite ct_* tables, optionally in the existing operator database (fixture verifies Queue state is unchanged), or a local telemetry-only database. It is not a second queue or dispatcher. There is no server, scheduler, agent control surface, chat history/response reader, browser action, export retrieval, private API, LLM or automatic handoff. No free text, message payload, private URLs, draft, raw tool result or credential is persisted. Identifiers must be purpose-issued logical codes, not secrets, titles, chat URLs or personal data. A local trusted caller must ensure this; an ID syntax check cannot distinguish an arbitrary string that is secretly a token. Do not commit the SQLite database.

## Measurement model

The key is project/agent/generation, scoped and explicitly registered with worker/coordinator role and optional known model, mode, work kind. Metadata is immutable within one generation; unknown values are null, and changed model/mode/work classification should be explicitly represented by a comparable new generation rather than retroactively relabelled. This is a measurement namespace, not chat lifecycle creation/routing. There is no generation migration or current-route ownership change.

- CC_DISPATCHER / MEASURED_SCOPED: positively verified delivered event receipts count dispatcher messages. Sum lengths only if actual delivered character count is supplied; uncertain/queued/not-sent or unverified delivery adds nothing. The separately verified completed-turn receipt counts dispatcher-managed completed turns, not general conversation turns. A SENT receipt does not itself prove a completed turn.
- LOCAL_INSTRUMENTATION / MEASURED_SCOPED: explicit measured operation receipts (TOOL, REPO_READ, REPO_WRITE, COMMIT, CI_RUN), one tool call plus category if applicable, optional actual elapsed ms/input bytes/result bytes. Record one receipt per actual tool operation with the most specific category; do not record the same operation again as TOOL. Local checkpoint records are also counted. Unknown dimensions are not manufactured. Partial sums are observed lower bounds, not full totals.
- GITHUB_VERIFIED / VERIFIED_PROTOCOL_ARTIFACT: use existing cc_requests.verified_event against explicitly authorized source config, immutable branch ancestry and event/document checks. Count verified logical events and checkpoint events only; bind each event explicitly to the correct generation and logical sender. A shared account author, commit count or CI actor is not evidence that the logical agent performed all Git/CI operations. No general GitHub history scan or operation inference. A verified Git checkpoint reference can be attached once to a local checkpoint; only repo, full commit SHA and event ID are retained as a pointer, not document body.
- AGENT_REPORT / DECLARED; OPERATOR_REPORT / OPERATOR_SUPPLIED; USER_EXPORT_AGGREGATE / USER_SUPPLIED_AGGREGATE: caller submits numeric cumulative snapshot from that named source. This last source means numbers already supplied from an official user-provided export, not automatic export import/retrieval. Optional importer is out of this base scope.

Metric inventory: user_messages, dispatcher_messages, assistant_messages, input_chars, output_chars, dispatcher_chars, turns, checkpoints, tool_calls, tool_ms, repo_reads, repo_writes, commits, ci_runs, tool_input_bytes, tool_result_bytes, github_events, github_checkpoint_events. All counts nonnegative integers; character count means Unicode code points according to the agreed measurement method; caller must use a consistent counting method across comparable reports. Tool duration is summed observed operation duration, not elapsed wall time, bytes are actual transferred sizes when known. Tool calls and category counts overlap intentionally. A commit operation receipt is not a repo read or the sum of all operations.

Each metric returns a state and per-source value, quality and coverage. FULL_GENERATION is a claim of coverage of that metric, not actual context coverage or proof the declaration is correct. PARTIAL is observed/reported subset. UNKNOWN is null; missing is not zero. Never sum or automatically pick a total across possibly overlapping sources. Full generation declarations must cover the named metric from start through the report point. Sequence is per source/generation, strictly increasing; retries with identical sequence/digest are idempotent, conflicting/stale reports rejected. Omitted metric becomes UNKNOWN for that source at the next snapshot; explicit zero is valid. Decrease under unchanged known coverage is rejected; changing coverage or reporting UNKNOWN is allowed but not merged with previous totals. Receipt IDs are immutable per project/source; duplicate retries do not increment, conflicts and reattribution fail closed. Local checkpoints are immutable, with snapshots captured transactionally and explicit source/quality/coverage retained.

## Trusted integration API (future panel, monitor, agent-control and handoff)

Examples use invented logical IDs only. Construct with a local path chosen by the trusted operator. Do not expose this library directly as an unauthenticated remote CLI or allow arbitrary untrusted source lists/identity/receipt claims. Bind these arguments using accepted scope authorization and actual generation/receipt ownership in the future integration; this delivery does not alter DEC-004 grant policy or route configuration. Do not pass an actual URL or transcript into these methods.

```python
from context_telemetry import Telemetry

t = Telemetry(local_database_path)
t.register_generation("P", "W", "G1", role="worker",
                      model="model-a", mode="mode-a", work_kind="code")
# From trusted dispatcher after actual positively verified receipt:
t.record_delivery("P", "W", "G1", "event1", outcome="SENT",
                  verified=True, char_count=120)
# From trusted lifecycle owner after verification of completed turn:
t.record_turn("P", "W", "G1", "turn1", verified=True)
# From actual instrumentation; not guessed from account activity:
t.record_operation("P", "W", "G1", "op1", kind="REPO_READ",
                   elapsed_ms=30, result_bytes=4096)
# Authorized numeric declaration, not chat scraping:
t.report("P", "W", "G1", source="AGENT_REPORT", sequence=1, metrics={
    "user_messages": {"value": 4, "coverage": "FULL_GENERATION"},
    "assistant_messages": {"value": None, "coverage": "UNKNOWN"},
    "input_chars": {"value": 1200, "coverage": "PARTIAL"},
})
# Explicit checkpoint from authorized assessor:
t.checkpoint("P", "W", "G1", "cp1", reason="TIME_CHECKPOINT",
             assessment="UNKNOWN")
generations = t.generations("P", "W", limit=50)
latest = t.snapshot("P", "W", "G1")
history = t.history("P", "W", "G1", limit=50)
advice = t.calibrate("P", "W", "G1", source="AGENT_REPORT")
```

record_github_event(project, agent, generation, sources=trusted_configured_sources, reference=verified_reference_fields) reuses the cc_requests reference shape: project, sender, recipient, event_id, correlation_id, release_correlation_id, repository, commit, path. It verifies independently and stores only deduplicated numeric evidence and pointer. checkpoint(..., github_event=event_id) requires the previously verified checkpoint event in the same generation. For the future panel, history returns checkpoint reason, assessment, assessor, immutable metric snapshot and optional Git repo/commit/event pointer; build a link only to that verified commit, not a chat. Page history with next_before (newest checkpoint first), generation listing with next_after (lexical ID, not chronology). Generation history survives restart. Snapshot exposes context_usage=UNKNOWN always; never show a context percentage.

## Empirical calibration and limitations

Reason labels: IN_PROGRESS, TASK_COMPLETE, TIME_CHECKPOINT, CONTEXT_RISK, LOST_CONTEXT, SERVICE_LIMIT, OTHER. Assessment UNKNOWN / NORMAL_OBSERVED / CONTEXT_RISK_CONFIRMED; nonunknown requires explicit AGENT/CONDUCTOR/OPERATOR assessor. A context-risk label cannot arise from the 15-minute checkpoint, service limit, completion or a numeric threshold alone. Other ending reasons do not count as risk examples. Only a genuinely explicitly observed normal checkpoint (IN_PROGRESS or TASK_COMPLETE) can enter the normal comparison set; a generation with any recorded context-risk reason is excluded from that set.

Conservative baseline compares one source at a time; require same project, role, known model/mode/work kind and full-generation input_chars, output_chars, tool_calls, tool_result_bytes. Missing/partial current metadata => UNKNOWN. Select latest comparable labelled checkpoint per historical generation, exclude current generation and don't double-count repeated checkpoints. Require at least three distinct generations of each class as a minimum evidence rule, not a context limit; until then CALIBRATING. Even after this minimum, overlapping empirical bands => CALIBRATING (no defensible separation). Return normal observed maximum and context-risk observed minimum/maximum for each metric with cohort count, sampled checkpoint/assessor/values, source quality and current values. With separated bands: NORMAL if all current metrics at or below normal maxima, WATCH if any exceed normal maxima, HANDOFF_RECOMMENDED if all reach the respective observed risk minima. This is a conservative comparison of numeric evidence, not a proven prediction; no universal limit or percentage. No mutation of queue, route or agent lifetime occurs. Sparse data and conservative multidimensional rule can miss real risk; independent human/agent observations still govern handoff.

With at least four generations in each class, descriptive leave-one-generation-out backtest retains minimum three training generations per class and counts misses, WATCH-only risks, false alerts and abstentions. It is retrospective and not a validated error rate on real work. Synthetic fixture validates algorithm and edge cases only, not real model reliability. Do not pool incompatible sources or interpret FULL_GENERATION as model context usage. Real calibration must start UNKNOWN/CALIBRATING and use actually collected authorized measurements.

## Evidence

First Windows CI 46625073978 / job 142564527329: 27/27 synthetic tests PASS; syntax PASS. Verified actual logs, tested commit ff1281cc6115b3dd85fff7dc382ea3573ee3067d. Final code adds explicit completed-turn receipt and generation discovery, two additional fixtures. Final Windows CI [46625463813](https://github.com/SirRosa/AST-Command-Center/actions/runs/46625463813), job 142565899238: SUCCESS, 29/29 PASS, syntax PASS, actual job logs verified; exact tested commit a478cc79906bf03c4c076b8793396a3e57da5417. No Linux/local tests. No production deployment, credential provisioning, real telemetry collection, UI integration or actual context-risk validation performed. Integration owner can import only new module, test and report; add test_context_telemetry to permanent Windows workflow when integrated. Do not gate communication acceptance on telemetry. 

Temporary branch-specific workflow removed after successful verification. Final delta is limited to the module, synthetic test suite and this report. **CONTEXT_TELEMETRY_BASE: COMPLETE_OFFLINE_SCOPED.** Real data collection, calibration and UI/agent-control integration remain NOT_RUN; no implementation blocker in assigned scope. No active local processes or acquired slots.
