"""Local HTTP capture fixture only. No live browser, no registry mutation."""
import json,sys,tempfile,unittest,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from transports.mv3_registered.bridge import provision
from transports.mv3_registered.route_capture import CaptureSession
R="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.install=Path(self.temp.name)/"installed"
        provision(Path(__file__).parent,self.install)
        self.cfg=json.loads((self.install/"local.json").read_text())
    def post(self,path,d,token=None):
        req=urllib.request.Request(self.cfg["endpoint"]+path,data=json.dumps(d).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+(self.cfg["token"] if token is None else token)},method="POST")
        try:
            with urllib.request.urlopen(req,timeout=4) as resp:return resp.status,json.load(resp)
        except urllib.error.HTTPError as e:return e.code,None
    def test_explicit_capture_one_candidate_no_send_or_registry(self):
        with CaptureSession(self.install,"CC-FIXTURE","A3",timeout=8) as s:
            self.assertEqual(self.post("/capture_request",{},"bad")[0],403)
            self.assertEqual(self.post("/target",{})[0],400)
            self.assertEqual(self.post("/capture_request",{"route":R})[0],400)
            offer=self.post("/capture_request",{})[1]["capture"]
            self.assertEqual((offer["project"],offer["agent"]),("CC-FIXTURE","A3"))
            self.assertEqual(self.post("/capture",{"ticket":"0"*32,"route":R})[0],400)
            self.assertEqual(self.post("/capture",{"ticket":offer["ticket"],"route":"https://example.test/"})[0],400)
            self.assertEqual(self.post("/capture",{"ticket":offer["ticket"],"route":R}),(200,{"accepted":True}))
            self.assertEqual(self.post("/capture_request",{}),(200,{"capture":None}))
            self.assertEqual(self.post("/capture",{"ticket":offer["ticket"],"route":R})[0],400)
            candidate=s.wait()
            self.assertEqual((candidate.project,candidate.agent,candidate.route),("CC-FIXTURE","A3",R))
            self.assertNotIn(R,repr(candidate))
        self.assertEqual(sorted(x.name for x in self.install.iterdir()),["extension","local.json"])
    def test_timeout_and_same_install_reuse(self):
        with CaptureSession(self.install,"CC-FIXTURE","A3",timeout=1) as s:
            self.assertIsNone(s.wait())
            self.assertEqual(self.post("/capture_request",{}),(200,{"capture":None}))
        with CaptureSession(self.install,"CC-FIXTURE","C2",timeout=3) as s:
            self.assertEqual(self.post("/capture_request",{})[1]["capture"]["agent"],"C2")
if __name__=="__main__":unittest.main(verbosity=2)
