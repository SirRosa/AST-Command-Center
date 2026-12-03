"""Isolated HTTP operator workflow: no browser/account/production data."""
import json
import re
import tempfile
import threading
import unittest
from unittest.mock import patch
from contextlib import ExitStack
from dataclasses import replace
from recipient_preview import FixturePreview, Pin, Record, git_blob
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


class Operator01(unittest.TestCase):
    """DEC-004 O1–O5: only disposable HTTP/Queue, no live sources or runtime."""
    tearDown=ManualWorkflow.tearDown
    get=ManualWorkflow.get
    post=ManualWorkflow.post
    state=ManualWorkflow.state
    lease=ManualWorkflow.lease
    claim=ManualWorkflow.claim
    finish=ManualWorkflow.finish

    def setUp(self):
        # Tripwires also cover accidentally swallowed calls; the fixture HTTP
        # server alone is running, on OS-assigned loopback port 0.
        for target in ("operator_panel.poll", "operator_panel.subprocess.run",
                       "operator_panel.play_notices", "agent_monitor.Monitor.tick",
                       "webbrowser.open"):
            guard=patch(target,side_effect=AssertionError("unexpected external effect: "+target))
            mocked=guard.start()
            self.addCleanup(guard.stop)
            self.addCleanup(mocked.assert_not_called)
        ManualWorkflow.setUp(self)
        self.assert_isolated()

    def assert_isolated(self):
        home=Path(self.temp.name)
        self.assertEqual(home,self.op.home)
        self.assertEqual(home/"operator-queue.sqlite3",self.op.q.path)
        self.assertEqual(home/"operator.json",self.op.config_path)
        self.assertTrue(self.op.fixture)
        self.assertFalse(self.op._fixture_dispatch)
        self.assertIsNone(self.op._runtime_thread)
        self.assertEqual("MANUAL_ONLY",self.op.runtime_status())
        self.assertEqual({"sources":[],"voice_files":{}},self.op.config)
        self.assertFalse(self.op.config_path.exists())
        self.assertEqual("127.0.0.1",self.server.server_address[0])
        self.assertNotIn(self.server.server_port,(0,8765,8876))

    def snapshot(self):
        # Full relevant semantic rows (including hidden leases and every log),
        # not production-file hashes or the truncated UI history.
        tables=("events","agents","log","settings","project_pauses",
                "resource_requirements","resource_locks","cc_turn_roles",
                "cc_turn_reservations","notices")
        with self.op.q.db() as c:
            c.execute("PRAGMA query_only=ON")
            return {table:[tuple(row) for row in c.execute(
                "SELECT * FROM "+table+" ORDER BY rowid")] for table in tables}

    def next_card(self,page=None):
        page=self.get() if page is None else page
        self.assertEqual(1,page.count('<section id="next-task">'))
        return page.split('<section id="next-task">',1)[1].split('</section>',1)[0]

    def assert_no_suggestion(self,card):
        self.assertNotIn('name="action" value="claim"',card)
        self.assertNotIn("Przypięte zadanie:",card)

    def guarded_pair(self):
        self.post("budget-role",project="P",agent="W",role="executor")
        self.post("budget-role",project="P",agent="C",role="conductor")
        self.post("budget-enable",maximum="1",checked="yes")
        q=self.op.q
        q.ingest(event("job-one","C","W","turn-one"),REPO)
        q.ingest(event("job-two","W","C","turn-two"),REPO)
        self.post("pause",value="0")
        self.claim("job-one")
        return q

    def sent_logs(self):
        with self.op.q.db() as c:
            return [(row["event"],row["action"]) for row in c.execute(
                "SELECT event,action FROM log WHERE action='SENT' ORDER BY seq")]

    def test_o1_next_read_only(self):
        q=self.op.q
        q.ingest(event("blocked","C","W","blocked-turn","BLOCKED",requires_user=True),REPO)
        first=event("first","C","W","first-correlation")
        first["task_id"]="first-task"
        first["document"]={"repository":REPO,"commit":"b"*40,"path":"tasks/first.md"}
        q.ingest(first,REPO)
        q.ingest(event("later-same-agent","C","W","later-turn"),REPO)
        self.post("register",project="Q",agent="C",url=self.url+"/fixture/qc")
        self.post("register",project="Q",agent="W",url=self.url+"/fixture/qw")
        second=event("other-project","C","W","other-turn")
        second["project_id"]="Q"
        q.ingest(second,REPO)
        self.assert_no_suggestion(self.next_card())  # global pause
        self.post("pause",value="0")
        before=self.snapshot()
        card=self.next_card()
        for value in ("Następne zadanie","Zdarzenie: first","Projekt: P","Adresat: W",
                      "Zadanie: first-task","Korelacja: first-correlation",
                      "https://github.com/"+REPO+"/blob/"+"b"*40+"/tasks/first.md",
                      'name="event" value="first"',"deklaracja operatora"):
            self.assertIn(value,card)
        for value in ("other-project","later-same-agent","Zdarzenie: blocked"):
            self.assertNotIn(value,card)
        self.assertEqual(card,self.next_card())
        self.assertEqual(before,self.snapshot())
        # The stale displayed event is no longer eligible, but another one is.
        self.post("project",project="P",value="1")
        self.assertIn("Zdarzenie: other-project",self.next_card())
        stale=self.snapshot()
        self.claim("first",400)
        self.assertEqual(stale,self.snapshot())
        self.post("project",project="Q",value="1")
        self.assert_no_suggestion(self.next_card())
        self.post("project",project="P",value="0")
        self.claim("later-same-agent",400)  # existing per-route ordering
        page=self.claim("first")
        self.assertIn("Aktywna rezerwacja: first",page)
        self.assertIn("oczekiwanie na jawne rozliczenie",self.next_card(page))
        self.assert_no_suggestion(self.next_card(page))
        self.assertEqual("DISPATCHING",self.state("first"))
        self.assertEqual("QUEUED",self.state("later-same-agent"))
        self.assertIsNone(self.lease("other-project"))
        self.finish("first","UNCERTAIN")
        self.post("project",project="Q",value="0")
        self.assertIn("Nierozliczony wynik",self.next_card())
        self.assert_no_suggestion(self.next_card())
        self.post("service-limit")
        self.assert_no_suggestion(self.next_card())

    def test_o2_confirmed(self):
        q=self.guarded_pair()
        active=q.turn_budget_status()["reservations"]
        self.assertEqual(1,len(active))
        self.assertEqual("job-one",active[0]["event_id"])
        page=self.get()
        self.assertIn("Deklaracja operatora: sprawdziłem wynik ręcznej czynności",page)
        self.assertIn("nie jest to niezależny dowód odbioru ani końca tury",page)
        self.finish("job-one","SENT")
        self.assertEqual("DELIVERED",self.state("job-one"))
        self.assertEqual("QUEUED",self.state("job-two"))
        self.assertIsNone(self.lease("job-two"))
        self.assertEqual(["job-one"],[e["id"] for e in q.state()["events"] if e["state"]=="DELIVERED"])
        self.assertEqual("WORKING",next(a["state"] for a in q.state()["agents"] if a["id"]=="W"))
        self.assertEqual([("job-one","SENT")],self.sent_logs())
        self.assertEqual(active,q.turn_budget_status()["reservations"])
        self.assert_no_suggestion(self.next_card())  # no slot; logical SENT is not end
        self.claim("job-two",400)
        self.assertEqual(active,q.turn_budget_status()["reservations"])

    def test_o3_no_confirmation(self):
        q=self.guarded_pair()
        lease=self.lease("job-one")
        self.assertIsNotNone(lease)
        active=q.turn_budget_status()["reservations"]
        before=self.snapshot()
        self.assert_no_suggestion(self.next_card())
        self.assertEqual(before,self.snapshot())  # no POST finish
        for fields in ({},{"checked":"no"}):
            self.post("finish",400,event="job-one",lease=lease,outcome="SENT",**fields)
            self.assertEqual(before,self.snapshot())
            self.assertEqual("DISPATCHING",self.state("job-one"))
            self.assertEqual(lease,self.lease("job-one"))
            self.assertEqual(active,q.turn_budget_status()["reservations"])
            self.assertEqual([],self.sent_logs())
            self.assertEqual("QUEUED",self.state("job-two"))
            self.assertIsNone(self.lease("job-two"))

    def test_o4_duplicate(self):
        q=self.guarded_pair()
        form=dict(event="job-one",lease=self.lease("job-one"),outcome="SENT",checked="yes")
        self.post("finish",**form)
        after=self.snapshot()
        self.post("finish",400,**form)  # exact same fields, including old lease
        self.assertEqual(after,self.snapshot())
        self.assertEqual([("job-one","SENT")],self.sent_logs())
        self.assertEqual("DELIVERED",self.state("job-one"))
        self.assertEqual("QUEUED",self.state("job-two"))
        self.assertIsNone(self.lease("job-two"))
        self.assertEqual(1,q.turn_budget_status()["active"])

    def test_o5_isolation(self):
        self.assert_isolated()
        with self.op.q.db() as c:
            self.assertEqual({self.url+"/fixture/c",self.url+"/fixture/w"},
                             {row[0] for row in c.execute("SELECT url FROM agents")})
            self.assertEqual(0,c.execute("SELECT count(*) FROM events").fetchone()[0])
        before=self.snapshot()
        self.assert_no_suggestion(self.next_card())
        self.assertEqual(before,self.snapshot())
        self.assertEqual([],self.sent_logs())
        self.assertEqual(0,self.op.q.turn_budget_status()["active"])



class RecipientPreviewTests(unittest.TestCase):
    """DEC-005 A1–A6, pinned local files and synthetic variants only."""

    def setUp(self):
        # Versioned reference bytes were copied from the exact DEC-005 pins.
        # Every case gets a fresh local fixture copy, not a real Git checkout.
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        source=Path(__file__).parent/"tests"/"fixtures"/"cc-operator-02"
        local=root/"fixture"
        local.mkdir()
        for name in ("manifest.json","receipt.json","result.txt","terminal.json"):
            (local/name).write_bytes((source/name).read_bytes())
        manifest=json.loads((local/"manifest.json").read_text(encoding="utf-8"))
        self.pins=tuple(Pin(x["kind"],x["commit"],x["blob"]) for x in manifest["pins"])
        self.records=tuple(Record(pin.kind,pin.commit,(local/item["file"]).read_bytes())
                           for pin,item in zip(self.pins,manifest["pins"]))
        self.base=FixturePreview(manifest["task_id"],manifest["recipient"],manifest["repository"],
                                 self.pins,self.records)
        self.assertEqual(("ae1ba35b17c5a7c10b1da592da556fc709921c86",
                          "7dd0b87ece88b006b4da5b4b097bdbc88e05d0be",
                          "0aca70a595912c6b670b0491172e29c2a2a1e71f"),
                         tuple(p.commit for p in self.pins))
        self.assertEqual(("692ae9b548c6b0cb44bfc17c16571fedffb65ea8",
                          "87523dd7a0632907d61799465827c3f08825fa47",
                          "ebcf7380b19d0424ab413f2eb51020e92eba6dee"),
                         tuple(p.blob for p in self.pins))
        self.assertEqual(tuple(p.blob for p in self.pins),
                         tuple(git_blob(r.content) for r in self.records))
        self.case=0

    def variant(self, kind, value):
        """A separately pinned synthetic record, not a rewritten historic pin."""
        i=("receipt","result","terminal").index(kind)
        content=value if isinstance(value,bytes) else json.dumps(value).encode("utf-8")
        commit=("def"[i])*40
        record=Record(kind,commit,content)
        pins=list(self.pins)
        pins[i]=Pin(kind,commit,git_blob(content))
        records=list(self.records)
        records[i]=record
        return replace(self.base,pins=tuple(pins),records=tuple(records))

    def card(self, fixture, receipt, terminal, *, error=False):
        self.case+=1
        home=Path(self.temp.name)/("home-"+str(self.case))
        self.assertFalse(home.exists())
        self.op=Operator(home,fixture=True,recipient_preview=fixture)
        q=self.op.q
        # A nonempty isolated Queue with an actual fixture lease and budget;
        # reading declarations must not touch these unrelated operator states.
        q.register("P","C","http://127.0.0.1:12345/fixture/c",True)
        q.register("P","W","http://127.0.0.1:12345/fixture/w",True)
        q.set_turn_role("P","C","conductor")
        q.set_turn_role("P","W","executor")
        q.enable_turn_budget(1)
        q.ingest(event("fixture-one","C","W","fixture-turn"),REPO)
        q.ingest(event("fixture-two","W","C","fixture-next"),REPO)
        q.pause(False)
        self.assertIsNotNone(q.claim(fixture=True,event_id="fixture-one",
                                    available={"http://127.0.0.1:12345/fixture/w"}))
        self.assertEqual(home/"operator-queue.sqlite3",q.path)
        self.assertIsNone(self.op._runtime_thread)
        self.assertFalse(self.op._fixture_dispatch)
        self.assertEqual({"sources":[],"voice_files":{}},self.op.config)
        self.assertFalse(self.op.config_path.exists())
        self.assertEqual(1,q.turn_budget_status()["active"])
        before=Operator01.snapshot(self)
        with ExitStack() as stack:
            targets=("operator_panel.poll","operator_panel.subprocess.run",
                     "operator_panel.play_notices","agent_monitor.Monitor.tick",
                     "webbrowser.open","cc_shared_transport.SharedMV3Adapter.observe",
                     "cc_shared_transport.SharedMV3Adapter.deliver",
                     "cc_mv3_bridge.MV3CCBridge.dispatch_once")
            # No transport adapter is constructed; forbid every effect path
            # that the read-only projection must never use.
            mocks=[stack.enter_context(patch(target,side_effect=AssertionError(target)))
                   for target in targets]
            for method in ("ingest","claim","finish","reconcile","release_resources",
                           "confirm_turn_end","pause","reserve_manual_turn"):
                mocks.append(stack.enter_context(patch.object(q,method,side_effect=AssertionError(method))))
            mocks.append(stack.enter_context(patch.object(self.op,"poll_all",side_effect=AssertionError("poll"))))
            mocks.append(stack.enter_context(patch.object(self.op.dispatcher,"tick",side_effect=AssertionError("tick"))))
            page=self.op.render()
            self.assertEqual(page,self.op.render())
            for mocked in mocks:
                mocked.assert_not_called()
        self.assertEqual(before,Operator01.snapshot(self))
        self.assertEqual(1,page.count('<section id="recipient-preview">'))
        card=page.split('<section id="recipient-preview">',1)[1].split('</section>',1)[0]
        self.assertIn("Deklaracja odbiorcy (dane testowe)",card)
        self.assertIn("Odrębne od deklaracji operatora",card)
        self.assertIn("nie jest to dowód dostawy, gotowości ani końca tury",card)
        self.assertIn("Odbiór: <strong>"+receipt+"</strong>",card)
        self.assertIn("Stan końcowy: <strong>"+terminal+"</strong>",card)
        self.assertEqual(error,"Błąd danych:" in card)
        self.assertNotIn("<form",card)
        self.assertNotIn("<button",card)
        self.assertNotRegex(card,r"\b(?:READY|DELIVERED|VERIFIED)\b")
        self.assertIn("Deklaracja operatora: sprawdziłem wynik ręcznej czynności",page)
        return card

    def test_a1_receipt_only(self):
        card=self.card(replace(self.base,records=self.records[:1]),"ODEBRANE","UNKNOWN")
        self.assertEqual(1,card.count("<strong>ODEBRANE</strong>"))
        self.assertNotIn("Przypięty commit wyniku",card)
        # Constructor-only injection, absent in the normal and uninjected fixture panel.
        home=Path(self.temp.name)/"ordinary"
        with self.assertRaises(ValueError):
            Operator(home,recipient_preview=self.base)
        self.assertFalse(home.exists())
        self.assertNotIn('id="recipient-preview"',Operator(home,fixture=True).render())
        self.assertNotIn('id="recipient-preview"',Operator(Path(self.temp.name)/"ordinary-manual").render())
        with self.assertRaises(ValueError):
            Operator(home,fixture=True,recipient_preview=self.base)

    def test_a2_missing_receipt(self):
        self.card(replace(self.base,records=()),"UNKNOWN","UNKNOWN")
        self.card(replace(self.base,records=self.records[2:]),"UNKNOWN","UNKNOWN",error=True)
        self.card(replace(self.base,records=self.records[1:]),"UNKNOWN","UNKNOWN",error=True)

    def test_a3_duplicate(self):
        receipt,result,terminal=self.records
        card=self.card(replace(self.base,records=(receipt,receipt,result,terminal,terminal)),
                       "ODEBRANE","GOTOWE")
        self.assertEqual(1,card.count("<strong>ODEBRANE</strong>"))
        self.assertEqual(1,card.count("<strong>GOTOWE</strong>"))
        self.assertEqual(1,card.count("Przypięty commit wyniku"))
        conflicting=replace(receipt,content=b"{}")
        self.card(replace(self.base,records=(receipt,conflicting,result,terminal)),
                  "UNKNOWN","UNKNOWN",error=True)
        card=self.card(replace(self.base,records=(receipt,result,terminal,replace(terminal,content=b"{}"))),
                       "ODEBRANE","UNKNOWN",error=True)
        self.assertNotIn("Przypięty commit wyniku",card)

    def test_a4_invalid_identity_format_pin_order(self):
        receipt,result,terminal=self.records
        good=json.loads(receipt.content)
        for value in ({**good,"task_id":"WRONG"}, {**good,"recipient":"WRONG"},
                      b'{"task_id":', b'{"status":"ODEBRANE","status":"ODEBRANE"}'):
            with self.subTest(value=value):
                v=self.variant("receipt",value)
                self.card(replace(v,records=v.records[:1]),"UNKNOWN","UNKNOWN",error=True)
        for bad in (replace(receipt,commit="0"*40),replace(receipt,content=b"{}")):
            self.card(replace(self.base,records=(bad,)),"UNKNOWN","UNKNOWN",error=True)
        wrong_terminal=self.variant("terminal",{**json.loads(terminal.content),"task_id":"WRONG"})
        self.card(wrong_terminal,"ODEBRANE","UNKNOWN",error=True)
        wrong_recipient=self.variant("terminal",{**json.loads(terminal.content),"recipient":"WRONG"})
        self.card(wrong_recipient,"ODEBRANE","UNKNOWN",error=True)
        self.card(replace(self.base,records=(receipt,result,replace(terminal,commit="0"*40))),
                  "ODEBRANE","UNKNOWN",error=True)
        self.card(replace(self.base,records=(receipt,terminal,result)),"ODEBRANE","UNKNOWN",error=True)
        self.card(replace(self.base,records=(result,receipt,terminal)),"ODEBRANE","UNKNOWN",error=True)
        self.card(replace(self.base,pins=(self.pins[1],self.pins[0],self.pins[2])),
                  "UNKNOWN","UNKNOWN",error=True)
        self.card(replace(self.base,repository="example/.."),"UNKNOWN","UNKNOWN",error=True)
        self.card(self.variant("terminal",b'{"status":'),"ODEBRANE","UNKNOWN",error=True)

    def test_a5_done_and_exact_result(self):
        receipt,result,terminal=self.records
        expected="https://github.com/"+self.base.repository+"/commit/"+result.commit
        card=self.card(self.base,"ODEBRANE","GOTOWE")
        self.assertIn('href="'+expected+'"',card)
        for link in ("https://example.invalid/commit/"+result.commit,
                     "https://github.com/"+self.base.repository+"/commit/"+"0"*40,
                     expected+"?redirect=other"):
            v=self.variant("terminal",{**json.loads(terminal.content),"result_commit":link})
            card=self.card(v,"ODEBRANE","UNKNOWN",error=True)
            self.assertNotIn("href=",card)
        self.card(replace(self.base,records=(receipt,terminal)),"ODEBRANE","UNKNOWN",error=True)
        self.card(replace(self.base,records=(receipt,replace(result,content=b"42\n"),terminal)),
                  "ODEBRANE","UNKNOWN",error=True)

    def test_a6_blocker(self):
        reason="Brak fikcyjnego wejścia <script>alert(1)</script>"
        data={"task_id":self.base.task_id,"status":"BLOKER","reason":reason}
        v=self.variant("terminal",data)
        card=self.card(replace(v,records=(v.records[0],v.records[2])),"ODEBRANE","BLOKER")
        self.assertIn("Brak fikcyjnego wejścia &lt;script&gt;alert(1)&lt;/script&gt;",card)
        self.assertNotIn("<script>",card)
        self.assertNotIn("href=",card)
        for reason in ("","  ",None,"\ud800"):
            bad=self.variant("terminal",{**data,"reason":reason})
            self.card(replace(bad,records=(bad.records[0],bad.records[2])),
                      "ODEBRANE","UNKNOWN",error=True)

if __name__=="__main__":
    unittest.main()
