"""Read-only evidence snapshot for the finite V016/V017 evidence namespaces.

No Queue construction, migration, claim, reconciliation, broker or browser.
A snapshot describes one SQLite read transaction; it grants no permission
and does not establish that the state is still current after the transaction.
"""
import contextlib
import hashlib
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

_CONTRACT = json.loads(Path(__file__).with_name("completion_scope.json").read_text(encoding="utf-8"))
REPO = _CONTRACT["repository"]


def _scope_for_project(entry):
    generation = entry["generation"]
    return {
        generation + "-" + phase["id"]: (
            phase["sender"], phase["recipient"], phase["type"],
            None if phase["prior"] is None else generation + "-" + phase["prior"] + "-turn",
            phase["document"],
            None if phase["next"] is None else generation + "-" + phase["next"],
        )
        for phase in _CONTRACT["phases"]
    }


def _binding(event_id):
    if not isinstance(event_id, str):
        return None
    for entry in _CONTRACT["projects"]:
        scope = _scope_for_project(entry)
        if event_id in scope:
            return entry["project"], entry["prefix"], scope
    return None


# Preserve V016 fixture imports; selection below is by exact event namespace.
PROJECT = _CONTRACT["projects"][0]["project"]
PREFIX = _CONTRACT["projects"][0]["prefix"]
SCOPE = _scope_for_project(_CONTRACT["projects"][0])
FIELDS = {"schema_version", "project_id", "task_id", "event_id", "correlation_id",
          "sender", "recipient", "type", "created_at", "document", "release_turn",
          "release_correlation_id", "requires_user"}
STATES = {"QUEUED", "DELIVERED", "RECORDED", "BLOCKED", "DISPATCHING", "UNCERTAIN"}


def _scoped_body(row, event_id, project, prefix, scope):
    sender, recipient, kind, prior, document, _ = scope[event_id]
    body = json.loads(row["body"])
    if not isinstance(body, dict) or set(body) != FIELDS:
        raise ValueError("EVENT_FIELDS")
    doc = body["document"]
    if (type(body["schema_version"]) is not int or body["schema_version"] != 2 or
            body["project_id"] != project or body["task_id"] != "AB" or
            body["event_id"] != event_id or body["correlation_id"] != event_id + "-turn" or
            (body["sender"], body["recipient"], body["type"]) != (sender, recipient, kind) or
            body["release_turn"] is not (prior is not None) or
            body["release_correlation_id"] != prior or body["requires_user"] is not False or
            row["recipient"] != recipient or row["state"] not in STATES or
            not isinstance(doc, dict) or set(doc) != {"repository", "commit", "path"} or
            doc["repository"] != REPO or doc["path"] != prefix + document or
            not isinstance(doc["commit"], str) or not re.fullmatch(r"[a-f0-9]{40}", doc["commit"]) or
            doc["commit"] == "0" * 40):
        raise ValueError("EVENT_SCOPE")
    stamp = body["created_at"]
    if not isinstance(stamp, str) or len(stamp) > 40 or datetime.fromisoformat(stamp.replace("Z", "+00:00")).tzinfo is None:
        raise ValueError("EVENT_TIMESTAMP")
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
    if hashlib.sha256(canonical.encode()).hexdigest() != row["digest"]:
        raise ValueError("EVENT_DIGEST")
    if type(row["seq"]) is not int or row["seq"] <= 0 or (
            row["claim_seq"] is not None and (type(row["claim_seq"]) is not int or row["claim_seq"] < row["seq"])):
        raise ValueError("EVENT_SEQUENCE")
    return body


def read_completion_snapshot(database, event_id):
    """Return scoped observations only. Never return URLs or actual lease values."""
    def fail(reason):
        return {"status": "REVIEW_REQUIRED", "reason": reason}

    bound = _binding(event_id)
    if bound is None:
        return fail("EVENT_OUT_OF_SCOPE")
    project, prefix, scope = bound
    next_id = scope[event_id][-1]
    if next_id is None:
        return fail("EVENT_OUT_OF_SCOPE")
    recipient = scope[event_id][1]
    try:
        path = Path(database).resolve(strict=True)
        if not path.is_file():
            return fail("DATABASE_UNAVAILABLE")
        with contextlib.closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            try:
                paused = conn.execute("SELECT value FROM settings WHERE key='paused'").fetchone()
                if paused is None or paused[0] not in ("0", "1"):
                    return fail("PAUSE_UNKNOWN")
                query = """SELECT recipient,body,digest,state,lease IS NOT NULL AS leased,seq,claim_seq
                           FROM events WHERE id=? AND project=?"""
                row = conn.execute(query, (event_id, project)).fetchone()
                release = conn.execute(query, (next_id, project)).fetchone()
                agent = conn.execute("SELECT project,id,state,correlation FROM agents WHERE project=? AND id=?",
                                     (project, recipient)).fetchone()
                if row is None or release is None or agent is None:
                    return fail("SNAPSHOT_INCOMPLETE")
                body = _scoped_body(row, event_id, project, prefix, scope)
                next_body = _scoped_body(release, next_id, project, prefix, scope)
                if release["leased"]:
                    return fail("RELEASE_LEASE_PRESENT")
                if agent["state"] not in ("IDLE", "WORKING", "DISPATCHING", "UNCERTAIN") or (
                        agent["correlation"] is not None and agent["correlation"] not in {x + "-turn" for x in scope}):
                    return fail("AGENT_STATE_UNKNOWN")
                conflicting = conn.execute("""SELECT 1 FROM events WHERE project=? AND recipient=? AND id<>?
                                               AND state IN ('DISPATCHING','UNCERTAIN') LIMIT 1""",
                                           (project, recipient, event_id)).fetchone()
                if conflicting is not None:
                    return fail("CONFLICTING_IN_FLIGHT_EVENT")
                locks = [dict(x) for x in conn.execute("SELECT project,agent FROM resource_locks WHERE project=? AND agent=?",
                                                      (project, recipient))]
                return {"status": "SNAPSHOT_OBSERVED", "snapshot": {
                    "paused": paused[0] == "1",
                    "event": {"body": body, "state": row["state"], "lease": "PRESENT" if row["leased"] else None,
                              "claim_seq": row["claim_seq"]},
                    "release": {"body": next_body, "state": release["state"], "seq": release["seq"]},
                    "agent": dict(agent), "resourceLocks": locks,
                }}
            finally:
                conn.rollback()
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError):
        # Do not expose paths, SQL values, raw exceptions or unrelated data.
        return fail("SNAPSHOT_UNVERIFIED")
