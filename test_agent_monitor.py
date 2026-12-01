"""Real temporary SQLite and injected, metadata-only fixture."""
from dataclasses import replace
from pathlib import Path
import tempfile
import threading
import unittest

from agent_monitor import Delivery, Monitor, Observation, Target
from command_center import Queue
from test_command_center import event, REPO
from test_turn_cycle import v2


class Fixture:
    def __init__(self, clock):
        self.clock = clock
        self.observations = []
        self.sends = []
        self.change = lambda obs, count: obs
        self.before_guard = lambda: None
        self.result = lambda target, generation: Delivery(target, generation, "SENT", True)

    def observe(self, target):
        self.observations.append(target)
        obs = Observation(target, "READY", self.clock(), "generation-1", True, True, True, True)
        return self.change(obs, len(self.observations))

    def deliver(self, claim, obs, authorize):
        self.before_guard()
        if not authorize():
            return Delivery(obs.target, obs.generation, "NOT_SENT", True,
                            claim["event_id"], claim["lease"])
        self.sends.append(claim["event_id"])
        result = self.result(obs.target, obs.generation)
        return replace(result, event_id=claim["event_id"], lease=claim["lease"])


class HookFixture:
    """A policy spy, not a CC-C implementation."""
    def __init__(self):
        self.calls=[]
        self.allow=True

    def targets(self,queue):
        with queue.db() as c:
            return [Target(row["project"],row["id"],row["url"])
                    for row in c.execute("SELECT project,id,url FROM agents ORDER BY project,id")]

    def promote(self,queue,obs):
        self.calls.append(("promote",obs))

    def claim(self,queue,obs,event_id,max_deliveries):
        self.calls.append(("claim",obs))
        return queue.claim(True,available={obs.target.url},
                           max_deliveries=max_deliveries,event_id=event_id)

    def authorize(self,queue,claim,obs):
        self.calls.append(("authorize",obs))
        return self.allow


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "queue.db"
        self.q = Queue(self.path)
        for a in ("C", "W"):
            self.q.register("P", a, "http://127.0.0.1:8765/fixture/"+a.lower(), True)
        self.q.pause(False)
        self.now = 100.0
        self.clock = lambda: self.now
        self.adapter = Fixture(self.clock)
        self.m = Monitor(self.q, self.adapter, fixture=True, clock=self.clock)
        self.q.ingest(event(), REPO)

    def tearDown(self):
        self.tmp.cleanup()

    def state(self, event_id="e1"):
        return next(e["state"] for e in self.q.state()["events"] if e["id"] == event_id)

    def test_manual_only_default_even_with_adapter(self):
        self.assertEqual(Monitor(self.q).tick().status, "MANUAL_ONLY")
        self.assertEqual(Monitor(self.q, self.adapter).tick().status, "MANUAL_ONLY")
        self.assertEqual(self.adapter.observations, [])
        self.assertEqual(self.state(), "QUEUED")

    def test_ready_twice_dedup_and_no_second_turn(self):
        self.assertFalse(self.q.ingest(event(), REPO))
        self.q.ingest(event("e2", corr="run2"), REPO)
        self.assertEqual(self.m.tick().status, "DELIVERED")
        self.assertEqual(len(self.adapter.observations), 3)
        self.assertEqual(self.m.tick().status, "WAITING")
        self.assertEqual(self.adapter.sends, ["e1"])
        self.assertEqual(self.state("e2"), "QUEUED")

    def test_busy_unknown_and_incomplete_never_claim(self):
        for changes in ({"state":"BUSY"}, {"state":"UNKNOWN"}, {"identity_verified":False},
                        {"turn_inactive":False}, {"send_enabled":False},
                        {"service_unrestricted":False}, {"generation":""},
                        {"observed_at":float("nan")}, {"observed_at":99.0},
                        {"observed_at":101.0}):
            with self.subTest(changes=changes):
                self.adapter.change = lambda obs, count: replace(obs, **changes)
                self.assertEqual(self.m.tick().status, "WAITING")
                self.assertEqual(self.state(), "QUEUED")
                self.assertEqual(self.adapter.sends, [])
        self.assertIsNone(self.q.state()["agents"][1]["correlation"])

    def test_probe_exception(self):
        def fail(*args):
            raise RuntimeError("private diagnostic")
        self.adapter.change = fail
        self.assertEqual(self.m.tick().status, "WAITING")
        self.assertEqual(self.state(), "QUEUED")

    def test_release_does_not_prove_ready(self):
        claim = self.q.claim(True)
        self.q.finish(claim["event_id"], claim["lease"], "SENT")
        self.q.ingest(v2("release","W","C","none","run1","TURN_RELEASED"), REPO)
        self.q.ingest(event("e2",corr="run2"), REPO)
        self.adapter.change = lambda obs, count: replace(obs, state="BUSY")
        self.assertEqual(self.m.tick().status, "WAITING")
        self.assertEqual(self.state("e2"), "QUEUED")

    def test_second_probe_changes(self):
        cases = ({"state":"BUSY"}, {"state":"UNKNOWN"}, {"generation":"new"},
                 {"target":Target("P","C","wrong")}, {"send_enabled":False})
        for changes in cases:
            with self.subTest(changes=changes):
                self.adapter.observations.clear()
                self.adapter.change = lambda obs, count: replace(obs, **changes) if count == 2 else obs
                self.assertEqual(self.m.tick().status, "QUEUED")
                self.assertEqual(self.adapter.sends, [])
                with self.q.db() as c:
                    c.execute("UPDATE events SET retry_after=0")

    def test_busy_at_effect_boundary(self):
        self.adapter.change = lambda obs,count: replace(obs,state="BUSY") if count==3 else obs
        self.assertEqual(self.m.tick().status, "QUEUED")
        self.assertEqual(self.adapter.sends, [])

    def test_wrong_lease_receipt_is_uncertain(self):
        def wrong(claim, obs, authorize):
            self.assertTrue(authorize())
            return Delivery(obs.target,obs.generation,"SENT",True,claim["event_id"],"wrong")
        self.adapter.deliver = wrong
        self.assertEqual(self.m.tick().status, "UNCERTAIN")

    def test_double_authorization_is_uncertain(self):
        def duplicate(claim, obs, authorize):
            self.assertTrue(authorize())
            self.assertFalse(authorize())
            return Delivery(obs.target,obs.generation,"SENT",True,claim["event_id"],claim["lease"])
        self.adapter.deliver = duplicate
        self.assertEqual(self.m.tick().status, "UNCERTAIN")

    def test_expired_after_observation_before_effect(self):
        self.adapter.before_guard = lambda: setattr(self, "now", 106.0)
        self.assertEqual(self.m.tick().status, "QUEUED")
        self.assertEqual(self.adapter.sends, [])

    def test_pause_before_claim(self):
        self.q.pause(True)
        self.assertEqual(self.m.tick().status, "PAUSED")
        self.assertEqual(self.adapter.observations, [])
        self.q.pause(False)
        self.q.pause_project("P", True)
        self.assertEqual(self.m.tick().status, "WAITING")
        self.assertEqual(self.adapter.observations, [])

    def test_pause_during_first_probe(self):
        def pause(obs, count):
            self.q.pause(True)
            return obs
        self.adapter.change = pause
        self.assertEqual(self.m.tick().status, "WAITING")
        self.assertEqual(self.state(), "QUEUED")
        self.assertEqual(self.adapter.sends, [])

    def test_project_pause_at_boundary(self):
        self.adapter.before_guard = lambda: self.q.pause_project("P",True)
        self.assertEqual(self.m.tick().status, "QUEUED")
        self.assertEqual(self.adapter.sends, [])

    def test_global_pause_at_boundary(self):
        self.adapter.before_guard = lambda: self.q.pause(True)
        self.assertEqual(self.m.tick().status, "QUEUED")
        self.assertEqual(self.adapter.sends, [])

    def test_route_change_after_claim(self):
        def change():
            with self.q.db() as c:
                c.execute("UPDATE agents SET url=? WHERE project='P' AND id='W'",
                          ("http://127.0.0.1:8765/fixture/other",))
        self.adapter.before_guard = change
        self.assertEqual(self.m.tick().status, "QUEUED")
        self.assertEqual(self.adapter.sends, [])

    def test_conflicting_release_after_claim(self):
        self.adapter.before_guard = lambda: self.q.ingest(
            v2("release","W","C","none","run1","TURN_RELEASED"), REPO)
        self.assertEqual(self.m.tick().status, "UNCERTAIN")
        self.assertEqual(self.adapter.sends, [])
        self.assertEqual(self.m.tick().status, "WAITING")

    def test_uncertain_no_retry_after_restart(self):
        self.adapter.result = lambda t,g: Delivery(t,g,"UNCERTAIN",False)
        self.assertEqual(self.m.tick().status, "UNCERTAIN")
        self.q = Queue(self.path)
        self.q.recover()
        self.q.pause(False)
        m = Monitor(self.q,self.adapter,fixture=True,clock=self.clock)
        self.assertEqual(m.tick().status, "WAITING")
        self.assertEqual(self.adapter.sends, ["e1"])

    def test_crash_inflight_requires_exclusive_recovery(self):
        self.q.claim(True)
        m = Monitor(Queue(self.path),self.adapter,fixture=True,clock=self.clock)
        self.assertEqual(m.tick().status, "WAITING")
        self.assertEqual(self.state(), "DISPATCHING")
        self.q.recover()
        self.assertEqual(m.tick().status, "PAUSED")
        self.assertEqual(self.state(), "UNCERTAIN")
        self.assertEqual(self.adapter.sends, [])

    def test_exception_after_effect(self):
        def fail(*args):
            raise RuntimeError("private URL")
        self.adapter.result = fail
        self.assertEqual(self.m.tick().status, "UNCERTAIN")
        self.assertEqual(self.m.tick().status, "WAITING")
        self.assertEqual(self.adapter.sends, ["e1"])

    def test_unverified_or_wrong_receipt(self):
        self.adapter.result = lambda t,g: Delivery(t,"other","SENT",True)
        self.assertEqual(self.m.tick().status, "UNCERTAIN")
        self.assertEqual(self.state(), "UNCERTAIN")

    def test_sent_without_authorization_is_uncertain(self):
        self.adapter.deliver = lambda claim, obs, authorize: Delivery(
            obs.target,obs.generation,"SENT",True,claim["event_id"],claim["lease"])
        self.assertEqual(self.m.tick().status, "UNCERTAIN")

    def test_busy_target_does_not_block_other_agent(self):
        self.q.ingest(event("e2","W","C","turn2",release=False), REPO)
        self.adapter.change = lambda obs,count: replace(obs,state="BUSY") if obs.target.agent=="W" else obs
        self.assertEqual(self.m.tick().event_id, "e2")
        self.assertEqual(self.state(), "QUEUED")
        self.assertEqual(self.adapter.sends, ["e2"])

    def test_resource_and_delivery_cap(self):
        self.q.pause(True)
        self.q.require_resource("P","W","UE")
        self.q.require_resource("P","C","UE")
        self.q.pause(False)
        self.q.ingest(event("e2","W","C","turn2",release=False), REPO)
        self.assertEqual(self.m.tick().event_id, "e1")
        self.assertEqual(self.m.tick().status, "WAITING")
        self.q.ingest(v2("release","W","C","none","run1","TURN_RELEASED"), REPO)
        m = Monitor(self.q,self.adapter,fixture=True,clock=self.clock,max_deliveries=1)
        self.assertEqual(m.tick().status, "WAITING")
        self.assertEqual(self.state("e2"), "QUEUED")

    def test_concurrent_monitors_single_claim(self):
        barrier = threading.Barrier(2)
        adapters = [Fixture(self.clock), Fixture(self.clock)]
        for adapter in adapters:
            def synchronize(obs,count):
                if count==1:
                    barrier.wait(timeout=5)
                return obs
            adapter.change=synchronize
        monitors = [Monitor(Queue(self.path),a,fixture=True,clock=self.clock) for a in adapters]
        results=[]
        errors=[]
        def run(m):
            try:
                results.append(m.tick().status)
            except Exception as exc:
                errors.append(exc)
        threads=[threading.Thread(target=run,args=(m,)) for m in monitors]
        for t in threads:t.start()
        for t in threads:t.join(10)
        self.assertFalse(any(t.is_alive() for t in threads))
        self.assertEqual(errors,[])
        self.assertCountEqual(results,["DELIVERED","WAITING"])
        self.assertEqual(sum(len(a.sends) for a in adapters),1)

    def test_resume_hooks_observe_claim_authorize_order(self):
        hooks=HookFixture()
        m=Monitor(self.q,self.adapter,fixture=True,clock=self.clock,resume_hooks=hooks)
        self.assertEqual(m.tick().status,"DELIVERED")
        calls=[(name,obs.target.agent) for name,obs in hooks.calls]
        self.assertEqual(calls,[("promote","C"),("promote","W"),("claim","W"),("authorize","W")])
        self.assertTrue(all(obs.state=="READY" and obs.generation=="generation-1"
                            for name,obs in hooks.calls))

    def test_resume_hooks_only_fresh_ready(self):
        hooks=HookFixture()
        m=Monitor(self.q,self.adapter,fixture=True,clock=self.clock,resume_hooks=hooks)
        self.adapter.change=lambda obs,count: replace(obs,state="UNKNOWN")
        self.assertEqual(m.tick().status,"WAITING")
        self.assertEqual(hooks.calls,[])
        self.q.pause(True)
        self.assertEqual(m.tick().status,"PAUSED")
        self.assertEqual(hooks.calls,[])

    def test_resume_policy_denies_effect(self):
        hooks=HookFixture()
        hooks.allow=False
        m=Monitor(self.q,self.adapter,fixture=True,clock=self.clock,resume_hooks=hooks)
        self.assertEqual(m.tick().status,"QUEUED")
        self.assertEqual(self.adapter.sends,[])
        self.assertEqual(hooks.calls[-1][0],"authorize")

    def test_resume_hooks_never_enabled_in_manual_mode(self):
        hooks=HookFixture()
        m=Monitor(self.q,self.adapter,clock=self.clock,resume_hooks=hooks)
        self.assertEqual(m.tick().status,"MANUAL_ONLY")
        self.assertEqual(hooks.calls,[])

    def test_resume_claim_exception_stops_dispatch(self):
        hooks=HookFixture()
        def bad(queue,obs,event_id,max_deliveries):
            queue.claim(True,available={obs.target.url},event_id=event_id)
            raise RuntimeError("private diagnostic")
        hooks.claim=bad
        m=Monitor(self.q,self.adapter,fixture=True,clock=self.clock,resume_hooks=hooks)
        self.assertEqual(m.tick().status,"RECONCILE_REQUIRED")
        self.assertEqual(self.state(),"DISPATCHING")
        self.assertEqual(self.adapter.sends,[])

    def test_production_url_never_observed(self):
        self.q.register("P","R","https://chatgpt.com/c/00000000-0000-0000-0000-000000000000")
        self.q.ingest(event("live",recipient="R",corr="live"), REPO)
        self.adapter.change = lambda obs,count: replace(obs,state="UNKNOWN")
        self.m.tick()
        self.assertTrue(all(t.agent!="R" for t in self.adapter.observations))
        self.assertEqual(self.state("live"),"QUEUED")


if __name__ == "__main__":
    unittest.main()
