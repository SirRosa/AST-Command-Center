"""Only new SharedMV3Adapter integration; no real browser/service/host."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from agent_monitor import Monitor, Observation, Target, QueueResumeHooks, FixtureTurnEnd
from command_center import Queue
from cc_requests import reserve_resume
from cc_shared_transport import SharedMV3Adapter, TransportBinding, FixtureReceipt

P="C2-SHARED-FIXTURE"
REPO="Fixture/Command-Center"
W="http://127.0.0.1:8765/fixture/w"
C="http://127.0.0.1:8765/fixture/c"
def event(eid,s,r,corr,kind="TASK_ASSIGNED",release=None):
    return dict(schema_version=2,event_id=eid,project_id=P,sender=s,recipient=r,
        type=kind,task_id="T",correlation_id=corr,created_at="2026-12-02T00:00:00Z",
        document=dict(repository=REPO,commit="a"*40,path="docs/task.md"),
        release_turn=release is not None,release_correlation_id=release,requires_user=False)

class SharedTransportTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.q=Queue(Path(td.name)/"q.db",reference_format="plain")
        self.q.register(P,"W",W,True)
        self.q.register(P,"C",C,True)
        self.q.set_turn_role(P,"W","executor")
        self.q.set_turn_role(P,"C","conductor")
        self.q.enable_turn_budget(6)
        self.q.pause(False)
        self.ready={"W":True,"C":False}
        self.generations={"W":"w1","C":"c1"}
        self.grants={a:TransportBinding(Target(P,a,url),self.generations[a],b*32,time.monotonic()+120,True)
                     for a,url,b in (("W",W,"a"),("C",C,"b"))}
        self.inputs=[]
        self.received={}
        self.ends=set()
        self.mode="exact"
        self.q.ingest(event("initial","C","W","turn0"),REPO)
        self.adapter=self.build()
        self.monitor=self.new_monitor(self.adapter)

    def observe(self,target):
        ready=self.ready[target.agent]
        return Observation(target,"READY" if ready else "BUSY",time.monotonic(),
                           self.generations[target.agent],True,ready,ready,True)

    def bind(self,target,generation):
        return self.grants[target.agent]

    def invoke(self,cmd,authorize):
        if self.mode=="duplicate":
            authorize()
            authorize()
        elif self.mode=="revoked":
            self.grants[cmd.target.agent]=replace(self.grants[cmd.target.agent],authorized=False)
            if authorize():self.fail("revoked binding admitted")
            return dict(taken=True,status="NOT_SENT",result=dict(status="NOT_SENT",
                reason="PRECONDITION_FAILED",compositionAttempted=False,sendInvoked=False,background=None))
        elif not authorize():
            return dict(taken=True,status="NOT_SENT",result=dict(status="NOT_SENT",
                reason="PRECONDITION_FAILED",compositionAttempted=False,sendInvoked=False,background=None))
        self.inputs.append(cmd)
        # Separate fixture input observation (recorded here as synthetic ground
        # truth for the independent reader; no live service involved).
        self.ready[cmd.target.agent]=False
        if self.mode!="no-receipt":
            with self.q.db() as c:
                lease=c.execute("SELECT lease FROM events WHERE id=?",(cmd.event_id,)).fetchone()[0]
            self.received[cmd.event_id]=FixtureReceipt(cmd.target,self.generations[cmd.target.agent],
                cmd.event_id,cmd.correlation_id,lease,hashlib.sha256(cmd.prompt.encode()).hexdigest(),
                time.monotonic(),True)
        return dict(taken=True,status="INPUT_ACTION_CONFIRMED",result=dict(
            status="INPUT_ACTION_CONFIRMED",reason="SEND_CLICK_RETURNED",compositionAttempted=True,
            sendInvoked=True,background=True))

    def receipt(self,expected):
        r=self.received.get(expected.event_id)
        if r and self.mode=="wrong-lease":return replace(r,lease="different")
        return r

    def ended(self,target,event_id,corr,generation):
        if (event_id,corr,generation) not in self.ends:return None
        return FixtureTurnEnd(target,event_id,corr,generation,time.monotonic(),True,True,True)

    def build(self,**changes):
        args=dict(fixture_only=True,observe_fixture=self.observe,bind_fixture=self.bind,
                  invoke_fixture=self.invoke,receipt_fixture=self.receipt)
        args.update(changes)
        return SharedMV3Adapter(self.q,**args)

    def new_monitor(self,adapter):
        return Monitor(self.q,adapter,fixture=True,resume_hooks=QueueResumeHooks(lambda obs:True),
                       fixture_turn_end=self.ended)

    def state(self,eid):
        return next(e["state"] for e in self.q.state()["events"] if e["id"]==eid)

    def test_exact_command_and_local_resume_share_monitor_and_budget(self):
        self.assertEqual(self.monitor.tick().status,"DELIVERED")
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        cp=event("cp","W","C","report1","CHECKPOINT_READY","turn0")
        with patch("cc_requests.verified_event",return_value=cp):
            self.assertEqual(reserve_resume(self.q,[],repository=REPO)["result"],"ACCEPTED")
        self.assertEqual(self.monitor.tick().status,"WAITING")
        self.ends.add(("initial","turn0","w1"))
        self.ready["W"]=True
        t=self.monitor.tick()
        self.assertEqual(t.status,"DELIVERED")
        self.assertTrue(t.event_id.startswith("cc-resume-"))
        self.assertEqual(len(self.inputs),2)
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        cmd=self.inputs[-1]
        self.assertEqual(cmd.event_id,t.event_id)
        self.assertIn("Kontynuuj",cmd.prompt)
        self.assertIn("commit: "+"a"*40,cmd.prompt)
        with self.q.db() as c:
            row=c.execute("SELECT authorized,state FROM cc_resume_intents WHERE promoted_event=?",(t.event_id,)).fetchone()
            self.assertEqual(tuple(row),(1,"DELIVERED"))
        self.assertEqual(self.monitor.tick().status,"WAITING")

    def test_input_only_and_wrong_receipt_are_uncertain(self):
        self.mode="no-receipt"
        self.assertEqual(self.monitor.tick().status,"RECONCILE_REQUIRED")
        self.assertEqual(self.state("initial"),"UNCERTAIN")
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT detail FROM events WHERE id='initial'").fetchone()[0],
                             "INPUT_ACTION_CONFIRMED")
        self.assertTrue(self.q.state()["paused"])
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        self.assertEqual(len(self.inputs),1)
        self.q.recover()
        self.q.pause(False)
        self.assertEqual(self.monitor.tick().status,"RECONCILE_REQUIRED")
        self.assertEqual(len(self.inputs),1)

    def test_wrong_lease_receipt(self):
        self.mode="wrong-lease"
        self.assertEqual(self.monitor.tick().status,"RECONCILE_REQUIRED")
        self.assertEqual(self.state("initial"),"UNCERTAIN")
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT detail FROM events WHERE id='initial'").fetchone()[0],
                             "INPUT_ACTION_CONFIRMED")

    def test_duplicate_guard_is_uncertain(self):
        self.mode="duplicate"
        self.assertEqual(self.monitor.tick().status,"RECONCILE_REQUIRED")
        self.assertEqual(self.state("initial"),"UNCERTAIN")

    def test_revoked_binding_before_effect(self):
        self.mode="revoked"
        self.assertEqual(self.monitor.tick().status,"QUEUED")
        self.assertEqual(self.inputs,[])
        self.assertEqual(self.q.turn_budget_status()["active"],0)

    def test_private_preinvoke_service_limit_latches_global_pause(self):
        calls=[]
        def observation(target):
            calls.append(target)
            # Monitor's two probes succeed. Adapter's additional private
            # probe observes a new limit before binding/invocation.
            if len(calls)==3:
                return Observation(target,"SERVICE_LIMIT",time.monotonic(),
                                   self.generations[target.agent],True)
            return self.observe(target)
        self.ready["C"]=True
        self.q.ingest(event("other","W","C","other-turn"),REPO)
        self.monitor=self.new_monitor(self.build(observe_fixture=observation))
        self.assertEqual(self.monitor.tick().status,"QUEUED")
        self.assertEqual(len(calls),3)
        self.assertEqual(self.inputs,[])
        self.assertEqual(self.q.turn_budget_status()["active"],0)
        self.assertTrue(self.q.turn_budget_status()["service_limit_latched"])
        self.assertTrue(self.q.state()["paused"])
        with self.assertRaises(ValueError):
            self.q.pause(False)
        self.assertEqual(self.monitor.tick().status,"PAUSED")
        self.assertEqual(self.state("other"),"QUEUED")
        self.q.recover()
        self.assertTrue(self.q.turn_budget_status()["service_limit_latched"])

    def test_default_and_live_route_never_call_sources(self):
        def forbidden(*args):self.fail("unavailable source invoked")
        disabled=SharedMV3Adapter(self.q,observe_fixture=forbidden,bind_fixture=forbidden,
                                  invoke_fixture=forbidden,receipt_fixture=forbidden)
        self.assertEqual(self.new_monitor(disabled).tick().status,"WAITING")
        missing=self.build(receipt_fixture=None,observe_fixture=forbidden)
        self.assertEqual(self.new_monitor(missing).tick().status,"WAITING")
        live=Target(P,"W","https://chatgpt.com/c/00000000-0000-0000-0000-000000000001")
        self.assertEqual(self.build(observe_fixture=forbidden).observe(live).state,"UNKNOWN")
        self.assertEqual(self.inputs,[])

if __name__=="__main__":
    unittest.main()
