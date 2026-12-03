"""Shared receipt evidence reader. No send, READY, end-turn or reconciliation.

A Git commit is cooperative evidence, not proof of actual input provenance.
The controller must independently establish the configured source, exact local
generation binding and independent input witness. Absent evidence -> UNKNOWN.
Only a loopback fixture can be adapted to the existing FixtureReceipt type.
"""
from dataclasses import dataclass, field
import hashlib
import json
import math
import re
import sqlite3
import subprocess
import time

import command_center as cc
from agent_monitor import Target, Observation
from cc_shared_transport import ReceiptExpectation, FixtureReceipt
from cc_requests import checkpoint_body
from generation_ingress import digest, managed, regular_blob, source_digest, unique_pairs
from turn_budget import active, cap, FIXTURE_ROUTE

_DIRECTORY = re.compile(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*")


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


@dataclass(frozen=True)
class LocalGeneration:
    """Independent current generation observation bound to existing reservation.

    For real routes this must come from an independently established local
    identity source, NOT from the agent's Git record, route alone or DB IDLE.
    No such real provider is implemented here.
    """
    target: Target
    reservation_id: int
    generation: str = field(repr=False)
    observed_at: float


@dataclass(frozen=True)
class AttemptPin:
    target: Target
    generation: str = field(repr=False)
    event_id: str
    correlation_id: str
    task_id: str
    lease: str = field(repr=False)
    prompt_sha256: str = field(repr=False)
    reservation_id: int
    claim_seq: int
    body_digest: str
    source_event_id: str
    source_event_digest: str
    source_digest: str
    baseline_head: str
    event_blob: str
    receipt_path: str
    prepared_at: float


@dataclass(frozen=True)
class InputWitness:
    """Independent observed input record, not sender evidence or Git metadata.

    A trusted reader must retrieve its own observation by event ID, with actual
    attempt binding. No expectation or receipt JSON is supplied to that reader.
    This is a contract, not an implementation of a real observer.
    """
    target: Target
    generation: str = field(repr=False)
    event_id: str
    correlation_id: str
    lease: str = field(repr=False)
    prompt_sha256: str = field(repr=False)
    observed_at: float
    receipt_commit: str
    observed_transport_input: bool = False
    manual_relay: bool = True


@dataclass(frozen=True)
class ReceiptReview:
    status: str
    reason: str
    cooperative_match: bool = False
    receipt_commit: str | None = None
    witness_at: float | None = field(default=None, repr=False)


class ReceiptSource:
    """Read-only verifier on one existing Queue and approved Git source list.

    Sources are controller-owned configuration, not received agent references.
    prepare() is called before the actual authorization/effect, review() after.
    Keep the immutable AttemptPin locally; never publish lease, route or binding.
    No polling loop, new database, receipt writer, credential or transport.
    """
    def __init__(self, queue, sources, *, receipt_directory="receipts",
                 generation_reader=None, witness_reader=None, clock=time.monotonic,
                 max_age=5.0):
        require(isinstance(receipt_directory,str) and _DIRECTORY.fullmatch(receipt_directory),
                "INVALID_RECEIPT_DIRECTORY")
        require(type(max_age) in (float,int) and math.isfinite(max_age) and 0<max_age<=5,
                "INVALID_AGE")
        # Freeze configured values; no branch, directory or path from receipts.
        self.sources=json.loads(json.dumps(sources))
        require(isinstance(self.sources,list),"INVALID_SOURCES")
        self.queue=queue
        self.directory=receipt_directory
        self.generation_reader=generation_reader
        self.witness_reader=witness_reader
        self.clock=clock
        self.max_age=max_age

    def _fresh(self, at, earliest):
        now=self.clock()
        return (type(at) in (float,int) and math.isfinite(at)
                and earliest<=at<=now and now-at<=self.max_age)

    def _source(self, target):
        matches=[s for s in self.sources if s.get("project")==target.project]
        require(len(matches)==1,"SOURCE_AMBIGUOUS")
        s=matches[0]
        events=s.get("event_directory","events")
        require(not (self.directory==events or self.directory.startswith(events+"/")
                     or events.startswith(self.directory+"/")),"RECEIPT_EVENT_SCOPE_COLLISION")
        return s

    def _context(self, source):
        ctx=cc.fetch_source(source)
        require(not cc.git(ctx[0],"replace","-l"),"REPLACEMENT_OBJECTS")
        require(cc.git(ctx[0],"cat-file","-t",ctx[5])=="commit","HEAD_NOT_COMMIT")
        return ctx

    def _snapshot(self, target, event_id, lease, generation, *, after=False):
        """One local read transaction. No authorization or settlement here."""
        require(type(target) is Target and all(isinstance(s,str) and cc.ID.fullmatch(s)
                    for s in (target.project,target.agent,event_id))
                and isinstance(generation,str) and 0<len(generation)<=512
                and isinstance(lease,str) and re.fullmatch(r"[a-f0-9]{48}",lease),
                "ATTEMPT_IDENTITY")
        with self.queue.db() as c:
            require(cap(c)>0 and not managed(c,target.project),"UNSUPPORTED_RESERVATION")
            row=c.execute("SELECT * FROM events WHERE id=?",(event_id,)).fetchone()
            a=c.execute("SELECT * FROM agents WHERE project=? AND id=?",
                        (target.project,target.agent)).fetchone()
            r=active(c,target.project,target.agent)
            require(row is not None and a is not None and r is not None,"RESERVATION_MISSING")
            states=("DISPATCHING","UNCERTAIN") if after else ("DISPATCHING",)
            require(row["state"] in states and a["state"]==row["state"]
                    and row["project"]==target.project and row["recipient"]==target.agent
                    and a["url"]==target.url and r["event_id"]==event_id
                    and r["handoff_request"] is None and r["claim_seq"]==row["claim_seq"]
                    and row["claim_seq"] is not None
                    and (row["lease"]==lease or (after and row["state"]=="UNCERTAIN"
                                                 and row["lease"] is None)),
                    "ATTEMPT_CHANGED")
            e=json.loads(row["body"],object_pairs_hook=unique_pairs)
            require(e["schema_version"]==2 and e["event_id"]==event_id
                    and e["project_id"]==target.project and e["recipient"]==target.agent
                    and e["correlation_id"]==a["correlation"]==r["correlation"]
                    and e["task_id"]==r["task"] and digest(e)==row["digest"],
                    "EVENT_BINDING")
            # Existing durable fixture binding, never reinterpret as real identity.
            if FIXTURE_ROUTE.fullmatch(target.url):
                require(r["fixture_generation"]==generation
                        and r["fixture_route_digest"]==sha256(target.url),"GENERATION_CHANGED")
            else:
                require(cc.CHAT.fullmatch(target.url) and callable(self.generation_reader),
                        "REAL_GENERATION_SOURCE_UNAVAILABLE")
            source_event=e
            if row["local_resume"]:
                intent=c.execute("SELECT * FROM cc_resume_intents WHERE promoted_event=?",
                                 (event_id,)).fetchone()
                require(intent is not None and intent["generation"]==generation
                        and intent["route_digest"]==sha256(target.url)
                        and intent["state"] in ("PROMOTED","UNCERTAIN")
                        and (not after or intent["authorized"]==1),"RESUME_BINDING")
                source_event=checkpoint_body(c,intent)
                require(source_event is not None,"CHECKPOINT_UNVERIFIED")
                derived=dict(source_event,type="RESUME_LOCAL",event_id=event_id,
                    sender=target.agent,recipient=target.agent,correlation_id=e["correlation_id"],
                    release_turn=False,release_correlation_id=None,requires_user=False)
                require(e==derived,"RESUME_SOURCE_MISMATCH")
            else:
                require(e["type"]!="RESUME_LOCAL","RESUME_NAMESPACE_MISMATCH")
            return (e,source_event,r["id"],row["claim_seq"],row["digest"],
                    sha256(self.queue.render_prompt(e)))

    def _generation(self, target, reservation_id, generation):
        if FIXTURE_ROUTE.fullmatch(target.url) and self.generation_reader is None:
            # Fixture only: the existing Monitor already binds the generation.
            return True
        if not callable(self.generation_reader):
            return False
        started=self.clock()
        try:
            g=self.generation_reader(target)
        except Exception:
            return False
        return (type(g) is LocalGeneration and g.target==target
                and g.reservation_id==reservation_id and g.generation==generation
                and self._fresh(g.observed_at,started))

    def _history(self, ctx, path, revision=None):
        return cc.git(ctx[0],"log","--full-history","--format=%H",revision or ctx[5],"--",path).splitlines()

    def _event(self, ctx, e):
        f=ctx[3]+"/"+e["event_id"]+".json"
        read=cc.read_source_event(ctx,f)
        strict=cc.validate(json.loads(cc.git(ctx[0],"show",ctx[5]+":"+f),
                                     object_pairs_hook=unique_pairs),ctx[1])
        require(read==strict==e,"SOURCE_EVENT_MISMATCH")
        regular_blob(ctx[0],e["document"]["commit"],e["document"]["path"])
        return f,regular_blob(ctx[0],ctx[5],f)

    def prepare(self, claim, observation):
        """Return local pin BEFORE authorization, or None. No external effect."""
        try:
            require(type(claim) is dict and type(observation) is Observation,"ATTEMPT_SHAPE")
            target=observation.target
            generation=observation.generation
            require(claim["project"]==target.project and claim["url"]==target.url
                    and observation.identity_verified is True
                    and self._fresh(observation.observed_at,self.clock()-self.max_age),
                    "TARGET_UNVERIFIED")
            snap=self._snapshot(target,claim["event_id"],claim["lease"],generation)
            e,source_event,rid,seq,body_digest,prompt_digest=snap
            require(sha256(claim["prompt"])==prompt_digest
                    and (claim.get("local_resume") is True)==(e["type"]=="RESUME_LOCAL"),
                    "CLAIM_PROMPT_MISMATCH")
            s=self._source(target)
            ctx=self._context(s)
            event_path,blob=self._event(ctx,source_event)
            path=self.directory+"/"+e["event_id"]+".json"
            require(not self._history(ctx,path)
                    and not cc.git(ctx[0],"ls-tree",ctx[5],"--",path),"RECEIPT_ALREADY_EXISTS")
            require(self._generation(target,rid,generation)
                    and self._snapshot(target,e["event_id"],claim["lease"],generation)==snap,"ATTEMPT_CHANGED")
            return AttemptPin(target,generation,e["event_id"],e["correlation_id"],e["task_id"],
                claim["lease"],prompt_digest,rid,seq,body_digest,source_event["event_id"],
                digest(source_event),source_digest(s),ctx[5],blob,path,self.clock())
        except (ValueError,TypeError,KeyError,AttributeError,OSError,sqlite3.Error,
                subprocess.SubprocessError,OverflowError):
            return None

    def _same(self, pin, snap):
        e,source_event,rid,seq,body_digest,prompt_digest=snap
        return (e["event_id"]==pin.event_id and e["correlation_id"]==pin.correlation_id
                and e["task_id"]==pin.task_id and rid==pin.reservation_id and seq==pin.claim_seq
                and body_digest==pin.body_digest and prompt_digest==pin.prompt_sha256
                and source_event["event_id"]==pin.source_event_id
                and digest(source_event)==pin.source_event_digest)

    def review(self, pin, expected):
        """Verify cooperative record plus independent witness; never settle Queue.

        UNKNOWN is also returned for a perfectly matching Git record when
        the independent observation is absent, stale or mismatched.
        """
        matched=False
        receipt_commit=None
        def unknown(reason):
            return ReceiptReview("UNKNOWN",reason,matched,receipt_commit)
        try:
            require(type(pin) is AttemptPin and type(expected) is ReceiptExpectation
                    and all(getattr(pin,k)==getattr(expected,k) for k in
                        ("target","generation","event_id","correlation_id","lease","prompt_sha256"))
                    and type(expected.authorized_at) in (float,int)
                    and math.isfinite(expected.authorized_at)
                    and pin.prepared_at<=expected.authorized_at<=self.clock(),"EXPECTATION_MISMATCH")
            snap=self._snapshot(pin.target,pin.event_id,pin.lease,pin.generation,after=True)
            require(self._same(pin,snap) and self._generation(pin.target,pin.reservation_id,pin.generation),
                    "ATTEMPT_CHANGED")
            s=self._source(pin.target)
            require(source_digest(s)==pin.source_digest,"SOURCE_CHANGED")
            ctx=self._context(s)
            cc.git(ctx[0],"merge-base","--is-ancestor",pin.baseline_head,ctx[5])
            event_path,blob=self._event(ctx,snap[1])
            require(blob==pin.event_blob and not self._history(
                ctx,event_path,pin.baseline_head+".."+ctx[5]),"SOURCE_EVENT_CHANGED")
            require(pin.receipt_path==self.directory+"/"+pin.event_id+".json","RECEIPT_PATH_MISMATCH")
            history=self._history(ctx,pin.receipt_path)
            if not history:
                return unknown("RECEIPT_NOT_AVAILABLE")
            require(len(history)==1 and cc.SHA.fullmatch(history[0]),"RECEIPT_HISTORY_AMBIGUOUS")
            commit=history[0]
            require(commit!=pin.baseline_head,"STALE_RECEIPT")
            cc.git(ctx[0],"merge-base","--is-ancestor",pin.baseline_head,commit)
            require(cc.git(ctx[0],"cat-file","-t",commit)=="commit","RECEIPT_NOT_COMMIT")
            lineage=cc.git(ctx[0],"rev-list","--parents","-n","1",commit).split()
            require(len(lineage)==2 and lineage[0]==commit,"RECEIPT_PARENT_AMBIGUOUS")
            require(cc.git(ctx[0],"diff-tree","--no-commit-id","--name-status","-r","--no-renames",
                lineage[1],commit)=="A\t"+pin.receipt_path,"RECEIPT_NOT_SINGLE_ADDITION")
            require(regular_blob(ctx[0],commit,pin.receipt_path)==regular_blob(ctx[0],ctx[5],pin.receipt_path),
                    "RECEIPT_CHANGED")
            require(0<int(cc.git(ctx[0],"cat-file","-s",commit+":"+pin.receipt_path))<=16384,
                    "RECEIPT_SIZE")
            body=json.loads(cc.git(ctx[0],"show",commit+":"+pin.receipt_path),object_pairs_hook=unique_pairs)
            e=snap[0]
            want={k:e[k] for k in ("project_id","task_id","event_id","correlation_id","sender","recipient","document")}
            want.update(receipt_source="NEW_CHAT_INPUT",manual_relay=False,attempt=1,
                        generation_sha256=sha256(pin.generation),prompt_sha256=pin.prompt_sha256)
            require(type(body) is dict and type(body.get("attempt")) is int
                    and body.get("manual_relay") is False and body==want,"RECEIPT_IDENTITY_MISMATCH")
            matched=True
            receipt_commit=commit
            # The independent reader receives ONLY event ID, not expected
            # metadata, Git proof, lease or requested generation to echo.
            if not callable(self.witness_reader):
                return unknown("INDEPENDENT_INPUT_SOURCE_UNAVAILABLE")
            try:
                witness=self.witness_reader(pin.event_id)
            except Exception:
                return unknown("INDEPENDENT_INPUT_SOURCE_UNAVAILABLE")
            if (type(witness) is not InputWitness or witness.receipt_commit!=commit
                    or witness.observed_transport_input is not True or witness.manual_relay is not False
                    or any(getattr(witness,k)!=getattr(expected,k) for k in
                        ("target","generation","event_id","correlation_id","lease","prompt_sha256"))
                    or not self._fresh(witness.observed_at,expected.authorized_at)):
                return unknown("INDEPENDENT_INPUT_UNVERIFIED")
            require(self._generation(pin.target,pin.reservation_id,pin.generation)
                    and self._same(pin,self._snapshot(pin.target,pin.event_id,pin.lease,pin.generation,after=True))
                    and self._fresh(witness.observed_at,expected.authorized_at),"ATTEMPT_CHANGED")
            return ReceiptReview("RECEIPT_VERIFIED","EXACT_INDEPENDENT_INPUT",True,commit,witness.observed_at)
        except (ValueError,TypeError,KeyError,AttributeError,OSError,sqlite3.Error,
                subprocess.SubprocessError,OverflowError):
            return unknown("EVIDENCE_UNVERIFIED")

    def fixture_receipt(self, pin, expected):
        """Existing synchronous adapter interface. Never return proof for live."""
        if (type(pin) is not AttemptPin or type(pin.target) is not Target
                or not isinstance(pin.target.url,str) or not FIXTURE_ROUTE.fullmatch(pin.target.url)):
            return None
        r=self.review(pin,expected)
        if r.status!="RECEIPT_VERIFIED":
            return None
        return FixtureReceipt(expected.target,expected.generation,expected.event_id,
                              expected.correlation_id,expected.lease,expected.prompt_sha256,
                              r.witness_at,True)
