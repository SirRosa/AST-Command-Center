"""Script ingress. The v2 event remains the sole deliverable; resume intent is
local metadata attached to an existing checkpoint, NEVER a dispatchable job.
Public resume promotion requires conductor approval and independent readiness.
"""
import argparse
import hashlib
import json
import sqlite3
import subprocess
import time
from pathlib import Path

from command_center import HOME, ID, REPO, SHA, Queue, fetch_source, read_source_event, require

TTL_SECONDS = 900
CANCEL_REASONS = ("MANUAL_RESUME", "HANDOFF", "SERVICE_LIMIT", "CANCELLED",
                  "COMPLETED", "WAITING_DECISION", "BLOCKED")


def identifier(value):
    require(isinstance(value, str) and ID.fullmatch(value), "invalid identifier")
    return value


def load(home):
    home = Path(home)
    require((home / "queue.sqlite3").is_file(), "queue not initialized")
    config = json.loads((home / "config.json").read_text(encoding="utf-8"))
    require(isinstance(config, dict) and isinstance(config.get("sources"), list), "invalid configuration")
    return Queue(home / "queue.sqlite3"), config["sources"]


def verified_event(sources, *, project, sender, recipient, event_id,
                   correlation_id, release_correlation_id, repository, commit, path):
    for value in (project, sender, recipient, event_id, correlation_id):
        identifier(value)
    if release_correlation_id is not None:
        identifier(release_correlation_id)
    require(isinstance(repository, str) and REPO.fullmatch(repository), "invalid repository")
    require(isinstance(commit, str) and SHA.fullmatch(commit), "invalid commit")
    require(isinstance(path, str), "invalid path")
    matches = [
        s for s in sources if s.get("project") == project and s.get("repository") == repository
        and path == s.get("event_directory", "events") + "/" + event_id + ".json"
    ]
    require(len(matches) == 1, "source missing or ambiguous")
    e = read_source_event(fetch_source(matches[0]), path, commit)
    require(e["schema_version"] == 2, "explicit submission requires v2")
    expected = dict(project_id=project, sender=sender, recipient=recipient, event_id=event_id,
                    correlation_id=correlation_id, release_correlation_id=release_correlation_id)
    require(all(e[k] == v for k, v in expected.items()), "event identity mismatch")
    return e


def send(q, sources, **reference):
    e = verified_event(sources, **reference)
    accepted = q.ingest(e, reference["repository"])
    with q.db() as c:
        row = c.execute("SELECT state FROM events WHERE id=?", (e["event_id"],)).fetchone()
        # Admission status is distinct from queue/delivery state.
        state = row["state"]
    return dict(result="ACCEPTED" if accepted else "DUPLICATE",
                event_id=e["event_id"], queue_state=state)


def route_digest(url):
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def init_resume_metadata(c):
    # No payload, independent dispatcher or second delivery queue.
    c.execute("""CREATE TABLE IF NOT EXISTS cc_resume_intents (
        project TEXT NOT NULL, agent TEXT NOT NULL, release_id TEXT NOT NULL,
        checkpoint TEXT, checkpoint_seq INTEGER, route_digest TEXT,
        created REAL NOT NULL, expires REAL NOT NULL, state TEXT NOT NULL,
        reason TEXT, PRIMARY KEY(project,agent,release_id),
        UNIQUE(checkpoint))""")


def resume_row(c, project, agent, release_id):
    return c.execute("SELECT * FROM cc_resume_intents WHERE project=? AND agent=? AND release_id=?",
                     (project, agent, release_id)).fetchone()


def conflict(c, project, agent, checkpoint, checkpoint_seq, route, now, expires):
    if now >= expires:
        return "EXPIRED"
    a = c.execute("SELECT state,url FROM agents WHERE project=? AND id=?", (project, agent)).fetchone()
    if a is None or route_digest(a["url"]) != route:
        return "ROUTING_CHANGED"
    # Release is not evidence of UI readiness. IDLE is only a necessary condition.
    if a["state"] != "IDLE":
        return "AGENT_NOT_IDLE"
    for row in c.execute("SELECT id,seq,body,state FROM events WHERE project=? ORDER BY seq", (project,)):
        if row["id"] == checkpoint:
            continue
        e = json.loads(row["body"])
        inbound = e["recipient"] == agent
        outgoing = e["sender"] == agent
        if inbound and row["state"] in ("QUEUED", "DISPATCHING", "UNCERTAIN", "BLOCKED"):
            return "PENDING_INBOUND"
        # Conservatively invalidate on newer activity; it may be a task, decision,
        # handoff, completion, block, manual action recorded in GitHub, or a new turn.
        if row["seq"] > checkpoint_seq and (inbound or outgoing):
            return "NEWER_ACTIVITY"
    return None


def refresh(c, row, now):
    if row["state"] == "PENDING_APPROVAL":
        reason = conflict(c, row["project"], row["agent"], row["checkpoint"],
                          row["checkpoint_seq"], row["route_digest"], now, row["expires"])
        if reason:
            c.execute("UPDATE cc_resume_intents SET state='INVALIDATED',reason=? WHERE project=? AND agent=? AND release_id=?",
                      (reason, row["project"], row["agent"], row["release_id"]))
            row = resume_row(c, row["project"], row["agent"], row["release_id"])
    return row


def resume_result(row, result):
    return dict(result=result, checkpoint_event_id=row["checkpoint"],
                resume_state=row["state"], reason=row["reason"])


def reserve_resume(q, sources, *, now=None, **reference):
    e = verified_event(sources, **reference)
    require(e["type"] == "CHECKPOINT_READY" and e["release_turn"] and not e["requires_user"],
            "resume requires a releasing checkpoint without user intervention")
    release = e["release_correlation_id"]
    project, agent = e["project_id"], e["sender"]
    # Before ingesting a releasing checkpoint, verify the previously acknowledged
    # turn and task. In particular, a mismatched task must not unlock an agent.
    # The existing polling contract remains unchanged; do not undo a checkpoint
    # which polling already admitted. Recheck under the reservation transaction.
    with q.db() as c:
        candidates = [
            row for row in c.execute("SELECT body,state FROM events WHERE project=? AND recipient=?",
                                     (project, agent))
            if json.loads(row["body"])["correlation_id"] == release
        ]
        if len(candidates) != 1 or candidates[0]["state"] != "DELIVERED":
            return dict(result="REJECTED", checkpoint_event_id=e["event_id"],
                        resume_state="NOT_REGISTERED", reason="TURN_NOT_CONFIRMED")
        if json.loads(candidates[0]["body"])["task_id"] != e["task_id"]:
            return dict(result="REJECTED", checkpoint_event_id=e["event_id"],
                        resume_state="NOT_REGISTERED", reason="TASK_MISMATCH")
    # The checkpoint is a normal message to its recipient. Poll and CLI converge.
    # A later resume conflict does not undo this independently valid notification.
    q.ingest(e, reference["repository"])
    now = time.time() if now is None else now
    with q.db() as c:
        init_resume_metadata(c)
        previous = resume_row(c, project, agent, release)
        if previous:
            previous = refresh(c, previous, now)
            if previous["checkpoint"] == e["event_id"]:
                return resume_result(previous, "DUPLICATE")
            return resume_result(previous, "REJECTED")
        checkpoint = c.execute("SELECT seq FROM events WHERE id=?", (e["event_id"],)).fetchone()
        a = c.execute("SELECT state,url FROM agents WHERE project=? AND id=?", (project, agent)).fetchone()
        # Exactly one acknowledged earlier turn with the requested correlation.
        matching = []
        for row in c.execute("SELECT * FROM events WHERE project=? AND recipient=? AND seq<? ORDER BY seq",
                             (project, agent, checkpoint["seq"])):
            prior = json.loads(row["body"])
            if prior["correlation_id"] == release:
                matching.append((row, prior))
        reason = None
        if len(matching) != 1 or matching[0][0]["state"] != "DELIVERED":
            # A transport still in flight is NOT a reason to synthesize a turn.
            # Do not create a tombstone: a later explicit retry may find its ACK.
            return dict(result="REJECTED", checkpoint_event_id=e["event_id"],
                        resume_state="NOT_REGISTERED", reason="TURN_NOT_CONFIRMED")
        prior, body = matching[0]
        if body["task_id"] != e["task_id"]:
            reason = "TASK_MISMATCH"
        # Reject any competing release or newer activity since the acknowledged turn.
        watermark = prior["claim_seq"]
        if watermark is None or watermark >= checkpoint["seq"]:
            reason = "TURN_ORDER_UNKNOWN"
        if reason is None:
            for row in c.execute("SELECT id,body,state,seq FROM events WHERE project=? AND seq>? AND seq<?",
                                 (project, watermark, checkpoint["seq"])):
                other = json.loads(row["body"])
                if other["sender"] == agent and (
                    other.get("release_turn") or other["type"] == "BLOCKED" or other["requires_user"]
                ):
                    reason = "COMPETING_RELEASE"
                    break
                if other["recipient"] == agent:
                    reason = "NEWER_ACTIVITY"
                    break
        route = route_digest(a["url"]) if a else ""
        if reason is None:
            reason = conflict(c, project, agent, e["event_id"], checkpoint["seq"], route, now, now+TTL_SECONDS)
        state = "INVALIDATED" if reason else "PENDING_APPROVAL"
        c.execute("INSERT INTO cc_resume_intents VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (project, agent, release, e["event_id"], checkpoint["seq"], route, now,
                   now+TTL_SECONDS, state, reason))
        return resume_result(resume_row(c, project, agent, release), "REJECTED" if reason else "ACCEPTED")


def inspect_resume(q, project, agent, release, *, cancel=None, now=None):
    for value in (project, agent, release):
        identifier(value)
    require(cancel is None or cancel in CANCEL_REASONS, "invalid cancellation")
    now = time.time() if now is None else now
    with q.db() as c:
        init_resume_metadata(c)
        row = resume_row(c, project, agent, release)
        if cancel is not None:
            require(c.execute("SELECT 1 FROM agents WHERE project=? AND id=?",
                              (project, agent)).fetchone() is not None, "unregistered agent")
            if row is None:
                # A manual action before registration must also prevent late re-registration.
                c.execute("INSERT INTO cc_resume_intents VALUES(?,?,?,NULL,NULL,NULL,?,?,?,?)",
                          (project, agent, release, now, now, "INVALIDATED", cancel))
            elif row["state"] == "PENDING_APPROVAL":
                c.execute("UPDATE cc_resume_intents SET state='INVALIDATED',reason=? WHERE project=? AND agent=? AND release_id=?",
                          (cancel, project, agent, release))
            return resume_result(resume_row(c, project, agent, release), "ACCEPTED")
        require(row is not None, "unknown resume")
        return resume_result(refresh(c, row, now), "FOUND")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo arbitrary argv, Git credentials, paths, or exception text.
        print(json.dumps({"result": "REJECTED", "reason": "INVALID_ARGUMENTS"}))
        raise SystemExit(2)


def add_reference(parser):
    for key in ("project", "sender", "recipient", "event-id", "correlation-id",
                "repository", "commit", "path"):
        parser.add_argument("--"+key, required=True)
    parser.add_argument("--release-correlation-id")


def execute(action, args):
    try:
        values = vars(args).copy()
        home = values.pop("home")
        values.pop("command", None)
        q, sources = load(home)
        if action == "send":
            result = send(q, sources, **values)
        elif action == "reserve":
            result = reserve_resume(q, sources, **values)
        else:
            result = inspect_resume(q, values["project"], values["agent"], values["release_correlation_id"],
                                    cancel=values.get("reason") if action == "cancel" else None)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, sqlite3.Error,
            subprocess.SubprocessError):
        result = dict(result="REJECTED", reason="VALIDATION_OR_SOURCE_UNAVAILABLE")
    print(json.dumps(result, sort_keys=True))
    return 2 if result["result"] == "REJECTED" else 0
