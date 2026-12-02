"""Finite isolated same-window A/B test over the existing Queue and MV3 bridge.

One real attempt per predeclared event. No direct service calls, no scheduler,
no production DB. Independent recipient receipts are checked by the controller
against immutable GitHub files before staging next hop and reconciliation.
"""
from pathlib import Path
import argparse,dataclasses,hashlib,json,os,sys,time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from command_center import Queue,validate
from agent_monitor import Target
from cc_mv3_bridge import Arm,MV3CCBridge
from transports.mv3_registered.bridge import RegisteredSession,resolve_registered_route
REPO="SirRosa/AST-Command-Center"
PROJECT="CC-SAMEWINDOW-AB-V016"
PREFIX="tests/cc-samewindow-ab-v016/"
SCOPE={
 "v016-start":("CONTROL","A","TASK_ASSIGNED","v016-start-turn",None,PREFIX+"contract.md"),
 "v016-ab":("A","B","TASK_ASSIGNED","v016-ab-turn","v016-start-turn",PREFIX+"task-b.md"),
 "v016-ba":("B","A","REPORT_READY","v016-ba-turn","v016-ab-turn",PREFIX+"reply-b.md"),
 "v016-finish":("A","CONTROL","TURN_RELEASED","v016-finish-turn","v016-ba-turn",PREFIX+"final-a.md"),
}
ORDER=tuple(SCOPE)
INSTALLED={
 "manifest.json":"95d95c6a7c0f75eff63d996fe0c3fa0167bda0e9",
 "worker.js":"aa1e7f1094bd09b2465e36c7a340fb09bf435b0d",
 "transport.js":"c865aa379f1daea8b04c1759b39508c2963cbbc5",
}
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def read(p):return json.loads(Path(p).read_text(encoding="utf-8"))
def write(p,v):
    with p.open("x",encoding="utf-8") as f:json.dump(v,f,indent=2)
def gitblob(p):
    data=p.read_bytes()
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def scoped_event(p):
    e=validate(read(p),REPO);require(e["event_id"] in SCOPE,"EVENT_OUT_OF_SCOPE")
    s,r,t,c,release,path=SCOPE[e["event_id"]]
    require((e["project_id"],e["schema_version"],e["task_id"],e["sender"],e["recipient"],e["type"],e["correlation_id"],e["release_turn"],e["release_correlation_id"],e["document"]["path"],e["requires_user"])==(PROJECT,2,"AB",s,r,t,c,release is not None,release,path,False),"EVENT_SCOPE_MISMATCH")
    return e
def safe_state(q):
    state=q.state()
    return dict(paused=state["paused"],agents=state["agents"],events=state["events"])
def setup(root,local_routes):
    routes=read(local_routes)
    require(type(routes) is list and len(routes)==2 and all(type(x) is dict and set(x)=={"id","route"} for x in routes),"INVALID_LOCAL_ROUTES")
    routes={x["id"]:x["route"] for x in routes}
    require(set(routes)=={"A","B"} and len(set(routes.values()))==2,"LOCAL_ROUTE_SCOPE")
    root.mkdir(exist_ok=False)
    q=Queue(root/"queue.sqlite3",reference_format="plain")
    for agent,route in routes.items():q.register(PROJECT,agent,route)
    q.register(PROJECT,"CONTROL","http://127.0.0.1:8765/fixture/controller",fixture=True)
    require(q.state()["paused"],"QUEUE_MUST_START_PAUSED")
    print("SINGLE_AB_QUEUE_CREATED_PAUSED",flush=True)
class ScopedSession(RegisteredSession):
    def __init__(self,installation,registry,e):
        self.event=e;self.offered=False
        super().__init__(installation,registry,PROJECT,e["recipient"],timeout=20)
    def _handle(self,path,d):
        # Existing broker route dispatch; deliberately fixture-only and
        # never installed by the ordinary live runner.
        from transports.mv3_passive.temporary_protocol import PATHS, TemporaryFixtureProtocol
        if path in PATHS:
            with self.cv:
                fixture=getattr(self,"temporary_fixture",None)
                if self.closed or type(fixture) is not TemporaryFixtureProtocol:
                    return {"accepted":False} if path=="/temporary-closed" else {}
                if (self.project,self.recipient,self.route)!=(fixture.project,fixture.recipient,fixture.route):
                    return {"accepted":False} if path=="/temporary-closed" else {}
                result=fixture.handle(path,d)
                if path=="/temporary-offer" and result:
                    self.offered=True
                    self._contacts+=1
                return result
        if getattr(self,"temporary_fixture",None) is not None:
            # Synthetic endpoint test must never expose legacy send paths.
            raise ValueError("TEMP_FIXTURE_NO_TRANSPORT")
        if path=="/test-target":
            with self.cv:
                if d!={} or self.closed or self.offered or self.taken or not self._route_ok():return {}
                self.offered=True;self._contacts+=1
                return dict(route=self.route,project=PROJECT,recipient=self.recipient,event_id=self.event["event_id"],correlation_id=self.event["correlation_id"])
        if path=="/target" or not self.offered:raise ValueError("SCOPED_TARGET_REQUIRED")
        return super()._handle(path,d)
    def wait_for_binding(self,timeout=85):
        end=time.monotonic()+timeout
        with self.cv:
            while self.binding is None and not self.closed and not self.collision and self._observation not in {"PREFLIGHT_BLOCKED","DOCUMENT_CHANGED","TARGET_FOREGROUND"} and time.monotonic()<end:
                self.cv.wait(min(.5,max(0,end-time.monotonic())))
            return self.binding if self.binding and not self.collision and not self.closed and self.binding.expires_at>time.monotonic() else None
def check_receipt(e,receipt):
    expected={"project_id":PROJECT,"task_id":"AB","event_id":e["event_id"],"correlation_id":e["correlation_id"],"sender":e["sender"],"recipient":e["recipient"],"document":e["document"],"receipt_source":"NEW_CHAT_INPUT","manual_relay":False,"attempt":1}
    require(receipt==expected,"RECEIPT_SCOPE_MISMATCH")
def reconcile_prior(q,root,next_e,receipt_path):
    i=ORDER.index(next_e["event_id"])
    if i==0:require(receipt_path is None,"UNEXPECTED_PRIOR_RECEIPT");return
    prior=ORDER[i-1]
    result=read(root/prior/"result.json")
    require(result["input_status"]=="INPUT_ACTION_CONFIRMED" and result["persisted_event_state"]=="UNCERTAIN","PRIOR_ACTION_UNVERIFIED")
    with q.db() as c:
        row=c.execute("SELECT body,state FROM events WHERE id=?",(prior,)).fetchone()
        require(row is not None and row["state"]=="UNCERTAIN","PRIOR_EVENT_NOT_UNCERTAIN")
        previous=json.loads(row["body"])
    require(receipt_path is not None,"PRIOR_RECEIPT_REQUIRED")
    check_receipt(previous,read(receipt_path))
    require(q.ingest(next_e,REPO),"NEXT_EVENT_ALREADY_INGESTED")
    q.reconcile(prior,"SENT")
    with q.db() as c:
        require(c.execute("SELECT state FROM events WHERE id=?",(prior,)).fetchone()[0]=="DELIVERED","RECONCILE_NOT_CONFIRMED")
        require(c.execute("SELECT state FROM agents WHERE project=? AND id=?",(PROJECT,previous["recipient"])).fetchone()[0]=="IDLE","RELEASE_NOT_CONFIRMED")
    print("PRIOR_RECEIPT_RECONCILED_AND_RELEASED",flush=True)
def run(root,installation,event_path,receipt_path=None):
    e=scoped_event(event_path);eid=e["event_id"]
    require(all(gitblob(installation/"extension"/n)==sha for n,sha in INSTALLED.items()),"INSTALLED_VERSION_PIN_MISMATCH")
    q=Queue(root/"queue.sqlite3",reference_format="plain")
    require(q.state()["paused"],"QUEUE_NOT_PAUSED")
    # Unique attempt directory survives browser reload and process failure.
    attempt=root/eid;attempt.mkdir(exist_ok=False)
    reconcile_prior(q,root,e,receipt_path)
    if eid==ORDER[0]:require(q.ingest(e,REPO),"FIRST_EVENT_DUPLICATE")
    if eid==ORDER[-1]:
        result=safe_state(q)
        require(all(a["state"]=="IDLE" for a in result["agents"]) and {x["id"]:x["state"] for x in result["events"]}=={**dict.fromkeys(ORDER[:-1],"DELIVERED"),ORDER[-1]:"RECORDED"},"FINAL_LIFECYCLE_NOT_CLOSED")
        write(attempt/"result.json",result);print(json.dumps(result),flush=True);return
    route=resolve_registered_route(root/"queue.sqlite3",PROJECT,e["recipient"])
    result=dict(event_id=eid,correlation_id=e["correlation_id"],scope="ISOLATED_SAME_WINDOW_AB",prompt_sha256=hashlib.sha256(q.render_prompt(e).encode()).hexdigest())
    with ScopedSession(installation,root/"queue.sqlite3",e) as session:
        print("WAIT_EXACT_BACKGROUND_BINDING",flush=True)
        binding=session.wait_for_binding()
        if binding is None:
            result.update(input_status="NOT_INVOKED",queue_state="QUEUED",diagnostics=session.diagnostics())
        else:
            arm=Arm(Target(PROJECT,e["recipient"],route),eid,e["correlation_id"],binding.binding,binding.expires_at,True)
            adapter=MV3CCBridge(q,session.invoke,fixture_only=True,delivery_cap=3)
            q.pause(False)
            try:result.update(dataclasses.asdict(adapter.dispatch_once(arm)),diagnostics=session.diagnostics())
            finally:q.pause(True)
    with q.db() as c:
        row=c.execute("SELECT state,claim_seq FROM events WHERE id=?",(eid,)).fetchone()
        result["persisted_event_state"]=row["state"];result["claim_recorded"]=row["claim_seq"] is not None
    result["paused"]=q.state()["paused"];require(result["paused"],"QUEUE_NOT_PAUSED_AFTER_ATTEMPT")
    write(attempt/"result.json",result);print(json.dumps(result),flush=True)
    print("BROKER_CLOSED_NO_RETRY",flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=Path);s=p.add_subparsers(dest="action",required=True)
    a=s.add_parser("setup");a.add_argument("local_routes",type=Path)
    a=s.add_parser("run");a.add_argument("installation",type=Path);a.add_argument("event",type=Path);a.add_argument("--prior-receipt",type=Path)
    a=s.add_parser("review",help="read-only completion diagnostic; trusted head required")
    a.add_argument("checkout",type=Path);a.add_argument("trusted_head");a.add_argument("event_id");a.add_argument("pins",nargs=5)
    a=s.add_parser("run-temporary",help="explicit finite V017 candidate; no automatic recovery")
    a.add_argument("installation",type=Path);a.add_argument("local_routes",type=Path);a.add_argument("checkout",type=Path)
    v=p.parse_args()
    if v.action=="run-temporary":
        from transports.mv3_passive.run_temporary import run_pilot
        run_pilot(v.root,v.installation,v.local_routes,v.checkout)
    elif v.action=="setup":setup(v.root,v.local_routes)
    elif v.action=="review":
        from transports.mv3_passive.completion_pin_reader import review_pinned_completion
        result=review_pinned_completion(v.checkout,v.trusted_head,v.root/"queue.sqlite3",v.event_id,v.pins)
        print(json.dumps(result),flush=True)
        raise SystemExit(0 if result["status"]=="DIAGNOSTIC_EVIDENCE_CONSISTENT" else 2)
    else:run(v.root,v.installation,v.event,v.prior_receipt)
