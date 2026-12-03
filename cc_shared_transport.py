"""Shared Monitor adapter for the existing MV3 Command/result contract.

Only independently supplied LOOPBACK FIXTURE sources can be used today.
No actual browser binding/permission/readiness/receipt source is implemented.
Monitor/QueueResumeHooks retain claim, lease, authorization, settlement,
budget, recovery and release ownership. The finite MV3CCBridge is unchanged.
"""
from dataclasses import dataclass, field
import hashlib
import json
import math
import re
import time
from typing import Callable, Protocol

from agent_monitor import Delivery, Observation, Target
from cc_mv3_bridge import Command, classify
from command_center import ID, Queue
from generation_ingress import managed
from turn_budget import valid_claim

_FIXTURE = re.compile(r"http://127\.0\.0\.1:[0-9]+/fixture/[a-z0-9-]+")
_BINDING = re.compile(r"[a-f0-9]{32}")


@dataclass(frozen=True)
class TransportBinding:
    """Trusted fixture grant for the exact current destination/generation."""
    target: Target
    generation: str
    binding: str = field(repr=False)
    expires_at: float = 0.0
    authorized: bool = False


@dataclass(frozen=True)
class ReceiptExpectation:
    """Expected identity only. Not a receipt or evidence of any action."""
    target: Target
    generation: str
    event_id: str
    correlation_id: str
    lease: str = field(repr=False)
    prompt_sha256: str = field(repr=False)
    authorized_at: float


@dataclass(frozen=True)
class FixtureReceipt:
    """Independent trusted fixture input observation for the expected attempt.

    The provider must actually observe the delivered fixture event, not echo
    the expectation, trust a click, or infer receipt from a later release.
    This type is deliberately not a live receipt or Git proof format.
    """
    target: Target
    generation: str
    event_id: str
    correlation_id: str
    lease: str = field(repr=False)
    prompt_sha256: str = field(repr=False)
    observed_at: float
    verified: bool = False


class FixtureCommand(Protocol):
    def __call__(self, command: Command, authorize: Callable[[], bool]) -> dict: ...


class SharedMV3Adapter:
    """Adapt the existing bounded command seam to Monitor's Adapter protocol.

    Sources must be trusted, independently supplied fixture observations,
    exact current grant binding, bounded command invocation and independent
    receipt. Never wire a production browser or a live route to this class.
    The injected invocation owns its final transport-level checks and must
    call authorize once immediately before effect. Monitor's callback owns
    the final fresh observation and the existing one-use resume authorization.
    No source configured means UNKNOWN and no invocation, even in fixture mode.
    """
    def __init__(self, queue: Queue, *, fixture_only=False,
                 observe_fixture=None, bind_fixture=None,
                 invoke_fixture: FixtureCommand | None = None,
                 receipt_fixture=None, receipt_source=None,
                 max_age=5.0, clock=time.monotonic):
        if type(max_age) not in (int,float) or not math.isfinite(max_age) or not 0<max_age<=5:
            raise ValueError("invalid fixture observation age")
        self.queue = queue
        self.clock = clock
        self.max_age = max_age
        self.observe_fixture = observe_fixture
        self.bind_fixture = bind_fixture
        self.invoke_fixture = invoke_fixture
        self.receipt_fixture = receipt_fixture
        self.receipt_source = receipt_source
        if receipt_source is not None:
            # Import only at construction; the reader shares our existing
            # evidence types. There is no live constructor or source.
            from cc_receipt_source import ReceiptSource
            if (fixture_only is not True or receipt_fixture is not None
                    or type(receipt_source) is not ReceiptSource
                    or receipt_source.queue is not queue):
                raise ValueError("exact shared fixture receipt source required")
        receipt_ready=(callable(receipt_fixture) if receipt_source is None
                       else callable(receipt_source.witness_reader))
        self.enabled = fixture_only is True and receipt_ready and all(callable(x) for x in
            (observe_fixture, bind_fixture, invoke_fixture))

    @staticmethod
    def _target(target):
        return (type(target) is Target and all(isinstance(s,str) and ID.fullmatch(s)
                    for s in (target.project,target.agent))
                and isinstance(target.url,str) and _FIXTURE.fullmatch(target.url) is not None)

    def _fresh(self, at, started):
        now = self.clock()
        return (type(at) in (int,float) and math.isfinite(at)
                and started <= at <= now and now-at <= self.max_age)

    def _ready(self, obs, target, started):
        return (type(obs) is Observation and obs.target == target
                and obs.state == "READY" and isinstance(obs.generation,str)
                and 0<len(obs.generation)<=512 and self._fresh(obs.observed_at,started)
                and all(x is True for x in (obs.identity_verified,obs.turn_inactive,
                                            obs.send_enabled,obs.service_unrestricted)))

    def observe(self, target):
        started = self.clock()
        unknown = Observation(target,"UNKNOWN",started,"")
        if not self.enabled or not self._target(target):
            return unknown
        try:
            obs = self.observe_fixture(target)
            if self._ready(obs,target,started):
                return obs
            # Explicit, fresh limit evidence must reach the existing latch.
            if (type(obs) is Observation and obs.target == target
                    and obs.state == "SERVICE_LIMIT" and obs.identity_verified is True
                    and self._fresh(obs.observed_at,started)):
                return obs
        except Exception:
            pass
        return unknown

    def _binding(self, target, generation):
        b = self.bind_fixture(target,generation)
        if (type(b) is TransportBinding and b.target == target and b.generation == generation
                and isinstance(b.binding,str) and _BINDING.fullmatch(b.binding)
                and type(b.expires_at) in (int,float) and math.isfinite(b.expires_at)
                and self.clock()<b.expires_at and b.authorized is True):
            return b
        return None

    def _command(self, job, target, generation, binding):
        """Read exact existing claim; never reserve, settle or release here."""
        fields = {"event_id","project","lease","url","prompt"}
        if (type(job) is not dict or set(job) not in (fields,fields|{"local_resume"})
                or ("local_resume" in job and job["local_resume"] is not True)
                or not all(isinstance(job[k],str) and job[k] for k in fields)
                or job["project"]!=target.project or job["url"]!=target.url):
            return None
        with self.queue.db() as c:
            if managed(c,target.project):
                return None
            row=c.execute("SELECT * FROM events WHERE id=?",(job["event_id"],)).fetchone()
            a=c.execute("SELECT * FROM agents WHERE project=? AND id=?",
                        (target.project,target.agent)).fetchone()
            if (row is None or a is None or row["project"]!=target.project
                    or row["recipient"]!=target.agent or row["state"]!="DISPATCHING"
                    or row["lease"]!=job["lease"] or row["claim_seq"] is None
                    or a["url"]!=target.url or a["state"]!="DISPATCHING"
                    or bool(row["local_resume"])!=(job.get("local_resume") is True)):
                return None
            e=json.loads(row["body"])
            if (e["event_id"]!=job["event_id"] or e["project_id"]!=target.project
                    or e["recipient"]!=target.agent or e["correlation_id"]!=a["correlation"]
                    or not ID.fullmatch(e["correlation_id"])
                    or job["prompt"]!=self.queue.render_prompt(e)
                    or self.queue.released_after_claim(c,row)
                    or not valid_claim(c,target.project,target.agent,row["id"])):
                return None
            # This shared seam requires an activated budget and the durable
            # generation/route binding made by the guarded Monitor.
            r=c.execute("""SELECT fixture_generation,fixture_route_digest FROM cc_turn_reservations
                        WHERE project=? AND agent=? AND event_id=? AND phase='ACTIVE'""",
                        (target.project,target.agent,row["id"])).fetchone()
            if (r is None or r["fixture_generation"]!=generation
                    or r["fixture_route_digest"]!=hashlib.sha256(target.url.encode()).hexdigest()):
                return None
            return Command(target,row["id"],e["correlation_id"],binding,job["prompt"])

    def deliver(self, claim, observation, authorize):
        target=observation.target
        generation=observation.generation
        uncertain=Delivery(target,generation,"UNCERTAIN")
        if type(claim) is not dict or not isinstance(claim.get("event_id"),str) or not isinstance(claim.get("lease"),str):
            return uncertain
        job=dict(claim)
        def result(outcome):
            return Delivery(target,generation,outcome,True,job["event_id"],job["lease"])
        if not self.enabled or not self._target(target) or not callable(authorize):
            return result("NOT_SENT")
        try:
            now=self.clock()
            if not self._ready(observation,target,now-self.max_age):
                return result("NOT_SENT")
            fresh=self.observe(target)
            # This private pre-invocation probe is not Monitor._observe().
            # Preserve explicit trusted limit evidence instead of collapsing
            # it into an ordinary NOT_SENT (which could admit another target).
            if fresh.state=="SERVICE_LIMIT":
                return result("SERVICE_LIMIT_BEFORE_EFFECT")
            if fresh.state!="READY" or fresh.generation!=generation:
                return result("NOT_SENT")
            binding=self._binding(target,generation)
            if binding is None:
                return result("NOT_SENT")
            cmd=self._command(job,target,generation,binding.binding)
            if cmd is None:
                return result("NOT_SENT")
            # Bind the cooperative proof baseline to the already reserved
            # exact attempt BEFORE any effect. Keep the pin in local memory
            # only; missing/failed preparation never invokes transport.
            # The existing guard still reobserves and authorizes afterwards.
            pin=None
            if self.receipt_source is not None:
                pin=self.receipt_source.prepare(job,fresh)
                if pin is None:
                    return result("NOT_SENT")
        except Exception:
            return result("NOT_SENT")

        called=allowed=duplicate=False
        authorized_at=None
        def guard():
            nonlocal called,allowed,duplicate,authorized_at
            if called:
                duplicate=True
                return False
            called=True
            try:
                current=self._binding(target,generation)
                if (current!=binding or self.clock()>=binding.expires_at
                        or self._command(job,target,generation,binding.binding)!=cmd):
                    return False
                # Do not call Queue.authorize_resume here. Existing Monitor
                # invokes that one-use guard via QueueResumeHooks.
                if authorize() is not True:
                    return False
                if (self.clock()>=binding.expires_at
                        or self._binding(target,generation)!=binding
                        or self._command(job,target,generation,binding.binding)!=cmd):
                    return False
                authorized_at=self.clock()
                allowed=True
                return True
            except Exception:
                return False

        try:
            raw=self.invoke_fixture(cmd,guard)
            outcome,status,_=classify(raw)
        except Exception:
            return uncertain
        if not called or duplicate:
            return uncertain
        if outcome=="NOT_SENT":
            return result("NOT_SENT")
        if not allowed or status!="INPUT_ACTION_CONFIRMED":
            return uncertain
        # Input action is not delivery. The only possible SENT path uses
        # distinct trusted fixture receipt observation, exact lease and digest.
        expectation=ReceiptExpectation(target,generation,cmd.event_id,cmd.correlation_id,
            job["lease"],hashlib.sha256(cmd.prompt.encode("utf-8")).hexdigest(),authorized_at)
        try:
            receipt=(self.receipt_source.fixture_receipt(pin,expectation)
                     if self.receipt_source is not None else self.receipt_fixture(expectation))
            if (type(receipt) is FixtureReceipt and receipt.verified is True
                    and all(getattr(receipt,k)==getattr(expectation,k) for k in
                        ("target","generation","event_id","correlation_id","lease","prompt_sha256"))
                    and self._fresh(receipt.observed_at,authorized_at)):
                return result("SENT")
        except Exception:
            pass
        # D2-SHARED-01: input-action evidence is independently distinct
        # from a missing/mismatched receipt. The integrated Monitor records
        # UNCERTAIN with this precise reason and an atomic budget pause.
        return result("INPUT_ACTION_CONFIRMED")
