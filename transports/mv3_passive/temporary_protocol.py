"""Finite temporary-tab endpoint lifecycle, fixture-only candidate.

The existing Queue remains the only event/claim/route authority. This module
does not start a broker, open a tab, invoke a transport or reconcile a Queue.
It deliberately accepts only isolated localhost fixture routes. The existing
controller may exercise the endpoint contract through a synthetic session;
ordinary RegisteredSession and production ChatGPT routes remain disabled.
"""
import contextlib
import json
import os
import secrets
import sqlite3
import threading
from pathlib import Path

from cc_mv3_bridge import Attempt
from transports.mv3_passive.completion_snapshot import _binding, _scoped_body, read_completion_snapshot
from transports.mv3_passive.completion_pin_reader import review_pinned_completion

PATHS = frozenset({"/temporary-offer", "/temporary-close", "/temporary-closed"})
PROJECT = "CC-DYNAMIC-AB-V017"
ROUTES = {agent: "http://127.0.0.1:8765/fixture/" + agent.lower() for agent in ("A", "B")}


class TemporaryFixtureProtocol:
    """One finite fixture lifecycle, no recovery/reoffer after a side effect.

    A journal in the existing attempt root is a blocking ownership tombstone,
    not a second queue or route registry. It is intentionally never cleared
    automatically, even after an ACK: an unknown response or process restart
    cannot authorize another tab. A future real lifecycle needs explicit
    verified session/ownership recovery and actual tool authorization.
    """
    def __init__(self, root, event_id, checkout, trusted_head, pins):
        self.root = Path(root).resolve(strict=True)
        self.database = self.root / "queue.sqlite3"
        self.event_id = event_id
        bound = _binding(event_id)
        if bound is None or bound[0] != PROJECT or bound[2][event_id][-1] is None:
            raise ValueError("TEMP_FIXTURE_SCOPE")
        self.project, self.prefix, self.scope = bound
        self.recipient = self.scope[event_id][1]
        self.routes = dict(ROUTES)
        self.route = self.routes[self.recipient]
        self.correlation = event_id + "-turn"
        self.checkout = Path(checkout).resolve(strict=True)
        self.trusted_head = trusted_head
        self.pins = tuple(pins)
        self.nonce = secrets.token_hex(16)
        self.lock = threading.RLock()
        self.stage = "NEW"
        self.event_body = None
        self.marker_dir = self.root
        self.marker = self.marker_dir / "temporary-owner.json"
        self.receipt_pin = None
        self.release_pin = None

    def _mark(self, path, state):
        # Create-only durable markers: never overwrite or automatically remove
        # an unknown/partial file. A crash may strand the fixture safely.
        data = {"project": self.project, "event_id": self.event_id,
                "correlation_id": self.correlation, "nonce": self.nonce, "stage": state}
        with path.open("x", encoding="utf-8") as f:
            json.dump(data, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())

    def _owned(self):
        try:
            return json.loads(self.marker.read_text(encoding="utf-8")) == {
                "project": self.project, "event_id": self.event_id,
                "correlation_id": self.correlation, "nonce": self.nonce, "stage": "OFFERED"}
        except (OSError, ValueError, TypeError):
            return False

    def _observe(self, expected_event, expected_agent, claimed):
        """One read transaction against the existing isolated fixture Queue."""
        try:
            with contextlib.closing(sqlite3.connect(self.database.resolve(strict=True).as_uri()+"?mode=ro",
                                                     uri=True, timeout=1)) as c:
                c.row_factory = sqlite3.Row
                c.execute("PRAGMA query_only=ON")
                c.execute("BEGIN")
                paused = c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()
                if not paused or paused[0] != "1":
                    return None
                if any(c.execute("SELECT 1 FROM "+table+" WHERE project<>? LIMIT 1", (self.project,)).fetchone()
                       for table in ("agents", "events")):
                    return None
                if c.execute("SELECT 1 FROM project_pauses WHERE project=?", (self.project,)).fetchone():
                    return None
                agents = {r["id"]: dict(r) for r in c.execute(
                    "SELECT id,url,state,correlation FROM agents WHERE project=?", (self.project,))}
                if set(agents) != {"A", "B", "CONTROL"}:
                    return None
                expected_routes = {**self.routes, "CONTROL": "http://127.0.0.1:8765/fixture/control"}
                if any(agents[k]["url"] != v for k,v in expected_routes.items()):
                    return None
                a = agents[self.recipient]
                if a["state"] != expected_agent or a["correlation"] != (self.correlation if expected_agent == "UNCERTAIN" else None):
                    return None
                if any(v["state"] != "IDLE" or v["correlation"] is not None
                       for k,v in agents.items() if k != self.recipient):
                    return None
                row = c.execute("""SELECT recipient,body,digest,state,lease,seq,claim_seq
                                   FROM events WHERE project=? AND id=?""",
                                (self.project, self.event_id)).fetchone()
                if (row is None or row["state"] != expected_event or row["lease"] is not None
                        or (row["claim_seq"] is not None) != claimed):
                    return None
                if c.execute("SELECT 1 FROM events WHERE id<>? AND state IN ('DISPATCHING','UNCERTAIN')",
                             (self.event_id,)).fetchone():
                    return None
                if c.execute("SELECT 1 FROM resource_locks LIMIT 1").fetchone():
                    return None
                return _scoped_body(row, self.event_id, self.project, self.prefix, self.scope)
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError):
            return None

    def _offer(self, data):
        if data != {} or self.stage != "NEW" or self.marker.exists():
            return {}
        body = self._observe("QUEUED", "IDLE", False)
        if body is None:
            return {}
        try:
            self._mark(self.marker, "OFFERED")
        except OSError:
            self.stage = "BLOCKED"
            return {}
        self.event_body = body
        self.stage = "OFFERED"
        return {"project": self.project, "event_id": self.event_id,
                "correlation_id": self.correlation, "recipient": self.recipient,
                "route": self.route, "nonce": self.nonce}

    def record_fixture_input(self, attempt):
        """Internal fixture-only seam, never accepted as an RPC payload.

        Simulated input action remains uncertain until independent evidence
        and existing Queue reconciliation. No operation is dispatched here.
        """
        with self.lock:
            if self.stage != "OFFERED" or not self._owned():
                return False
            if (type(attempt) is not Attempt or
                    (attempt.queue_state, attempt.input_status, attempt.reason) !=
                    ("UNCERTAIN", "INPUT_ACTION_CONFIRMED", "TRANSPORT_RESULT") or
                    self._observe("UNCERTAIN", "UNCERTAIN", True) != self.event_body):
                self.stage = "BLOCKED"
                return False
            try:
                self._mark(self.marker_dir/"temporary-input.json", "INPUT_OBSERVED")
            except OSError:
                self.stage = "BLOCKED"
                return False
            self.stage = "INPUT_OBSERVED"
            return True

    def _close(self, data):
        if data != {} or self.stage != "INPUT_OBSERVED" or not self._owned():
            return {}
        # The trusted head and pins are controller configuration, never
        # supplied by a browser request or an agent's claimed status.
        before = read_completion_snapshot(self.database, self.event_id)
        if before.get("status") != "SNAPSHOT_OBSERVED" or before["snapshot"]["event"]["body"] != self.event_body:
            return {}
        result = review_pinned_completion(self.checkout, self.trusted_head, self.database,
                                          self.event_id, self.pins)
        expected = {"status": "DIAGNOSTIC_EVIDENCE_CONSISTENT", "event_id": self.event_id,
                    "event_commit": self.pins[1] if len(self.pins)==5 else None,
                    "receipt_commit": self.pins[2] if len(self.pins)==5 else None,
                    "release_commit": self.pins[4] if len(self.pins)==5 else None}
        after = read_completion_snapshot(self.database, self.event_id)
        if (result != expected or before != after or
                self._observe("DELIVERED", "IDLE", True) != self.event_body):
            return {}
        q = after["snapshot"]
        if (q["paused"] is not True or q["event"]["state"] != "DELIVERED"
                or q["event"]["lease"] is not None or q["agent"]["state"] != "IDLE"
                or q["agent"]["correlation"] is not None or q["resourceLocks"]):
            return {}
        try:
            self._mark(self.marker_dir/"temporary-close-issued.json", "CLOSE_ISSUED")
        except OSError:
            self.stage = "BLOCKED"
            return {}
        self.receipt_pin = result["receipt_commit"]
        self.release_pin = result["release_commit"]
        self.stage = "CLOSE_ISSUED"
        return {"project": self.project, "event_id": self.event_id,
                "correlation_id": self.correlation, "recipient": self.recipient,
                "route": self.route, "nonce": self.nonce,
                "receipt_commit": self.receipt_pin, "release_commit": self.release_pin}

    def _closed(self, data):
        if (self.stage != "CLOSE_ISSUED" or not self._owned() or
                data != {"event_id": self.event_id, "nonce": self.nonce}):
            return {"accepted": False}
        # This is fixture client acknowledgement only, not native proof.
        # Keep the global blocking owner marker even after ACK.
        try:
            self._mark(self.marker_dir/"temporary-closed-ack.json", "CLOSED_ACK_RECORDED")
        except OSError:
            self.stage = "BLOCKED"
            return {"accepted": False}
        self.stage = "CLOSED_ACK_RECORDED"
        return {"accepted": True}

    def handle(self, path, data):
        with self.lock:
            if path == "/temporary-offer":
                return self._offer(data)
            if path == "/temporary-close":
                return self._close(data)
            if path == "/temporary-closed":
                return self._closed(data)
            raise ValueError("TEMP_FIXTURE_ENDPOINT")
