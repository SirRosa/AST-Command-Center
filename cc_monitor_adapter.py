"""DEC-002: thin bridge to pinned CC-A2 localhost FixtureAdapter.

No production activation. A2's synchronous positive fixture receipt verifies
the event and same instance/revision transition; the exact guarded invocation
binds that evidence to the reserved lease. It is not a browser-issued lease.
"""
import json
import math
import re

from agent_monitor import Delivery, Observation, Target
from transports import cc_a2

A2_PIN = "64c571940e4ad8c552342c64afb7ef5a3705c0b4"
_NOT_SENT = frozenset({
    "URL_MISMATCH", "STALE_OR_NOT_READY", "STATE_CHANGED",
    "CLAIM_REJECTED", "PRE_INJECTION_ERROR",
})


def _generation(raw):
    return json.dumps([raw.instance, raw.revision], ensure_ascii=True,
                      separators=(",", ":"))


class FixtureBridge:
    """Only the concrete trusted fixture adapter is accepted.

    The caller must supply its trusted loopback port and the same monotonic
    clock to Monitor and A2. No cached observations, route guessing or
    free-form prompt transport.
    """
    def __init__(self, queue, adapter):
        if type(adapter) is not cc_a2.FixtureAdapter:
            raise TypeError("pinned fixture adapter required")
        self.queue = queue
        self.adapter = adapter
        self.clock = adapter.clock

    def _raw(self, target):
        a2_target = cc_a2.Target(target.project, target.agent, target.url)
        return a2_target, self.adapter.observe(a2_target)

    def _map(self, target, expected, raw):
        if type(raw) is not cc_a2.Observation or raw.target != expected:
            return Observation(target, "UNKNOWN", self.clock(), "")
        now = self.clock()
        fresh = (type(raw.observed_at) in (float, int)
                 and math.isfinite(raw.observed_at)
                 and 0 <= now - raw.observed_at <= self.adapter.max_age)
        if not fresh or not expected.valid():
            return Observation(target, "UNKNOWN", now, "")
        if raw.state == "BUSY" and raw.reason == "BUSY":
            return Observation(target, "BUSY", raw.observed_at, "")
        if (raw.state != "READY" or raw.reason != "READY"
                or not isinstance(raw.instance, str) or not raw.instance
                or not isinstance(raw.revision, str)
                or re.fullmatch(r"[0-9]{1,12}", raw.revision) is None):
            return Observation(target, "UNKNOWN", raw.observed_at, "")
        # A2 inspect() establishes ALL these facts for this fixture only:
        # exact identity, explicit inactive state/no busy, enabled empty
        # editor and send control, explicit clear service state.
        return Observation(target, "READY", raw.observed_at, _generation(raw),
                           True, True, True, True)

    def observe(self, target):
        try:
            expected, raw = self._raw(target)
            return self._map(target, expected, raw)
        except Exception:
            return Observation(target, "UNKNOWN", self.clock(), "")

    def deliver(self, claim, observation, authorize):
        target = observation.target
        uncertain = Delivery(target, observation.generation, "UNCERTAIN")
        # No side effect from this bridge before the synchronous A2 invocation.
        try:
            job = dict(claim)
            fields = {"event_id", "project", "lease", "url", "prompt"}
            if set(job) not in (fields, fields | {"local_resume"}):
                return uncertain
            if "local_resume" in job and job["local_resume"] is not True:
                return uncertain
            if (job["project"] != target.project or job["url"] != target.url
                    or not all(isinstance(job[k], str) and job[k] for k in fields)):
                return uncertain
            with self.queue.db() as c:
                row = c.execute("SELECT * FROM events WHERE id=?", (job["event_id"],)).fetchone()
                if row is None:
                    return uncertain
                local = "local_resume" in row.keys() and row["local_resume"] == 1
                if local != (job.get("local_resume") is True):
                    return uncertain
            def result(outcome):
                return Delivery(target, observation.generation, outcome, True,
                                job["event_id"], job["lease"])
            if (observation.state != "READY"
                    or not all(x is True for x in (observation.identity_verified,
                        observation.turn_inactive, observation.send_enabled,
                        observation.service_unrestricted))
                    or not 0 <= self.clock()-observation.observed_at <= self.adapter.max_age):
                return result("NOT_SENT")
            expected, raw = self._raw(target)
            fresh = self._map(target, expected, raw)
            if fresh.state != "READY" or fresh.generation != observation.generation:
                return result("NOT_SENT")
        except Exception:
            return uncertain

        called = False
        authorized = False
        inconsistent = False

        def guard(candidate, destination):
            nonlocal called, authorized, inconsistent
            if called or candidate != job or destination != expected:
                inconsistent = True
                return False
            called = True
            if not cc_a2.authorize_claim(self.queue, candidate, destination):
                return False
            authorized = authorize() is True
            return authorized

        try:
            # Separate copies: a mutated candidate cannot change the guard snapshot.
            actual = self.adapter.deliver(dict(job), raw, guard)
        except Exception:
            return uncertain
        if type(actual) is not cc_a2.Delivery or inconsistent:
            return uncertain
        if (actual.outcome, actual.reason) == ("SENT", "FIXTURE_RECEIPT"):
            return result("SENT") if called and authorized else uncertain
        if actual.outcome == "NOT_SENT" and actual.reason in _NOT_SENT:
            # A2 contract guarantees these specific exits are before mutation.
            return result("NOT_SENT")
        return uncertain
