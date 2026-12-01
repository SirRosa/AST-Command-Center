"""Assembled DEC-012 Queue/C2/A3 fixture with actual localhost broker.
The fake browser client does NOT touch ChatGPT or any real conversation.
"""
import json,sys,tempfile,threading,time,unittest,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from command_center import Queue,prompt
from agent_monitor import Target
from cc_mv3_bridge import Arm,MV3CCBridge
from transports.mv3_registered.bridge import provision,RegisteredSession

PROJECT="CC-DEC012-ASSEMBLED-FIXTURE"
REPO="SirRosa/AST-Command-Center"
S="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
R="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002"
BINDING="b"*32

class Assembled(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        self.db=root/"queue.sqlite"
        self.q=Queue(self.db)
        self.q.register(PROJECT,"S",S);self.q.register(PROJECT,"R",R)
        self.e=dict(schema_version=2,event_id="report",project_id=PROJECT,sender="S",recipient="R",
          type="REPORT_READY",task_id="T",correlation_id="turn",
          created_at="2026-12-01T00:00:00Z",document=dict(repository=REPO,commit="a"*40,path="tasks/report.md"),
          release_turn=False,release_correlation_id=None,requires_user=False)
        self.q.ingest(self.e,REPO)
        self.install=root/"installed_once"
        provision(Path(__file__).parent,self.install)
        self.cfg=json.loads((self.install/"local.json").read_text())
    def post(self,path,value):
        req=urllib.request.Request(self.cfg["endpoint"]+path,data=json.dumps(value).encode(),
            headers={"Authorization":"Bearer "+self.cfg["token"],"Content-Type":"application/json"},method="POST")
        with urllib.request.urlopen(req,timeout=4) as resp:return json.load(resp)
    def attempt(self,pause_before_auth=False,no_take=False):
        with RegisteredSession(self.install,self.db,PROJECT,"R",timeout=1 if no_take else 8) as session:
            self.assertEqual(self.post("/target",{}),{"route":R})
            poll={"route":R,"binding":BINDING}
            self.assertEqual(self.post("/poll",poll),{"request":None})
            b=session.wait_for_binding(1)
            arm=Arm(Target(PROJECT,"R",R),"report","turn",b.binding,b.expires_at,True)
            adapter=MV3CCBridge(self.q,session.invoke,fixture_only=True)
            self.q.pause(False)
            out=[]
            t=threading.Thread(target=lambda:out.append(adapter.dispatch_once(arm)))
            t.start()
            if not no_take:
                for _ in range(100):
                    request=self.post("/poll",poll)["request"]
                    if request is not None:break
                    time.sleep(.02)
                self.assertIsNotNone(request)
                self.assertEqual(request["prompt"],self.q.render_prompt(self.e))
                self.assertEqual(request["event_id"],"report")
                self.assertEqual(request["correlation_id"],"turn")
                k={"binding":BINDING,"request_id":request["request_id"]}
                if pause_before_auth:self.q.pause(True)
                self.assertEqual(self.post("/authorize",k)["allowed"],not pause_before_auth)
                v=dict(status="NOT_SENT" if pause_before_auth else "INPUT_ACTION_CONFIRMED",
                    reason="QUEUE_AUTHORIZATION_DENIED" if pause_before_auth else "SEND_CLICK_RETURNED",
                    compositionAttempted=not pause_before_auth,sendInvoked=not pause_before_auth,background=True)
                self.assertTrue(self.post("/result",{**k,"result":v})["accepted"])
            t.join(5)
            self.assertFalse(t.is_alive())
            self.assertEqual(len(out),1)
            self.assertTrue(self.q.state()["paused"])
            self.assertEqual(adapter.dispatch_once(arm).queue_state,"ARM_CONSUMED")
            return out[0]
    def test_exact_queue_prompt_action_is_not_receipt(self):
        a=self.attempt()
        self.assertEqual((a.queue_state,a.input_status),("UNCERTAIN","INPUT_ACTION_CONFIRMED"))
    def test_plain_document_reference_uses_exact_existing_queue_and_guard(self):
        self.q=Queue(self.db,reference_format="plain")
        self.assertNotIn("https://",self.q.render_prompt(self.e))
        self.assertIn(self.e["document"]["commit"],self.q.render_prompt(self.e))
        self.assertIn(self.e["document"]["path"],self.q.render_prompt(self.e))
        a=self.attempt()
        self.assertEqual((a.queue_state,a.input_status),("UNCERTAIN","INPUT_ACTION_CONFIRMED"))
    def test_pause_between_take_and_authorization(self):
        a=self.attempt(pause_before_auth=True)
        self.assertEqual((a.queue_state,a.input_status),("QUEUED","NOT_SENT"))
    def test_no_take_preserves_conservative_uncertainty(self):
        a=self.attempt(no_take=True)
        self.assertEqual((a.queue_state,a.input_status),("UNCERTAIN","UNCERTAIN"))

if __name__=="__main__":unittest.main(verbosity=2)