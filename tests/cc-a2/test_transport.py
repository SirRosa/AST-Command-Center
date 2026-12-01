"""Real isolated Chrome fixture plus real Queue; never connects to ChatGPT."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from command_center import Queue
from transports.cc_a2 import FixtureAdapter, Target, authorize_claim

REPO = "SirRosa/AST-Command-Center"
HTML = """<!doctype html><meta charset="utf-8"><title>CC-A2 fixture</title>
<main data-cc-fixture data-cc-project="P" data-cc-agent="AGENT"
 data-cc-instance="INSTANCE" data-cc-revision="0" data-cc-limit="clear"
 data-cc-state="ready" data-cc-receipt="">
 <textarea data-cc-editor></textarea><button data-cc-send>Send</button>
 <button data-cc-busy hidden>Busy</button>
</main><script>
const root=document.querySelector("main"), editor=document.querySelector("textarea");
window.stats={clicks:0,accepted:0,mode:"accept",last:""};
window.resetFixture=()=>{
 root.dataset.ccState="ready";root.dataset.ccLimit="clear";root.dataset.ccReceipt="";
 root.dataset.ccProject="P";root.dataset.ccAgent="AGENT";root.dataset.ccInstance="INSTANCE";
 root.dataset.ccRevision=String(Number(root.dataset.ccRevision)+1);
 document.querySelector("[data-cc-busy]").hidden=true;
 document.querySelector("[data-cc-send]").disabled=false;
 editor.value="";editor.readOnly=false;
 window.stats={clicks:0,accepted:0,mode:"accept",last:""};
 document.querySelectorAll("[data-extra]").forEach(e=>e.remove());
};
document.querySelector("[data-cc-send]").onclick=()=>{
 stats.clicks++;
 const event=editor.value.split("\\n")[0].split(" | ")[2];
 root.dataset.ccState="busy";
 if(stats.mode==="busy_only")return;
 root.dataset.ccReceipt=stats.mode==="wrong_receipt"?"different-event":event;
 root.dataset.ccRevision=String(Number(root.dataset.ccRevision)+1);
 if(stats.mode==="wrong_mapping")root.dataset.ccInstance="unexpected";
 stats.accepted++;stats.last=editor.value;editor.value="";
};
</script>"""


def event(id="task1", sender="C", recipient="W", correlation="turn1", release=None):
    return {"schema_version":2,"event_id":id,"project_id":"P","sender":sender,"recipient":recipient,
            "type":"TASK_ASSIGNED","task_id":"task","correlation_id":correlation,
            "created_at":"2026-12-01T00:00:00Z","release_turn":release is not None,
            "release_correlation_id":release,"requires_user":False,
            "document":{"repository":REPO,"commit":"a"*40,"path":"tests/example.md"}}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        agent={"/fixture/c":"C","/fixture/w":"W"}.get(self.path)
        if not agent:
            self.send_error(404)
            return
        body=HTML.replace("AGENT",agent).replace("INSTANCE","instance-"+agent).encode()
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self,*args):
        pass


class Browser:
    def __init__(self, path, base):
        self.chrome=self.bridge=None
        self.tabs={}
        self.base=base
        self.profile=Path(path)/"profile"
        self.profile.mkdir()
        chrome=os.environ.get("CC_A2_CHROME") or shutil.which("chromium") or shutil.which("google-chrome")
        if not chrome and os.name=="nt":
            chrome=r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        node=shutil.which("node")
        if not chrome or not Path(chrome).is_file() or not node:
            raise RuntimeError("fixture requires existing Chrome/Chromium and Node 22+")
        flags=["--headless=new","--remote-debugging-port=0","--no-first-run",
               "--no-default-browser-check","--disable-background-networking",
               "--disable-component-update","--disable-sync","--disable-extensions",
               "--user-data-dir="+str(self.profile)]
        # Linux root in a disposable CI container only; never on the user's Windows host.
        if os.name!="nt" and os.geteuid()==0:
            flags.append("--no-sandbox")
        try:
            self.chrome=subprocess.Popen([chrome,*flags,"about:blank"],
                                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            portfile=self.profile/"DevToolsActivePort"
            for _ in range(150):
                # Windows can create the endpoint file before releasing its
                # write handle. Wait for a complete readable endpoint, bounded
                # to fixture setup; no transport retry or relaxed guard.
                try:
                    parts=portfile.read_text().splitlines()
                    if len(parts)>=2 and parts[0].isdigit() and parts[1].startswith("/devtools/"):
                        port,path=parts[:2]
                        break
                except (FileNotFoundError,PermissionError):
                    pass
                # Windows Chrome may hand off from its launcher process before port creation.
                if os.name!="nt" and self.chrome.poll() is not None:
                    raise RuntimeError("isolated Chrome exited")
                time.sleep(.1)
            else:
                raise RuntimeError("isolated Chrome debug port unavailable")
            self.bridge=subprocess.Popen([node,str(Path(__file__).with_name("bridge.cjs")),
                                          "ws://127.0.0.1:"+port+path],
                                         stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL,text=True,encoding="utf-8")
            self.version=self.call("Browser.getVersion")["product"]
            self.front=self.add(base+"/fixture/c",False)
            self.back=self.add(base+"/fixture/w",True)
            self.call("Target.activateTarget",{"targetId":self.front[0]})
            for _ in range(50):
                if self.eval(self.front,"document.visibilityState")=="visible" and self.eval(
                        self.back,"document.visibilityState")=="hidden":
                    break
                time.sleep(.1)
            else:
                raise RuntimeError("fixture could not establish real background tab")
        except BaseException:
            self.close()
            raise

    def call(self,method,params=None,session=None):
        data={"method":method,"params":params or {}}
        if session:
            data["sessionId"]=session
        self.bridge.stdin.write(json.dumps(data)+"\n")
        self.bridge.stdin.flush()
        result=json.loads(self.bridge.stdout.readline())
        if "error" in result:
            raise RuntimeError("fixture protocol error")
        return result["result"]

    def add(self,url,background):
        # Same bounded startup-only navigation pattern as MV3Browser.
        # No retry of a queue claim, delivery, or actual conversation.
        if url not in (self.base+"/fixture/c",self.base+"/fixture/w"):
            raise ValueError("fixture navigation only")
        tid=self.call("Target.createTarget",{"url":"about:blank","background":background})["targetId"]
        session=self.call("Target.attachToTarget",{"targetId":tid,"flatten":True})["sessionId"]
        tab=(tid,session)
        self.tabs[tid]=tab
        for _ in range(50):
            if self.eval(tab,"document.readyState==='complete' && location.href==='about:blank'"):
                break
            time.sleep(.1)
        else:
            raise RuntimeError("isolated blank fixture target unavailable")
        for attempt in range(3):
            navigation=self.call("Page.navigate",{"url":url},session)
            error=navigation.get("errorText")
            if not error:
                break
            if error!="net::ERR_ABORTED" or attempt==2:
                raise RuntimeError("fixture navigation rejected: "+str(error)[:100])
            print("BRIDGE_FIXTURE_STARTUP_NAVIGATION_RETRY",attempt+1,flush=True)
            time.sleep(.5)
        for _ in range(150):
            if self.eval(tab,"document.readyState==='complete' && location.href==="+json.dumps(url)):
                return tab
            time.sleep(.1)
        raise RuntimeError("fixture page unavailable")

    def eval(self,tab,expression):
        result=self.call("Runtime.evaluate",{"expression":expression,"returnByValue":True,
                                             "awaitPromise":True},tab[1])
        if "exceptionDetails" in result:
            raise RuntimeError("fixture JavaScript error")
        return result["result"].get("value")

    def evaluate(self,url,script,args):
        # Resolve against browser inventory on every call; never activate or navigate a tab.
        if url not in (self.base+"/fixture/c",self.base+"/fixture/w"):
            raise ValueError("fixture target denied")
        matches=[t for t in self.call("Target.getTargets")["targetInfos"]
                 if t["type"]=="page" and t["url"]==url]
        if len(matches)!=1 or matches[0]["targetId"] not in self.tabs:
            raise ValueError("missing or duplicate fixture target")
        return self.eval(self.tabs[matches[0]["targetId"]],"("+script+")("+json.dumps(args)+")")

    def close(self):
        if self.bridge is not None:
            try:
                self.call("Browser.close")
            except Exception:
                pass
            self.bridge.stdin.close()
            try:
                self.bridge.wait(timeout=6)
            except subprocess.TimeoutExpired:
                self.bridge.terminate()
                self.bridge.wait(timeout=5)
        if self.chrome is not None:
            try:
                self.chrome.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.chrome.terminate()
                self.chrome.wait(timeout=5)


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.q=Queue(Path(self.temp.name)/"queue.db")
        self.target=Target("P","W","http://127.0.0.1:8765/fixture/w")
        self.q.register("P","W",self.target.url,True)
        self.q.register("P","C","http://127.0.0.1:8765/fixture/c",True)
        self.q.pause(False)
        self.q.ingest(event(),REPO)
        self.job=self.q.claim(True)
        self.guard=lambda j,t:authorize_claim(self.q,j,t)
        self.calls=0
        self.now=100.0
        self.adapter=FixtureAdapter(self.evaluate,clock=lambda:self.now)

    def evaluate(self,url,script,args):
        if args["action"]=="observe":
            return {"state":"READY","reason":"READY","instance":"x","revision":"1"}
        self.calls+=1
        return {"outcome":"SENT","reason":"FIXTURE_RECEIPT"}

    def test_exact_claim(self):
        self.assertTrue(self.guard(self.job,self.target))
        for k,v in (("lease","wrong"),("event_id","wrong"),("project","wrong"),
                    ("url","http://127.0.0.1:8765/fixture/c"),("prompt","arbitrary text")):
            self.assertFalse(self.guard(dict(self.job,**{k:v}),self.target),k)
        self.assertFalse(self.guard(self.job,Target("P","C",self.target.url)))
        with self.q.db() as db:
            db.execute("UPDATE agents SET correlation='wrong' WHERE id='W'")
        self.assertFalse(self.guard(self.job,self.target))

    def test_global_and_project_pause(self):
        for project in (False,True):
            self.q.pause_project("P",True) if project else self.q.pause(True)
            obs=self.adapter.observe(self.target)
            self.assertEqual(self.adapter.deliver(self.job,obs,self.guard).outcome,"NOT_SENT")
            self.q.pause_project("P",False) if project else self.q.pause(False)
        self.assertEqual(self.calls,0)

    def test_release_before_dispatch(self):
        self.q.ingest(event("report","W","C","report-turn","turn1"),REPO)
        self.assertFalse(self.guard(self.job,self.target))

    def test_stale(self):
        obs=self.adapter.observe(self.target)
        self.now+=3
        self.assertEqual(self.adapter.deliver(self.job,obs,self.guard).outcome,"NOT_SENT")
        self.assertEqual(self.calls,0)

    def test_guard_elapsed(self):
        obs=self.adapter.observe(self.target)
        def slow(j,t):
            self.now+=3
            return self.guard(j,t)
        self.assertEqual(self.adapter.deliver(self.job,obs,slow).outcome,"NOT_SENT")
        self.assertEqual(self.calls,0)

    def test_post_invocation_exception_and_restart(self):
        def lost(url,script,args):
            if args["action"]=="deliver":
                self.calls+=1
                raise RuntimeError("lost result")
            return self.evaluate(url,script,args)
        a=FixtureAdapter(lost)
        obs=a.observe(self.target)
        result=a.deliver(self.job,obs,self.guard)
        self.assertEqual(result.outcome,"UNCERTAIN")
        self.assertEqual(a.deliver(self.job,obs,self.guard).outcome,"UNCERTAIN")
        self.assertEqual(self.calls,1)
        self.q.finish(self.job["event_id"],self.job["lease"],result.outcome,result.queue_reason)
        self.q.recover()
        self.q.pause(False)
        self.assertIsNone(self.q.claim(True))
        self.assertFalse(self.guard(self.job,self.target))

    def test_restart_during_dispatch(self):
        self.q.recover()
        self.q.pause(False)
        self.assertIsNone(self.q.claim(True))
        self.assertFalse(self.guard(self.job,self.target))

    def test_nonlocal_never_resolved(self):
        def forbidden(*args):
            self.fail("nonfixture reached browser port")
        a=FixtureAdapter(forbidden)
        t=Target("P","W","https://chatgpt.com/c/00000000-0000-4000-8000-000000000001")
        obs=a.observe(t)
        self.assertEqual(obs.state,"UNKNOWN")
        self.assertEqual(a.deliver(self.job,obs,self.guard).outcome,"NOT_SENT")


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix="cc-a2-chrome-")
        cls.addClassCleanup(cls.cleanup_profile)
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        cls.addClassCleanup(cls.server.server_close)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.addClassCleanup(cls.server.shutdown)
        cls.base="http://127.0.0.1:"+str(cls.server.server_port)
        cls.browser=Browser(cls.temp.name,cls.base)
        cls.addClassCleanup(cls.browser.close)
        print("ISOLATED_BROWSER",cls.browser.version,flush=True)

    @classmethod
    def cleanup_profile(cls):
        for attempt in range(25):
            try:
                cls.temp.cleanup()
                return
            except PermissionError:
                if attempt==24:
                    raise
                time.sleep(.2)

    def setUp(self):
        self.b=self.browser
        self.b.eval(self.b.back,"resetFixture()")
        self.temp2=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp2.cleanup)
        self.q=Queue(Path(self.temp2.name)/"queue.db")
        self.target=Target("P","W",self.base+"/fixture/w")
        self.q.register("P","W",self.target.url,True)
        self.q.register("P","C",self.base+"/fixture/c",True)
        self.q.pause(False)
        self.q.ingest(event(),REPO)
        self.adapter=FixtureAdapter(self.b.evaluate,max_age=5)
        self.guard=lambda j,t:authorize_claim(self.q,j,t)

    def claim(self):
        obs=self.adapter.observe(self.target)
        self.assertEqual(obs.state,"READY",obs.reason)
        job=self.q.claim(True,available={self.target.url})
        self.assertIsNotNone(job)
        return job,obs

    def deliver(self,job,obs):
        result=self.adapter.deliver(job,obs,self.guard)
        self.q.finish(job["event_id"],job["lease"],result.outcome,result.queue_reason)
        return result

    def stats(self):
        return self.b.eval(self.b.back,"stats")

    def test_positive_receipt_and_background(self):
        job,obs=self.claim()
        before=[self.b.eval(t,"[document.visibilityState,document.hasFocus()]")
                for t in (self.b.front,self.b.back)]
        self.assertEqual(before,[["visible",True],["hidden",False]])
        r=self.deliver(job,obs)
        self.assertEqual((r.outcome,r.reason),("SENT","FIXTURE_RECEIPT"))
        self.assertEqual(self.stats()["last"],job["prompt"])
        self.assertEqual(self.stats()["accepted"],1)
        self.assertEqual(self.b.eval(self.b.front,"stats.clicks"),0)
        self.assertEqual(before,[self.b.eval(t,"[document.visibilityState,document.hasFocus()]")
                                 for t in (self.b.front,self.b.back)])
        self.assertEqual(self.q.state()["events"][0]["state"],"DELIVERED")
        self.assertIsNone(self.q.claim(True))

    def test_busy_and_contradiction(self):
        for script in ("root.dataset.ccState='busy'",
                       "root.dataset.ccState='ready';document.querySelector('[data-cc-busy]').hidden=false"):
            self.b.eval(self.b.back,script)
            self.assertEqual(self.adapter.observe(self.target).state,"BUSY")
        self.assertEqual(self.stats()["clicks"],0)

    def test_unknown_signals(self):
        cases=("root.dataset.ccState='unknown'","root.dataset.ccLimit='limited'",
               "root.dataset.ccAgent='C'","editor.value='human draft'","editor.readOnly=true",
               "document.querySelector('[data-cc-send]').disabled=true",
               "let e=editor.cloneNode();e.dataset.extra='1';root.append(e)")
        for script in cases:
            with self.subTest(script=script):
                self.b.eval(self.b.back,"resetFixture();"+script)
                self.assertEqual(self.adapter.observe(self.target).state,"UNKNOWN")
                self.assertEqual(self.stats()["clicks"],0)

    def test_active_tab_unknown(self):
        self.assertEqual(self.adapter.observe(Target("P","C",self.base+"/fixture/c")).state,"UNKNOWN")

    def test_duplicate_tab(self):
        dup=self.b.add(self.target.url,True)
        try:
            self.assertEqual(self.adapter.observe(self.target).state,"UNKNOWN")
            self.assertEqual(self.stats()["clicks"],0)
        finally:
            self.b.call("Target.closeTarget",{"targetId":dup[0]})
            self.b.tabs.pop(dup[0])

    def test_changed_mapping_before_dispatch(self):
        job,obs=self.claim()
        self.b.eval(self.b.back,"root.dataset.ccInstance='new-instance'")
        self.assertEqual(self.deliver(job,obs).outcome,"NOT_SENT")
        self.assertEqual(self.stats()["clicks"],0)

    def test_changed_after_guard(self):
        job,obs=self.claim()
        def raced(j,t):
            allowed=self.guard(j,t)
            self.b.eval(self.b.back,"root.dataset.ccState='busy'")
            return allowed
        r=self.adapter.deliver(job,obs,raced)
        self.assertEqual(r.outcome,"NOT_SENT")
        self.assertEqual(self.stats()["clicks"],0)

    def test_ack_missing_busy_is_not_sent(self):
        job,obs=self.claim()
        self.b.eval(self.b.back,"stats.mode='busy_only'")
        r=self.deliver(job,obs)
        self.assertEqual((r.outcome,r.reason),("UNCERTAIN","RECEIPT_MISSING"))
        self.assertEqual(self.stats()["clicks"],1)
        self.assertEqual(self.adapter.deliver(job,obs,self.guard).outcome,"UNCERTAIN")
        self.q.recover()
        self.q.pause(False)
        self.assertIsNone(self.q.claim(True))
        self.assertEqual(self.stats()["clicks"],1)

    def test_wrong_receipt(self):
        job,obs=self.claim()
        self.b.eval(self.b.back,"stats.mode='wrong_receipt'")
        self.assertEqual(self.deliver(job,obs).outcome,"UNCERTAIN")

    def test_wrong_mapping_after_click(self):
        job,obs=self.claim()
        self.b.eval(self.b.back,"stats.mode='wrong_mapping'")
        self.assertEqual(self.deliver(job,obs).outcome,"UNCERTAIN")

    def test_prior_receipt_no_retry(self):
        job,obs=self.claim()
        self.b.eval(self.b.back,"root.dataset.ccReceipt='task1'")
        self.assertEqual(self.deliver(job,obs).outcome,"UNCERTAIN")
        self.assertEqual(self.stats()["clicks"],0)

    def test_input_event_changes_state(self):
        job,obs=self.claim()
        self.b.eval(self.b.back,"editor.addEventListener('input',()=>{root.dataset.ccState='busy'},{once:true})")
        self.assertEqual(self.deliver(job,obs).outcome,"UNCERTAIN")
        self.assertEqual(self.stats()["clicks"],0)


if __name__=="__main__":
    unittest.main(verbosity=2)
