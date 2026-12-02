"""DEC-004: scoped, local agent entrypoint for the existing operator queue.

The operator provisions credentials and grants once. This CLI does not own
transport, configuration, registration, recovery, or a dispatcher. The policy
is an application-level boundary, not a sandbox against the Windows account
that can already edit the database, trusted Git source or operator code.
"""
import contextlib
import hashlib
import hmac
import json
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from command_center import HOME, ID, Queue, TYPES, require
from cc_requests import (Parser, CANCEL_REASONS, identifier, route_digest, send,
                         reserve_resume, inspect_resume)

from telemetry_reporting import TELEMETRY_ACTIONS, add_commands, execute_telemetry

OPERATOR_HOME = HOME / "operator"
POLICY = "agent-access.json"
DB = "operator-queue.sqlite3"
CONFIG = "operator.json"
TOKEN = re.compile(r"[A-Za-z0-9_-]{43,128}")
DIGEST = re.compile(r"[0-9a-f]{64}")
ACTIONS = {"status", "send", "reserve", "resume-status", "cancel-resume", "pause-project"} | TELEMETRY_ACTIONS
WORKER_TYPES = TYPES - {"TASK_ASSIGNED"}
GRANT_FIELDS = {"token_sha256", "project", "agent", "role", "route_sha256",
                "expires_at", "actions", "recipients", "event_types"}
EVENT_STATES = {"QUEUED", "DISPATCHING", "DELIVERED", "UNCERTAIN", "BLOCKED",
                "RECORDED", "CANCELLED"}
AGENT_STATES = {"IDLE", "WORKING", "DISPATCHING", "UNCERTAIN", "BLOCKED",
                "CREATING", "CHECKPOINT", "WAITING", "COMPLETED", "INTERRUPTED"}
RESUME_STATES = EVENT_STATES | {"AWAITING_RECEIPT", "PENDING_APPROVAL", "PROMOTED", "INVALIDATED",
                               "NOT_REGISTERED"}
RESUME_REASONS = set(CANCEL_REASONS) | {
    "EXPIRED", "ROUTING_CHANGED", "AGENT_NOT_IDLE", "AGENT_NOT_DISPATCHING",
    "PENDING_INBOUND", "NEWER_ACTIVITY", "TURN_NOT_CONFIRMED", "TASK_MISMATCH",
    "TURN_ORDER_UNKNOWN", "COMPETING_RELEASE", "GENERATION_CHANGED",
    "CHECKPOINT_UNVERIFIED", "LOCAL_ID_COLLISION", "UNAUTHORIZED_RESULT",
}
PAGE_LIMIT = 50


def read_json(path, limit=262144):
    # Bound configuration reads; neither a path nor raw JSON may enter output.
    with path.open("rb") as f:
        data = f.read(limit + 1)
    require(len(data) <= limit, "configuration too large")
    def unique_pairs(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, "duplicate JSON key")
            result[k] = v
        return result
    return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_pairs)


def checked_list(value, allowed=None):
    require(isinstance(value, list) and len(value) <= 256, "invalid grant list")
    for item in value:
        identifier(item)
        require(allowed is None or item in allowed, "invalid grant value")
    require(len(set(value)) == len(value), "duplicate grant value")


def authenticate(home, token_digest, action):
    """Match exactly one operator-issued credential; never trust a claimed ID."""
    data = read_json(home / POLICY)
    require(isinstance(data, dict) and set(data) == {"version", "grants"}
            and type(data["version"]) is int and data["version"] == 1
            and isinstance(data["grants"], list) and len(data["grants"]) <= 256,
            "invalid access policy")
    matches, seen = [], set()
    for g in data["grants"]:
        require(isinstance(g, dict) and set(g) == GRANT_FIELDS, "invalid grant")
        for key in ("project", "agent"):
            identifier(g[key])
        require(g["role"] in ("worker", "coordinator"), "invalid role")
        require(all(isinstance(g[k], str) and DIGEST.fullmatch(g[k])
                    for k in ("token_sha256", "route_sha256")), "invalid digest")
        require(type(g["expires_at"]) is int and g["expires_at"] > 0, "invalid expiry")
        checked_list(g["actions"], ACTIONS)
        checked_list(g["recipients"])
        checked_list(g["event_types"], TYPES if g["role"] == "coordinator" else WORKER_TYPES)
        require(g["agent"] not in g["recipients"], "self recipient")
        require(g["role"] == "coordinator" or "pause-project" not in g["actions"],
                "worker cannot pause project")
        require(g["token_sha256"] not in seen, "duplicate credential")
        seen.add(g["token_sha256"])
        if hmac.compare_digest(g["token_sha256"], token_digest):
            matches.append(g)
    require(len(matches) == 1, "credential not authorized")
    grant = matches[0]
    require(time.time() < grant["expires_at"] and action in grant["actions"],
            "grant expired or action denied")
    return grant


class ScopedQueue(Queue):
    """Attach existing operator database, never initialize/recover another queue.

    Existing methods execute through db(), which rechecks the local grant and
    actor's registered route inside every SQLite transaction. The new interface
    exposes only selected methods; raw Queue and operator CLI remain trusted
    operator surfaces. Policy updates must be atomic, while paused.
    """
    def __init__(self, home, token_digest, grant, action):
        self.home = home
        self.path = home / DB
        self.token_digest = token_digest
        self.grant = grant
        self.action = action
        self.bound_sources = None
        require(self.path.is_file() and (home / CONFIG).is_file(),
                "operator database not initialized")

    def validate_scope(self, c):
        current = authenticate(self.home, self.token_digest, self.action)
        require(current == self.grant, "grant changed")
        row = c.execute("SELECT url FROM agents WHERE project=? AND id=?",
                        (current["project"], current["agent"])).fetchone()
        require(row is not None and hmac.compare_digest(route_digest(row["url"]),
                                                        current["route_sha256"]),
                "actor mapping changed or unregistered")
        from generation_ingress import scoped_binding
        scoped_binding(c,current,self.action)
        if self.bound_sources is not None:
            require(sources_for(self.home,current["project"]) == self.bound_sources,
                    "trusted source changed")

    @contextlib.contextmanager
    def db(self):
        require(self.path.is_file(), "operator database unavailable")
        with super().db() as c:
            self.validate_scope(c)
            yield c

    def _ingest_transaction(self,c,event,repo,*,proof=None):
        g = self.grant
        require(self.action in ("send", "reserve") and event["project_id"] == g["project"]
                and event["sender"] == g["agent"] and event["recipient"] in g["recipients"]
                and event["type"] in g["event_types"], "event outside grant")
        # Enforce the same actor scope inside the existing transaction, also
        # when checkpoint admission and resume intent must commit together.
        return super()._ingest_transaction(c,event,repo,proof=proof)

    def submit_pinned(self,sources,**reference):
        """Only authenticated send can supply the central gate's proof."""
        from generation_ingress import scoped_binding,verify_pin
        from cc_requests import verified_event
        require(self.action=="send" and self.bound_sources is not None
                and self.bound_sources==sources,"source binding required")
        with self.db() as c:
            binding=scoped_binding(c,self.grant,self.action)
        if binding is None:
            # Preserve accepted legacy behavior and its test seams.
            require(reference.get("fixture_attempt") is None,"fixture attempt not valid in legacy mode")
            reference.pop("fixture_attempt",None)
            e=verified_event(sources,**reference)
            accepted=self.ingest(e,reference["repository"])
            with self.db() as c:
                row=c.execute("SELECT state FROM events WHERE id=?",(e["event_id"],)).fetchone()
                state=row["state"]
        else:
            e,pin=verify_pin(sources,binding,reference)
            with self.db() as c:
                accepted=self._ingest_transaction(c,e,reference["repository"],
                                                 proof=(self.grant,pin,sources))
                state=c.execute("SELECT state FROM events WHERE id=?",(e["event_id"],)).fetchone()["state"]
                self.validate_scope(c)
        return dict(result="ACCEPTED" if accepted else "DUPLICATE",
                    event_id=e["event_id"],queue_state=state)


def sources_for(home, project):
    data = read_json(home / CONFIG)
    require(isinstance(data, dict) and isinstance(data.get("sources"), list)
            and all(isinstance(s, dict) for s in data["sources"]), "invalid source config")
    sources = [s for s in data["sources"] if s.get("project") == project]
    require(len(sources) == 1, "project source missing or ambiguous")
    return sources


def safe_id(value):
    return value if isinstance(value, str) and ID.fullmatch(value) else None


def safe_state(value, allowed):
    return value if isinstance(value, str) and value in allowed else "UNKNOWN"


def status(q):
    g = q.grant
    project, agent = g["project"], g["agent"]
    wide = g["role"] == "coordinator"
    with q.db() as c:
        global_pause = c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()
        require(global_pause is not None and global_pause[0] in ("0", "1"), "invalid queue settings")
        project_paused = c.execute("SELECT 1 FROM project_pauses WHERE project=?", (project,)).fetchone() is not None
        a_sql = "SELECT id,state,correlation FROM agents WHERE project=?"
        a_args = (project,)
        if not wide:
            a_sql += " AND id=?"
            a_args += (agent,)
        a_rows = c.execute(a_sql+" ORDER BY id LIMIT ?", a_args+(PAGE_LIMIT+1,)).fetchall()

        # Filter by project in SQLite before reading metadata. A worker sees
        # only their own inbound/outbound events. Never project raw bodies.
        e_sql = """SELECT id,recipient,state,local_resume,
            json_extract(body,'$.sender') AS sender,
            json_extract(body,'$.type') AS kind,
            json_extract(body,'$.task_id') AS task,
            json_extract(body,'$.correlation_id') AS correlation
            FROM events WHERE project=?"""
        e_args = (project,)
        if not wide:
            e_sql += " AND (recipient=? OR json_extract(body,'$.sender')=?)"
            e_args += (agent, agent)
        e_rows = c.execute(e_sql+" ORDER BY seq DESC LIMIT ?", e_args+(PAGE_LIMIT+1,)).fetchall()
        agents = [{"agent_id": safe_id(x["id"]), "queue_state": safe_state(x["state"], AGENT_STATES),
                   "correlation_id": safe_id(x["correlation"])} for x in a_rows[:PAGE_LIMIT]]
        events = [{"event_id": safe_id(x["id"]), "sender": safe_id(x["sender"]),
                   "recipient": safe_id(x["recipient"]), "type": safe_state(x["kind"], TYPES | {"RESUME_LOCAL"}),
                   "task_id": safe_id(x["task"]), "correlation_id": safe_id(x["correlation"]),
                   "queue_state": safe_state(x["state"], EVENT_STATES),
                   "local_resume": x["local_resume"] == 1} for x in e_rows[:PAGE_LIMIT]]
        from self_address import own_route
        return dict(result="FOUND", project_id=project, agent_id=agent, role=g["role"],
                    self_address=own_route(c,g),
                    mode="MANUAL_ONLY", readiness="UNKNOWN",
                    allowed_actions=sorted(g["actions"]), allowed_recipients=sorted(g["recipients"]),
                    allowed_event_types=sorted(g["event_types"]),
                    global_paused=global_pause[0]=="1", project_paused=project_paused,
                    agents=agents, agents_truncated=len(a_rows)>PAGE_LIMIT,
                    events=events, events_truncated=len(e_rows)>PAGE_LIMIT)


def known_release(q, release):
    """A cancellation tombstone may only name the actor's actual queue turn."""
    identifier(release)
    g = q.grant
    with q.db() as c:
        known = c.execute("""SELECT 1 FROM events WHERE project=? AND recipient=?
            AND json_extract(body,'$.correlation_id')=? AND state IN ('DELIVERED','DISPATCHING','UNCERTAIN')""",
            (g["project"], g["agent"], release)).fetchone()
        require(known is not None, "unknown own turn")


def sanitized(raw):
    """Whitelist result fields rather than relay arbitrary diagnostic strings."""
    result = safe_state(raw.get("result"), {"ACCEPTED", "DUPLICATE", "REJECTED", "FOUND"})
    require(result != "UNKNOWN", "invalid result")
    out = {"result": result}
    for key in ("event_id", "checkpoint_event_id"):
        if key in raw:
            out[key] = safe_id(raw[key])
    if "queue_state" in raw:
        out["queue_state"] = safe_state(raw["queue_state"], EVENT_STATES)
    if "resume_state" in raw:
        out["resume_state"] = safe_state(raw["resume_state"], RESUME_STATES)
    if "reason" in raw:
        reason = raw["reason"]
        out["reason"] = None if reason is None else safe_state(reason, RESUME_REASONS)
    return out


class AgentParser(Parser):
    def __init__(self, *args, **kwargs):
        kwargs["allow_abbrev"] = False
        super().__init__(*args, **kwargs)


def main(argv=None, stdin=None, *, generation_resolver=None):
    parser = AgentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=OPERATOR_HOME,
                        help="Existing operator home; never creates a new queue.")
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("status")
    subs.add_parser("pause-project")
    for action in ("send", "reserve"):
        p = subs.add_parser(action)
        for key in ("recipient", "event-id", "correlation-id", "repository", "commit", "path"):
            p.add_argument("--"+key, required=True)
        p.add_argument("--release-correlation-id", required=action=="reserve")
        if action=="send":
            p.add_argument("--fixture-attempt",help="Non-secret explicit fixture turn identity; never a credential")
    for action in ("resume-status", "cancel-resume"):
        p = subs.add_parser(action)
        p.add_argument("--release-correlation-id", required=True)
        if action=="cancel-resume":
            p.add_argument("--reason", choices=CANCEL_REASONS, required=True)
    add_commands(subs)
    args = vars(parser.parse_args(argv))
    home, action = args.pop("home"), args.pop("action")
    try:
        # Never a command line flag, environment variable, terminal prompt, or
        # returned field. ReMCP passes a locally provisioned file through stdin.
        stream = sys.stdin if stdin is None else stdin
        require(not stream.isatty(), "credential pipe required")
        token = stream.read(257)
        require(len(token)<257 and TOKEN.fullmatch(token.strip()), "invalid credential")
        token_digest = hashlib.sha256(token.strip().encode("ascii")).hexdigest()
        del token
        grant = authenticate(home, token_digest, action)
        q = ScopedQueue(home, token_digest, grant, action)
        project, agent = grant["project"], grant["agent"]
        # Check mapping before external Git fetch, and recheck in every write.
        with q.db():
            pass
        if action in TELEMETRY_ACTIONS:
            result = execute_telemetry(q, action, args, resolver=generation_resolver)
        elif action == "status":
            result = status(q)
        elif action == "pause-project":
            require(grant["role"] == "coordinator", "coordinator required")
            q.pause_project(project, True)
            result = dict(result="ACCEPTED", project_id=project, project_paused=True)
        elif action in ("send", "reserve"):
            require(args["recipient"] in grant["recipients"], "recipient denied")
            if action=="reserve":
                require("CHECKPOINT_READY" in grant["event_types"], "checkpoint denied")
            q.bound_sources = sources_for(home, project)
            method = send if action=="send" else reserve_resume
            if args.get("fixture_attempt") is None:
                args.pop("fixture_attempt",None)
            result = sanitized(method(q, q.bound_sources, project=project, sender=agent, **args))
        else:
            release = args["release_correlation_id"]
            if action == "cancel-resume":
                known_release(q, release)
            result = sanitized(inspect_resume(q, project, agent, release, cancel=args.get("reason")))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, sqlite3.Error,
            subprocess.SubprocessError, OverflowError):
        result = {"result": "REJECTED", "reason": "AUTHORIZATION_OR_VALIDATION_FAILED"}
    print(json.dumps(result, sort_keys=True))
    return 2 if result["result"] == "REJECTED" else 0


def scoped_script(argv, *, action=None, stdin=None):
    """Explicit aliases for send_message/resume_agent using the existing
    scoped agent entrypoint. No alternate credentials or unscoped fallback.
    """
    p=AgentParser(add_help=False)
    p.add_argument("--home",type=Path,default=OPERATOR_HOME)
    opts,rest=p.parse_known_args(list(argv))
    if action is None:
        aliases={"reserve":"reserve","status":"resume-status","cancel":"cancel-resume"}
        if not rest or rest[0] not in aliases:
            p.error("invalid resume action")
        action=aliases[rest.pop(0)]
    require(action in ("send","reserve","resume-status","cancel-resume"),"invalid scoped action")
    return main(["--home",str(opts.home),action,*rest],stdin=stdin)


if __name__ == "__main__":
    raise SystemExit(main())
