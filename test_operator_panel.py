"""Isolated HTTP operator workflow: no browser/account/production data."""
import json
import re
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode

from operator_panel import Operator, make_server, exclusive_home

REPO = "example/test"
def event(eid, sender, recipient, correlation, typ="TASK_ASSIGNED", release=None, requires_user=False):
    return {"schema_version":2, "event_id":eid, "project_id":"P", "sender":sender, "recipient":recipient,
            "type":typ, "task_id":"task", "correlation_id":correlation, "created_at":"2026-11-30T00:00:00Z",
            "document":{"repository":REPO,"commit":"a"*40,"path":"tasks/example.md"},
            "release_turn":release is not None, "release_correlation_id":release, "requires_user":requires_user}

class ManualWorkflow(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.op=Operator(Path(self.temp.name), fixture=True)
        self.server=make_server(self.op,0)
        self.url=f"http://127.0.0.1:{self.server.server_port}"
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.post("register",project="P",agent="C",url=self.url+"/fixture/c")
        self.post("register",project="P",agent="W",url=self.url+"/fixture/w")

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def get(self):
        with urlopen(self.url+"/",timeout=5) as r:
            return r.read().decode()

    def post(self,action,expected=200,**fields):
        data=urlencode({"action":action,"csrf":self.op.csrf,**fields}).encode()
        req=Request(self.url+"/",data=data,headers={"Origin":self.url,"Content-Type":"application/x-www-form-urlencoded"})
        try:
            with urlopen(req,timeout=5) as r:
                self.assertEqual(expected,r.status)
                return r.read().decode()
        except HTTPError as e:
            self.assertEqual(expected,e.code)
            return e.read().decode()

    def state(self,eid):
        return next(e["state"] for e in self.op.q.state()["events"] if e["id"]==eid)

    def lease(self,eid):
        with self.op.q.db() as c:
            return c.execute("SELECT lease FROM events WHERE id=?",(eid,)).fetchone()[0]

    def claim(self,eid,expected=200,ready="yes"):
        return self.post("claim",expected,event=eid,ready=ready)

    def finish(self,eid,outcome,expected=200):
        return self.post("finish",expected,event=eid,lease=self.lease(eid),outcome=outcome,checked="yes")

    def test_cycle_and_dedup(self):
        q=self.op.q
        t1=event("task1","C","W","turn1")
        self.assertTrue(q.ingest(t1,REPO))
        self.claim("task1",400)
        self.post("pause",value="0")
        self.claim("task1",400,ready="no")
        self.assertIn("Agent gotowy",self.get())
        self.post("project",project="P",value="1")
        self.claim("task1",400)
        self.post("project",project="P",value="0")
        page=self.claim("task1")
        self.assertIn("Kopiuj wiadomość",page)
        self.assertIn("correlation_id: turn1",page)
        self.finish("task1","SENT")
        self.assertEqual("DELIVERED",self.state("task1"))
        self.assertFalse(q.ingest(t1,REPO))
        q.ingest(event("task2","C","W","turn2"),REPO)
        self.claim("task2",400)
        q.ingest(event("report","W","C","report1","REPORT_READY","turn1"),REPO)
        self.claim("report")
        self.finish("report","SENT")
        q.ingest(event("release","C","W","release1","TURN_RELEASED","report1"),REPO)
        self.assertEqual("RECORDED",self.state("release"))
        self.claim("task2")
        self.finish("task2","SENT")
        self.claim("task1",400)

    def test_uncertain_and_restart(self):
        q=self.op.q
        q.ingest(event("t","C","W","t1"),REPO)
        self.post("pause",value="0")
        self.claim("t")
        self.finish("t","UNCERTAIN")
        self.assertEqual("UNCERTAIN",self.state("t"))
        self.post("reconcile",400,event="t",outcome="NOT_SENT",checked="yes")
        self.post("pause",value="1")
        self.post("reconcile",event="t",outcome="NOT_SENT",checked="yes")
        self.assertEqual("QUEUED",self.state("t"))
        self.post("pause",value="0")
        self.claim("t")
        q.recover()
        self.assertEqual("UNCERTAIN",self.state("t"))
        self.assertTrue(q.state()["paused"])
        self.post("reconcile",event="t",outcome="SENT",checked="yes")
        self.assertEqual("DELIVERED",self.state("t"))
        self.post("pause",value="0")
        self.claim("t",400)

    def test_not_sent_resource_and_blocked(self):
        q=self.op.q
        self.post("resource",project="P",agent="W",resource="UE")
        q.ingest(event("t","C","W","t1"),REPO)
        q.ingest(event("blocked","W","C","b1","BLOCKED",requires_user=True),REPO)
        self.post("pause",value="0")
        self.claim("blocked",400)
        self.claim("t")
        self.assertEqual("UE",q.state()["resource_locks"][0]["resource"])
        self.finish("t","NOT_SENT")
        self.assertEqual("QUEUED",self.state("t"))
        self.assertFalse(q.state()["resource_locks"])
        self.claim("t",400)  # core retry delay
        self.assertEqual("BLOCKED",self.state("blocked"))

    def test_security_and_stale_finish(self):
        q=self.op.q
        q.ingest(event("t","C","W","t1"),REPO)
        self.post("pause",value="0")
        self.claim("t")
        stale=self.lease("t")
        self.finish("t","SENT")
        self.post("finish",400,event="t",lease=stale,outcome="NOT_SENT",checked="yes")
        for origin,token in [("https://example.com",self.op.csrf),(self.url,"bad")]:
            req=Request(self.url+"/",data=urlencode({"action":"pause","value":"1","csrf":token}).encode(),headers={"Origin":origin})
            with self.assertRaises(HTTPError) as ctx: urlopen(req,timeout=5)
            self.assertEqual(403,ctx.exception.code)
        self.assertFalse(q.state()["paused"])
        self.assertEqual("DELIVERED",self.state("t"))

    def test_get_root_tracking_allowlist_and_headers(self):
        for path in ("/", "/?utm_source=chatgpt.com", "/?utm_source=chat%20link"):
            with urlopen(self.url+path,timeout=5) as r:
                self.assertEqual(200,r.status)
                self.assertEqual("same-origin",r.headers["Referrer-Policy"])
                self.assertEqual("no-store",r.headers["Cache-Control"])
                self.assertIn("form-action 'self'",r.headers["Content-Security-Policy"])
                self.assertIn("AST Command Center",r.read().decode())
        marker="tracking-marker-not-panel-data"
        with urlopen(self.url+"/?utm_source="+marker,timeout=5) as r:
            self.assertNotIn(marker,r.read().decode())
        for path in ("/?utm_source=", "/?utm_source=x&utm_source=y",
                     "/?utm_source=x&action=pause", "/?unknown=x",
                     "/?utm_source="+("x"*257), "/?utm_source",
                     "/copy.js?utm_source=x", "/missing?utm_source=x"):
            with self.subTest(path=path[:80]):
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(self.url+path,timeout=5)
                self.assertEqual(404,ctx.exception.code)
        self.assertTrue(self.op.q.state()["paused"])

    def test_host_origin_csrf_and_post_route_remain_strict(self):
        data=urlencode({"action":"pause","value":"0","csrf":self.op.csrf}).encode()
        valid={"Origin":self.url,"Content-Type":"application/x-www-form-urlencoded"}
        for path,headers,body in (
            ("/",{"Host":"untrusted.invalid"},None),
            ("/?utm_source=chatgpt.com",{"Host":"untrusted.invalid"},None),
            ("/",{**valid,"Host":"untrusted.invalid"},data),
            ("/",{**valid,"Origin":"null"},data),
            ("/",{"Content-Type":valid["Content-Type"]},data),
            ("/",{**valid,"Origin":"https://example.com"},data),
            ("/",valid,urlencode({"action":"pause","value":"0","csrf":"bad"}).encode()),
            ("/?utm_source=chatgpt.com",valid,data),
            ("/missing",valid,data),
        ):
            with self.subTest(path=path,headers=headers):
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(Request(self.url+path,data=body,headers=headers),timeout=5)
                self.assertEqual(403,ctx.exception.code)
                self.assertTrue(self.op.q.state()["paused"])
        self.post("pause",value="0")
        self.assertFalse(self.op.q.state()["paused"])

    def test_targeted_claim_preserves_agent_order(self):
        q=self.op.q
        q.ingest(event("first","C","W","t1"),REPO)
        q.ingest(event("second","C","W","t2"),REPO)
        self.post("pause",value="0")
        self.claim("second",400)
        self.assertEqual("QUEUED",self.state("first"))
        self.claim("first")
        self.finish("first","SENT")

    def test_same_home_exclusive(self):
        home=Path(self.temp.name)
        with exclusive_home(home):
            with self.assertRaises(RuntimeError):
                with exclusive_home(home):
                    self.fail("second instance accepted")
        with exclusive_home(home):
            pass

    def test_shutdown_requires_pause_confirmation_and_settled_turn(self):
        self.assertIn("Zatrzymaj panel", self.get())
        self.post("shutdown", 400, checked="no")
        self.assertFalse(self.op.stop.is_set())
        self.post("pause", value="0")
        self.post("shutdown", 400, checked="yes")
        self.op.q.ingest(event("maint", "C", "W", "maint-turn"), REPO)
        self.claim("maint")
        self.post("pause", value="1")
        self.post("shutdown", 400, checked="yes")
        self.assertFalse(self.op.stop.is_set())
        self.finish("maint", "NOT_SENT")
        # Authentication and explicit confirmation still apply.
        bad = Request(self.url+"/", data=urlencode({"action":"shutdown",
            "csrf":"bad", "checked":"yes"}).encode(), headers={"Origin":self.url})
        with self.assertRaises(HTTPError) as ctx:
            urlopen(bad, timeout=5)
        self.assertEqual(403, ctx.exception.code)
        self.assertFalse(self.op.stop.is_set())
        self.assertIn("Zatrzymywanie panelu", self.post("shutdown", checked="yes"))
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())
        self.assertTrue(self.op.stop.is_set())
        self.assertTrue(self.op.q.state()["paused"])
        self.assertEqual("QUEUED", self.state("maint"))
        with self.assertRaises(ValueError):
            self.op.action({"action":"pause", "value":"0"})

    def test_source_configuration(self):
        self.post("source",project="P",repo=REPO,branch="main",directory="events")
        self.assertTrue((Path(self.temp.name)/"source-P"/".git").exists())
        self.assertEqual(REPO,self.op.config["sources"][0]["repository"])
        self.post("source",400,project="P",repo=REPO,branch="main",directory="events")
        self.assertEqual(self.op.config,Operator(Path(self.temp.name),True).config)

class BudgetPanel(unittest.TestCase):
    # Reuse setup and HTTP helper methods, not inherited legacy tests.
    setUp=ManualWorkflow.setUp
    tearDown=ManualWorkflow.tearDown
    get=ManualWorkflow.get
    post=ManualWorkflow.post
    state=ManualWorkflow.state
    lease=ManualWorkflow.lease
    claim=ManualWorkflow.claim
    finish=ManualWorkflow.finish
    def test_budget_uses_existing_panel_queue(self):
        q=self.op.q
        self.post("budget-role",project="P",agent="W",role="executor")
        self.post("budget-role",project="P",agent="C",role="conductor")
        self.post("budget-enable",400,maximum="1",checked="no")
        self.post("budget-enable",maximum="1",checked="yes")
        self.assertTrue(q.turn_budget_status()["enabled"])
        self.assertFalse((Path(self.temp.name)/"queue.sqlite3").exists())
        q.ingest(event("job","C","W","turn1"),REPO)
        self.post("pause",value="0")
        self.claim("job")
        self.finish("job","SENT")
        q.ingest(event("release","W","C","rel","TURN_RELEASED","turn1"),REPO)
        q.ingest(event("job2","C","W","turn2"),REPO)
        page=self.get()
        self.assertIn("1/1",page)
        self.assertIn("IDLE · REZERWACJA",page)
        self.claim("job2",400)
        self.post("budget-confirm-end",400,project="P",agent="W",correlation="turn1",checked="no")
        self.post("budget-confirm-end",project="P",agent="W",correlation="turn1",checked="yes")
        self.assertEqual(q.turn_budget_status()["active"],0)
        self.claim("job2")
        self.finish("job2","NOT_SENT")
        self.assertEqual(q.turn_budget_status()["active"],0)

    def test_service_latch_and_manual_reservation(self):
        self.post("budget-role",project="P",agent="C",role="conductor")
        self.post("budget-enable",maximum="1",checked="yes")
        self.post("pause",value="0")
        self.post("budget-manual-start",400,project="P",agent="C",task="task",correlation="m1",checked="no")
        self.post("budget-manual-start",project="P",agent="C",task="task",correlation="m1",checked="yes")
        self.post("service-limit")
        self.assertIn("SERVICE_LIMIT",self.get())
        self.post("pause",400,value="0")
        self.post("service-clear",400,checked="no")
        self.post("service-clear",checked="yes")
        self.assertTrue(self.op.q.state()["paused"])
        self.post("budget-manual-cancel",project="P",agent="C",correlation="m1",checked="yes")
        self.assertEqual(self.op.q.turn_budget_status()["active"],0)
        self.post("pause",value="0")

if __name__=="__main__":
    unittest.main()
