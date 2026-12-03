"""DEC-008 four focused groups only, no server or network."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import threading
import unittest
from unittest.mock import patch

from initial_fixture import InitialFixture, InitialReport
from ready_fixture import Clock, Report
from test_ready_fixture import event, REPO, ROUTE, ReadyQueue01
from command_center import Queue
import turn_budget as budget


class InitialReady01(unittest.TestCase):
    rows=ReadyQueue01.rows
    state=ReadyQueue01.state

    def make(self,*,cap=6,full=False,role="executor",resource=False):
        f=InitialFixture()
        self.addCleanup(f.close)
        q=f.q
        q.register("P","C","http://127.0.0.1:12345/fixture/c",True)
        q.register("P","W",ROUTE,True)
        q.set_turn_role("P","C","conductor")
        q.set_turn_role("P","W",role)
        if resource:
            q.require_resource("P","W","fixture-resource")
        if full:
            for a,r in (("X","executor"),("Y","executor"),("Z","executor"),
                        ("V","executor"),("T","tester")):
                q.register("P",a,"http://127.0.0.1:12345/fixture/"+a.lower(),True)
                q.set_turn_role("P",a,r)
        q.enable_turn_budget(cap)
        q.ingest(event("first"),REPO)
        q.ingest(event("second"),REPO)
        q.pause(False)
        self.assertTrue(f.bind_initial("P","W",ROUTE,"epoch-one"))
        if full:
            for a in ("C","X","Y","Z","V","T"):
                q.reserve_manual_turn("P",a,"other-"+a,"turn-other-"+a,operator_confirmed=True)
        return f,InitialReport("initial-one","P","W",ROUTE,"epoch-one",True)

    def setUp(self):
        # Tripwires for the entire test case, including setup.
        for target in ("command_center.poll","agent_monitor.Monitor.tick",
                       "cc_shared_transport.SharedMV3Adapter.observe",
                       "cc_shared_transport.SharedMV3Adapter.deliver",
                       "cc_mv3_bridge.MV3CCBridge.dispatch_once",
                       "webbrowser.open","socket.create_connection",
                       "turn_budget.confirm_end"):
            guard=patch(target,side_effect=AssertionError(target))
            mock=guard.start()
            self.addCleanup(guard.stop)
            self.addCleanup(mock.assert_not_called)

    def epoch(self,f):
        with f.q.db() as c:
            return dict(c.execute("""SELECT * FROM fixture_initial_epochs
                WHERE project='P' AND recipient='W' AND epoch='epoch-one'""").fetchone())

    def queued(self,f):
        for eid in ("first","second"):
            row=self.state(f,eid)
            self.assertEqual("QUEUED",row["state"])
            self.assertIsNone(row["lease"])

    def test_i1_initial_delay_and_slot(self):
        f,r=self.make(resource=True)
        before=self.rows(f)
        self.assertEqual("INVALID",f.tick_initial(None))
        self.queued(f)
        self.assertEqual(0,f.q.turn_budget_status()["active"])
        f.clock.advance(500)
        self.assertEqual("WAIT",f.tick_initial(r))
        self.assertEqual(500,self.epoch(f)["t0"])
        f.clock.advance(14999)
        self.assertEqual("WAIT",f.tick_initial(r))
        self.assertEqual(before,self.rows(f))
        self.assertEqual([],f.recorder.attempts)
        f.clock.advance(1)
        self.assertEqual("QUALIFIED",f.tick_initial(r))
        self.assertEqual([("initial-one","first","QUALIFIED")],f.recorder.attempts)
        self.assertEqual("DISPATCHING",self.state(f,"first")["state"])
        self.assertIsNotNone(self.state(f,"first")["lease"])
        self.assertEqual("QUEUED",self.state(f,"second")["state"])
        with f.q.db() as c:
            slot=budget.active(c,"P","W")
            self.assertEqual("first",slot["event_id"])
            self.assertEqual("epoch-one",slot["fixture_generation"])
            self.assertEqual(slot["id"],c.execute("SELECT reservation_id FROM fixture_initial_epochs").fetchone()[0])
            self.assertEqual("turn-first",c.execute("SELECT correlation FROM resource_locks").fetchone()[0])
            self.assertTrue(budget.consistent(c))
            self.assertTrue(budget.within(c))
        self.assertEqual(1,f.q.turn_budget_status()["active"])
        # Exact existing order skips a retry-blocked first task.
        f,r=self.make()
        with f.q.db() as c:
            c.execute("UPDATE events SET retry_after=9999999999 WHERE id='first'")
        f.tick_initial(r)
        f.clock.advance(15000)
        self.assertEqual("QUALIFIED",f.tick_initial(r))
        self.assertEqual("QUEUED",self.state(f,"first")["state"])
        self.assertEqual("DISPATCHING",self.state(f,"second")["state"])

    def test_i2_replay_epoch_race_reopen(self):
        f,r=self.make()
        alias=replace(r,report_id="initial-two")
        f.clock.advance(100)
        self.assertEqual("WAIT",f.tick_initial(r))
        f.clock.advance(1000)
        self.assertEqual("WAIT",f.tick_initial(alias))
        f.reopen()
        f.clock.advance(13999)
        self.assertEqual("WAIT",f.tick_initial(r))
        self.assertEqual(100,self.epoch(f)["t0"])
        f.clock.advance(1)
        barrier=threading.Barrier(2)
        def run(report):
            barrier.wait(timeout=5)
            return f.tick_initial(report)
        with ThreadPoolExecutor(max_workers=2) as ex:
            futures=[ex.submit(run,x) for x in (r,alias)]
            self.assertCountEqual(["QUALIFIED","ALREADY_QUALIFIED"],
                                  [x.result(timeout=10) for x in futures])
        f.reopen()
        for x in (r,alias,replace(r,report_id="initial-three")):
            self.assertEqual("ALREADY_QUALIFIED",f.tick_initial(x))
        self.assertEqual(100,self.epoch(f)["t0"])
        self.assertEqual(1,len(f.recorder.attempts))
        self.assertEqual(1,f.q.turn_budget_status()["active"])
        self.assertEqual("QUEUED",self.state(f,"second")["state"])
        for change in ("backwards","domain"):
            f,r=self.make()
            f.clock.advance(100)
            f.tick_initial(r)
            if change=="backwards":
                f.clock.ms=0
            else:
                f.clock=Clock()
                f.clock.advance(20000)
            self.assertEqual("CLOCK_UNKNOWN",f.tick_initial(r))
            f.clock.advance(15000)
            self.assertEqual("CLOCK_UNKNOWN",f.tick_initial(r))
            self.queued(f)

    def test_i3_identity_epoch_and_not_first(self):
        for fields in ({"ready":False},{"ready":1},{"recipient":"C"},{"project":"Q"},
                       {"route":"http://127.0.0.1:12345/fixture/other"},
                       {"epoch":"unknown"},{"report_id":""}):
            f,r=self.make()
            before=self.rows(f)
            self.assertEqual("INVALID",f.tick_initial(replace(r,**fields)))
            f.clock.advance(15000)
            f.tick_initial(replace(r,**fields))
            self.queued(f)
            self.assertEqual(before,self.rows(f))
            self.assertEqual([],f.recorder.attempts)
        f,r=self.make()
        f.tick_initial(r)
        self.assertEqual("CONFLICT",f.tick_initial(replace(r,ready=False)))
        f.clock.advance(15000)
        self.assertEqual("ALREADY_CONFLICT",f.tick_initial(r))
        self.queued(f)
        f,r=self.make()
        self.assertEqual("INVALID",f.tick_initial(Report(
            r.report_id,"P","W","old","task-old","turn-old",1,"epoch-one",ROUTE,"GOTOWE",True)))
        f.tick_initial(r)
        self.assertTrue(f.bind_initial("P","W",ROUTE,"epoch-two"))
        self.assertFalse(f.bind_initial("P","W",ROUTE,"epoch-one"))
        f.clock.advance(15000)
        self.assertEqual("INVALID",f.tick_initial(r))
        newer=replace(r,report_id="fresh",epoch="epoch-two")
        self.assertEqual("WAIT",f.tick_initial(newer))
        self.queued(f)
        f,r=self.make()
        f.tick_initial(r)
        with f.q.db() as c:
            c.execute("UPDATE agents SET url=? WHERE project='P' AND id='W'",
                      ("http://127.0.0.1:12345/fixture/replaced",))
        f.clock.advance(15000)
        self.assertEqual("INVALID",f.tick_initial(r))
        self.queued(f)
        # Ordinary prior claim, even positively NOT_SENT and now IDLE,
        # is still prior assignment history. Never treat it as first.
        for finish in ("SENT","NOT_SENT",None):
            f,r=self.make()
            f.tick_initial(r)
            job=f.q.claim(fixture=True,available={ROUTE},event_id="first")
            self.assertIsNotNone(job)
            if finish:
                f.q.finish("first",job["lease"],finish)
            before=self.rows(f)
            f.clock.advance(15000)
            self.assertEqual("INVALID",f.tick_initial(r))
            self.assertEqual(before,self.rows(f))
            self.assertEqual([],f.recorder.attempts)
            self.assertFalse(f.bind_initial("P","W",ROUTE,"epoch-two"))
        f,r=self.make()
        f.q.reserve_manual_turn("P","W","manual","manual-turn",operator_confirmed=True)
        before=self.rows(f)
        f.tick_initial(r)
        f.clock.advance(15000)
        f.tick_initial(r)
        self.assertEqual(before,self.rows(f))
        self.queued(f)

    def test_i4_gates_no_retry_isolation(self):
        for gate in ("full","role","global-cap","denied","unavailable","pause","project",
                     "service","delivery-cap","resource","in-flight"):
            with self.subTest(gate=gate):
                f,r=self.make(full=gate=="full",role="conductor" if gate=="role" else "executor",
                              cap=1 if gate=="global-cap" else 6,resource=gate=="resource")
                f.tick_initial(r)
                f.clock.advance(15000)
                kwargs={}
                if gate in ("role","global-cap"):
                    f.q.reserve_manual_turn("P","C","other","other-turn",operator_confirmed=True)
                elif gate=="denied": kwargs["allowed"]=False
                elif gate=="unavailable": kwargs["available"]=False
                elif gate=="pause": f.q.pause(True)
                elif gate=="project": f.q.pause_project("P",True)
                elif gate=="service": f.q.record_service_limit()
                elif gate=="delivery-cap":
                    f.q.ingest(event("other","C",sender="W"),REPO)
                    job=f.q.claim(fixture=True,available={"http://127.0.0.1:12345/fixture/c"})
                    f.q.finish("other",job["lease"],"SENT")
                    kwargs["max_deliveries"]=1
                elif gate=="resource":
                    f.q.reserve_manual_turn("P","C","other","other-turn",operator_confirmed=True)
                    with f.q.db() as c:
                        c.execute("INSERT INTO resource_locks VALUES('fixture-resource','P','C','other-turn')")
                elif gate=="in-flight":
                    f.q.ingest(event("other","C",sender="W"),REPO)
                    self.assertIsNotNone(f.q.claim(fixture=True,available={"http://127.0.0.1:12345/fixture/c"}))
                if gate=="full":
                    self.assertEqual(6,f.q.turn_budget_status()["active"])
                    self.assertEqual({"conductor":1,"executor":4,"tester":1},f.q.turn_budget_status()["roles"])
                before=self.rows(f)
                f.tick_initial(r,**kwargs)
                self.assertEqual(before,self.rows(f))
                self.queued(f)
                self.assertEqual([],f.recorder.attempts)
                if gate=="denied":
                    self.assertEqual("ALREADY_DENIED",f.tick_initial(replace(r,report_id="alias")))
                    self.queued(f)
        for outcome in ("REFUSED","UNCERTAIN"):
            f,r=self.make()
            f.tick_initial(r)
            f.clock.advance(15000)
            f.recorder.outcome=outcome
            before=self.rows(f)
            self.assertEqual(outcome,f.tick_initial(r))
            if outcome=="REFUSED":
                self.assertEqual(before,self.rows(f))
                self.queued(f)
            else:
                self.assertEqual("UNCERTAIN",self.state(f,"first")["state"])
                self.assertTrue(f.q.state()["paused"])
                self.assertEqual(1,f.q.turn_budget_status()["active"])
            f.reopen()
            f.clock.advance(15000)
            f.recorder.outcome="QUALIFIED"
            self.assertEqual("ALREADY_"+outcome,f.tick_initial(replace(r,report_id="alias")))
            self.assertEqual(1,len(f.recorder.attempts))
            self.assertEqual("QUEUED",self.state(f,"second")["state"])
        f,r=self.make()
        self.assertEqual(f.q.path,f._path)
        self.assertFalse(hasattr(Queue,"tick_initial"))
        other,_=self.make()
        f.q=other.q
        with patch.object(f.q,"db",side_effect=AssertionError("foreign DB")) as db:
            self.assertEqual("ISOLATION",f.tick_initial(r))
            db.assert_not_called()


if __name__=="__main__":
    # Explicit class, so importing the accepted R helper cannot run R1-R6.
    unittest.main(defaultTest="InitialReady01")
