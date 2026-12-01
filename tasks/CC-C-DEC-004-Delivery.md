# CC-C DEC-004 — AGENT_CONTROL_INTERFACE (implementation checkpoint)

Baseline: b3a52976e59164a0b8f5b7f816cef540eaaf1772; scope new agent_control.py, tests and this document. Windows only. No local host or PWG changes.

## Gap and design
The accepted send_message.py/resume_agent.py use queue.sqlite3/config.json, while the actual operator panel uses operator-queue.sqlite3/operator.json under %LOCALAPPDATA%/AST-Command-Center/operator. Running the previous CLIs against the panel home cannot address its queue. Existing operator CLI/status expose all targets or support privileged manual claim/finish/reconcile; those are not agent entrypoints.

agent_control.py attaches the already initialized operator database and reuses cc_requests.send/reserve_resume/inspect_resume and Queue.pause_project. No new HTTP server, polling loop, queue, browser action, config write, or recovery. It reads a separate operator-provisioned grant policy (agent-access.json) in that home; never auto-creates it. Credential comes through stdin, not argv, and binds exact project/actor, current route digest, expiry, explicit action/event types/recipient list. Worker status is own inbound/outbound only; coordinator status is scoped to the granted project. No raw target URLs, lease, event body, path, detail, config, key or token returned. Operator remains responsible for creating chats, mapping, configuration, unpause, manual delivery and reconciliation. No READY/SENT/transport control in agent CLI.

Security boundary: this is application-level authorization for cooperative agents through the local trusted Windows/ReMCP account. It is not a security sandbox against code with arbitrary access to that account, database, other credential files, policy or trusted Git branch. Separate OS principals/ACL or a privileged broker would be needed for adversarial isolation. Existing GitHub polling remains trusted-source based and is not an authentication scheme for individual GitHub authors. The operator must provision, isolate and rotate grants; no automatic granting by agents. No actual deployment or transport is authorized by this decision.

## Integration
Windows CI and final usage examples pending. No new public GitHub event schema. MANUAL_ONLY; real readiness remains UNKNOWN. No local slot acquired.
