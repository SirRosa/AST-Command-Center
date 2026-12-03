"""Focused R1–R6, offline only."""
from dataclasses import replace
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from ready_fixture import Fixture, Report, Clock
from command_center import Queue
from agent_monitor import Target
import turn_budget as budget

REPO = "example/test"
ROUTE = "http://127.0.0.1:12345/fixture/w"


def event(eid, recipient="W", project="P", sender="C"):
    return {"schema_version":2,"event_id":eid,"project_id":project,
            "sender":sender,"recipient":recipient,"type":"TASK_ASSIGNED",
            "task_id":"task-"+eid,"correlation_id":"turn-"+eid,
            "created_at":"2026-12-03T00:00:00Z",
            "document":{"repository":REPO,"commit":"a"*40,"path":"tasks/fake.md"},
            "release_turn":False,"release_correlation_id":None,"requires_user":False}


class ReadyQueue01(unittest.TestCase):
    def make(self, *, cap=6, resource=False, full=False):
        f=Fixture()
        self.addCleanup(f.close)
        q=f.q
        q.register("P","C","http://127.0.0.1:12345/fixture/c",True)
        q.register("P","W",ROUTE,True)
        q.set_turn_role("P","C","conductor")
        q.set_turn_role("P","W","executor")
        if resource:
            q.require_resource("P","W","fixture-resource")
        if full:
            for a,role in (("X","executor"),("Y","executor"),("Z","executor"),("T","tester")):
                q.register("P",a,"http://127.0.0.1:12345/fixture/"+a.lower(),True)
                q.set_turn_role("P",a,role)
        q.enable_turn_budget(cap)
        q.ingest(event("prior"),REPO)
        q.ingest(event("next-one"),REPO)
        q.ingest(event("next-two"),REPO)
        q.pause(False)
        job=q.claim(fixture=True,available={ROUTE},event_id="prior")
        self.assertIsNotNone(job)
        with q.db() as c:
            self.assertTrue(budget.bind_fixture_claim(c,job,Target("P","W",ROUTE),"gen-one"))
        q.finish("prior",job["lease"],"SENT")  # seed fictional settled delivery
        if full:
            for agent in ("C","X","Y","Z","T"):
                q.reserve_manual_turn("P",agent,"other-"+agent,"other-turn-"+agent,operator_confirmed=True)
        with q.db() as c:
            prior=c.execute("SELECT * FROM events WHERE id='prior'").fetchone()
            r=Report("report-one","P","W","prior","task-prior","turn-prior",
                     prior["claim_seq"],"gen-one",ROUTE,"GOTOWE",True)
        return f,r

    def rows(self,f):
        with f.q.db() as c:
            c.execute("PRAGMA query_only=ON")
            return {table:[tuple(row) for row in c.execute("SELECT * FROM "+table+" ORDER BY rowid")]
                    for table in ("events","agents","log","settings","project_pauses",
                                  "resource_requirements","resource_locks","cc_turn_roles",
                                  "cc_turn_reservations","notices")}

    def state(self,f,eid):
        with f.q.db() as c:
            return dict(c.execute("SELECT * FROM events WHERE id=?",(eid,)).fetchone())

    def report(self,f):
        with f.q.db() as c:
            return dict(c.execute("SELECT * FROM fixture_ready_reports WHERE id='report-one'").fetchone())

    def assert_queued(self,f):
        for eid in ("next-one","next-two"):
            row=self.state(f,eid)
            self.assertEqual("QUEUED",row["state"])
            self.assertIsNone(row["lease"])

    def test_r1_exact_delay_working(self):
        f,r=self.make()
        before=self.rows(f)
        self.assertEqual("WAIT",f.tick(r))
        self.assertEqual(0,self.report(f)["t0"])
        f.clock.advance(14999)
        self.assertEqual("WAIT",f.tick(r))
        self.assertEqual(before,self.rows(f))
        self.assert_queued(f)
        self.assertEqual([],f.recorder.attempts)
        with patch.object(f.q,"confirm_turn_end",side_effect=AssertionError("end confirmation")) as end, \
             patch("turn_budget.confirm_end",side_effect=AssertionError("end confirmation")) as independent:
            f.clock.advance(1)
            self.assertEqual("QUALIFIED",f.tick(r))
            end.assert_not_called()
            independent.assert_not_called()
        self.assertEqual([("report-one","next-one","QUALIFIED")],f.recorder.attempts)
        self.assertEqual("DISPATCHING",self.state(f,"next-one")["state"])
        self.assertIsNotNone(self.state(f,"next-one")["lease"])
        self.assertEqual("QUEUED",self.state(f,"next-two")["state"])
        self.assertEqual("DELIVERED",self.state(f,"prior")["state"])
        # An earlier waiting event subject to retry is not eligible.
        f,r=self.make()
        with f.q.db() as c:
            c.execute("UPDATE events SET retry_after=? WHERE id='next-one'",(f.clock.wall()+60,))
        f.tick(r)
        f.clock.advance(15000)
        self.assertEqual("QUALIFIED",f.tick(r))
        self.assertEqual([("report-one","next-two","QUALIFIED")],f.recorder.attempts)
        self.assertEqual("QUEUED",self.state(f,"next-one")["state"])

    def test_r2_idempotence_race_reopen(self):
        f,r=self.make()
        f.clock.advance(600)
        f.tick(r)
        f.clock.advance(1000)
        f.tick(r)
        self.assertEqual(600,self.report(f)["t0"])
        f.reopen()
        f.clock.advance(13999)
        self.assertEqual("WAIT",f.tick(r))
        f.clock.advance(1)
        barrier=threading.Barrier(2)
        def run():
            barrier.wait(timeout=5)
            return f.tick(r)
        with ThreadPoolExecutor(max_workers=2) as ex:
            futures=[ex.submit(run) for _ in range(2)]
            self.assertCountEqual(["QUALIFIED","ALREADY_QUALIFIED"],
                                  [future.result(timeout=10) for future in futures])
        f.reopen()
        f.clock.advance(1000)
        f.tick(r)
        f.tick(replace(r,report_id="report-new"))
        self.assertEqual(600,self.report(f)["t0"])
        self.assertEqual(1,len(f.recorder.attempts))
        self.assertEqual("QUEUED",self.state(f,"next-two")["state"])
        # Uncertain clock domain or backwards controlled time fails closed.
        for domain in (True,False):
            other,rep=self.make()
            other.clock.advance(100)
            other.tick(rep)
            if domain:
                other.clock=Clock()
                other.clock.advance(20000)
            else:
                other.clock.ms=0
            self.assertEqual("CLOCK_UNKNOWN",other.tick(rep))
            other.clock.advance(20000)
            self.assertEqual("CLOCK_UNKNOWN",other.tick(rep))
            self.assert_queued(other)

    def test_r3_identity_and_conflict(self):
        for fields in ({"project":"Q"},{"recipient":"C"},{"previous_event":"old"},
                       {"task":"wrong"},{"correlation":"wrong"},{"claim_seq":9999},
                       {"generation":"gen-two"},{"route":"http://127.0.0.1:12345/fixture/other"}):
            with self.subTest(fields=fields):
                f,r=self.make()
                before=self.rows(f)
                bad=replace(r,**fields)
                f.tick(bad)
                f.clock.advance(15000)
                f.tick(bad)
                self.assertEqual([],f.recorder.attempts)
                self.assertEqual(before,self.rows(f))
                self.assert_queued(f)
        f,r=self.make()
        f.tick(r)
        f.tick(replace(r,task="conflict"))
        f.clock.advance(15000)
        self.assertEqual("CONFLICT",f.tick(r))
        self.assert_queued(f)
        self.assertEqual([],f.recorder.attempts)
        f,r=self.make()
        f.tick(r)
        f.tick(replace(r,ready=1))
        f.clock.advance(15000)
        self.assertEqual("CONFLICT",f.tick(r))
        self.assert_queued(f)
        f,r=self.make()
        f.tick(r)
        with f.q.db() as c:
            c.execute("UPDATE agents SET url=? WHERE project='P' AND id='W'",
                      ("http://127.0.0.1:12345/fixture/replaced",))
        f.clock.advance(15000)
        self.assertEqual("INVALID",f.tick(r))
        self.assert_queued(f)
        # Exact report detected only after another assignment is current.
        f,r=self.make()
        with f.q.db() as c:
            c.execute("UPDATE cc_turn_reservations SET fixture_generation='new-gen' WHERE event_id='prior'")
        f.clock.advance(15000)
        self.assertEqual("INVALID",f.tick(r))
        self.assert_queued(f)

    def test_r4_no_explicit_ready(self):
        for fields in (None,{"status":"ODEBRANE"},{"status":"BLOKER"},
                       {"ready":False},{"ready":1},{"status":"UNKNOWN"},
                       {"report_id":""}):
            f,r=self.make()
            before=self.rows(f)
            candidate=None if fields is None else replace(r,**fields)
            f.tick(candidate)
            f.clock.advance(15000)
            f.tick(candidate)
            self.assert_queued(f)
            self.assertEqual(before,self.rows(f))
            self.assertEqual([],f.recorder.attempts)

    def test_r5_gates_refusal_uncertainty(self):
        for gate in ("unavailable","denied","pause","project","service","resource",
                     "delivery-cap","no-slot","over-capacity","in-flight","retry"):
            with self.subTest(gate=gate):
                f,r=self.make(resource=gate=="resource",full=gate=="over-capacity")
                f.tick(r)
                f.clock.advance(15000)
                kwargs={}
                if gate=="unavailable": kwargs["available"]=False
                elif gate=="denied": kwargs["allowed"]=False
                elif gate=="pause": f.q.pause(True)
                elif gate=="project": f.q.pause_project("P",True)
                elif gate=="service": f.q.record_service_limit()
                elif gate=="delivery-cap": kwargs["max_deliveries"]=1
                elif gate=="retry":
                    with f.q.db() as c:
                        c.execute("UPDATE events SET retry_after=? WHERE state='QUEUED'",(f.clock.wall()+60,))
                elif gate=="no-slot":
                    # Synthetic inconsistent loss of the exact prior slot.
                    with f.q.db() as c:
                        c.execute("DELETE FROM cc_turn_reservations WHERE event_id='prior'")
                elif gate=="over-capacity":
                    # A corrupted/unknown capacity snapshot cannot admit a transfer.
                    with f.q.db() as c:
                        c.execute("UPDATE settings SET value='5' WHERE key='turn_budget_cap'")
                elif gate=="resource":
                    # Validly reserve a different fictional resource owner.
                    # Its lock blocks W's later requirement.
                    f.q.reserve_manual_turn("P","C","other","other-turn",operator_confirmed=True)
                    with f.q.db() as c:
                        c.execute("DELETE FROM resource_requirements WHERE project='P' AND agent='W'")
                        c.execute("INSERT INTO resource_requirements VALUES('P','W','other-resource')")
                        c.execute("INSERT INTO resource_locks VALUES('other-resource','P','C','other-turn')")
                elif gate=="in-flight":
                    f.q.ingest(event("other","C",sender="W"),REPO)
                    self.assertIsNotNone(f.q.claim(fixture=True,available={"http://127.0.0.1:12345/fixture/c"}))
                before=self.rows(f)
                f.tick(r,**kwargs)
                self.assertEqual(before,self.rows(f))
                self.assert_queued(f)
                self.assertEqual([],f.recorder.attempts)
                if gate=="denied":
                    self.assertEqual("ALREADY_DENIED",f.tick(r))
                    self.assert_queued(f)
                    self.assertEqual([],f.recorder.attempts)
        for outcome in ("REFUSED","UNCERTAIN"):
            f,r=self.make()
            f.tick(r)
            f.clock.advance(15000)
            f.recorder.outcome=outcome
            before=self.rows(f)
            self.assertEqual(outcome,f.tick(r))
            if outcome=="REFUSED":
                self.assertEqual(before,self.rows(f))
                self.assert_queued(f)
            else:
                self.assertEqual("UNCERTAIN",self.state(f,"next-one")["state"])
                self.assertTrue(f.q.state()["paused"])
                self.assertEqual(1,f.q.turn_budget_status()["active"])
            f.recorder.outcome="QUALIFIED"
            f.reopen()
            f.clock.advance(15000)
            f.tick(r)
            self.assertEqual(1,len(f.recorder.attempts))
            self.assertEqual("QUEUED",self.state(f,"next-two")["state"])

    def test_r6_atomic_accounting_isolation(self):
        f,r=self.make(full=True,resource=True)
        self.assertEqual(6,f.q.turn_budget_status()["active"])
        self.assertEqual({"conductor":1,"executor":4,"tester":1},f.q.turn_budget_status()["roles"])
        f.q.ingest(event("foreign-queued","C",sender="W"),REPO)
        foreign=self.state(f,"foreign-queued")
        old_prior=self.state(f,"prior")
        with f.q.db() as c:
            old_slot=budget.active(c,"P","W")["id"]
        before=self.rows(f)
        self.assertFalse(hasattr(Queue,"tick"))
        # Normal claim cannot transfer an occupied slot; no new runtime seam.
        self.assertIsNone(f.q.claim(fixture=True,available={ROUTE},event_id="next-one"))
        self.assertEqual(before,self.rows(f))
        f.tick(r)
        f.clock.advance(15000)
        with patch("turn_budget.confirm_end",side_effect=AssertionError("end")) as end, \
             patch("agent_monitor.Monitor.tick",side_effect=AssertionError("adapter")) as monitor, \
             patch("command_center.poll",side_effect=AssertionError("poll")) as poll:
            self.assertEqual("QUALIFIED",f.tick(r))
            for mock in (end,monitor,poll):
                mock.assert_not_called()
        with f.q.db() as c:
            self.assertTrue(budget.consistent(c))
            self.assertTrue(budget.within(c))
            self.assertEqual(6,budget.status(c)["active"])
            active=budget.active(c,"P","W")
            self.assertEqual("next-one",active["event_id"])
            self.assertEqual(old_slot,active["id"])
            self.assertEqual(c.execute("SELECT reservation_id FROM fixture_ready_reports WHERE id='report-one'").fetchone()[0],active["id"])
            self.assertEqual("turn-next-one",c.execute("SELECT correlation FROM resource_locks WHERE resource='fixture-resource'").fetchone()[0])
            self.assertFalse(c.execute("SELECT 1 FROM log WHERE action LIKE '%end-confirmed%'").fetchone())
            self.assertEqual(1,c.execute("SELECT COUNT(*) FROM log WHERE action='fixture-ready-qualified'").fetchone()[0])
        after=self.rows(f)
        self.assertEqual([x for x in before["cc_turn_reservations"] if x[2]!="W"],
                         [x for x in after["cc_turn_reservations"] if x[2]!="W"])
        self.assertEqual([x for x in before["agents"] if x[1]!="W"],
                         [x for x in after["agents"] if x[1]!="W"])
        self.assertEqual("QUEUED",self.state(f,"next-two")["state"])
        self.assertEqual(1,len(f.recorder.attempts))
        self.assertEqual(old_prior,self.state(f,"prior"))
        self.assertEqual(foreign,self.state(f,"foreign-queued"))
        self.assertEqual(f._path,f.q.path)
        self.assertTrue(f._path.parent.name.startswith("cc-ready-queue-01-"))
        with self.assertRaises(TypeError):
            Fixture(f.q.path)
        # Another fictional Queue cannot be substituted; no DB open occurs.
        other,_=self.make()
        f.q=other.q
        with patch.object(f.q,"db",side_effect=AssertionError("foreign DB access")) as db:
            self.assertEqual("ISOLATION",f.tick(r))
            db.assert_not_called()


if __name__=="__main__":
    unittest.main()
