"""DEC-002 integration: pinned A2 browser fixture + real CC-D Queue.

CC_D_A2_PIN_DIR points to the exact A2 checkout in Windows CI. No user Chrome.
"""
import importlib.util
import os
from pathlib import Path
import sys
import unittest

from agent_monitor import Monitor, Target
from command_center import Queue

PIN = "64c571940e4ad8c552342c64afb7ef5a3705c0b4"
PIN_DIR = os.environ.get("CC_D_A2_PIN_DIR")
if PIN_DIR:
    root = Path(PIN_DIR).resolve()
    sys.path.insert(0, str(root))
    from cc_monitor_adapter import FixtureBridge
    from transports.cc_a2 import FixtureAdapter
    spec = importlib.util.spec_from_file_location(
        "pinned_a2_fixture", root / "tests" / "cc-a2" / "test_transport.py")
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)


@unittest.skipUnless(PIN_DIR, "requires explicitly pinned A2 checkout")
class BridgeBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.BrowserTests.setUpClass.__func__(cls)

    @classmethod
    def cleanup_profile(cls):
        fixture.BrowserTests.cleanup_profile.__func__(cls)

    def setUp(self):
        fixture.BrowserTests.setUp(self)
        self.bridge = FixtureBridge(self.q, self.adapter)
        self.monitor = Monitor(self.q, self.bridge, fixture=True,
                               max_age=5, clock=self.bridge.clock)

    def state(self):
        return next(e["state"] for e in self.q.state()["events"] if e["id"] == "task1")

    def stats(self):
        return fixture.BrowserTests.stats(self)

    def test_exact_receipt_and_background(self):
        before = [self.b.eval(t,"[document.visibilityState,document.hasFocus()]")
                  for t in (self.b.front,self.b.back)]
        result = self.monitor.tick()
        self.assertEqual((result.status,result.event_id),("DELIVERED","task1"))
        self.assertEqual(self.stats()["accepted"],1)
        self.assertEqual(self.stats()["clicks"],1)
        self.assertEqual(self.b.eval(self.b.front,"stats.clicks"),0)
        self.assertEqual(before,[self.b.eval(t,"[document.visibilityState,document.hasFocus()]")
                                 for t in (self.b.front,self.b.back)])
        self.assertEqual(self.state(),"DELIVERED")
        self.assertEqual(self.monitor.tick().status,"WAITING")

    def test_busy_unknown_never_claim(self):
        for expression in ("document.querySelector('main').dataset.ccState='busy'",
                           "document.querySelector('main').dataset.ccLimit='blocked'",
                           "document.querySelector('main').dataset.ccProject='other'"):
            self.b.eval(self.b.back,"resetFixture()")
            self.b.eval(self.b.back,expression)
            self.assertEqual(self.monitor.tick().status,"WAITING")
            self.assertEqual(self.state(),"QUEUED")
            self.assertEqual(self.stats()["clicks"],0)

    def test_wrong_receipt_uncertain_restart_no_retry(self):
        self.b.eval(self.b.back,"stats.mode='wrong_receipt'")
        self.assertEqual(self.monitor.tick().status,"UNCERTAIN")
        self.assertEqual(self.stats()["clicks"],1)
        q = Queue(self.q.path)
        q.recover()
        q.pause(False)
        m = Monitor(q,FixtureBridge(q,self.adapter),fixture=True,
                    max_age=5,clock=self.bridge.clock)
        self.assertEqual(m.tick().status,"WAITING")
        self.assertEqual(self.stats()["clicks"],1)
        self.assertEqual(self.state(),"UNCERTAIN")

    def test_busy_only_uncertain(self):
        self.b.eval(self.b.back,"stats.mode='busy_only'")
        self.assertEqual(self.monitor.tick().status,"UNCERTAIN")
        self.assertEqual(self.stats()["clicks"],1)
        self.assertEqual(self.stats()["accepted"],0)
        self.assertEqual(self.monitor.tick().status,"WAITING")

    def test_revision_change_before_mutation(self):
        evaluate = self.adapter.evaluate
        def change(url,script,args):
            if args["action"]=="deliver":
                self.b.eval(self.b.back,"resetFixture()")
            return evaluate(url,script,args)
        self.adapter.evaluate = change
        self.assertEqual(self.monitor.tick().status,"QUEUED")
        self.assertEqual(self.stats()["clicks"],0)

    def test_pause_at_final_probe(self):
        evaluate = self.adapter.evaluate
        observed = 0
        def change(url,script,args):
            nonlocal observed
            if args["action"]=="observe":
                observed += 1
                if observed==5:
                    self.q.pause(True)
            return evaluate(url,script,args)
        self.adapter.evaluate = change
        self.assertEqual(self.monitor.tick().status,"QUEUED")
        self.assertGreaterEqual(observed,5)
        self.assertEqual(self.stats()["clicks"],0)

    def test_tampered_prompt_rejected_by_exact_a2_guard(self):
        target=Target("P","W",self.base+"/fixture/w")
        obs=self.bridge.observe(target)
        self.assertEqual(obs.state,"READY")
        job=self.q.claim(True,available={target.url})
        job["prompt"]="not queue-generated"
        result=self.bridge.deliver(job,obs,lambda:True)
        self.assertEqual((result.outcome,result.verified),("NOT_SENT",True))
        self.assertEqual(self.stats()["clicks"],0)
        self.q.finish(job["event_id"],job["lease"],result.outcome)

    def test_default_manual_only(self):
        self.assertEqual(Monitor(self.q,self.bridge).tick().status,"MANUAL_ONLY")
        self.assertEqual(self.stats()["clicks"],0)
        self.assertEqual(self.state(),"QUEUED")


if __name__=="__main__":
    unittest.main()
