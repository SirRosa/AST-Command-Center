"""Windows-only real MV3 fixture. CDP pipe installs test extension and inspects
synthetic pages only. All adapter operations go through MV3 HTTP RPC."""
import json, os, queue, subprocess, tempfile, time, unittest, threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from test_transport import Browser, Handler, event, REPO, ROOT
from transports.cc_a2 import FixtureAdapter, Target, authorize_claim, _SCRIPT
from transports.mv3_port import MV3Port
from command_center import Queue

class MV3Browser(Browser):
    """Harness uses explicitly inherited Windows handles, not Unix fd 3/4."""
    def __init__(self,path,base,extension):
        if os.name!="nt":
            raise RuntimeError("Windows only")
        import msvcrt
        self.chrome=None
        self.tabs={}
        self.base=base
        self.profile=Path(path)/"profile"
        self.profile.mkdir()
        self.outbox=queue.Queue()
        self.seq=0
        self.write_fd=self.read_fd=None
        chrome=os.environ.get("CC_A2_CHROME",r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        if not Path(chrome).is_file():
            raise RuntimeError("existing Chrome required")
        read_child, self.write_fd=os.pipe()
        self.read_fd, write_child=os.pipe()
        handles=[msvcrt.get_osfhandle(fd) for fd in (read_child,write_child)]
        for handle in handles:
            os.set_handle_inheritable(handle,True)
        si=subprocess.STARTUPINFO()
        si.lpAttributeList={"handle_list":handles}
        try:
            self.chrome=subprocess.Popen([chrome,"--headless=new","--no-first-run",
                "--no-default-browser-check","--disable-background-networking","--disable-sync",
                "--disable-component-update","--remote-debugging-pipe",
                "--remote-debugging-io-pipes="+",".join(map(str,handles)),
                "--enable-unsafe-extension-debugging","--user-data-dir="+str(self.profile),
                "about:blank"],startupinfo=si,close_fds=True,stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        finally:
            os.close(read_child)
            os.close(write_child)
        threading.Thread(target=self._read,daemon=True).start()
        try:
            ext=self.call("Extensions.loadUnpacked",{"path":str(extension)})
            if not ext.get("id"):
                raise RuntimeError("fixture extension load: missing id")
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

    def _read(self):
        buffer=b""
        try:
            while True:
                data=os.read(self.read_fd,4096)
                if not data:
                    break
                buffer+=data
                while b"\0" in buffer:
                    raw,buffer=buffer.split(b"\0",1)
                    msg=json.loads(raw)
                    if "id" in msg:self.outbox.put(msg)
        except (OSError,ValueError):
            pass
        self.outbox.put(None)

    def call(self,method,params=None,session=None):
        self.seq+=1
        data={"id":self.seq,"method":method,"params":params or {}}
        if session:data["sessionId"]=session
        os.write(self.write_fd,json.dumps(data).encode()+b"\0")
        until=time.monotonic()+8
        while True:
            msg=self.outbox.get(timeout=max(.01,until-time.monotonic()))
            if msg is None:raise RuntimeError("fixture CDP pipe closed")
            if msg["id"]!=self.seq:continue
            if "error" in msg:raise RuntimeError(msg["error"]["message"])
            return msg.get("result",{})

    def close(self):
        if self.write_fd is not None:
            try:self.call("Browser.close")
            except Exception:pass
            os.close(self.write_fd)
            self.write_fd=None
        if self.chrome:
            try:self.chrome.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.chrome.terminate();self.chrome.wait(timeout=5)
        if self.read_fd is not None:
            os.close(self.read_fd)
            self.read_fd=None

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
