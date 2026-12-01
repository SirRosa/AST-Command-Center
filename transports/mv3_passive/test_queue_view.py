"""Real existing Queue schema and localhost HTTP; no ChatGPT page or live send."""
import hashlib,json,socket,sys,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from command_center import Queue
from transports.mv3_passive.queue_view import project_view,digest,ViewServer

A="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
B="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002"
C="https://chatgpt.com/c/00000000-0000-0000-0000-000000000003"
P="CC-PASSIVE-FIXTURE"
REPO="SirRosa/AST-Command-Center"
ROUTES={"A":A,"B":B}
TOKEN="t"*32
def event(id,sender,recipient,corr,blocked=False):
    return dict(schema_version=2,event_id=id,project_id=P,sender=sender,recipient=recipient,type="TASK_ASSIGNED",task_id="T",correlation_id=corr,created_at="2026-12-01T00:00:00Z",document=dict(repository=REPO,commit="a"*40,path="tasks/fixture.md"),release_turn=False,release_correlation_id=None,requires_user=blocked)
def request():
    return {"schema":1,"agents":[{"id":k,"route_sha256":digest(v)} for k,v in ROUTES.items()]}
class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"queue.sqlite3";self.q=Queue(self.path,reference_format="plain")
        self.q.register(P,"A",A);self.q.register(P,"B",B);self.q.register("OTHER","C",C)
        self.q.ingest(event("ab","A","B","ab-turn"),REPO)
        self.q.ingest(event("ba","B","A","ba-turn",True),REPO)
    def view(self,r=None,project=P,routes=ROUTES):
        return project_view(self.path,project,routes,request() if r is None else r)
    def test_scoped_counts_and_no_mutation(self):
        before=self.q.state();v=self.view();self.assertEqual(self.q.state(),before)
        self.assertTrue(v["paused"]);self.assertEqual([(a["id"],a["state"],a["queued"],a["blocked"]) for a in v["agents"]],[("A","IDLE",0,1),("B","IDLE",1,0)])
        self.assertNotIn("OTHER",json.dumps(v));self.assertNotIn("https://",json.dumps(v));self.assertNotIn("lease",json.dumps(v))
    def test_queue_uncertain_and_project_pause_preserved(self):
        self.q.pause(False);a=self.q.claim(available={B});self.assertIsNotNone(a)
        self.q.finish(a["event_id"],a["lease"],"UNCERTAIN","TRANSPORT_RESULT");self.q.pause_project(P,True);self.q.pause(True)
        v=self.view();self.assertTrue(v["project_paused"]);self.assertEqual(v["agents"][1]["state"],"UNCERTAIN");self.assertEqual(v["agents"][1]["uncertain"],1);self.assertEqual(v["agents"][1]["queued"],0)
    def test_reject_wrong_route_duplicate_and_wrong_project(self):
        bad=request();bad["agents"][0]["route_sha256"]=digest(C)
        with self.assertRaises(ValueError):self.view(bad)
        bad=request();bad["agents"][1]=bad["agents"][0]
        with self.assertRaises(ValueError):self.view(bad)
        with self.assertRaises(ValueError):self.view(project="OTHER")
        with self.assertRaises(ValueError):self.view(routes={"A":C,"B":B})
    def test_authenticated_loopback_and_no_dispatch_endpoints(self):
        with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        endpoint=f"http://127.0.0.1:{port}"
        with ViewServer(endpoint,TOKEN,self.path,P,ROUTES) as server:
            t=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True);t.start()
            def post(path,token):
                r=urllib.request.Request(endpoint+path,data=json.dumps(request()).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+token},method="POST")
                with urllib.request.urlopen(r,timeout=3) as resp:return json.load(resp)
            try:
                with self.assertRaises(urllib.error.HTTPError) as e:post("/passive-view","wrong")
                self.assertEqual(e.exception.code,403)
                with self.assertRaises(urllib.error.HTTPError) as e:post("/claim",TOKEN)
                self.assertEqual(e.exception.code,404)
                self.assertEqual(post("/passive-view",TOKEN),self.view());self.assertEqual(server.accepted,1)
                self.assertTrue(self.q.state()["paused"])
            finally:server.shutdown();t.join(2)
if __name__=="__main__":unittest.main(verbosity=2)
