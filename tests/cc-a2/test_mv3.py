"""Windows-only real MV3 fixture. CDP pipe installs test extension and inspects
synthetic pages only. All adapter operations go through MV3 HTTP RPC."""
import json, os, shutil, subprocess, tempfile, time, unittest, threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from test_transport import Browser, Handler, event, REPO, ROOT
from transports.cc_a2 import FixtureAdapter, Target, authorize_claim, _SCRIPT
from transports.mv3_port import MV3Port
from command_center import Queue

class MV3Browser(Browser):
    def __init__(self,path,base,extension):
        self.chrome=self.bridge=None
        self.tabs={}
        self.base=base
        self.profile=Path(path)/"profile"
        self.profile.mkdir()
        chrome=os.environ.get("CC_A2_CHROME",r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        node=shutil.which("node")
        if os.name!="nt" or not node or not Path(chrome).is_file():
            raise RuntimeError("Windows existing Chrome and Node required")
        try:
            self.bridge=subprocess.Popen([node,str(Path(__file__).with_name("mv3_harness.cjs")),
                chrome,str(self.profile),str(extension)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,text=True,encoding="utf-8")
            init=json.loads(self.bridge.stdout.readline())
            if not init.get("result",{}).get("id"):
                raise RuntimeError("fixture extension load: "+str(init.get("error","missing id")))
            self.version=self.call("Browser.getVersion")["product"]
            self.front=self.add(base+"/fixture/c",False)
            self.back=self.add(base+"/fixture/w",True)
            self.call("Target.activateTarget",{"targetId":self.front[0]})
            for _ in range(50):
                if self.eval(self.front,"document.visibilityState")=="visible" and self.eval(self.back,"document.visibilityState")=="hidden":
                    break
                time.sleep(.1)
            else:
                raise RuntimeError("background tab unavailable")
        except BaseException:
            self.close()
            raise

class MV3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix="cc-a2-mv3-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        cls.addClassCleanup(cls.server.server_close)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.addClassCleanup(cls.server.shutdown)
        cls.base="http://127.0.0.1:"+str(cls.server.server_port)
        cls.c=Target("P","C",cls.base+"/fixture/c")
        cls.w=Target("P","W",cls.base+"/fixture/w")
        cls.port=MV3Port([cls.c,cls.w],timeout=1.5)
        cls.addClassCleanup(cls.port.close)
        ext=cls.port.prepare_extension(Path(cls.temp.name)/"extension")
        cls.b=MV3Browser(cls.temp.name,cls.base,ext)
        cls.addClassCleanup(cls.b.close)
        print("MV3_BROWSER",cls.b.version,flush=True)
        for _ in range(5):
            if FixtureAdapter(cls.port).observe(cls.w).state=="READY":
                break
        else:
            raise RuntimeError("MV3 port did not become ready")

    def setUp(self):
        self.b.eval(self.b.back,"resetFixture()")
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.q=Queue(Path(self.tmp.name)/"q.db")
        for t in (self.c,self.w):self.q.register(t.project,t.agent,t.url,True)
        self.q.pause(False)
        self.q.ingest(event(),REPO)
        self.a=FixtureAdapter(self.port,max_age=4)
        self.guard=lambda j,t:authorize_claim(self.q,j,t)

    def claim(self):
        o=self.a.observe(self.w)
        self.assertEqual(o.state,"READY",o.reason)
        j=self.q.claim(True,available={self.w.url})
        self.assertIsNotNone(j)
        return j,o

    def send(self,j,o):
        r=self.a.deliver(j,o,self.guard)
        self.q.finish(j["event_id"],j["lease"],r.outcome,r.queue_reason)
        return r

    def test_delivery_hidden_focus(self):
        j,o=self.claim()
        before=[self.b.eval(t,"[document.visibilityState,document.hasFocus()]") for t in (self.b.front,self.b.back)]
        r=self.send(j,o)
        self.assertEqual((r.outcome,r.reason),("SENT","FIXTURE_RECEIPT"))
        self.assertEqual(self.b.eval(self.b.back,"stats.last"),j["prompt"])
        self.assertEqual(self.b.eval(self.b.back,"stats.clicks"),1)
        self.assertEqual(self.b.eval(self.b.front,"stats.clicks"),0)
        self.assertEqual(before,[self.b.eval(t,"[document.visibilityState,document.hasFocus()]") for t in (self.b.front,self.b.back)])

    def test_busy_and_active(self):
        self.b.eval(self.b.back,"root.dataset.ccState='busy'")
        self.assertEqual(self.a.observe(self.w).state,"BUSY")
        self.assertEqual(self.a.observe(self.c).state,"UNKNOWN")

    def test_duplicate_mapping(self):
        dup=self.b.add(self.w.url,True)
        try:self.assertEqual(self.a.observe(self.w).state,"UNKNOWN")
        finally:
            self.b.call("Target.closeTarget",{"targetId":dup[0]})
            self.b.tabs.pop(dup[0])

    def test_uncertain_without_retry(self):
        j,o=self.claim()
        self.b.eval(self.b.back,"stats.mode='busy_only'")
        self.assertEqual(self.send(j,o).outcome,"UNCERTAIN")
        self.assertEqual(self.a.deliver(j,o,self.guard).outcome,"UNCERTAIN")
        self.q.recover();self.q.pause(False)
        self.assertIsNone(self.q.claim(True))
        self.assertEqual(self.b.eval(self.b.back,"stats.clicks"),1)

    def test_reload_generation(self):
        j,o=self.claim()
        self.b.call("Page.reload",{},self.b.back[1])
        for _ in range(40):
            if self.b.eval(self.b.back,"document.readyState==='complete'"):break
            time.sleep(.1)
        self.assertEqual(self.send(j,o).outcome,"NOT_SENT")
        self.assertEqual(self.b.eval(self.b.back,"stats.clicks"),0)

    def test_route_and_arbitrary_script_rejected(self):
        with self.assertRaises(ValueError):self.port(self.w.url,"arbitrary",{})
        self.assertEqual(self.a.observe(Target("P","W","https://chatgpt.com/c/00000000-0000-4000-8000-000000000001")).state,"UNKNOWN")

if __name__=="__main__":unittest.main(verbosity=2)
