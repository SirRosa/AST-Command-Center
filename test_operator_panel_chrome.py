"""DEC-004: real native Chrome form submission on an isolated local panel.

Run on Windows CI with Chrome and Node 22. No ChatGPT pages, user profile,
transport automation or user desktop. CDP is solely the fixture driver.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

from operator_panel import Operator, make_server

ROOT = Path(__file__).resolve().parent


def until(predicate, description, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(.1)
    raise AssertionError(description)


class PanelBrowser:
    def __init__(self, profile):
        self.chrome = self.bridge = None
        chrome = os.environ.get("CC_D_PANEL_CHROME") or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
        node = shutil.which("node")
        if os.name != "nt" or not Path(chrome).is_file() or not node:
            raise RuntimeError("Windows Chrome and Node 22 required")
        try:
            self.chrome = subprocess.Popen([chrome, "--headless=new",
                "--no-first-run", "--no-default-browser-check",
                "--disable-background-networking", "--disable-component-update",
                "--disable-sync", "--disable-extensions", "--remote-debugging-port=0",
                "--user-data-dir="+str(profile), "about:blank"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            endpoint = profile / "DevToolsActivePort"
            def read_endpoint():
                try:
                    parts = endpoint.read_text().splitlines()
                    if len(parts)>=2 and parts[0].isdigit() and parts[1].startswith("/devtools/"):
                        self.address = "ws://127.0.0.1:"+parts[0]+parts[1]
                        return True
                except (FileNotFoundError,PermissionError):
                    pass
                return False
            until(read_endpoint,"isolated Chrome debug port unavailable")
            self.bridge = subprocess.Popen([node, str(ROOT/"tests/cc-a2/bridge.cjs"), self.address],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, encoding="utf-8")
            self.version = self.call("Browser.getVersion")["product"]
            targets = self.call("Target.getTargets")["targetInfos"]
            pages = [t for t in targets if t["type"]=="page" and t["url"]=="about:blank"]
            if len(pages)!=1:
                raise RuntimeError("expected one isolated blank page")
            self.session = self.call("Target.attachToTarget",{
                "targetId":pages[0]["targetId"],"flatten":True})["sessionId"]
        except BaseException:
            self.close()
            raise

    def call(self, method, params=None, session=None):
        data={"method":method,"params":params or {}}
        if session is not None:
            data["sessionId"]=session
        self.bridge.stdin.write(json.dumps(data)+"\n")
        self.bridge.stdin.flush()
        result=json.loads(self.bridge.stdout.readline())
        if "error" in result:
            raise RuntimeError("isolated CDP protocol error")
        return result["result"]

    def evaluate(self, expression):
        result=self.call("Runtime.evaluate",{"expression":expression,
            "returnByValue":True,"awaitPromise":True},self.session)
        if "exceptionDetails" in result:
            raise RuntimeError("isolated page evaluation failed")
        return result["result"].get("value")

    def navigate(self, url):
        self.call("Page.navigate",{"url":url},self.session)
        until(lambda:self.evaluate("document.readyState==='complete' && location.href==="+json.dumps(url)),
              "isolated panel navigation failed")

    def close(self):
        failed=False
        if self.bridge is not None:
            try:
                self.call("Browser.close")
            except (OSError,ValueError,RuntimeError):
                # Browser.close may disconnect before returning its reply.
                pass
            finally:
                self.bridge.stdin.close()
                try:
                    code=self.bridge.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.bridge.kill()
                    self.bridge.wait(timeout=5)
                    code=-1
                self.bridge.stdout.close()
                failed |= code!=0
        if self.chrome is not None:
            try:
                code=self.chrome.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.chrome.kill()
                self.chrome.wait(timeout=5)
                code=-1
            failed |= code!=0
        if failed:
            raise AssertionError("isolated browser/bridge did not exit cleanly")


class ChromePanelFormTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="cc-d-panel-")
        self.addCleanup(self.cleanup_profile)
        self.op=Operator(Path(self.temp.name)/"data",fixture=True)
        self.server=make_server(self.op,0)
        self.url=f"http://127.0.0.1:{self.server.server_port}"
        self.posts=[]
        posts=self.posts
        original=self.server.RequestHandlerClass

        class ObserveOnly(original):
            def send_response(self,code,message=None):
                if self.command=="POST":
                    posts.append((self.path,self.headers.get("Origin"),code))
                return super().send_response(code,message)

        # Observe actual HTTP metadata, never change any header or guard.
        self.server.RequestHandlerClass=ObserveOnly
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
        profile=Path(self.temp.name)/"profile"
        profile.mkdir()
        self.browser=PanelBrowser(profile)
        self.addCleanup(self.browser.close)
        print("PANEL_BROWSER",self.browser.version,flush=True)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.assertFalse(self.thread.is_alive())

    def cleanup_profile(self):
        # Windows can hold temporary profile files briefly after clean exit.
        until(self.try_cleanup,"isolated profile cleanup failed",timeout=20)

    def try_cleanup(self):
        try:
            self.temp.cleanup()
            return True
        except OSError:
            # TemporaryDirectory's finalizer may already be detached.
            try:
                shutil.rmtree(self.temp.name)
                return True
            except FileNotFoundError:
                return True
            except OSError:
                return False

    def submit(self,action,fields,expected):
        n=len(self.posts)
        # Native HTML form submission, not fetch(), not an injected Origin,
        # not a bypass of browser referrer policy.
        js="""(() => {
            const action=%s, fields=%s;
            const form=[...document.forms].find(f=>f.elements.namedItem("action")?.value===action);
            // Hidden input named "action" shadows HTMLFormElement.action.
            if(!form || form.method!=="post") return false;
            const destination=new URL(form.getAttribute("action"),location.href);
            if(destination.origin!==location.origin || destination.pathname!=="/" || destination.search) return false;
            for(const [name,value] of Object.entries(fields)) {
                const input=form.elements.namedItem(name);
                if(!input) return false;
                input.value=value;
            }
            const button=form.querySelector("button");
            if(!button || button.disabled || !form.checkValidity()) return false;
            setTimeout(()=>button.click(),0);
            return true;
        })()""" % (json.dumps(action),json.dumps(fields))
        self.assertTrue(self.browser.evaluate(js))
        until(lambda:len(self.posts)>n,"native form did not reach panel")
        self.assertEqual(self.posts[n:], [("/",self.url,expected)])
        marker="Operacja wykonana." if expected==200 else "Forbidden"
        until(lambda:self.browser.evaluate("document.readyState==='complete' && location.href==="+
            json.dumps(self.url+"/")+" && document.body.innerText.includes("+json.dumps(marker)+")"),
            "native form response not rendered")

    def test_real_chrome_clean_and_tracking_forms(self):
        self.browser.navigate(self.url+"/")
        self.assertTrue(self.browser.evaluate("document.title.includes('Command Center')"))
        self.submit("register",{"project":"P","agent":"C",
            "url":self.url+"/fixture/c"},200)
        self.browser.navigate(self.url+"/?utm_source=chatgpt.com")
        self.assertTrue(self.browser.evaluate("document.title.includes('Command Center')"))
        self.submit("register",{"project":"P","agent":"W",
            "url":self.url+"/fixture/w"},200)
        self.assertEqual([(a["project"],a["id"]) for a in self.op.q.state()["agents"]],
                         [("P","C"),("P","W")])
        self.assertTrue(self.op.q.state()["paused"])
        self.submit("register",{"project":"P","agent":"X","url":self.url+"/fixture/x",
            "csrf":"bad-token"},403)
        self.assertEqual(len(self.op.q.state()["agents"]),2)
        self.assertTrue(self.op.q.state()["paused"])


if __name__=="__main__":
    unittest.main(verbosity=2)
