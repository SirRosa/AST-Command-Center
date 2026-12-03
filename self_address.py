"""CC-E: identity-only initial registration and scoped self-route readback.

Only a trusted LOCAL lifecycle owner may instantiate InitialAddress. No CLI,
browser discovery, new queue, transport, permission request or live admission.
An owner must supply actual, independently checked bootstrap authorization,
one-shot document capture and settled bootstrap evidence. Nothing in this
module manufactures those facts; absent owner wiring, there is no live path.
"""
from dataclasses import dataclass, field
import copy
import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time

import chat_lifecycle as cl
import command_center as cc
import turn_budget as budget
from cc_requests import route_digest
from generation_ingress import deny_managed
from transports.mv3_roundtrip.bridge import ROUTE

_HEX32 = re.compile(r"[a-f0-9]{32}")
_DOC = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", re.I)
_MAX_AGE_MS = 5000
UNKNOWN = {"status": "UNKNOWN", "generation": None, "route_id": None}


@dataclass(frozen=True)
class Ticket:
    project: str
    agent: str
    generation: str
    request_id: str
    role: str
    budget_role: str
    manifest_digest: str
    challenge: str = field(repr=False)

    def browser_binding(self):
        # Local paired owner only. Do not send challenge to a chat or GitHub.
        return {k: getattr(self, k) for k in ("project", "agent", "generation",
                "request_id", "manifest_digest", "challenge")}


@dataclass(frozen=True)
class Capture:
    ticket: Ticket
    tab_id: int = field(repr=False)
    window_id: int = field(repr=False)
    document_id: str = field(repr=False)
    route: str = field(repr=False)
    observed_at_ms: int


def _fresh(observed, now):
    return type(observed) is int and 0 <= now - observed <= _MAX_AGE_MS


def _capture(ticket, raw, now):
    # This is validation of the trusted owner's private, authenticated input,
    # NOT authentication of arbitrary JSON by schema or a caller's boolean.
    expected = ticket.browser_binding()
    extra = {"status", "tab_id", "window_id", "document_id", "route", "observed_at_ms"}
    cc.require(type(raw) is dict and set(raw) == set(expected) | extra
               and raw["status"] == "CANDIDATE"
               and all(raw[k] == v for k, v in expected.items()),
               "SELF_ADDRESS_CAPTURE_MISMATCH")
    cc.require(all(type(raw[k]) is int and raw[k] >= 0 for k in ("tab_id", "window_id"))
               and isinstance(raw["document_id"], str) and _DOC.fullmatch(raw["document_id"])
               and isinstance(raw["route"], str) and ROUTE.fullmatch(raw["route"])
               and _fresh(raw["observed_at_ms"], now), "SELF_ADDRESS_CAPTURE_INVALID")
    return Capture(ticket, raw["tab_id"], raw["window_id"], raw["document_id"],
                   raw["route"], raw["observed_at_ms"])


def _public(project, agent, generation, request_id):
    # Stable within a generation; not derived from the private URL or its
    # digest, not a credential and not an independent readiness observation.
    handle = hashlib.sha256(("cc-self-address-v1:" + cl.canonical(
        [project, agent, generation, request_id])).encode("ascii")).hexdigest()
    return {"status": "BOUND", "generation": generation, "route_id": handle}


def own_route(c, grant):
    """Call inside the existing authenticated ScopedQueue status transaction.

    The grant, never a caller-selected identity, selects the logical agent.
    BOUND identifies the credential's registered generation, not a browser
    readiness signal or proof that an arbitrary caller owns that conversation.
    """
    try:
        project, agent = grant["project"], grant["agent"]
        if ("status" not in grant["actions"] or time.time() >= grant["expires_at"]
                or not all(isinstance(s, str) and cc.ID.fullmatch(s)
                           for s in (project, agent))):
            return dict(UNKNOWN)
        a = c.execute("SELECT url FROM agents WHERE project=? AND id=?",
                      (project, agent)).fetchone()
        if a is None:
            return dict(UNKNOWN)
        digest = route_digest(a["url"])
        if not hmac.compare_digest(digest, grant["route_sha256"]):
            return dict(UNKNOWN)
        generation = cl.resolve_generation(c, project, agent, digest)
        if generation is None or c.execute("""SELECT 1 FROM cl_generations
             WHERE project=? AND agent=? AND state IN ('PREPARED','STAGED','UNCERTAIN')""",
             (project, agent)).fetchone():
            return dict(UNKNOWN)
        row = c.execute("""SELECT request_id,role FROM cl_generations
            WHERE project=? AND agent=? AND generation=? AND state='ACTIVE'""",
            (project, agent, generation)).fetchone()
        if (row is None or row["role"] != grant["role"]
                or not isinstance(row["request_id"], str)
                or not cc.ID.fullmatch(row["request_id"])):
            return dict(UNKNOWN)
        return _public(project, agent, generation, row["request_id"])
    except (sqlite3.Error, ValueError, TypeError, KeyError, AttributeError):
        return dict(UNKNOWN)


def _initial_boundary(c, ticket, *, pending=False):
    # Same registry and budget; no implicit downgrade of a managed project.
    deny_managed(c, ticket.project)
    cc.require(budget.setting(c, "paused") == "1" and not budget.latched(c),
               "SELF_ADDRESS_PAUSE_REQUIRED")
    cc.require(1 <= budget.cap(c) <= 6 and not budget.has_uncertainty(c)
               and budget.consistent(c) and budget.within(c),
               "SELF_ADDRESS_BUDGET_UNAVAILABLE")
    cl.init(c)
    p, a = ticket.project, ticket.agent
    cc.require(not c.execute("SELECT 1 FROM agents WHERE project=? AND id=?", (p, a)).fetchone(),
               "SELF_ADDRESS_ALREADY_REGISTERED")
    if pending:
        row=c.execute("""SELECT * FROM cl_generations WHERE project=? AND agent=?
            AND request_id=? AND generation=? AND predecessor IS NULL AND state='PREPARED'
            AND route_digest IS NULL""",(p,a,ticket.request_id,ticket.generation)).fetchone()
        r=budget.require_handoff(c,p,a,ticket.request_id)
        cc.require(row is not None and row["manifest_digest"]==ticket.manifest_digest
                   and row["role"]==ticket.role and r is not None and r["role"]==ticket.budget_role
                   and r["task"]=="initial-bootstrap" and r["correlation"]==budget.initial_correlation(ticket.request_id),
                   "SELF_ADDRESS_INITIAL_RESERVATION_MISMATCH")
    else:
        cc.require(not c.execute("""SELECT 1 FROM cl_generations WHERE
            (project=? AND agent=? AND state!='CANCELLED') OR request_id=? OR generation=?""",
            (p,a,ticket.request_id,ticket.generation)).fetchone()
            and budget.active(c,p,a) is None,"SELF_ADDRESS_ALREADY_REGISTERED")
    cc.require(not c.execute("SELECT 1 FROM project_pauses WHERE project=?",(p,)).fetchone()
               and budget.role_for(c, p, a) is None
               and not c.execute("SELECT 1 FROM resource_locks WHERE project=? AND agent=?",
                                 (p, a)).fetchone()
               and not c.execute("SELECT 1 FROM events WHERE state='DISPATCHING' OR lease IS NOT NULL").fetchone()
               and not any(cl.related(c, p, a)), "SELF_ADDRESS_UNSETTLED_STATE")


class InitialAddress:
    """One local owner's one-shot identity registration; no external send.

    authorize_bootstrap(ticket): read-only verification of the existing
    explicit fixture grant; no action permitted by this callback. The
    constructor records the exact one-shot ownership before returning.
    read_capture(ticket): obtain fresh paired exact-document evidence (private).
    confirm_completed(c,ticket,capture): independently revalidate the owner,
    immutable bootstrap receipt, actual completion/inactivity, absence of draft
    and service restriction, and accounted/settled global turn reservation.
    It must be a read-only trusted local verifier, never an agent assertion or
    generic caller-supplied JSON. Missing verifier means no registration.

    Explicit fixture-only construction: the current V017 has no live sources.
    Use the same lifecycle PREPARED row and global capacity ledger, never a
    placeholder agent. Unknown results retain the reservation and pause until
    independent no-effect reconciliation; no automatic replay or cutover.
    The metadata reservation is not a grant to create or contact a service.
    """
    def __init__(self, q, sources, *, project, agent, generation, request_id,
                 role, budget_role, label, bootstrap, authorize_bootstrap,
                 read_capture, confirm_completed, fixture_only=False):
        cc.require(fixture_only is True and type(q) is cc.Queue, "SELF_ADDRESS_FIXTURE_OWNER_REQUIRED")
        cc.require(all(callable(f) for f in (authorize_bootstrap, read_capture,
                   confirm_completed)), "SELF_ADDRESS_OWNER_UNAVAILABLE")
        cc.require((role == "coordinator" and budget_role == "conductor")
                   or (role == "worker" and budget_role in ("executor", "tester")),
                   "SELF_ADDRESS_ROLE_MISMATCH")
        self._q, self._sources = q, copy.deepcopy(sources)
        self._args = dict(project=project, agent=agent, generation=generation,
                          request_id=request_id, role=role, label=label,
                          bootstrap=copy.deepcopy(bootstrap), predecessor=None,
                          checkpoint=None)
        digest, event = cl.verify(self._sources, **self._args)
        cc.require(event is None, "SELF_ADDRESS_INITIAL_ONLY")
        self.ticket = Ticket(project, agent, generation, request_id, role,
                             budget_role, digest, secrets.token_hex(16))
        with q.db() as c:
            _initial_boundary(c, self.ticket)
        cc.require(authorize_bootstrap(self.ticket) is True,
                   "SELF_ADDRESS_BOOTSTRAP_NOT_AUTHORIZED")
        with q.db() as c:
            t=self.ticket
            _initial_boundary(c,t)
            budget.reserve_initial(c,t.project,t.agent,t.request_id,t.role,t.budget_role,cl.watermark(c))
            cl.insert_generation(c,project=t.project,agent=t.agent,request_id=t.request_id,
                generation=t.generation,predecessor=None,role=t.role,label=self._args["label"],
                bootstrap=self._args["bootstrap"],checkpoint=None,manifest_digest=t.manifest_digest,
                checkpoint_id=None,checkpoint_seq=None,route=None,state="PREPARED",activated_seq=None)
            cc.require(budget.consistent(c) and budget.within(c),"SELF_ADDRESS_INITIAL_RESERVATION_INVALID")
        self._read_capture, self._confirm = read_capture, confirm_completed
        self._lock, self._used = threading.Lock(), False

    def register(self):
        with self._lock:
            cc.require(not self._used, "SELF_ADDRESS_ATTEMPT_CONSUMED")
            # Unknown or failed effect is never automatically retried.
            self._used = True
        try:
            return self._register()
        except BaseException:
            # Unknown or failed evidence must never release the reservation.
            # A crash leaves PREPARED durably; explicit no-effect cancel is
            # the only available reconciliation path in this fixture scope.
            with self._q.db() as c:
                t=self.ticket
                row=c.execute("SELECT state FROM cl_generations WHERE request_id=? AND generation=?",
                              (t.request_id,t.generation)).fetchone()
                if row is not None and row["state"]=="PREPARED":
                    budget.require_handoff(c,t.project,t.agent,t.request_id)
                    c.execute("UPDATE cl_generations SET state='UNCERTAIN',changed=? WHERE request_id=?",
                              (time.time(),t.request_id))
                    c.execute("UPDATE settings SET value='1' WHERE key='paused'")
            raise

    def _register(self):
        t = self.ticket
        digest, event = cl.verify(self._sources, **self._args)
        cc.require(event is None and digest == t.manifest_digest,
                   "SELF_ADDRESS_BOOTSTRAP_CHANGED")
        candidate = _capture(t, self._read_capture(t), int(time.time() * 1000))
        url = candidate.route
        rd = route_digest(url)
        with self._q.db() as c:
            _initial_boundary(c, t, pending=True)
            before = c.total_changes
            cc.require(_fresh(candidate.observed_at_ms, int(time.time()*1000))
                       and self._confirm(c, t, candidate) is True,
                       "SELF_ADDRESS_COMPLETION_UNVERIFIED")
            cc.require(c.total_changes == before, "SELF_ADDRESS_VERIFIER_MUTATED_QUEUE")
            # Check again after the verifier; it must not mutate the queue.
            _initial_boundary(c, t, pending=True)
            cc.require(_fresh(candidate.observed_at_ms, int(time.time()*1000)),
                       "SELF_ADDRESS_CAPTURE_EXPIRED")
            cc.require(not c.execute("SELECT 1 FROM agents WHERE url=?", (url,)).fetchone()
                       and not c.execute("SELECT 1 FROM cl_generations WHERE route_digest=?",
                                         (rd,)).fetchone(), "SELF_ADDRESS_ROUTE_COLLISION")
            c.execute("INSERT INTO agents VALUES(?,?,?,'IDLE',NULL)", (t.project,t.agent,url))
            changed=c.execute("""UPDATE cl_generations SET route_digest=?,state='ACTIVE',activated_seq=?,changed=?
                WHERE request_id=? AND generation=? AND state='PREPARED'""",
                (rd,cl.watermark(c),time.time(),t.request_id,t.generation))
            cc.require(changed.rowcount==1,"SELF_ADDRESS_INITIAL_RESERVATION_MISMATCH")
            budget.settle_handoff(c,t.project,t.agent,t.request_id)
            budget.set_role(c, t.project, t.agent, t.budget_role)
            cc.require(cl.resolve_generation(c,t.project,t.agent,rd)==t.generation
                       and budget.consistent(c) and budget.within(c),
                       "SELF_ADDRESS_REGISTRY_INVARIANT")
            c.execute("INSERT INTO log(event,action) VALUES(?,?)",
                      (t.request_id,"self-address-initial-registration"))
            return _public(t.project,t.agent,t.generation,t.request_id)
