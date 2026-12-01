"""Create one isolated paused A/B queue with synthetic events for passive UI verification."""
from pathlib import Path
import argparse,json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from command_center import Queue,validate
from transports.mv3_passive.queue_view import project_view,digest
PROJECT="CC-PASSIVE-AB-V014"
REPO="SirRosa/AST-Command-Center"
PIN="23952d18996576c35340a2b3b14cf34dabdcf0cc"
def main(local_routes,destination):
    values=json.loads(local_routes.read_text(encoding="utf-8"))
    assert type(values) is list and len(values)==2
    routes={v["id"]:v["route"] for v in values}
    assert set(routes)=={"A","B"} and len(set(routes.values()))==2
    destination.mkdir(exist_ok=False)
    db=destination/"queue.sqlite3"
    q=Queue(db,reference_format="plain")
    for agent,route in routes.items():q.register(PROJECT,agent,route)
    for eid,s,r,blocked in (("view-demo-ab","A","B",False),("view-demo-ba","B","A",True)):
        e=dict(schema_version=2,event_id=eid,project_id=PROJECT,sender=s,recipient=r,type="TASK_ASSIGNED",task_id="VIEW-DEMO",correlation_id=eid+"-turn",created_at="2026-12-01T00:00:00Z",document=dict(repository=REPO,commit=PIN,path="transports/mv3_passive/README.md"),release_turn=False,release_correlation_id=None,requires_user=blocked)
        q.ingest(validate(e,REPO),REPO)
    request={"schema":1,"agents":[{"id":k,"route_sha256":digest(v)} for k,v in sorted(routes.items())]}
    v=project_view(db,PROJECT,routes,request)
    assert v["paused"] and not v["project_paused"]
    assert [(a["id"],a["state"],a["queued"],a["blocked"],a["uncertain"]) for a in v["agents"]]==[("A","IDLE",0,1,0),("B","IDLE",1,0,0)]
    print("ISOLATED_AB_VIEW_DEMO_READY_PAUSED_NO_CLAIMS_OR_SENDS",flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("local_routes",type=Path);p.add_argument("destination",type=Path);a=p.parse_args()
    main(a.local_routes,a.destination)
