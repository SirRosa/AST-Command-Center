"""DEC-002 combined fixture: CC-D + pinned CC-A2 + pinned CC-C core.

The prior turn is a verified SQLite fixture, GitHub verification is stubbed
only for the checkpoint admission (covered independently by CC-C).
Lifecycle clearance is explicit fixture ground truth, never inferred from A2.
"""
import os
import unittest
from unittest.mock import patch

from agent_monitor import Monitor, QueueResumeHooks
from command_center import Queue
import test_monitor_bridge as harness


@unittest.skipUnless(os.environ.get("CC_D_C_PIN_DIR") and harness.PIN_DIR,
                     "requires explicit pinned C core and A2 checkout")
class ResumeBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        harness.fixture.BrowserTests.setUpClass.__func__(cls)

    @classmethod
    def cleanup_profile(cls):
        harness.fixture.BrowserTests.cleanup_profile.__func__(cls)

    def setUp(self):
        from cc_requests import reserve_resume
        harness.fixture.BrowserTests.setUp(self)
        self.bridge=harness.FixtureBridge(self.q,self.adapter)
        job=self.q.claim(True)
        self.q.finish(job["event_id"],job["lease"],"SENT")
        cp=harness.fixture.event("cp","W","C","report1","turn1")
        cp["type"]="CHECKPOINT_READY"
        with patch("cc_requests.verified_event",return_value=cp):
            accepted=reserve_resume(self.q,[],repository=harness.fixture.REPO)
        self.assertEqual(accepted["result"],"ACCEPTED")
        self.lifecycle=True
        self.checks=0

    def lifecycle_clear(self,observation):
        if observation.target.agent!="W":
            return False
        self.checks+=1
        return self.lifecycle

    def monitor(self, lifecycle=True):
        hooks=QueueResumeHooks(self.lifecycle_clear if lifecycle else None)
        return Monitor(self.q,self.bridge,fixture=True,max_age=5,
                       clock=self.bridge.clock,resume_hooks=hooks)

    def local(self):
        with self.q.db() as c:
            return [dict(row) for row in c.execute("SELECT * FROM events WHERE local_resume=1")]

    def clicks(self):
        return self.b.eval(self.b.back,"stats.clicks")

    def test_one_shot_resume_actual_fixture_receipt(self):
        m=self.monitor()
        result=m.tick()
        self.assertEqual(result.status,"DELIVERED")
        self.assertTrue(result.event_id.startswith("cc-resume-"))
        rows=self.local()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["state"],"DELIVERED")
        self.assertIn("Kontynuuj",self.b.eval(self.b.back,"stats.last"))
        self.assertEqual(self.clicks(),1)
        self.assertGreaterEqual(self.checks,3)
        self.assertEqual(m.tick().status,"WAITING")
        self.assertEqual(self.clicks(),1)

    def test_ready_without_lifecycle_does_not_promote(self):
        self.assertEqual(self.monitor(lifecycle=False).tick().status,"WAITING")
        self.assertEqual(self.local(),[])
        self.assertEqual(self.clicks(),0)

    def test_promoted_without_hooks_cannot_be_claimed(self):
        from agent_monitor import Target
        obs=self.bridge.observe(Target("P","W",self.base+"/fixture/w"))
        self.assertTrue(self.q.promote_resume(obs,lifecycle_clear=True))
        m=Monitor(self.q,self.bridge,fixture=True,max_age=5,clock=self.bridge.clock)
        self.assertEqual(m.tick().status,"WAITING")
        self.assertEqual(self.local()[0]["state"],"QUEUED")
        self.assertEqual(self.clicks(),0)

    def test_new_task_wins_after_promotion(self):
        from agent_monitor import Target
        obs=self.bridge.observe(Target("P","W",self.base+"/fixture/w"))
        self.assertTrue(self.q.promote_resume(obs,lifecycle_clear=True))
        self.q.ingest(harness.fixture.event("decision","C","W","turn2"),harness.fixture.REPO)
        m=self.monitor()
        self.assertEqual(m.tick().event_id,"decision")
        self.assertEqual(self.clicks(),1)
        self.assertEqual(self.local()[0]["state"],"CANCELLED")

    def test_lifecycle_lost_at_authorize_cancels(self):
        def lifecycle(obs):
            if obs.target.agent!="W":return False
            self.checks+=1
            return self.checks<3
        self.lifecycle_clear=lifecycle
        self.assertEqual(self.monitor().tick().status,"CANCELLED")
        self.assertEqual(self.clicks(),0)
        self.assertEqual(self.local()[0]["state"],"CANCELLED")

    def test_uncertain_resume_restart_no_retry(self):
        self.b.eval(self.b.back,"stats.mode='wrong_receipt'")
        self.assertEqual(self.monitor().tick().status,"UNCERTAIN")
        self.assertEqual(self.clicks(),1)
        self.q=Queue(self.q.path)
        self.q.recover()
        self.q.pause(False)
        self.bridge=harness.FixtureBridge(self.q,self.adapter)
        self.assertEqual(self.monitor().tick().status,"WAITING")
        self.assertEqual(self.clicks(),1)
        self.assertEqual(self.local()[0]["state"],"UNCERTAIN")


if __name__=="__main__":
    unittest.main()
