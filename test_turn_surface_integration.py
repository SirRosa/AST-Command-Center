"""DEC-010 cross-component verification of controlled fixture turn binding.
Disposable Git/SQLite, real scoped CLI and panel/monitor API only.
No real browser action, actual chat, credential or audible notification.
"""
import time
import unittest

import agent_control as ac
import command_center as cc
import cc_requests as cr
import generation_ingress as gi
import generation_turns as gt
import test_generation_turns as turns
import test_generation_ingress as ingress
from agent_monitor import Monitor, QueueResumeHooks, Observation, Target
from test_agent_monitor import Fixture
from operator_panel import Operator


class TurnSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.f=turns.TurnTests("test_exact_claim_and_early_release_then_sent")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.q=self.f.q
        self.op=Operator(self.f.home,fixture=True)
        self.adapter=Fixture(time.monotonic)
        self.monitor=Monitor(self.q,self.adapter,fixture=True,
                             resume_hooks=QueueResumeHooks(lambda obs:True))

    def test_explicit_turn_only_panel_monitor_restart_and_other_project(self):
        x=self.f
        x.init_turns()
        e,ref=x.event("task")
        self.assertEqual(x.send(ref)[1]["result"],"ACCEPTED")
        self.q.pause(False)
        before=x.rows()
        self.assertEqual(Monitor(self.q,self.adapter).tick().status,"MANUAL_ONLY")
        self.assertEqual(self.monitor.tick().status,"WAITING")
        self.assertEqual(self.adapter.sends,[])
        with self.assertRaises(ValueError):
            self.op.action(dict(action="claim",event="task",ready="yes"))
        self.assertNotIn('id="message"',self.op.render())
        self.assertEqual(x.rows(),before)
        self.assertEqual(self.q.state()["targets"],[])
        self.assertEqual(self.q.pending_notices(True),[])
        with self.assertRaises(ValueError):
            gt.claim_fixture(self.q,"task",turns.OLD)
        with self.assertRaises(ValueError):
            gt.claim_fixture(self.q,"task",ingress.LIVE,operator_confirmed=True)
        j=x.claim()
        self.assertIsNotNone(j)
        self.assertEqual(x.states(),("DISPATCHING","DISPATCHING",1))
        # Ordinary finish cannot settle the explicitly reserved attempt.
        with self.assertRaises(ValueError):
            self.op.action(dict(action="finish",event="task",lease=j["lease"],
                                checked="yes",outcome="SENT"))
        self.assertEqual(x.states(),("DISPATCHING","DISPATCHING",1))
        self.assertEqual(self.monitor.tick().status,"WAITING")
        self.assertEqual(self.adapter.sends,[])
        rel,res=x.release(j)
        self.assertEqual(res[1]["result"],"ACCEPTED")
        self.assertEqual(x.states(),("DISPATCHING","DISPATCHING",1))
        self.op.poll_all()
        self.assertEqual(self.op.poll_status[turns.P]["duplicates"],2)
        self.assertEqual(len(x.receipts()),2)
        self.q=x.q=cc.Queue(self.q.path)
        self.op=Operator(x.home,fixture=True)
        self.q.recover()
        self.assertEqual(x.states(),("UNCERTAIN","UNCERTAIN",1))
        self.assertEqual(x.attempt()["attempt"],j["fixture_attempt"])
        self.assertEqual(x.attempt()["release_id"],"rel")
        self.assertTrue(self.q.state()["paused"])
        for outcome in ("SENT","NOT_SENT"):
            with self.assertRaises(ValueError):
                self.op.action(dict(action="reconcile",event="task",
                                    checked="yes",outcome=outcome))
        with self.assertRaises(ValueError):
            x.reconcile(j,"NOT_SENT")
        _,next_ref=x.event("next",corr="next-turn")
        self.assertEqual(x.send(next_ref)[1]["result"],"ACCEPTED")
        self.q.pause(False)
        self.assertIsNone(x.claim("next"))
        self.assertEqual(self.q.pending_notices(True),[])
        self.assertEqual(self.q.resume_targets(),[])
        obs=Observation(Target(turns.P,turns.W,turns.OLD),"READY",
                        time.monotonic(),"fixture-document",True,True,True,True)
        self.assertIsNone(self.q.promote_resume(obs,lifecycle_clear=True))
        # UNCERTAIN blocks managed project, not independent legacy work.
        a="http://127.0.0.1:8765/fixture/other-a"
        b="http://127.0.0.1:8765/fixture/other-b"
        self.q.register("OTHER","A",a,True)
        self.q.register("OTHER","B",b,True)
        other=dict(e,project_id="OTHER",event_id="other",sender="A",recipient="B",
                   correlation_id="other-turn")
        self.assertTrue(self.q.ingest(other,turns.REPO))
        monitor=Monitor(self.q,self.adapter,fixture=True,
                        resume_hooks=QueueResumeHooks(lambda obs:True))
        self.assertEqual(monitor.tick().status,"DELIVERED")
        self.assertEqual(self.adapter.sends,["other"])
        self.assertEqual(x.states(),("UNCERTAIN","UNCERTAIN",1))
        self.q.pause(True)
        x.reconcile(j,"SENT")
        self.assertEqual(x.states(),("IDLE","DELIVERED",0))
        self.assertEqual(x.attempt()["phase"],"RELEASED")
        self.assertEqual(x.send(rel,j["fixture_attempt"])[1]["result"],"DUPLICATE")
        x.reject(x.send(rel,"0"*48))
        self.assertEqual(len(x.receipts()),3)
        self.assertIsNone(x.claim())

    def test_revocation_after_early_release_exact_settlement_only(self):
        x=self.f
        j=x.start()
        rel,res=x.release(j)
        self.assertEqual(res[1]["result"],"ACCEPTED")
        before=x.attempt()
        closed=gi.revoke_grant(self.q,x.grant,operator_confirmed=True)
        self.assertEqual((closed["gate"],closed["epoch"]),("CLOSED",2))
        x.reject(x.send(rel,j["fixture_attempt"]))
        self.assertEqual(x.attempt(),before)
        self.assertTrue(self.q.state()["paused"])
        with self.assertRaises(ValueError):
            gi.open_fixture(self.q,turns.P,operator_confirmed=True)
        with self.assertRaises(ValueError):
            self.op.action(dict(action="finish",event="task",lease=j["lease"],
                                checked="yes",outcome="SENT"))
        x.finish(j,"NOT_SENT")
        self.assertEqual(x.states(),("UNCERTAIN","UNCERTAIN",1))
        with self.assertRaises(ValueError):
            x.reconcile(j,"NOT_SENT")
        x.reconcile(j,"SENT")
        self.assertEqual(x.states(),("IDLE","DELIVERED",0))
        self.assertEqual(x.attempt()["phase"],"RELEASED")
        x.reject(x.send(rel,j["fixture_attempt"]))
        with self.q.db() as c:
            p=gi.project_row(c,turns.P)
            self.assertEqual((p["mode"],p["gate"],p["epoch"]),(gt.MODE,0,2))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM gt_attempts").fetchone()[0],1)
        self.assertEqual(len(x.receipts()),2)
        self.assertEqual(self.q.pending_notices(True),[])

    def test_revocation_before_release_does_not_invent_release_or_unlock(self):
        x=self.f
        j=x.start()
        gi.close_fixture(self.q,turns.P,operator_confirmed=True)
        rel,res=x.release(j)
        x.reject(res)
        x.finish(j,"SENT")
        self.assertEqual(x.states(),("WORKING","DELIVERED",1))
        self.assertEqual(x.attempt()["phase"],"WORKING")
        self.assertIsNone(x.attempt()["release_id"])
        self.q=x.q=cc.Queue(self.q.path)
        self.q.recover()
        self.assertEqual(x.states(),("WORKING","DELIVERED",1))
        with self.assertRaises(ValueError):
            gi.open_fixture(self.q,turns.P,operator_confirmed=True)
        with self.assertRaises(ValueError):
            x.reconcile(j,"NOT_SENT")
        x.reject(x.send(rel,j["fixture_attempt"]))
        self.assertEqual(len(x.receipts()),1)
        with self.q.db() as c:
            self.assertEqual(gi.project_row(c,turns.P)["gate"],0)
        self.assertEqual(self.q.pending_notices(True),[])


class AdmissionOnlyModeTests(unittest.TestCase):
    def test_explicit_attempt_does_not_upgrade_admission_only_or_legacy(self):
        x=ingress.IngressTests("test_scoped_exact_admission_receipt_and_dedup")
        self.addCleanup(x.doCleanups)
        x.setUp()
        x.enable()
        e,ref=x.event()
        self.assertEqual(x.send(ref)[1]["result"],"ACCEPTED")
        x.q.pause(False)
        self.assertIsNone(gt.claim_fixture(x.q,"report",ingress.C,operator_confirmed=True))
        self.assertIsNone(x.q.claim(True))
        with self.assertRaises(ValueError):
            gt.enable_fixture(x.q,ingress.P,operator_confirmed=True)
        with x.q.db() as c:
            self.assertEqual(gi.project_row(c,ingress.P)["mode"],gi.MODE)
            self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE name='gt_attempts'").fetchone())
        a="http://127.0.0.1:8765/fixture/other-a"
        b="http://127.0.0.1:8765/fixture/other-b"
        x.q.register("OTHER","A",a,True)
        x.q.register("OTHER","B",b,True)
        other=dict(e,project_id="OTHER",event_id="other",sender="A",recipient="B",
                   correlation_id="other-turn",type="TASK_ASSIGNED")
        self.assertTrue(x.q.ingest(other,ingress.REPO))
        self.assertIsNone(gt.claim_fixture(x.q,"other",b,operator_confirmed=True))
        j=x.q.claim(True,available={b},event_id="other")
        self.assertIsNotNone(j)
        self.assertNotIn("fixture_attempt",j)
        with self.assertRaises(ValueError):
            gt.finish_fixture(x.q,"other",j["lease"],"0"*48,"SENT",operator_confirmed=True)
        x.q.finish("other",j["lease"],"SENT")
        self.assertEqual(len(x.receipts()),1)


if __name__=="__main__":
    unittest.main(verbosity=2)
