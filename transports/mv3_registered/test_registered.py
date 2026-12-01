"""Offline: actual HTTP broker and synthetic Queue schema; no ChatGPT/UI send."""
import hashlib,json,sqlite3,sys,tempfile,threading,time,unittest,urllib.request,urllib.error
from pathlib import Path
from contextlib import closing
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from transports.mv3_registered.bridge import provision, RegisteredSession
P="CC-REGISTERED-FIXTURE"
ROUTE="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
B="a"*32
class Test(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.db=self.root/"queue.sqlite3"
        with closing(sqlite3.connect(self.db)) as c,c:
            c.execute("CREATE TABLE agents(project TEXT,id TEXT,url TEXT UNIQUE, state TEXT NOT NULL, correlation TEXT, PRIMARY KEY(project,id))")
            c.execute("INSERT INTO agents VALUES(?,?,?,'IDLE',NULL)",(P,"R",ROUTE))
        self.install=self.root/"installed_once"
        provision(Path(__file__).parent,self.install)
        self.cfg=json.loads((self.install/"local.json").read_text())
    def tearDown(self):self.temp.cleanup()
    def post(self,path,d,token=None):
        req=urllib.request.Request(self.cfg["endpoint"]+path,data=json.dumps(d).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+(token if token is not None else self.cfg["token"])},method="POST")
        try:
            with urllib.request.urlopen(req,timeout=4) as resp:return resp.status,json.load(resp)
        except urllib.error.HTTPError as e:return e.code,None
    def command(self,binding,event):
        return SimpleNamespace(target=SimpleNamespace(project=P,agent="R",url=ROUTE),binding=binding,event_id=event,correlation_id=event+"-turn",prompt="Queue exact fixture\nSecond line")
    def run_attempt(self,event,allowed=True):
        with RegisteredSession(self.install,self.db,P,"R",timeout=8) as s:
            self.assertEqual(self.post("/target",{},"bad")[0],403)
            self.assertEqual(self.post("/target",{"arbitrary":"query"})[0],400)
            self.assertEqual(self.post("/target",{}),(200,{"route":ROUTE}))
            self.assertEqual(self.post("/poll",{"binding":B,"route":ROUTE},"bad")[0],403)
            self.assertEqual(self.post("/poll",{"binding":B,"route":ROUTE+"x"})[0],400)
            self.assertEqual(self.post("/poll",{"binding":B,"route":ROUTE}),(200,{"request":None}))
            arm=s.wait_for_binding(1);self.assertEqual(arm.binding,B)
            cmd=self.command(arm.binding,event);calls=[];out=[]
            def auth():calls.append(1);return allowed
            t=threading.Thread(target=lambda:out.append(s.invoke(cmd,auth)));t.start()
            for _ in range(50):
                code,body=self.post("/poll",{"binding":B,"route":ROUTE})
                if body["request"] is not None:break
                time.sleep(.02)
            a=body["request"];self.assertIsNotNone(a)
            self.assertEqual(a["prompt"],cmd.prompt)
            self.assertEqual(a["prompt_sha256"],hashlib.sha256(cmd.prompt.encode()).hexdigest())
            self.assertEqual(a["event_id"],event)
            self.assertEqual(self.post("/target",{}),(200,{"route":None}))
            self.assertEqual(self.post("/poll",{"binding":B,"route":ROUTE}),(200,{"request":None}))
            key={"binding":B,"request_id":a["request_id"]}
            self.assertEqual(self.post("/authorize",{**key,"binding":"b"*32})[0],400)
            self.assertEqual(self.post("/authorize",key),(200,{"allowed":allowed}))
            self.assertEqual(self.post("/authorize",key),(200,{"allowed":False}))
            result={"status":"NOT_SENT","reason":"TEST_FIXTURE" if allowed else "QUEUE_AUTHORIZATION_DENIED","compositionAttempted":False,"sendInvoked":False,"background":True}
            if not allowed:
                bad={"status":"INPUT_ACTION_CONFIRMED","reason":"SEND_CLICK_RETURNED","compositionAttempted":True,"sendInvoked":True,"background":True}
                self.assertEqual(self.post("/result",{**key,"result":bad})[0],400)
            self.assertEqual(self.post("/result",{**key,"result":result}),(200,{"accepted":True}))
            t.join(3);self.assertFalse(t.is_alive());self.assertEqual(calls,[1]);self.assertEqual(out,[{"taken":True,"result":result,"status":"NOT_SENT"}])
            self.assertEqual(s.diagnostics()["stage"],"RESULT_RECEIVED")
            self.assertTrue(s.diagnostics()["authorization_called"])
            self.assertTrue(s.diagnostics()["result_received"])
            self.assertEqual(s.diagnostics()["authorization_granted"],allowed)
            self.assertEqual(s.diagnostics()["transport_result"],result)
            self.assertNotIn(cmd.prompt,json.dumps(s.diagnostics()))
            self.assertNotIn(ROUTE,json.dumps(s.diagnostics()))
            with self.assertRaises(RuntimeError):s.invoke(cmd,auth)
    def test_same_install_and_binding_two_separate_events(self):
        self.run_attempt("event-one");self.run_attempt("event-two")
        self.assertEqual(json.loads((self.install/"local.json").read_text()),self.cfg)
        with self.assertRaises(FileExistsError):provision(Path(__file__).parent,self.install)
    def test_denied_authorization(self):self.run_attempt("denied",False)
    def test_observations_are_redacted_and_advisory(self):
        with RegisteredSession(self.install,self.db,P,"R",timeout=8) as s:
            self.assertEqual(s.diagnostics()["observation"],"NO_BROKER_CONTACT")
            self.assertEqual(self.post("/target",{}),(200,{"route":ROUTE}))
            self.assertEqual(self.post("/observe",{"route":ROUTE,"reason":"NO_GRANTED_TARGET"},"bad")[0],403)
            self.assertEqual(self.post("/observe",{"route":ROUTE+"x","reason":"NO_GRANTED_TARGET"})[0],400)
            self.assertEqual(self.post("/observe",{"route":ROUTE,"reason":"arbitrary private text"})[0],400)
            self.assertEqual(self.post("/observe",{"route":ROUTE,"reason":"PREFLIGHT_BLOCKED"}),(200,{"accepted":True}))
            self.assertIsNone(s.wait_for_binding(.01))
            d=s.diagnostics()
            self.assertEqual(d,dict(stage="WAIT_BINDING",observation="PREFLIGHT_BLOCKED",contacts=1,polls=0,taken=False,authorization_called=False,authorization_granted=None,result_received=False,transport_result=None))
            self.assertNotIn(ROUTE,json.dumps(d))
            self.assertEqual(self.post("/poll",{"binding":B,"route":ROUTE}),(200,{"request":None}))
            self.assertEqual(s.diagnostics()["stage"],"BINDING_OBSERVED")
            self.assertEqual(s.diagnostics()["polls"],1)
            self.assertEqual(s.wait_for_binding(1).binding,B)
    def test_diagnostic_only_never_takes_or_authorizes(self):
        with RegisteredSession(self.install,self.db,P,"R",timeout=8,diagnostic_only=True) as s:
            self.assertEqual(self.post("/target",{}),(200,{"route":ROUTE,"mode":"draft_structure"}))
            self.assertEqual(self.post("/poll",{"binding":B,"route":ROUTE})[0],400)
            with self.assertRaises(RuntimeError):s.invoke(self.command(B,"never"),lambda:True)
            with self.assertRaises(RuntimeError):s.wait_for_binding(1)
            shape={"status":"STRUCTURE_ONLY","nodes":[{"tag":"BR","parent":"P","depth":2,"flags":["TRAILING_BREAK","EMPTY_TEXT","LEAF"]}],"truncated":False,"readback":"NOT_REQUESTED"}
            bad={**shape,"nodes":[{**shape["nodes"][0],"flags":["private arbitrary string"]}]}
            self.assertEqual(self.post("/inspect",{"route":ROUTE,"binding":B,"inspection":bad})[0],400)
            self.assertEqual(self.post("/inspect",{"route":ROUTE,"binding":B,"inspection":shape},"bad")[0],403)
            self.assertEqual(self.post("/inspect",{"route":ROUTE+"x","binding":B,"inspection":shape})[0],400)
            self.assertEqual(self.post("/inspect",{"route":ROUTE,"binding":B,"inspection":shape}),(200,{"accepted":True}))
            self.assertEqual(s.wait_for_inspection(),shape)
            self.assertEqual(self.post("/inspect",{"route":ROUTE,"binding":B,"inspection":shape})[0],400)
            self.assertFalse(s.taken);self.assertFalse(s.authorize_called)
            self.assertIsNone(s.command)
    def test_diagnostic_digest_returns_only_comparison(self):
        digest="a"*64
        with RegisteredSession(self.install,self.db,P,"R",timeout=8,diagnostic_only=True,expected_sha256=digest) as s:
            self.assertEqual(self.post("/target",{}),(200,{"route":ROUTE,"mode":"draft_structure","expected_sha256":digest}))
            shape={"status":"STRUCTURE_ONLY","nodes":[],"truncated":False,"readback":"MATCH"}
            self.assertEqual(self.post("/inspect",{"route":ROUTE,"binding":B,"inspection":{**shape,"readback":"arbitrary"}})[0],400)
            self.assertEqual(self.post("/inspect",{"route":ROUTE,"binding":B,"inspection":{**shape,"readback":"NOT_REQUESTED"}})[0],400)
            self.assertEqual(self.post("/inspect",{"route":ROUTE,"binding":B,"inspection":shape}),(200,{"accepted":True}))
            self.assertEqual(s.wait_for_inspection(),shape)
            self.assertFalse(s.taken);self.assertFalse(s.authorize_called)
    def test_ambiguous_binding_fails_closed(self):
        with RegisteredSession(self.install,self.db,P,"R",timeout=8) as s:
            self.post("/poll",{"binding":B,"route":ROUTE})
            self.post("/poll",{"binding":"b"*32,"route":ROUTE})
            self.assertIsNone(s.wait_for_binding(1))
            self.assertEqual(s.invoke(self.command(B,"collision"),lambda:True)["status"],"NOT_SENT")
    def test_registry_change_rejected(self):
        with RegisteredSession(self.install,self.db,P,"R",timeout=8) as s:
            self.post("/poll",{"binding":B,"route":ROUTE});arm=s.wait_for_binding(1)
            with closing(sqlite3.connect(self.db)) as c,c:
                c.execute("UPDATE agents SET url=? WHERE project=? AND id=?",("https://chatgpt.com/c/00000000-0000-0000-0000-000000000002",P,"R"))
            self.assertEqual(self.post("/target",{}),(200,{"route":None}))
            self.assertEqual(s.invoke(self.command(arm.binding,"changed"),lambda:True)["status"],"NOT_SENT")
if __name__=="__main__":unittest.main(verbosity=2)
