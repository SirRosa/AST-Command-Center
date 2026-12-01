"""DEC-003: combined Monitor -> bridge -> A2 -> MV3 -> Chrome -> Queue.

Uses only the isolated existing localhost harness. The lifecycle callback
is synthetic fixture ground truth, never real ChatGPT readiness. Checkpoint
source verification is separately exercised by test_cc_requests.
"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess
import sys

import test_mv3 as mv3
from test_transport import event, REPO, ROOT
from agent_monitor import Monitor, QueueResumeHooks
from cc_monitor_adapter import FixtureBridge
from cc_requests import reserve_resume


class FullMV3Cycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mv3.MV3Tests.setUpClass.__func__(cls)

    @classmethod
    def cleanup_profile(cls):
        mv3.MV3Tests.cleanup_profile.__func__(cls)

    def setUp(self):
        mv3.MV3Tests.setUp(self)
        self.bridge = FixtureBridge(self.q, self.a)

    def row(self, event_id):
        with self.q.db() as c:
            return dict(c.execute("SELECT * FROM events WHERE id=?",
                                  (event_id,)).fetchone())

    def focus(self):
        return [self.b.eval(t,"[document.visibilityState,document.hasFocus()]")
                for t in (self.b.front,self.b.back)]

    def clicks(self):
        return self.b.eval(self.b.back,"stats.clicks")

    def monitor(self, hooks=None):
        return Monitor(self.q,self.bridge,fixture=True,max_age=4,
                       clock=self.bridge.clock,resume_hooks=hooks)

    def test_full_task_checkpoint_resume_cycle(self):
        before = self.focus()
        self.assertEqual(before,[["visible",True],["hidden",False]])
        self.assertEqual(Monitor(self.q,self.bridge).tick().status,"MANUAL_ONLY")
        self.assertEqual(self.clicks(),0)

        m = self.monitor()
        task = m.tick()
        self.assertEqual((task.status,task.event_id),("DELIVERED","task1"))
        self.assertEqual(self.row("task1")["state"],"DELIVERED")
        self.assertEqual(self.clicks(),1)
        self.assertEqual(self.b.eval(self.b.back,"stats.accepted"),1)
        self.assertIn(" | task1",self.b.eval(self.b.back,"stats.last"))
        self.assertEqual(self.focus(),before)
        self.assertEqual(m.tick().status,"WAITING")

        cp = event("cp","W","C","report1","turn1")
        cp["type"] = "CHECKPOINT_READY"
        with patch("cc_requests.verified_event",return_value=cp):
            accepted=reserve_resume(self.q,[],repository=REPO)
        self.assertEqual(accepted["result"],"ACCEPTED")

        # Fixture operator releases synthetic UI and independently supplies
        # lifecycle ground truth for this one specific agent/checkpoint.
        self.b.eval(self.b.back,"resetFixture()")
        self.assertEqual(self.monitor(QueueResumeHooks()).tick().status,"WAITING")
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM events WHERE local_resume=1").fetchone()[0],0)
        checks=[]
        def synthetic_lifecycle(observation):
            allowed = observation.target.project=="P" and observation.target.agent=="W" and observation.target.url==self.w.url
            if allowed: checks.append(observation.generation)
            return allowed
        m = self.monitor(QueueResumeHooks(synthetic_lifecycle,max_age=4))
        resumed=m.tick()
        self.assertEqual(resumed.status,"DELIVERED")
        self.assertTrue(resumed.event_id.startswith("cc-resume-"))
        row=self.row(resumed.event_id)
        self.assertEqual((row["state"],row["local_resume"]),("DELIVERED",1))
        self.assertNotEqual(json.loads(row["body"])["correlation_id"],"turn1")
        self.assertIn("Kontynuuj",self.b.eval(self.b.back,"stats.last"))
        self.assertIn(resumed.event_id,self.b.eval(self.b.back,"stats.last"))
        self.assertEqual(self.b.eval(self.b.back,"stats.accepted"),1)
        self.assertEqual(self.clicks(),1)
        self.assertGreaterEqual(len(checks),3)
        self.assertEqual(len(set(checks)),1)
        self.assertEqual(self.b.eval(self.b.front,"stats.clicks"),0)
        self.assertEqual(self.focus(),before)
        self.assertEqual(m.tick().status,"WAITING")
        self.assertEqual(self.clicks(),1)
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM events WHERE local_resume=1").fetchone()[0],1)

    def test_full_path_uncertain_no_retry(self):
        self.b.eval(self.b.back,"stats.mode='busy_only'")
        self.assertEqual(self.monitor().tick().status,"UNCERTAIN")
        self.assertEqual(self.row("task1")["state"],"UNCERTAIN")
        self.assertEqual(self.clicks(),1)
        self.q.recover()
        self.q.pause(False)
        self.assertEqual(self.monitor().tick().status,"WAITING")
        self.assertEqual(self.clicks(),1)


class SafetyGates(unittest.TestCase):
    def test_fixture_permissions_and_legacy_live_block(self):
        manifest=json.loads((ROOT/"transports/mv3/manifest.json").read_text())
        self.assertEqual(manifest["host_permissions"],["http://127.0.0.1/*"])
        self.assertNotIn("debugger",manifest["permissions"])
        legacy=json.loads((ROOT/"extension/manifest.json").read_text())
        self.assertEqual(legacy["host_permissions"],["http://127.0.0.1/*"])
        with tempfile.TemporaryDirectory() as home:
            # Exercise the actual legacy gate after valid fixture configuration,
            # not an earlier missing-config failure.
            (Path(home)/"config.json").write_text(json.dumps({
                "token":"fixture-only-"+"x"*32,"sources":[]}),encoding="utf-8")
            p=subprocess.run([sys.executable,"-B",str(ROOT/"command_center.py"),
                              "--home",home,"serve","--live"],capture_output=True,
                             text=True,timeout=10)
            self.assertNotEqual(p.returncode,0)
            self.assertIn("Legacy live transport disabled",p.stderr+p.stdout)
        p=subprocess.run([sys.executable,"-B",str(ROOT/"agent_monitor.py")],
                         capture_output=True,text=True,timeout=10,check=True)
        self.assertEqual(json.loads(p.stdout)["status"],"MANUAL_ONLY")


if __name__=="__main__":
    unittest.main(verbosity=2)
