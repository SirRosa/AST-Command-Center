"""V017 finite pilot, one existing Queue and existing RegisteredSession per event.

Candidate only. Explicit run, three messages, no generic scheduler, no chat
history/output collection, no private API, no replay after any effect.
A/B routes are local configuration, never emitted in logs. The caller must
use an approved checkout and actual authorization. No host action on import.
"""
import json
import re
import subprocess
import time
from pathlib import Path

import command_center as cc
from agent_monitor import Target
from cc_mv3_bridge import Arm, MV3CCBridge
from generation_ingress import regular_blob, unique_pairs
from transports.mv3_registered.bridge import RegisteredSession, resolve_registered_route
from transports.mv3_passive.build_v017_candidate import PAYLOAD, git_blob
from transports.mv3_passive.completion_pin_reader import read_pinned_completion, review_pinned_completion
from transports.mv3_passive.completion_snapshot import _binding, read_completion_snapshot
from transports.mv3_passive.temporary_protocol import TemporaryFixtureProtocol, PATHS, PROJECT

REPO = "SirRosa/AST-Command-Center"
BRANCH = "cc-dynamic-ab-v017"
PREFIX = "tests/cc-dynamic-ab-v017/"
ORDER = ("v017-start", "v017-ab", "v017-ba")
FILES = {"v017-start": ("contract.md","event-start.json","receipt-start.json","task-b.md","event-ab.json"),
         "v017-ab": ("task-b.md","event-ab.json","receipt-ab.json","reply-b.md","event-ba.json"),
         "v017-ba": ("reply-b.md","event-ba.json","receipt-ba.json","final-a.md","event-finish.json")}
CHAT = re.compile(r"https://chatgpt\.com/c/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}")
SHA = re.compile(r"[a-f0-9]{40}")


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def pinned_addition(checkout, head, name):
    path = PREFIX + name
    # Paths come exclusively from the finite FILES mapping.
    pins = cc.git(checkout, "log", "--format=%H", "--diff-filter=A", "-n", "2", head, "--", path).splitlines()
    require(len(pins)==1 and SHA.fullmatch(pins[0]), "EVIDENCE_ADDITION_UNAVAILABLE")
    pin = pins[0]
    require(regular_blob(checkout,pin,path)==regular_blob(checkout,head,path), "EVIDENCE_CHANGED")
    parents=cc.git(checkout,"rev-list","--parents","-n","1",pin).split()
    require(len(parents)==2 and parents[0]==pin, "EVIDENCE_PARENT")
    require(cc.git(checkout,"diff-tree","--no-commit-id","--name-status","-r","--no-renames",parents[1],pin)=="A\t"+path,
            "EVIDENCE_DELTA")
    return pin


def event_at(checkout, head, event_id, document_name, event_name):
    doc_pin=pinned_addition(checkout,head,document_name)
    event_pin=pinned_addition(checkout,head,event_name)
    path=PREFIX+event_name
    require(cc.git(checkout,"rev-parse",event_pin+"^")==doc_pin,"EVENT_DOCUMENT_ANCESTRY")
    require(0<int(cc.git(checkout,"cat-file","-s",event_pin+":"+path))<=16384,"EVENT_SIZE")
    e=cc.validate(json.loads(cc.git(checkout,"show",event_pin+":"+path),object_pairs_hook=unique_pairs),REPO)
    project,prefix,scope=_binding(event_id)
    s,r,t,prior,doc,_=scope[event_id]
    require((e["project_id"],e["event_id"],e["schema_version"],e["task_id"],e["sender"],e["recipient"],
             e["type"],e["correlation_id"],e["release_turn"],e["release_correlation_id"],e["requires_user"],
             e["document"])==(project,event_id,2,"AB",s,r,t,event_id+"-turn",prior is not None,prior,False,
             {"repository":REPO,"commit":doc_pin,"path":prefix+doc}),"EVENT_SCOPE")
    return e


def source_head(checkout):
    # Reuse the repository's existing trusted-origin and fixed-branch fetch.
    _,_,_,_,_,head=cc.fetch_source({"checkout":str(checkout),"repository":REPO,"branch":BRANCH,
                                    "project":PROJECT,"event_directory":PREFIX.rstrip("/")})
    require(not cc.git(checkout,"replace","-l"),"REPLACEMENT_OBJECTS_PRESENT")
    return head


def completed_chain(checkout, head, e):
    eid=e["event_id"]
    names=FILES[eid]
    pins=tuple(pinned_addition(checkout,head,name) for name in names)
    read=read_pinned_completion(checkout,head,eid,pins)
    require(read.get("status")=="PINNED_OBSERVATIONS_READ","PINNED_COMPLETION_UNAVAILABLE")
    records=read["chain"]["records"]
    require(records[1]["file"]["data"]==e,"RECEIVED_EVENT_CHANGED")
    expected={"project_id":PROJECT,"task_id":"AB","event_id":eid,"correlation_id":e["correlation_id"],
              "sender":e["sender"],"recipient":e["recipient"],"document":e["document"],
              "receipt_source":"NEW_CHAT_INPUT","manual_relay":False,"attempt":1}
    require(records[2]["file"]["data"]==expected,"RECEIPT_SCOPE")
    next_id=_binding(eid)[2][eid][-1]
    next_e=event_at(checkout,head,next_id,names[3],names[4])
    require(records[4]["file"]["data"]==next_e and next_e["release_correlation_id"]==e["correlation_id"],
            "RELEASE_SCOPE")
    return head,pins,next_e


class TemporaryPilotProtocol(TemporaryFixtureProtocol):
    """Use the same finite lifecycle with existing registered exact routes."""
    def __init__(self,root,e,checkout,routes):
        super().__init__(root,e["event_id"],checkout,"",())
        self.routes=dict(routes)
        require(set(self.routes)=={"A","B"} and len(set(self.routes.values()))==2 and
                all(CHAT.fullmatch(v) for v in self.routes.values()),"PILOT_ROUTE_SCOPE")
        require(all(resolve_registered_route(self.database,PROJECT,a)==v for a,v in self.routes.items()),
                "REGISTERED_ROUTE_CHANGED")
        self.route=self.routes[self.recipient]
        self.marker_dir=self.root/self.event_id
        self.marker_dir.mkdir(exist_ok=False)
        self.marker=self.marker_dir/"temporary-owner.json"
        self.close_snapshot=None

    def prepare_close(self,head,pins):
        with self.lock:
            require(self.stage=="INPUT_OBSERVED" and self._owned(),"CLOSE_OWNER_UNKNOWN")
            snapshot=read_completion_snapshot(self.database,self.event_id)
            review=review_pinned_completion(self.checkout,head,self.database,self.event_id,pins)
            want={"status":"DIAGNOSTIC_EVIDENCE_CONSISTENT","event_id":self.event_id,
                  "event_commit":pins[1],"receipt_commit":pins[2],"release_commit":pins[4]}
            require(review==want and snapshot.get("status")=="SNAPSHOT_OBSERVED" and
                    snapshot==read_completion_snapshot(self.database,self.event_id) and
                    self._observe("DELIVERED","IDLE",True)==self.event_body,"CLOSE_EVIDENCE_UNVERIFIED")
            self.close_snapshot=snapshot
            self.receipt_pin=pins[2]
            self.release_pin=pins[4]

    def _close(self,data):
        if (data!={} or self.stage not in ("INPUT_OBSERVED","CLOSE_ISSUED") or
                self.close_snapshot is None or not self._owned()):
            return {}
        if (read_completion_snapshot(self.database,self.event_id)!=self.close_snapshot or
                self._observe("DELIVERED","IDLE",True)!=self.event_body):
            return {}
        # The same immutable proof may be read again while the browser is
        # still waiting for idle. No new offer, Send or removal is authorized.
        # The client remains CLOSING after any ambiguous removal.
        if self.stage=="INPUT_OBSERVED":
            try:self._mark(self.marker_dir/"temporary-close-issued.json","CLOSE_ISSUED")
            except OSError:
                self.stage="BLOCKED"
                return {}
            self.stage="CLOSE_ISSUED"
        return dict(project=PROJECT,event_id=self.event_id,correlation_id=self.correlation,
                    recipient=self.recipient,route=self.route,nonce=self.nonce,
                    receipt_commit=self.receipt_pin,release_commit=self.release_pin)


class TemporaryPilotSession(RegisteredSession):
    """Reuse the existing authenticated loopback broker and authorization seam."""
    def __init__(self,installation,protocol):
        self.protocol=protocol
        self.offered=False
        super().__init__(installation,protocol.database,PROJECT,protocol.recipient,timeout=20)

    def _handle(self,path,d):
        with self.cv:
            if self.closed:
                raise ValueError("SESSION_CLOSED")
            if path in PATHS:
                if not self._route_ok():
                    return {"accepted":False} if path=="/temporary-closed" else {}
                result=self.protocol.handle(path,d)
                if path=="/temporary-offer" and result:
                    self.offered=True
                    self._contacts+=1
                self.cv.notify_all()
                return result
            if (not self.offered or self.protocol.stage!="OFFERED" or
                    path not in ("/observe","/poll","/authorize","/result")):
                raise ValueError("TEMPORARY_TARGET_REQUIRED")
            return super()._handle(path,d)

    def wait_closed_ack(self,timeout=85):
        end=time.monotonic()+timeout
        with self.cv:
            while self.protocol.stage not in ("CLOSED_ACK_RECORDED","BLOCKED") and not self.closed:
                remaining=end-time.monotonic()
                if remaining<=0:break
                self.cv.wait(remaining)
            return self.protocol.stage=="CLOSED_ACK_RECORDED"


def local_routes(path,installation):
    routes=json.loads(Path(path).read_text(encoding="utf-8"),object_pairs_hook=unique_pairs)
    require(type(routes) is list and len(routes)==2 and all(type(x) is dict and set(x)=={"id","route"} for x in routes),
            "LOCAL_ROUTE_CONFIG")
    by_id={x["id"]:x["route"] for x in routes}
    require(set(by_id)=={"A","B"} and len(set(by_id.values()))==2 and
            all(isinstance(v,str) and CHAT.fullmatch(v) for v in by_id.values()),"LOCAL_ROUTE_SCOPE")
    # Read only the local declared route array, not pairing credentials.
    configured=(Path(installation)/"extension"/"routes.js").read_text(encoding="utf-8")
    match=re.fullmatch(r"\s*(?:/\*[^*]*\*/\s*)?const\s+CC_PASSIVE_ROUTES\s*=\s*(?:Object\.freeze\(\s*(\[.*\])\s*\)|(\[.*\]))\s*;\s*",configured,re.S)
    require(match is not None,"INSTALLED_ROUTE_FORMAT")
    items=json.loads(match[1] or match[2],object_pairs_hook=unique_pairs)
    require(items==routes or (isinstance(items,list) and len(items)==2 and
            all(type(x) is dict and set(x)=={"id","route"} for x in items) and
            {x["id"]:x["route"] for x in items}==by_id),"INSTALLED_ROUTE_MISMATCH")
    return by_id


def wait_completion(checkout,e,timeout=150):
    end=time.monotonic()+timeout
    # Wait only for finite cooperative GitHub artifacts, not chat output.
    # A missing receipt is not a reason to resend.
    while time.monotonic()<end:
        try:
            head=source_head(checkout)
            names=FILES[e["event_id"]]
            # Do not treat malformed evidence as an absent receipt.
            listed=set(cc.git(checkout,"ls-tree","-r","--name-only",head,PREFIX).splitlines())
            if all(PREFIX+n in listed for n in names):
                return completed_chain(checkout,head,e)
        except subprocess.SubprocessError:
            raise RuntimeError("TRUSTED_GIT_FETCH_FAILED") from None
        time.sleep(min(5,max(0,end-time.monotonic())))
    raise RuntimeError("INDEPENDENT_RECEIPT_RELEASE_TIMEOUT")


def run_pilot(root,installation,routes_path,checkout):
    """Explicit single-run candidate. A lost session cannot be resumed here."""
    root=Path(root);installation=Path(installation).resolve(strict=True)
    checkout=Path(checkout).resolve(strict=True)
    require(all(git_blob((installation/"extension"/n).read_bytes())==pin for n,pin in PAYLOAD.items()),
            "INSTALLED_V017_PIN_MISMATCH")
    routes=local_routes(routes_path,installation)
    head=source_head(checkout)
    first_names=FILES[ORDER[0]]
    # New finite V017 pilot; refuse to use an already completed evidence branch.
    existing=set(cc.git(checkout,"ls-tree","-r","--name-only",head,PREFIX).splitlines())
    require(existing=={PREFIX+first_names[0],PREFIX+first_names[1]},"PILOT_EVIDENCE_NOT_FRESH")
    e=event_at(checkout,head,ORDER[0],first_names[0],first_names[1])
    root.mkdir(exist_ok=False)
    q=cc.Queue(root/"queue.sqlite3",reference_format="plain")
    for a,route in routes.items():q.register(PROJECT,a,route)
    q.register(PROJECT,"CONTROL","http://127.0.0.1:8765/fixture/control",fixture=True)
    require(q.ingest(e,REPO),"PILOT_INITIAL_EVENT")
    for eid in ORDER:
        require(e["event_id"]==eid,"PILOT_ORDER")
        protocol=TemporaryPilotProtocol(root,e,checkout,routes)
        with TemporaryPilotSession(installation,protocol) as session:
            print(eid+" WAIT_TEMPORARY_BINDING",flush=True)
            binding=session.wait_for_binding(timeout=85)
            require(binding is not None and protocol.stage=="OFFERED","TEMPORARY_BINDING_UNVERIFIED")
            arm=Arm(Target(PROJECT,protocol.recipient,protocol.route),eid,e["correlation_id"],
                    binding.binding,binding.expires_at,True)
            adapter=MV3CCBridge(q,session.invoke,fixture_only=True,delivery_cap=3)
            q.pause(False)
            try:attempt=adapter.dispatch_once(arm)
            finally:q.pause(True)
            require(protocol.record_fixture_input(attempt),"INPUT_UNCERTAIN_OR_NOT_CONFIRMED")
            print(eid+" INPUT_CONFIRMED_AWAIT_RECEIPT",flush=True)
            head,pins,next_e=wait_completion(checkout,e)
            require(q.ingest(next_e,REPO),"RELEASE_ALREADY_PRESENT")
            q.reconcile(eid,"SENT")
            protocol.prepare_close(head,pins)
            require(session.wait_closed_ack(),"NATIVE_CLOSE_ACK_UNKNOWN")
            print(eid+" RECEIPT_RELEASE_CLOSED_ACK",flush=True)
        e=next_e
    state=q.state()
    require(state["paused"] and all(a["state"]=="IDLE" for a in state["agents"]) and
            {x["id"]:x["state"] for x in state["events"]}=={
              **dict.fromkeys(ORDER,"DELIVERED"),"v017-finish":"RECORDED"} and
            not state["resource_locks"],"PILOT_FINAL_STATE")
    print("V017_PILOT_COOPERATIVE_ROUNDTRIP_AND_CLOSE_ACK",flush=True)
