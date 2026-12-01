"""P06 only: distinct plain-reference delivery test using the integrated exact Queue renderer.
No scheduler, production DB, background job, arbitrary recipient or retry.
The user-authorized real browser test deliberately uses the isolated adapter
test switch; the result must never be reported as fixture or production PASS.
"""
import argparse, dataclasses, hashlib, json, os, sqlite3, sys, tempfile
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from command_center import Queue, validate, prompt
from agent_monitor import Target
from cc_mv3_bridge import Arm, MV3CCBridge
from transports.mv3_registered.bridge import RegisteredSession, resolve_registered_route
REPO="SirRosa/AST-Command-Center"
PROJECT="CC-DEC012-REGISTERED-P06"
SENDER_TARGET={"sr":("CC-A3","CC-3"),"rs":("CC-3","CC-A3")}
SCOPE={"sr":("cc-reg-p06-continue","cc-reg-p06-continue-turn"),"rs":("cc-reg-p06-reply","cc-reg-p06-reply-turn")}
def blob(p):
    b=p.read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def run(direction,event_path):
    p=Path(os.environ["LOCALAPPDATA"])/"AST-Command-Center"/"MV3-Registered-Preview"
    for path,sha in ((ROOT/"command_center.py","b226098f97c8267709af176bed246c4678ded9d7"),
                     (ROOT/"agent_monitor.py","f9e6840412dd2e1ce183b2500d1f2bb87e0e6b82"),
                     (ROOT/"generation_ingress.py","1afddb9327ece68cafc85a2d3a18942197472536"),
                     (ROOT/"cc_mv3_bridge.py","5103de567f9e9ae90ca89caf3f24f65075e1614c"),
                     (ROOT/"transports/mv3_registered/bridge.py","ee4accba760da9755662108760e8e792145b86dc"),
                     (p/"extension/worker.js","3e611a313b964b7aca133f2020ee55ed376d6735"),
                     (p/"extension/manifest.json","2bd9d0756305c0706b457da4eb80957752c4fc6f")):
        if blob(path)!=sha:raise SystemExit("PIN_MISMATCH")
    # Never reset the earlier uncertain attempt or use its event as this test.
    old=Path(os.environ["TEMP"])/"cc-dec012-report-queue-ibhwbc04"/"queue.sqlite3"
    old_project="CC-DEC012-REPORT-01"
    routes={"CC-A3":resolve_registered_route(old,old_project,"S"),
            "CC-3":resolve_registered_route(old,old_project,"R")}
    e=validate(json.loads(event_path.read_text(encoding="utf-8")),REPO)
    sender,recipient=SENDER_TARGET[direction]
    eid,corr=SCOPE[direction]
    if (e["schema_version"],e["project_id"],e["event_id"],e["correlation_id"],e["sender"],e["recipient"],e["type"],e["task_id"],e["requires_user"])!=(2,PROJECT,eid,corr,sender,recipient,"TASK_ASSIGNED","P06",False):
        raise SystemExit("EVENT_OUT_OF_SCOPE")
    if direction=="sr" and (e["release_turn"] or e["document"]["path"]!="tasks/CC-A3-P06-Continuation.md"):
        raise SystemExit("REPORT_OUT_OF_SCOPE")
    if direction=="rs" and (not e["release_turn"] or e["release_correlation_id"]!=SCOPE["sr"][1] or e["document"]["path"]!="tests/cc-dec012-reg-p06/reply.md"):
        raise SystemExit("REPLY_OUT_OF_SCOPE")
    # Exclusive durable one-shot marker per direction. Never delete or reset it.
    testroot=ROOT/"p06-live-state"
    testroot.mkdir(exist_ok=True)
    attempt=testroot/direction
    attempt.mkdir(exist_ok=False)
    q=Queue(attempt/"queue.sqlite3",reference_format="plain")
    for agent,route in routes.items():q.register(PROJECT,agent,route)
    assert q.ingest(e,REPO)
    assert q.state()["paused"]
    print("P06_EXACT_EVENT_STAGED_PAUSED",flush=True)
    result={"event_id":eid,"correlation_id":corr,"direction":direction,
            "prompt_sha256":hashlib.sha256(q.render_prompt(e).encode("utf-8")).hexdigest(),
            "scope":"ISOLATED_LIVE_BROWSER_TEST"}
    with RegisteredSession(p,attempt/"queue.sqlite3",PROJECT,recipient,timeout=65) as session:
        print("P06_WAIT_EXACT_REGISTERED_BINDING",flush=True)
        binding=session.wait_for_binding(65)
        if binding is None:
            result.update(input_status="NOT_INVOKED",queue_state="QUEUED",diagnostics=session.diagnostics())
        else:
            arm=Arm(Target(PROJECT,recipient,routes[recipient]),eid,corr,binding.binding,binding.expires_at,True)
            adapter=MV3CCBridge(q,session.invoke,fixture_only=True)
            print("P06_BOUND_AUTHORIZED_TEST_ONE_EVENT",flush=True)
            q.pause(False)
            try:
                status=adapter.dispatch_once(arm)
                result.update(dataclasses.asdict(status),diagnostics=session.diagnostics())
            finally:q.pause(True)
    result["paused"]=q.state()["paused"]
    assert result["paused"]
    with q.db() as c:
        row=c.execute("SELECT state,claim_seq FROM events WHERE id=?",(eid,)).fetchone()
        result["persisted_event_state"]=row["state"]
        result["claim_recorded"]=row["claim_seq"] is not None
    with (attempt/"result.json").open("x",encoding="utf-8") as f:json.dump(result,f)
    print(json.dumps(result),flush=True)
    print("P06_SERVER_CLOSED_NO_RETRY",flush=True)
if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("direction",choices=("sr",))
    a.add_argument("event",type=Path)
    v=a.parse_args()
    run(v.direction,v.event)
