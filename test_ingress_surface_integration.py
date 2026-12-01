"""DEC-009 cross-component fence verification. Disposable Git/SQLite only.
No real browser, credential, conversation, host or audible notice.
"""
import json
import time
import unittest
from unittest.mock import patch

import agent_control as ac
import command_center as cc
import cc_requests as cr
import generation_ingress as gi
import chat_lifecycle as cl
import test_generation_ingress as f
import test_chat_lifecycle as lf
from context_telemetry import Telemetry
from agent_monitor import Monitor, Observation, Target, QueueResumeHooks
from test_agent_monitor import Fixture
from operator_panel import Operator


class IngressSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.f = f.IngressTests("test_scoped_exact_admission_receipt_and_dedup")
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.q = self.f.q
        self.t = Telemetry(self.f.home/ac.DB)
        self.t.register_generation(f.P,f.W,"g1",role="worker")
        # Give all telemetry capabilities in policy before approval: the
        # managed fence, not absence of ACL permission, must deny them.
        self.f.grant["actions"] += ["telemetry-report","telemetry-checkpoint",
                                     "telemetry-status","telemetry-history"]
        self.f.write_policy()
        self.op = Operator(self.f.home,fixture=True)

    def test_panel_monitor_poll_and_notices_other_project_progress(self):
        self.f.enable()
        e,ref = self.f.event()
        self.op.poll_all()
        self.assertEqual(self.op.poll_status[f.P]["admission_required"],1)
        self.assertEqual(self.f.rows(),[])
        self.assertEqual(self.f.send(ref)[1]["result"],"ACCEPTED")
        self.op.poll_all()
        self.assertEqual(self.op.poll_status[f.P]["duplicates"],1)
        self.q.pause(False)
        before=self.f.rows()
        with self.assertRaises(ValueError):
            self.op.action(dict(action="claim",event="report",ready="yes"))
        self.assertEqual(self.f.rows(),before)
        self.assertNotIn('id="message"',self.op.render())
        self.assertEqual(self.q.state()["targets"],[])
        self.assertEqual(self.q.pending_notices(True),[])
        played=[]
        cc.play_notices(self.q,{"REPORT_READY":r"C:\\fixture.wav"},
                        include_reports=True,player=played.append)
        self.assertEqual(played,[])
        adapter=Fixture(time.monotonic)
        self.assertEqual(Monitor(self.q,adapter).tick().status,"MANUAL_ONLY")
        self.assertEqual(adapter.observations,[])
        monitor=Monitor(self.q,adapter,fixture=True,
                        resume_hooks=QueueResumeHooks(lambda obs:True))
        self.assertEqual(monitor.tick().status,"WAITING")
        self.assertEqual(adapter.sends,[])
        self.assertEqual(self.f.rows(),before)
        # Ordinary other-project traffic can still progress through the
        # same monitor and the same Queue; never switch the managed fence off.
        a="http://127.0.0.1:8765/fixture/other-a"
        b="http://127.0.0.1:8765/fixture/other-b"
        self.q.register("OTHER","A",a,True)
        self.q.register("OTHER","B",b,True)
        other=dict(e,project_id="OTHER",event_id="other",sender="A",recipient="B",
                   correlation_id="other-turn",type="TASK_ASSIGNED")
        self.assertTrue(self.q.ingest(other,f.REPO))
        self.assertEqual(monitor.tick().status,"DELIVERED")
        self.assertEqual(adapter.sends,["other"])
        self.assertEqual([x for x in self.f.rows() if x["project"]==f.P],before)
        self.assertEqual(len(self.f.receipts()),1)

    def test_managed_telemetry_and_resume_gate_survives_restart(self):
        # Actual legacy default resolver works before opt-in with identical
        # explicit grant. The existing generation and history stay intact.
        cp=("telemetry-checkpoint","--sequence","1","--reason","TIME_CHECKPOINT",
            "--metric","input_chars=100:PARTIAL")
        self.assertEqual(self.f.cli(f.TOKEN,*cp)[0],0)
        snap=self.t.snapshot(f.P,f.W,"g1")
        hist=self.t.history(f.P,f.W,"g1")
        self.f.enable()
        _,ref=self.f.event()
        self.assertEqual(self.f.send(ref)[0],0)
        status=self.f.cli(f.TOKEN,"status")[1]
        self.assertEqual((status["mode"],status["readiness"]),("MANUAL_ONLY","UNKNOWN"))
        self.assertEqual(status["events"][0]["queue_state"],"QUEUED")
        self.f.q=self.q=cc.Queue(self.q.path)
        self.op=Operator(self.f.home,fixture=True)
        for args in (("telemetry-status",),("telemetry-history",),
                     ("telemetry-report","--sequence","2","--metric","input_chars=200:PARTIAL"),
                     ("telemetry-checkpoint","--sequence","2","--reason","TIME_CHECKPOINT"),
                     ("resume-status","--release-correlation-id","old-turn"),
                     ("cancel-resume","--release-correlation-id","old-turn","--reason","HANDOFF")):
            with self.subTest(args=args):
                self.f.reject(self.f.cli(f.TOKEN,*args))
        obs=Observation(Target(f.P,f.W,f.OLD),"READY",time.monotonic(),
                        "fixture-document",True,True,True,True)
        self.q.pause(False)
        self.assertEqual(self.q.resume_targets(),[])
        self.assertIsNone(self.q.promote_resume(obs,lifecycle_clear=True))
        self.q.pause(True)
        self.assertEqual(self.t.snapshot(f.P,f.W,"g1"),snap)
        self.assertEqual(self.t.history(f.P,f.W,"g1"),hist)
        gi.close_fixture(self.q,f.P,operator_confirmed=True)
        with self.assertRaises(ValueError):
            gi.enable_fixture(self.q,self.f.source,operator_confirmed=True)
        with self.q.db() as c:
            c.execute("DELETE FROM gi_projects WHERE project=?",(f.P,))
        self.q=cc.Queue(self.q.path)
        with self.q.db() as c:self.assertTrue(gi.managed(c,f.P))
        self.f.reject(self.f.cli(f.TOKEN,"status"))
        e,ref2=self.f.event("late")
        with self.assertRaises(ValueError):self.q.ingest(e,f.REPO)
        self.q.pause(False)
        self.assertIsNone(self.q.claim(True))
        self.assertEqual(self.q.pending_notices(True),[])
        self.assertEqual(self.q.state()["targets"],[])
        self.assertEqual(len(self.f.rows()),1)

    def test_panel_finish_reconcile_and_recovery_cannot_override_fence(self):
        self.f.enable()
        _,ref=self.f.event()
        self.assertEqual(self.f.send(ref)[0],0)
        # Corrupt synthetic rows deliberately: the panel's affirmative
        # confirmation must not become authorization for managed delivery.
        with self.q.db() as c:
            c.execute("UPDATE events SET state='DISPATCHING',lease='fixture-lease' WHERE id='report'")
        before=self.f.rows()
        with self.assertRaises(ValueError):
            self.op.action(dict(action="finish",event="report",lease="fixture-lease",
                                checked="yes",outcome="SENT"))
        with self.assertRaises(ValueError):self.q.recover()
        self.assertEqual(self.f.rows(),before)
        with self.q.db() as c:
            c.execute("UPDATE events SET state='UNCERTAIN',lease=NULL WHERE id='report'")
            c.execute("UPDATE agents SET state='UNCERTAIN' WHERE project=? AND id='C'",(f.P,))
        before=self.f.rows()
        for outcome in ("SENT","NOT_SENT"):
            with self.assertRaises(ValueError):
                self.op.action(dict(action="reconcile",event="report",checked="yes",outcome=outcome))
        self.assertEqual(self.f.rows(),before)
        self.assertEqual(self.q.pending_notices(True),[])


class ManagedLifecycleBoundaryTests(unittest.TestCase):
    def test_valid_successor_bootstrap_cannot_start_managed_handoff(self):
        x=lf.LifecycleTests("test_atomic_cutover_preserves_history_ordinary_queue_and_role")
        self.addCleanup(x.doCleanups)
        x.setUp()
        x.start_turn()
        _,cp,_=x.checkpoint()
        x.q.pause(True)
        boot=x.manifest("r2","g2","g1",cp,label="W generation 2")
        args=dict(project=lf.P,agent=lf.W,request_id="r2",generation="g2",
                  predecessor="g1",role="worker",label="W generation 2",
                  bootstrap=boot,checkpoint=cp)
        gi.enable_fixture(x.q,x.sources[0],operator_confirmed=True)
        before=x.rows()
        with self.assertRaisesRegex(ValueError,"managed project is admission-only"):
            x.l.prepare(x.sources,**args)
        self.assertEqual(x.rows(),before)
        self.assertEqual(x.route(),lf.OLD)
        self.assertEqual(x.generation(lf.OLD),"g1")
        self.assertIsNone(x.generation(lf.NEW))
        with x.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM cl_generations").fetchone()[0],1)
        self.assertTrue(x.q.state()["paused"])


if __name__=="__main__":
    unittest.main(verbosity=2)
