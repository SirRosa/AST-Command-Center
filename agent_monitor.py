"""Metadata-only, fixture-scoped monitor. No live adapter is enabled."""
from dataclasses import dataclass, field
import json
import math
import threading
import time
from typing import Callable, Protocol

from command_center import Queue
import turn_budget as budget


@dataclass(frozen=True)
class Target:
    project: str
    agent: str
    url: str = field(repr=False)


@dataclass(frozen=True)
class Observation:
    target: Target
    state: str
    observed_at: float  # same monotonic clock as Monitor
    generation: str    # opaque identity of observed conversation instance
    identity_verified: bool = False
    turn_inactive: bool = False
    send_enabled: bool = False
    service_unrestricted: bool = False


@dataclass(frozen=True)
class FixtureTurnEnd:
    """Independent trusted fixture ground truth for one exact delivered turn.
    NOT a live readiness implementation or an agent's self-attestation.
    """
    target: Target
    event_id: str
    correlation: str
    generation: str
    observed_at: float
    identity_verified: bool = False
    turn_inactive: bool = False
    service_unrestricted: bool = False


@dataclass(frozen=True)
class Delivery:
    target: Target
    generation: str
    outcome: str
    verified: bool = False  # proof for the explicit outcome, not a generic ACK
    event_id: str | None = None
    lease: str | None = field(default=None, repr=False)


class Adapter(Protocol):
    def observe(self, target: Target) -> Observation: ...
    def deliver(self, claim: dict, observation: Observation,
                authorize: Callable[[], bool]) -> Delivery:
        """Independently recheck UI readiness/identity at the send boundary.
        Invoke authorize exactly once immediately before any side effect.
        Do not send if false; UNCERTAIN if effect cannot be excluded.
        SERVICE_LIMIT_BEFORE_EFFECT is a fresh, explicit trusted limit
        observation before invoking transport; Monitor latches global pause.
        Never derive SENT from a click alone. INPUT_ACTION_CONFIRMED means
        exact input-action evidence only, never a delivery receipt; it
        retains the reservation and stops for independent reconciliation.
        """
        ...


class ResumeHooks(Protocol):
    """Injected trusted CC-C policy, not a second queue or dispatcher.

    Implementations own transaction-level validation and must reject stale
    observations, priority conflicts, expiry, cancellation and generation
    drift. No external effects. Normal events still use the existing Queue.
    """
    def targets(self, queue: Queue) -> list[Target]: ...
    def promote(self, queue: Queue, observation: Observation) -> None: ...
    def claim(self, queue: Queue, observation: Observation, event_id: str,
              max_deliveries: int | None) -> dict | None: ...
    def authorize(self, queue: Queue, claim: dict,
                  observation: Observation) -> bool: ...


class QueueResumeHooks:
    """Bridge to CC-C's DEC-002 Queue API (no resume policy implementation).

    lifecycle_clear must be a trusted independent, current confirmation of
    lifecycle (including manual activity, terminal/waiting status and handoff).
    A2 READY alone is NOT such evidence. Default means no resume.
    """
    def __init__(self, lifecycle_clear=None, *, max_age=5.0):
        if not math.isfinite(max_age) or not 0 < max_age <= 5:
            raise ValueError("invalid resume observation age")
        self.lifecycle_clear = lifecycle_clear
        self.max_age = max_age

    def _clear(self, observation):
        if self.lifecycle_clear is None:
            return False
        try:
            return self.lifecycle_clear(observation) is True
        except Exception:
            return False

    def targets(self, queue):
        if self.lifecycle_clear is None:
            return []
        return [Target(row["project"], row["agent"], row["url"])
                for row in queue.resume_targets()]

    def promote(self, queue, observation):
        if self._clear(observation):
            queue.promote_resume(observation, lifecycle_clear=True,
                                 max_age=self.max_age)

    def claim(self, queue, observation, event_id, max_deliveries):
        return queue.claim(fixture=True, available={observation.target.url},
                           max_deliveries=max_deliveries, event_id=event_id,
                           resume_observation=observation,
                           resume_lifecycle_clear=self._clear(observation),
                           resume_max_age=self.max_age)

    def authorize(self, queue, claim, observation):
        if claim.get("local_resume") is not True:
            return True
        return (self._clear(observation)
                and queue.authorize_resume(claim, observation,
                    lifecycle_clear=True, max_age=self.max_age) is True)


@dataclass(frozen=True)
class Tick:
    status: str
    event_id: str | None = None


class Monitor:
    """One loop for all agents; Queue remains sole durable authority.

    Exclusive operator recovery uses Queue.recover(), not automatic recovery
    on creation (which could race an active dispatcher).
    """
    def __init__(self, queue: Queue, adapter: Adapter | None = None, *,
                 fixture: bool = False, max_age: float = 5.0,
                 max_deliveries: int | None = None, clock=time.monotonic,
                 resume_hooks: ResumeHooks | None = None,
                 fixture_turn_end: Callable[[Target, str, str, str], FixtureTurnEnd | None] | None = None,
                 stop_event: threading.Event | None = None):
        if not math.isfinite(max_age) or max_age <= 0:
            raise ValueError("invalid observation age")
        if max_deliveries is not None and (type(max_deliveries) is not int or max_deliveries <= 0):
            raise ValueError("invalid delivery cap")
        self.queue = queue
        self.adapter = adapter
        self.fixture = fixture is True
        self.max_age = max_age
        self.max_deliveries = max_deliveries
        self.clock = clock
        self.resume_hooks = resume_hooks
        if fixture_turn_end is not None and (not self.fixture or adapter is None or resume_hooks is None
                                             or not callable(fixture_turn_end) or max_age>5):
            raise ValueError("trusted fixture turn-end observer requires guarded fixture monitor")
        self.fixture_turn_end = fixture_turn_end
        self._tick_lock = threading.Lock()
        if stop_event is not None and not isinstance(stop_event,threading.Event):
            raise ValueError("invalid runtime stop event")
        self.stop_event=stop_event

    def _stopping(self):
        return self.stop_event is not None and self.stop_event.is_set()

    def _settle_fixture_ends(self):
        # No evidence source is enabled by default. Observation happens
        # outside SQLite, then the exact reservation is revalidated under
        # its existing write transaction. No manual or live route inferred.
        with self.queue.db() as c:
            if not budget.cap(c):
                return Tick("BUDGET_REQUIRED")
            if budget.paused(c):
                return Tick("PAUSED")
            if (not budget.consistent(c) or not budget.within(c)
                    or budget.has_uncertainty(c)):
                c.execute("UPDATE settings SET value='1' WHERE key='paused'")
                return Tick("RECONCILE_REQUIRED")
            expected=budget.fixture_completed(c)
        for e in expected:
            if self._stopping():
                return Tick("STOPPED")
            target=Target(e["project"],e["agent"],e["url"])
            started=time.monotonic()
            try:
                obs=self.fixture_turn_end(target,e["event_id"],e["correlation"],e["generation"])
            except Exception:
                continue
            if (type(obs) is not FixtureTurnEnd or obs.target!=target
                    or type(obs.observed_at) not in (float,int)
                    or not started<=obs.observed_at<=time.monotonic()):
                continue
            with self.queue.db() as c:
                budget.confirm_fixture_end(c,e,obs,max_age=self.max_age)
        return None

    def _ready(self, obs, target, started):
        now = self.clock()
        return (isinstance(obs, Observation) and obs.target == target
                and obs.state == "READY" and isinstance(obs.generation, str)
                and bool(obs.generation)
                and type(obs.observed_at) in (float, int)
                and math.isfinite(obs.observed_at)
                and started <= obs.observed_at <= now
                and now - obs.observed_at <= self.max_age
                and all(flag is True for flag in (
                    obs.identity_verified, obs.turn_inactive,
                    obs.send_enabled, obs.service_unrestricted)))

    def _observe(self, target):
        started = self.clock()
        try:
            obs = self.adapter.observe(target)
        except Exception:
            return None, started
        # A trusted adapter may explicitly report an observed service limit.
        # Unknown readiness/default false flags do not imply a limit.
        if (isinstance(obs, Observation) and obs.target == target and obs.state == "SERVICE_LIMIT"
                and obs.identity_verified is True and type(obs.observed_at) in (float,int)
                and started <= obs.observed_at <= self.clock()):
            self.queue.record_service_limit()
        return (obs if self._ready(obs, target, started) else None), started

    def _candidates(self):
        # Read-only eligibility snapshot; Queue.claim remains authoritative.
        with self.queue.db() as c:
            if c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0] != "0":
                return None
            if c.execute("SELECT 1 FROM events WHERE state='DISPATCHING'").fetchone():
                return []
            # CC-C adds local_resume. Exclude it entirely without trusted
            # hooks; order ordinary work ahead of local resumes when enabled.
            has_resume = any(col["name"] == "local_resume"
                             for col in c.execute("PRAGMA table_info(events)"))
            resume_filter = " AND e.local_resume=0" if has_resume and self.resume_hooks is None else ""
            order = "e.local_resume,e.seq" if has_resume else "e.seq"
            rows = c.execute("""SELECT e.id,e.project,e.recipient,a.url
                FROM events e JOIN agents a ON e.project=a.project AND e.recipient=a.id
                WHERE e.state='QUEUED' AND a.state='IDLE' AND a.correlation IS NULL
                AND a.url LIKE 'http://127.0.0.1:%/fixture/%' AND e.retry_after<=?
                AND NOT EXISTS (SELECT 1 FROM project_pauses p WHERE p.project=e.project)
                AND NOT EXISTS (SELECT 1 FROM resource_requirements r JOIN resource_locks l
                    ON l.resource=r.resource WHERE r.project=e.project AND r.agent=e.recipient)
                """ + resume_filter + " ORDER BY " + order, (time.time(),))
            seen = set()
            candidates = []
            for row in rows:
                target = Target(row["project"], row["recipient"], row["url"])
                if target not in seen:
                    seen.add(target)
                    candidates.append((row["id"], target))
            return candidates

    def _promote_ready(self):
        # A resume intent may exist without a queued event. Discover only
        # C's pending targets, not every agent. C owns intent eligibility.
        if self.resume_hooks is None:
            return
        with self.queue.db() as c:
            if c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0] != "0":
                return
            if c.execute("SELECT 1 FROM events WHERE state='DISPATCHING'").fetchone():
                return
        seen = set()
        for target in self.resume_hooks.targets(self.queue):
            if self._stopping():
                return
            if not isinstance(target, Target) or target in seen:
                continue
            seen.add(target)
            with self.queue.db() as c:
                row = c.execute("""SELECT 1 FROM agents a
                    WHERE a.project=? AND a.id=? AND a.url=?
                    AND a.state='IDLE' AND a.correlation IS NULL
                    AND a.url LIKE 'http://127.0.0.1:%/fixture/%'
                    AND NOT EXISTS (SELECT 1 FROM project_pauses p WHERE p.project=a.project)
                    AND (SELECT value FROM settings WHERE key='paused')='0'
                    AND NOT EXISTS (SELECT 1 FROM events WHERE state='DISPATCHING')""",
                    (target.project, target.agent, target.url)).fetchone()
                if self.fixture_turn_end is not None and budget.active(c,target.project,target.agent) is not None:
                    continue
            if row is None:
                continue
            obs, started = self._observe(target)
            if obs is not None and self._ready(obs, target, started):
                # Promotion must atomically recheck pause, route and freshness.
                self.resume_hooks.promote(self.queue, obs)

    def _lease_valid(self, claim, target):
        if self._stopping():
            return False
        with self.queue.db() as c:
            if c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0] != "0":
                return False
            if c.execute("SELECT 1 FROM project_pauses WHERE project=?", (target.project,)).fetchone():
                return False
            row = c.execute("SELECT * FROM events WHERE id=?", (claim["event_id"],)).fetchone()
            if (row is None or row["state"] != "DISPATCHING"
                    or row["lease"] != claim["lease"] or row["project"] != target.project
                    or row["recipient"] != target.agent or claim["url"] != target.url
                    or claim["project"] != target.project):
                return False
            if not budget.valid_claim(c,target.project,target.agent,row["id"]):
                return False
            if claim.get("prompt")!=self.queue.render_prompt(json.loads(row["body"])):
                return False
            local = "local_resume" in row.keys() and row["local_resume"] == 1
            if (claim.get("local_resume") is True) != local:
                return False
            if local and self.resume_hooks is None:
                return False
            agent = c.execute("SELECT * FROM agents WHERE project=? AND id=?",
                              (target.project, target.agent)).fetchone()
            corr = json.loads(row["body"])["correlation_id"]
            if (agent is None or agent["url"] != target.url or agent["state"] != "DISPATCHING"
                    or agent["correlation"] != corr or self.queue.released_after_claim(c, row)):
                return False
            if c.execute("""SELECT 1 FROM resource_requirements r
                    WHERE r.project=? AND r.agent=? AND NOT EXISTS (
                    SELECT 1 FROM resource_locks l WHERE l.resource=r.resource
                    AND l.project=r.project AND l.agent=r.agent AND l.correlation=?)""",
                         (target.project, target.agent, corr)).fetchone():
                return False
            return True

    def _finish(self, claim, outcome, reason=None):
        try:
            self.queue.finish(claim["event_id"], claim["lease"], outcome, reason)
        except ValueError:
            return Tick("RECONCILE_REQUIRED", claim["event_id"])
        with self.queue.db() as c:
            state = c.execute("SELECT state FROM events WHERE id=?", (claim["event_id"],)).fetchone()
        return Tick(state["state"], claim["event_id"])

    def _dispatch(self, claim, target, first):
        if self._stopping():
            return self._finish(claim, "NOT_SENT", "STATE_CHANGED")
        second, started = self._observe(target)
        if (second is None or second.generation != first.generation
                or not self._lease_valid(claim, target)
                or not self._ready(second, target, started)):
            return self._finish(claim, "NOT_SENT", "STATE_CHANGED")
        called = False
        authorized = False
        duplicate_guard = False

        def authorize():
            nonlocal called, authorized, duplicate_guard
            if called:
                duplicate_guard = True
                return False
            called = True
            if self._stopping() or not self._ready(second, target, started):
                return False
            # A fresh probe at the effect boundary, not a cached READY.
            final, final_started = self._observe(target)
            if (final is None or final.generation != second.generation
                    or not self._lease_valid(claim, target)
                    or not self._ready(final, target, final_started)):
                return False
            if self.resume_hooks is not None:
                try:
                    if self.resume_hooks.authorize(self.queue, dict(claim), final) is not True:
                        return False
                except Exception:
                    return False
            authorized = (self._lease_valid(claim, target)
                          and self._ready(final, target, final_started)
                          and not self._stopping())
            return authorized

        try:
            result = self.adapter.deliver(dict(claim), second, authorize)
        except Exception:
            return self._finish(claim, "UNCERTAIN", "TRANSPORT_ERROR")

        if (not isinstance(result, Delivery) or result.target != target
                or result.generation != second.generation or result.verified is not True
                or result.event_id != claim["event_id"] or result.lease != claim["lease"]
                or duplicate_guard):
            return self._finish(claim, "UNCERTAIN", "TRANSPORT_RESULT")
        if result.outcome == "SERVICE_LIMIT_BEFORE_EFFECT":
            # Trusted adapter observed the restriction before invoking the
            # transport. Even an inconsistent result must stop admission;
            # only a positively no-effect path can return the reservation.
            try:
                self.queue.record_service_limit()
            except Exception:
                return self._finish(claim, "UNCERTAIN", "TRANSPORT_ERROR")
            if called or authorized:
                return self._finish(claim, "UNCERTAIN", "TRANSPORT_RESULT")
            return self._finish(claim, "NOT_SENT", "STATE_CHANGED")
        if result.outcome == "SENT" and authorized:
            return self._finish(claim, "SENT")
        if result.outcome == "INPUT_ACTION_CONFIRMED" and authorized:
            return self._finish(claim, "UNCERTAIN", "INPUT_ACTION_CONFIRMED")
        if result.outcome == "NOT_SENT":
            return self._finish(claim, "NOT_SENT", "STATE_CHANGED" if not authorized else None)
        return self._finish(claim, "UNCERTAIN", "TRANSPORT_RESULT")

    def tick(self):
        # One owner per Monitor, even if an accidental second caller tries
        # a tick while transport is awaiting an independent result.
        if not self._tick_lock.acquire(blocking=False):
            return Tick("RUNTIME_BUSY")
        try:
            return self._tick()
        finally:
            self._tick_lock.release()

    def _tick(self):
        if self._stopping():
            return Tick("STOPPED")
        if not self.fixture or self.adapter is None:
            return Tick("MANUAL_ONLY")
        try:
            if self.fixture_turn_end is not None:
                stop=self._settle_fixture_ends()
                if stop is not None:return stop
            self._promote_ready()
        except Exception:
            return Tick("RESUME_POLICY_ERROR")
        candidates = self._candidates()
        if candidates is None:
            return Tick("PAUSED")
        for event_id, target in candidates:
            if self._stopping():
                return Tick("STOPPED")
            first, started = self._observe(target)
            if first is None or not self._ready(first, target, started):
                continue
            if self._stopping():
                return Tick("STOPPED")
            if self.resume_hooks is None:
                claim = self.queue.claim(fixture=True, available={target.url},
                                         max_deliveries=self.max_deliveries, event_id=event_id)
            else:
                try:
                    claim = self.resume_hooks.claim(self.queue, first, event_id,
                                                    self.max_deliveries)
                except Exception:
                    # Claim may have committed; never attempt another dispatch.
                    return Tick("RECONCILE_REQUIRED", event_id)
            if claim is None:
                continue
            if (not isinstance(claim, dict) or claim.get("event_id") != event_id
                    or claim.get("project") != target.project or claim.get("url") != target.url
                    or not isinstance(claim.get("lease"), str) or not claim["lease"]):
                return Tick("RECONCILE_REQUIRED", event_id)
            if self.fixture_turn_end is not None:
                try:
                    with self.queue.db() as c:
                        bound=budget.bind_fixture_claim(c,claim,target,first.generation)
                    if not bound:
                        return self._finish(claim,"NOT_SENT","STATE_CHANGED")
                except Exception:
                    return Tick("RECONCILE_REQUIRED",event_id)
            result=self._dispatch(claim, target, first)
            if self.fixture_turn_end is not None and result.status=="UNCERTAIN":
                self.queue.pause(True)
                return Tick("RECONCILE_REQUIRED",event_id)
            return result
        return Tick("WAITING")

    def run(self, stop, interval=2.0):
        """One interruptible loop; caller owns process lifecycle and recovery."""
        if not math.isfinite(interval) or interval <= 0:
            raise ValueError("invalid interval")
        if not self.fixture or self.adapter is None:
            return Tick("MANUAL_ONLY")
        while not stop.is_set():
            result = self.tick()
            if result.status in ("RECONCILE_REQUIRED", "RESUME_POLICY_ERROR", "BUDGET_REQUIRED"):
                return result
            stop.wait(interval)
        return Tick("STOPPED")


if __name__ == "__main__":
    print(json.dumps({"status": "MANUAL_ONLY"}))
