# CC-C DEC-004 — AGENT_CONTROL_INTERFACE

Baseline: b3a52976e59164a0b8f5b7f816cef540eaaf1772; scope new agent_control.py, tests and this document. Windows only. No local host or PWG changes.

## Gap and design
The accepted send_message.py/resume_agent.py use queue.sqlite3/config.json, while the actual operator panel uses operator-queue.sqlite3/operator.json under %LOCALAPPDATA%/AST-Command-Center/operator. Running the previous CLIs against the panel home cannot address its queue. Existing operator CLI/status expose all targets or support privileged manual claim/finish/reconcile; those are not agent entrypoints.

agent_control.py attaches the already initialized operator database and reuses cc_requests.send/reserve_resume/inspect_resume and Queue.pause_project. No new HTTP server, polling loop, queue, browser action, config write, or recovery. It reads a separate operator-provisioned grant policy (agent-access.json) in that home; never auto-creates it. Credential comes through stdin, not argv, and binds exact project/actor, current route digest, expiry, explicit action/event types/recipient list. Worker status is own inbound/outbound only; coordinator status is scoped to the granted project. No raw target URLs, lease, event body, path, detail, config, key or token returned. Operator remains responsible for creating chats, mapping, configuration, unpause, manual delivery and reconciliation. No READY/SENT/transport control in agent CLI.

Security boundary: this is application-level authorization for cooperative agents through the local trusted Windows/ReMCP account. It is not a security sandbox against code with arbitrary access to that account, database, other credential files, policy or trusted Git branch. Separate OS principals/ACL or a privileged broker would be needed for adversarial isolation. Existing GitHub polling remains trusted-source based and is not an authentication scheme for individual GitHub authors. The operator must provision, isolate and rotate grants; no automatic granting by agents. No actual deployment or transport is authorized by this decision.

## Integration
Windows CI evidence and operator provisioning/ReMCP usage below. No new public GitHub event schema. MANUAL_ONLY; real readiness remains UNKNOWN. No local slot acquired.


## One-time provisioning (operator only; not performed in this assignment)

Use the installed, verified checkout and the existing operator home. Do not initialize a second queue. Register the conversation routes and configured source once using the existing operator workflow. While globally paused, the operator or explicitly authorized administrator creates one credential per actor/project and grants only the required operations. Save agent-access.json beside operator.json; the schema is deliberately separate so ordinary panel saves cannot overwrite permissions. The raw credential is never stored in JSON, Git, an agent prompt, or a ReMCP tool argument. Give the agent only the authorized credential-file locator through local bootstrap; access to that file is a capability.

The following is an operator-side Python provisioning example (run locally outside the repository only after explicitly checking the values). It reads the already registered actor route, creates a random token in a new local file and atomically updates the policy; no actual token is printed. The example grants a worker status/send/reserve/status of own resume/cancel own resume. For a coordinator, set role to coordinator, explicitly include pause-project if desired, TASK_ASSIGNED and the authorized recipient IDs. Choose a suitable expiry. Perform provisioning exclusively while globally paused; no concurrent policy edits. Preserve local ACLs, never publish the files. Use a new credential filename for rotation, remove the old grant by operator-authorized atomic policy replacement, and retain/delete the old file according to local security practice. Do not give workers the operator CLI or other agents' credentials.

```python
import hashlib, json, os, secrets, sqlite3, time
from pathlib import Path

home = Path(os.environ["LOCALAPPDATA"]) / "AST-Command-Center" / "operator"
project, agent = "P", "W"            # replace with explicitly authorized IDs
recipients = ["C"]
role = "worker"
actions = ["status", "send", "reserve", "resume-status", "cancel-resume"]
event_types = ["REPORT_READY", "CHECKPOINT_READY", "TURN_RELEASED", "BLOCKED"]
expires_at = int(time.time()) + 86400  # example; operator selects expiry
credential_dir = home / "agent-credentials"
credential_path = credential_dir / "P-W-example.credential"  # unique name

db_path = home / "operator-queue.sqlite3"
assert db_path.is_file() and (home / "operator.json").is_file()
with sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True) as db:
    assert db.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0] == "1"
    route, = db.execute("SELECT url FROM agents WHERE project=? AND id=?",
                        (project, agent)).fetchone()
    for recipient in recipients:
        assert db.execute("SELECT 1 FROM agents WHERE project=? AND id=?",
                          (project, recipient)).fetchone()
policy_path = home / "agent-access.json"
policy = json.loads(policy_path.read_text(encoding="utf-8-sig")) if policy_path.exists() else {"version":1,"grants":[]}
assert policy["version"] == 1
assert not any(g["project"]==project and g["agent"]==agent for g in policy["grants"])
token = secrets.token_urlsafe(32)
grant = dict(token_sha256=hashlib.sha256(token.encode("ascii")).hexdigest(),
             project=project, agent=agent, role=role,
             route_sha256=hashlib.sha256(route.encode("utf-8")).hexdigest(),
             expires_at=expires_at, actions=actions, recipients=recipients,
             event_types=event_types)
credential_dir.mkdir(exist_ok=True)
with credential_path.open("x", encoding="ascii") as f:
    f.write(token)
policy["grants"].append(grant)
tmp = home / ("agent-access-" + secrets.token_hex(8) + ".tmp")
with tmp.open("x", encoding="utf-8") as f:
    json.dump(policy, f, indent=2)
os.replace(tmp, policy_path)
del token
```

A failed provisioning after credential-file creation leaves an ungranted file, not active authority. Resolve as operator; never overwrite another actor's grant. On an OS account shared by all ReMCP sessions this file isolation is procedural, not a hard multi-tenant boundary; OS-level isolation or a privileged broker is required if agents are not mutually trusted. Expiry/revocation is checked for each SQLite transaction. Changing the actor route invalidates the grant. A changed trusted source configuration during Git verification stops admission. Policy and source reconfiguration must be explicit, globally paused and coordinated.

## ReMCP agent commands (Windows CMD; no actual local invocation here)

Use ReMCP start_process with the authorized device ID and one command string. Use CMD input redirection to the credential file, not an argv token or a terminal echo. Replace placeholders with the verified checkout, authorized local credential locator, and exact Git event metadata. If ReMCP returns a running PID, read_process_output for that PID until exited (exit 0/2). No persistent listener and no other panel/dispatcher process. Default home is the panel home; --home before the subcommand is available only for an explicitly authorized alternate operator home (e.g. isolated fixture). Do not use the legacy queue home.

```bat
py -3.11 "<checkout>\agent_control.py" status < "<credential-file>"
py -3.11 "<checkout>\agent_control.py" send --recipient C --event-id report1 --correlation-id report-turn1 --release-correlation-id task-turn1 --repository owner/repo --commit FULL_EVENT_COMMIT_SHA --path events/report1.json < "<credential-file>"
py -3.11 "<checkout>\agent_control.py" reserve --recipient C --event-id cp1 --correlation-id checkpoint-turn1 --release-correlation-id task-turn1 --repository owner/repo --commit FULL_EVENT_COMMIT_SHA --path events/cp1.json < "<credential-file>"
py -3.11 "<checkout>\agent_control.py" resume-status --release-correlation-id task-turn1 < "<credential-file>"
py -3.11 "<checkout>\agent_control.py" cancel-resume --release-correlation-id task-turn1 --reason SERVICE_LIMIT < "<credential-file>"
py -3.11 "<checkout>\agent_control.py" pause-project < "<coordinator-credential-file>"
```

The shell must be CMD for the redirection syntax; if running via PowerShell, invoke an equivalent explicitly quoted CMD command. Never run type/Get-Content without directing the credential to stdin. No token, private conversation URL, lease, or raw exception returned by the interface.

- status: JSON FOUND, own project/agent, role, allowed actions/recipients/event types, global and project pause, queue-state metadata (worker: own inbound/outbound; coordinator: own project). Latest 50 events and up to 50 agents, truncation flags. IDLE is not READY; mode MANUAL_ONLY and readiness UNKNOWN. No raw event body, path, detail, config, target URL, or credentials.
- send: verified immutable GitHub v2 event using existing cc_requests.send. Actor/project are derived exclusively from the grant; no --sender or --project override. Event sender/type/recipient and trusted source are checked. ACCEPTED or DUPLICATE confirms admission only; queue_state is not an assertion of delivery by this script.
- reserve: existing verified checkpoint intent; requires authorized CHECKPOINT_READY, exact earlier acknowledged release correlation and task. Same queue; no direct promotion, claim or transport.
- resume-status/cancel-resume: only own release; cancellation is irreversible and only for a known queue turn. No retry after uncertainty.
- pause-project: coordinator with explicit grant may set own project's pause; idempotent and cannot clear it or affect global/other-project pause.
- No registration/config mutation, unpause, READY, SENT, manual reservation/finish, reconciliation, or UI automation is exposed. These remain operator/monitor functions. No arbitrary prompt payload or direct SQL exposed to agents.

All commands return one JSON object. Exit 0 for ACCEPTED/DUPLICATE/FOUND, 2 for REJECTED. Admission and a later readback are distinct transactions; an interruption or grant revocation after admission can leave a valid event queued despite a rejected/no-response CLI result. Check status and safely resubmit the same immutable reference only if still authorized (deduplication), never interpret uncertainty as permission to resend an external message. A rejected resume may still admit its valid checkpoint notification under existing contract; never bypass the release/READY gates.

The actual ReMCP invocation and credential provisioning on the user host remain NOT_RUN under local-slot denial. This closes the missing scoped CLI and shared queue integration offline; normal autonomous delivery still depends on accepted real readiness/transport. No change to PWG, panel, monitor, existing send/resume entrypoints, GitHub source contract or shared core.

## Windows verification and handoff

- Baseline b3a52976e59164a0b8f5b7f816cef540eaaf1772; first tested code ea3234db02c41df105ef5ea7ca08d2793c41bc1c. Windows-only CI [46620905886](https://github.com/SirRosa/AST-Command-Center/actions/runs/46620905886), job 142550069155: 118/118 PASS (28 new interface tests + 90 affected regression), syntax PASS, logs verified.
- Final code 868e5b53e143c30db8fb5b8b6d7ce74e5c34c9e0; Windows-only CI [46621452540](https://github.com/SirRosa/AST-Command-Center/actions/runs/46621452540), job 142551952268: SUCCESS, 120/120 PASS (30 new interface tests + 90 affected regression), syntax PASS, actual job logs verified. Final code adds trusted-source revalidation, concurrent admission and granted-scope metadata. No Linux runs.
- Temporary branch-specific CI workflow removed after final run began; final delivery delta contains only agent_control.py, test_agent_control.py and this report. Integrator should add test_agent_control to permanent Windows regression command on integration, not modify CC-D panel scope.
- No local host or slot used; no actual credential provisioning, ReMCP invocation, live transport, UI or PWG changes. No core changes. No active local processes. Application-level permission model on shared Windows account, not adversarial process isolation. Actual readiness and automatic transport remain NOT_VERIFIED/MANUAL_ONLY.

**Final status: AGENT_CONTROL_INTERFACE COMPLETE_OFFLINE_SCOPED.** Local ReMCP invocation/provisioning and live transport NOT_RUN. Integration awaits conductor; no implementation blocker in assigned offline scope.
