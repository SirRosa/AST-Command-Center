"""DEC-012: explicit one-shot MV3 queue adapter, OFFLINE FIXTURE ONLY.

No browser/client implementation, scheduler, route registry or autonomous READY.
The normal Monitor remains fixture-only. A3 owns the actual bridge and tab binding.
"""
from dataclasses import dataclass, field
import json
import math
import re
import threading
import time

from agent_monitor import Monitor, Observation, Target
from command_center import CHAT, ID, Queue, prompt


@dataclass(frozen=True)
class Arm:
    target: Target
    event_id: str
    correlation_id: str
    binding: str = field(repr=False)  # opaque, local A3 document/arm reference
    expires_at: float
    operator_confirmed: bool = False


@dataclass(frozen=True)
class Command:
    target: Target
    event_id: str
    correlation_id: str
    binding: str = field(repr=False)
    prompt: str = field(repr=False)


@dataclass(frozen=True)
class Attempt:
    queue_state: str
    input_status: str = "NOT_INVOKED"
    reason: str = "NONE"


def classify(raw):
    """Pinned T03 sanitized response shape; input action is not delivery."""
    uncertain = ("UNCERTAIN", "UNCERTAIN", "TRANSPORT_RESULT")
    fields = {"taken", "result", "status"}
    if type(raw) is not dict or set(raw) not in (fields, fields | {"os_foreground_sample"}):
        return uncertain
    if "os_foreground_sample" in raw:
        sample = raw["os_foreground_sample"]
        if (type(sample) is not dict or set(sample) != {"samples", "changes", "available"}
                or any(type(sample[k]) is not int or sample[k] < 0 for k in ("samples", "changes"))
                or type(sample["available"]) is not bool
                or sample["changes"] > max(0, sample["samples"] - 1)
                or sample["available"] != (sample["samples"] > 0)):
            return uncertain
        # Samples describe OS observations, not proof of continuous foreground invariance.
    if type(raw["taken"]) is not bool:
        return uncertain
    v = raw["result"]
    if raw["taken"] is False and v is None and raw["status"] == "NOT_SENT":
        return ("NOT_SENT", "NOT_SENT", "PRE_INJECTION_ERROR")
    if type(v) is not dict:
        return uncertain
    fields = {"status", "reason", "compositionAttempted", "sendInvoked", "background"}
    if (set(v) != fields or v["status"] != raw["status"]
            or not isinstance(v["reason"], str)
            or re.fullmatch(r"[A-Z0-9_]{1,90}", v["reason"]) is None
            or any(type(v[k]) not in (bool, type(None))
                   for k in ("compositionAttempted", "sendInvoked", "background"))):
        return uncertain
    if (raw["taken"] is True and v["status"] == "INPUT_ACTION_CONFIRMED"
            and v["reason"] == "SEND_CLICK_RETURNED"
            and all(v[k] is True for k in ("compositionAttempted", "sendInvoked", "background"))):
        return ("UNCERTAIN", "INPUT_ACTION_CONFIRMED", "TRANSPORT_RESULT")
    if (v["status"] == "NOT_SENT" and v["compositionAttempted"] is False
            and v["sendInvoked"] is False
            and (raw["taken"] is True or v["reason"] == "REGISTERED_ROUTE_CHANGED_OR_UNAVAILABLE")):
        return ("NOT_SENT", "NOT_SENT", "PRE_INJECTION_ERROR")
    return uncertain


class MV3CCBridge:
    """Single explicit attempt against an isolated existing Queue.

    The caller owns an exclusive disposable Queue and trusted fixture command
    callable. No live command implementation is included or wired. A3 must
    bind the command to the existing registry route and exact granted document,
    recheck controls at effect time and call authorize() exactly once before
    invoking its bounded command. Returned evidence is synchronous and scoped
    to that command. No arbitrary browser JS or raw response data is accepted.
    """
    def __init__(self, queue: Queue, invoke=None, *, fixture_only=False, clock=time.monotonic, delivery_cap=1):
        self.queue = queue
        self.invoke = invoke
        self.fixture_only = fixture_only is True
        if type(delivery_cap) is not int or not 1 <= delivery_cap <= 3:
            raise ValueError("invalid bounded test delivery cap")
        self.delivery_cap = delivery_cap
        self.clock = clock
        self._used = False
        self._lock = threading.Lock()
        self._monitor = Monitor(queue)

    def observe(self, target):
        # Even a valid arm or logical IDLE cannot prove real autonomous READY.
        return Observation(target, "UNKNOWN", self.clock(), "")

    def _fresh(self, arm):
        return (type(arm) is Arm and type(arm.target) is Target
                and all(isinstance(s, str) and ID.fullmatch(s)
                        for s in (arm.target.project, arm.target.agent,
                                  arm.event_id, arm.correlation_id))
                and isinstance(arm.target.url, str) and CHAT.fullmatch(arm.target.url)
                and isinstance(arm.binding, str) and bool(arm.binding)
                and type(arm.expires_at) in (float, int) and math.isfinite(arm.expires_at)
                and self.clock() < arm.expires_at and arm.operator_confirmed is True)

    def _eligible(self, arm, claim=None):
        """Read-only exact event/route check; Queue.claim remains authoritative."""
        target = arm.target
        with self.queue.db() as c:
            if c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0] != "0":
                return False
            # This one-shot path is intentionally unavailable on mixed-project DBs.
            for table in ("agents", "events"):
                if c.execute("SELECT 1 FROM " + table + " WHERE project<>?",
                             (target.project,)).fetchone():
                    return False
            row = c.execute("SELECT * FROM events WHERE id=?", (arm.event_id,)).fetchone()
            agent = c.execute("SELECT * FROM agents WHERE project=? AND id=?",
                              (target.project, target.agent)).fetchone()
            if (not row or not agent or row["project"] != target.project
                    or row["recipient"] != target.agent or agent["url"] != target.url
                    or row["local_resume"]):
                return False
            event = json.loads(row["body"])
            if (event["project_id"], event["recipient"], event["event_id"],
                    event["correlation_id"]) != (target.project, target.agent,
                                                  arm.event_id, arm.correlation_id):
                return False
            if claim is None:
                # A claim leaves its durable watermark even when NOT_SENT requeues.
                # Never re-arm a previously attempted event through this adapter.
                return (row["state"] == "QUEUED" and row["claim_seq"] is None
                        and agent["state"] == "IDLE" and agent["correlation"] is None)
            return (set(claim) == {"event_id", "project", "lease", "url", "prompt"}
                    and claim["event_id"] == arm.event_id
                    and claim["project"] == target.project and claim["url"] == target.url
                    and claim["prompt"] == self.queue.render_prompt(event)
                    and row["state"] == "DISPATCHING" and row["lease"] == claim["lease"]
                    and row["claim_seq"] is not None)

    def _valid(self, arm, claim):
        return (self._fresh(arm) and self._eligible(arm, claim)
                and self._monitor._lease_valid(claim, arm.target))

    def _settle(self, claim, outcome, status, reason):
        try:
            # Stop the isolated queue before releasing the in-flight reservation.
            # No implicit unpause or reconciliation; operator owns both.
            self.queue.pause(True)
            self.queue.finish(claim["event_id"], claim["lease"], outcome, reason)
            with self.queue.db() as c:
                state = c.execute("SELECT state FROM events WHERE id=?",
                                  (claim["event_id"],)).fetchone()[0]
            return Attempt(state, status, reason)
        except Exception:
            return Attempt("RECONCILE_REQUIRED", status, "SETTLE_FAILED")

    def dispatch_once(self, arm=None):
        if not self.fixture_only or self.invoke is None:
            return Attempt("MANUAL_ONLY")
        with self._lock:
            if self._used:
                return Attempt("ARM_CONSUMED")
            self._used = True
        try:
            if not self._fresh(arm) or not self._eligible(arm):
                return Attempt("NOT_ELIGIBLE")
        except Exception:
            return Attempt("NOT_ELIGIBLE")
        try:
            claim = self.queue.claim(fixture=False, available={arm.target.url},
                                     event_id=arm.event_id, max_deliveries=self.delivery_cap)
        except Exception:
            return Attempt("RECONCILE_REQUIRED")
        if claim is None:
            return Attempt("WAITING")
        try:
            if not self._valid(arm, claim):
                return self._settle(claim, "NOT_SENT", "NOT_INVOKED", "STATE_CHANGED")
        except Exception:
            return self._settle(claim, "NOT_SENT", "NOT_INVOKED", "STATE_CHANGED")

        called = authorized = duplicate = False

        def authorize():
            nonlocal called, authorized, duplicate
            if called:
                duplicate = True
                return False
            called = True
            try:
                authorized = self._valid(arm, claim) is True
            except Exception:
                authorized = False
            return authorized

        cmd = Command(arm.target, arm.event_id, arm.correlation_id,
                      arm.binding, claim["prompt"])
        try:
            raw = self.invoke(cmd, authorize)
            outcome, status, reason = classify(raw)
        except Exception:
            outcome, status, reason = "UNCERTAIN", "UNCERTAIN", "TRANSPORT_ERROR"
        if not called or duplicate or (not authorized and outcome != "NOT_SENT"):
            outcome, status, reason = "UNCERTAIN", "UNCERTAIN", "TRANSPORT_RESULT"
        # No possible path to SENT here: positive input action is not receipt.
        return self._settle(claim, outcome, status, reason)
