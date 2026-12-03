"""Existing monitor + Queue + trusted local fixture Git source, no browser.

Fixture adapter supplies independent simulated receipts and end observations.
No real ChatGPT output, private API, actual transport or host operations.
"""
import contextlib
import hashlib
import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import command_center as cc
from agent_monitor import Monitor, QueueResumeHooks, Observation, Delivery, FixtureTurnEnd
from cc_requests import route_digest
from operator_panel import Operator, exclusive_home
from cc_shared_transport import SharedMV3Adapter, TransportBinding, FixtureReceipt
from cc_receipt_source import ReceiptSource, InputWitness
from agent_monitor import Target
from agent_control import DB, CONFIG, POLICY
import send_message
import resume_agent

P="SELF-HOST-MONITOR"
REPO="Fixture/Command-Center"
W="http://127.0.0.1:8765/fixture/w"
C="http://127.0.0.1:8765/fixture/c"


class FixtureAdapter:
    def __init__(self):
        self.ready={"A5":True,"CC-3":True}
        self.generation={"A5":"fixture-w1","CC-3":"fixture-c1"}
        self.receipts={}
        self.ends=set()
        self.deliveries=[]
        self.end_mode="exact"
        self.next_outcome="SENT"
        self.before_finish=None

    def observe(self,target):
        ready=self.ready[target.agent]
        return Observation(target,"READY" if ready else "BUSY",time.monotonic(),
                           self.generation[target.agent],True,ready,ready,True)

    def deliver(self,claim,observation,authorize):
        target=observation.target
        if not authorize():
            return Delivery(target,observation.generation,"NOT_SENT",True,claim["event_id"],claim["lease"])
        self.deliveries.append(claim["event_id"])
        self.ready[target.agent]=False
        outcome=self.next_outcome
        if outcome=="SENT":
            self.receipts[claim["event_id"]]=(target,observation.generation)
        if self.before_finish is not None:
            self.before_finish(claim)
        return Delivery(target,observation.generation,outcome,outcome in ("SENT","INPUT_ACTION_CONFIRMED"),claim["event_id"],claim["lease"])

    def end(self,agent,event_id,corr):
        target,g=self.receipts[event_id]
        assert target.agent==agent
        self.ends.add((event_id,corr,g))
        self.ready[agent]=True

    def ended(self,target,event_id,corr,generation):
        # Separate simulated fixture truth, not a released DB state or a
        # generic READY observation. Wrong generation/correlation never settle.
        if (event_id,corr,generation) not in self.ends or not self.ready[target.agent]:
            return None
        g=self.generation[target.agent]
        mode=self.end_mode
        return FixtureTurnEnd(target,event_id,
            "wrong-turn" if mode=="wrong-correlation" else corr,g,
            time.monotonic()-30 if mode=="stale" else time.monotonic(),
            True,mode!="busy",mode!="restricted")


class SelfHostingMonitorTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root=Path(td.name)
        self.repo=self.root/"source"
        self.repo.mkdir()
        self.git("init","-b","main")
        self.git("config","user.email","fixture@example.invalid")
        self.git("config","user.name","Fixture")
        self.doc=self.publish("docs/task.md","Fixture task")
        self.checkout=self.root/"checkout"
        cc.git(self.root,"clone",str(self.repo),str(self.checkout))
        original=cc.git
        def local_git(path,*args):
            if args==("remote","get-url","origin"):
                return "https://github.com/"+REPO+".git"
            return original(path,*args)
        p=patch.object(cc,"git",side_effect=local_git)
        p.start()
        self.addCleanup(p.stop)
        self.sources=[dict(checkout=str(self.checkout),repository=REPO,project=P,branch="main",event_directory="events")]
        self.home=self.root/"operator"
        self.home.mkdir()
        self.path=self.home/DB
        self.q=cc.Queue(self.path,reference_format="plain")
        (self.home/CONFIG).write_text(json.dumps({"sources":self.sources}),encoding="utf-8")
        # These are disposable fixture-only credentials, never real account
        # secrets. Existing scoped authentication derives actor from stdin.
        self.tokens={"A5":"A"*43,"CC-3":"B"*43}
        grants=[]
        for actor,role,url,recipient in (("A5","worker",W,"CC-3"),("CC-3","coordinator",C,"A5")):
            grants.append(dict(token_sha256=hashlib.sha256(self.tokens[actor].encode()).hexdigest(),
                project=P,agent=actor,role=role,route_sha256=route_digest(url),expires_at=int(time.time())+600,
                actions=["send","reserve","resume-status","cancel-resume"],recipients=[recipient],
                event_types=["REPORT_READY","CHECKPOINT_READY","TURN_RELEASED"]+(["TASK_ASSIGNED"] if actor=="CC-3" else [])))
        (self.home/POLICY).write_text(json.dumps({"version":1,"grants":grants}),encoding="utf-8")
        self.q.register(P,"A5",W,True)
        self.q.register(P,"CC-3",C,True)
        self.q.set_turn_role(P,"A5","executor")
        self.q.set_turn_role(P,"CC-3","conductor")
        self.q.enable_turn_budget(6)
        self.q.pause(False)
        self.adapter=FixtureAdapter()
        self.monitor=self.new_monitor()

    def git(self,*args):
        return cc.git(self.repo,*args)

    def publish(self,path,body):
        f=self.repo/path
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(body if isinstance(body,str) else json.dumps(body),encoding="utf-8")
        self.git("add",path)
        self.git("commit","-m","fixture "+path)
        return self.git("rev-parse","HEAD")

    def event(self,eid,sender,recipient,corr,*,kind="TASK_ASSIGNED",release=None,task="T"):
        body=dict(schema_version=2,event_id=eid,project_id=P,sender=sender,recipient=recipient,
                  type=kind,task_id=task,correlation_id=corr,created_at="2026-12-02T00:00:00Z",
                  document=dict(repository=REPO,commit=self.doc,path="docs/task.md"),
                  release_turn=release is not None,release_correlation_id=release,requires_user=False)
        path="events/"+eid+".json"
        pin=self.publish(path,body)
        ref=dict(project=P,sender=sender,recipient=recipient,event_id=eid,correlation_id=corr,
                 release_correlation_id=release,repository=REPO,commit=pin,path=path)
        return ref

    def new_monitor(self):
        return Monitor(self.q,self.adapter,fixture=True,resume_hooks=QueueResumeHooks(lambda obs: True),
                       fixture_turn_end=self.adapter.ended)

    def submit(self,ref,*,resume=False,actor=None):
        args=["--scoped","--home",str(self.home)]
        if resume:args.append("reserve")
        for key in ("recipient","event_id","correlation_id","repository","commit","path","release_correlation_id"):
            if ref[key] is not None:args.extend(["--"+key.replace("_","-"),ref[key]])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc=(resume_agent.main if resume else send_message.main)(args,stdin=io.StringIO(self.tokens[actor or ref["sender"]]))
        result=json.loads(out.getvalue())
        self.assertEqual(rc,2 if result["result"]=="REJECTED" else 0)
        return result

    def ingest(self,*args,**kwargs):
        self.assertEqual(self.submit(self.event(*args,**kwargs))["result"],"ACCEPTED")

    def checkpoint(self,n,corr):
        ref=self.event("checkpoint"+str(n),"A5","CC-3","cp"+str(n),kind="CHECKPOINT_READY",release=corr)
        self.assertEqual(self.submit(ref,resume=True)["result"],"ACCEPTED")
        return ref

    def correlation(self,event_id):
        with self.q.db() as c:
            return json.loads(c.execute("SELECT body FROM events WHERE id=?",(event_id,)).fetchone()[0])["correlation_id"]

    def delivered(self,eid=None):
        result=self.monitor.tick()
        self.assertEqual(result.status,"DELIVERED",result)
        if eid is not None:self.assertEqual(result.event_id,eid)
        return result.event_id

    def start_worker(self):
        self.ingest("initial","CC-3","A5","turn0")
        self.delivered("initial")
        self.adapter.ready["CC-3"]=False # conductor is independently unavailable
        self.assertEqual(self.q.turn_budget_status()["active"],1)

    def test_two_resumes_report_next_assignment_same_monitor_and_queue(self):
        self.start_worker()
        prior="initial"
        corr="turn0"
        resume_ids=[]
        for n in (1,2):
            ref=self.checkpoint(n,corr)
            self.assertEqual(self.submit(ref,resume=True)["result"],"DUPLICATE")
            self.assertEqual(self.monitor.tick().status,"WAITING")
            self.assertEqual(self.q.turn_budget_status()["active"],1)
            if n==2:
                # The durable intent and generation binding survive exclusive
                # restart; recovery pauses before deliberate fixture resume.
                self.q=cc.Queue(self.path,reference_format="plain")
                self.q.recover()
                self.monitor=self.new_monitor()
                self.assertEqual(self.monitor.tick().status,"PAUSED")
                self.q.pause(False)
            self.adapter.end("A5",prior,corr)
            eid=self.delivered()
            self.assertTrue(eid.startswith(cc.LOCAL_RESUME_PREFIX))
            self.assertNotIn(eid,resume_ids)
            resume_ids.append(eid)
            self.assertEqual(self.q.turn_budget_status()["active"],1)
            prior=eid
            corr=self.correlation(eid)
        self.ingest("final","A5","CC-3","report",kind="REPORT_READY",release=corr)
        self.adapter.end("A5",prior,corr)
        self.adapter.ready["CC-3"]=True
        # Checkpoints are ordinary queued notifications in the existing
        # contract; they remain FIFO and must also be settled, not discarded.
        for eid,turn in (("checkpoint1","cp1"),("checkpoint2","cp2")):
            self.delivered(eid)
            self.ingest("release-"+eid,"CC-3","A5","end-"+eid,kind="TURN_RELEASED",release=turn)
            self.adapter.end("CC-3",eid,turn)
        self.delivered("final")
        self.ingest("next","CC-3","A5","turn-next",release="report",task="T")
        self.adapter.end("CC-3","final","report")
        self.delivered("next")
        self.assertEqual(self.adapter.deliveries,["initial",*resume_ids,"checkpoint1","checkpoint2","final","next"])
        self.assertEqual(self.q.resume_targets(),[])
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        self.assertEqual(self.monitor.tick().status,"WAITING")

    def test_generic_ready_stale_wrong_generation_and_wrong_correlation_do_not_free(self):
        self.start_worker()
        self.checkpoint(1,"turn0")
        self.adapter.ready["A5"]=True
        self.assertEqual(self.monitor.tick().status,"WAITING")
        self.adapter.end("A5","initial","turn0")
        for mode in ("wrong-correlation","stale","busy","restricted"):
            self.adapter.end_mode=mode
            self.assertEqual(self.monitor.tick().status,"WAITING")
            self.assertEqual(self.q.turn_budget_status()["active"],1)
        self.adapter.end_mode="exact"
        self.adapter.generation["A5"]="changed"
        self.assertEqual(self.monitor.tick().status,"WAITING")
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        self.adapter.generation["A5"]="fixture-w1"
        self.assertTrue(self.delivered().startswith(cc.LOCAL_RESUME_PREFIX))

    def test_generation_changes_after_exact_end_but_before_promotion(self):
        self.start_worker()
        self.checkpoint(1,"turn0")
        self.adapter.end("A5","initial","turn0")
        original=self.adapter.ended
        def drift(*args):
            proof=original(*args)
            # Old turn really ended, but the next readiness probe sees a
            # different fixture generation. The old intent cannot follow it.
            self.adapter.generation["A5"]="replacement"
            return proof
        self.monitor.fixture_turn_end=drift
        self.assertEqual(self.monitor.tick().status,"WAITING")
        self.assertEqual(self.q.turn_budget_status()["active"],0)
        with self.q.db() as c:
            row=c.execute("SELECT state,reason FROM cc_resume_intents WHERE checkpoint='checkpoint1'").fetchone()
            self.assertEqual(tuple(row),("INVALIDATED","GENERATION_CHANGED"))
        self.assertEqual(self.adapter.deliveries,["initial"])

    def test_scoped_wrappers_fail_closed_with_wrong_actor_and_never_create_legacy_db(self):
        ref=self.event("initial","CC-3","A5","turn0")
        self.assertEqual(self.submit(ref,actor="A5")["result"],"REJECTED")
        self.assertEqual(self.q.state()["events"],[])
        self.assertFalse((self.home/"queue.sqlite3").exists())
        self.assertEqual(self.submit(ref)["result"],"ACCEPTED")
        self.assertFalse((self.home/"queue.sqlite3").exists())

    def test_uncertain_delivery_pauses_and_never_promotes_resume(self):
        self.ingest("initial","CC-3","A5","turn0")
        self.adapter.next_outcome="UNCERTAIN"
        self.assertEqual(self.monitor.tick().status,"RECONCILE_REQUIRED")
        self.assertTrue(self.q.state()["paused"])
        ref=self.event("cp","A5","CC-3","cp1",kind="CHECKPOINT_READY",release="turn0")
        accepted=self.submit(ref,resume=True)
        self.assertEqual((accepted["result"],accepted["resume_state"]),("ACCEPTED","AWAITING_RECEIPT"))
        self.q=cc.Queue(self.path,reference_format="plain")
        self.q.recover()
        self.monitor=self.new_monitor()
        self.assertEqual(self.monitor.tick().status,"PAUSED")
        self.assertEqual(self.submit(ref,resume=True)["resume_state"],"AWAITING_RECEIPT")
        self.assertEqual(self.adapter.deliveries,["initial"])
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        # Reopening the queue or manually unpausing cannot turn a checkpoint
        # into receipt evidence. The monitor pauses again and never sends.
        self.q.pause(False)
        self.assertEqual(self.monitor.tick().status,"RECONCILE_REQUIRED")
        self.assertEqual(self.adapter.deliveries,["initial"])
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM events WHERE local_resume=1").fetchone()[0],0)

    def test_checkpoint_arrives_before_delivery_settlement(self):
        self.ingest("initial","CC-3","A5","turn0")
        self.adapter.ready["CC-3"]=False
        def early(claim):
            ref=self.event("early-cp","A5","CC-3","cp-early",kind="CHECKPOINT_READY",release="turn0")
            result=self.submit(ref,resume=True)
            self.assertEqual((result["result"],result["resume_state"]),("ACCEPTED","AWAITING_RECEIPT"))
            self.assertEqual(self.q.turn_budget_status()["active"],1)
            self.assertIsNone(self.q.claim(True,available={W}))
        self.adapter.before_finish=early
        self.delivered("initial")
        self.adapter.before_finish=None
        self.assertEqual(self.monitor.tick().status,"WAITING")
        self.adapter.end("A5","initial","turn0")
        self.assertTrue(self.delivered().startswith(cc.LOCAL_RESUME_PREFIX))
        self.assertEqual(len(self.adapter.deliveries),2)

    def test_awaiting_receipt_cancel_is_durable_and_not_promoted(self):
        self.ingest("initial","CC-3","A5","turn0")
        self.adapter.next_outcome="UNCERTAIN"
        self.assertEqual(self.monitor.tick().status,"RECONCILE_REQUIRED")
        ref=self.event("cp-cancel","A5","CC-3","cp1",kind="CHECKPOINT_READY",release="turn0")
        self.assertEqual(self.submit(ref,resume=True)["resume_state"],"AWAITING_RECEIPT")
        from cc_requests import inspect_resume
        self.assertEqual(inspect_resume(self.q,P,"A5","turn0",cancel="CANCELLED")["resume_state"],"INVALIDATED")
        self.assertEqual(self.submit(ref,resume=True)["resume_state"],"INVALIDATED")
        self.assertTrue(self.q.state()["paused"])

    def test_service_latch_blocks_observation_dispatch_and_release(self):
        self.start_worker()
        self.checkpoint(1,"turn0")
        self.adapter.end("A5","initial","turn0")
        self.q.record_service_limit()
        self.assertEqual(self.monitor.tick().status,"PAUSED")
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        self.assertEqual(self.adapter.deliveries,["initial"])
        with self.assertRaises(ValueError):self.q.pause(False)
        self.q.clear_service_limit(operator_confirmed=True)
        self.assertEqual(self.monitor.tick().status,"PAUSED")
        self.q.pause(False)
        self.assertTrue(self.delivered().startswith(cc.LOCAL_RESUME_PREFIX))

    def test_live_and_unbudgeted_monitor_are_not_enabled(self):
        with self.assertRaises(ValueError):
            Monitor(self.q,self.adapter,fixture_turn_end=self.adapter.ended)
        other=cc.Queue(self.root/"unbudgeted.db")
        m=Monitor(other,self.adapter,fixture=True,resume_hooks=QueueResumeHooks(lambda obs: True),
                  fixture_turn_end=self.adapter.ended)
        self.assertEqual(m.tick().status,"BUDGET_REQUIRED")


    def test_operator_owns_same_queue_runtime_and_joins_before_restart(self):
        self.ingest("initial","CC-3","A5","turn0")
        with exclusive_home(self.home):
            op=Operator(self.home,fixture=True,fixture_adapter=self.adapter,
                        fixture_turn_end=self.adapter.ended,fixture_lifecycle_clear=lambda obs:True)
            self.assertEqual(op.dispatcher.queue.path,self.path)
            self.assertIs(op.dispatcher.queue,op.q)
            # Disable Git polling only in this test: immutable input already
            # traverses the actual scoped send script; no remote poll required.
            with patch.object(op,"poll_all"):
                with op.running():
                    self.assertTrue(op.q.state()["paused"])
                    self.assertFalse((self.home/"queue.sqlite3").exists())
                    with self.assertRaises(ValueError):
                        with op.running():pass
                    with self.assertRaises(ValueError):
                        op.action(dict(action="claim",event="initial",ready="yes"))
                    op.q.pause(False)
                    deadline=time.monotonic()+5
                    while time.monotonic()<deadline and op.q.state()["events"][0]["state"]!="DELIVERED":
                        time.sleep(.02)
                    self.assertEqual(op.q.state()["events"][0]["state"],"DELIVERED")
                    self.assertEqual(op.q.turn_budget_status()["active"],1)
                self.assertFalse(op._runtime_thread.is_alive())
                self.assertTrue(op.q.state()["paused"])
                self.assertEqual(op.runtime_status(),"STOPPED")
        with exclusive_home(self.home):
            reopened=Operator(self.home)
            with patch.object(reopened,"poll_all"):
                with reopened.running():
                    self.assertEqual(reopened.dispatcher.tick().status,"MANUAL_ONLY")
                    self.assertTrue(reopened.q.state()["paused"])
                    self.assertEqual(reopened.q.turn_budget_status()["active"],1)
        self.assertEqual(self.adapter.deliveries,["initial"])

    def test_input_action_is_not_receipt_and_blocks_new_claim(self):
        self.ingest("initial","CC-3","A5","turn0")
        self.adapter.next_outcome="INPUT_ACTION_CONFIRMED"
        self.assertEqual(self.monitor.tick().status,"RECONCILE_REQUIRED")
        self.assertTrue(self.q.state()["paused"])
        e=self.q.state()["events"][0]
        self.assertEqual((e["state"],e["detail"]),("UNCERTAIN","INPUT_ACTION_CONFIRMED"))
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        ref=self.event("cp-action","A5","CC-3","cp",kind="CHECKPOINT_READY",release="turn0")
        self.assertEqual(self.submit(ref,resume=True)["resume_state"],"AWAITING_RECEIPT")
        self.assertEqual(self.monitor.tick().status,"PAUSED")
        self.assertEqual(self.adapter.deliveries,["initial"])
        self.assertEqual(self.q.turn_budget_status()["active"],1)

    def test_monitor_tick_is_single_owner_and_default_injection_denied(self):
        self.ingest("initial","CC-3","A5","turn0")
        self.adapter.before_finish=lambda claim:self.assertEqual(self.monitor.tick().status,"RUNTIME_BUSY")
        self.delivered("initial")
        self.assertEqual(self.adapter.deliveries,["initial"])
        with self.assertRaises(ValueError):
            Operator(self.home,fixture_adapter=self.adapter,
                     fixture_turn_end=self.adapter.ended,fixture_lifecycle_clear=lambda obs:True)
        with self.assertRaises(ValueError):
            Operator(self.home,fixture=True,fixture_adapter=self.adapter)


    def test_operator_composes_c2_adapter_on_same_queue_and_resumes(self):
        self.ingest("initial","CC-3","A5","turn0")
        self.adapter.ready["CC-3"]=False
        grants={a:TransportBinding(Target(P,a,u),self.adapter.generation[a],h*32,time.monotonic()+120,True)
                for a,u,h in (("A5",W,"a"),("CC-3",C,"b"))}
        observed={}
        def binding(target,generation):
            return grants.get(target.agent)
        def invoke(cmd,authorize):
            if not authorize():
                return dict(taken=True,status="NOT_SENT",result=dict(status="NOT_SENT",
                    reason="PRECONDITION_FAILED",compositionAttempted=False,sendInvoked=False,background=None))
            # Independent disposable fixture ground truth, not a live input.
            with op.q.db() as c:
                row=c.execute("SELECT lease,body FROM events WHERE id=?",(cmd.event_id,)).fetchone()
                lease=row["lease"]
                body=json.loads(row["body"])
            target=cmd.target
            generation=self.adapter.generation[target.agent]
            self.adapter.receipts[cmd.event_id]=(target,generation)
            self.adapter.deliveries.append(cmd.event_id)
            self.adapter.ready[target.agent]=False
            digest=hashlib.sha256(cmd.prompt.encode()).hexdigest()
            # Simulated independent observed input, plus a real disposable
            # immutable Git receipt. No evidence is echoed from the reader's
            # expectation or a live chat.
            receipt={k:body[k] for k in ("project_id","task_id","event_id","correlation_id","sender","recipient","document")}
            receipt.update(receipt_source="NEW_CHAT_INPUT",manual_relay=False,attempt=1,
                           generation_sha256=hashlib.sha256(generation.encode()).hexdigest(),prompt_sha256=digest)
            commit=self.publish("receipts/"+cmd.event_id+".json",receipt)
            observed[cmd.event_id]=InputWitness(target,generation,cmd.event_id,cmd.correlation_id,
                lease,digest,time.monotonic(),commit,True,False)
            return dict(taken=True,status="INPUT_ACTION_CONFIRMED",result=dict(
                status="INPUT_ACTION_CONFIRMED",reason="SEND_CLICK_RETURNED",compositionAttempted=True,
                sendInvoked=True,background=True))
        sources=dict(observe_fixture=self.adapter.observe,bind_fixture=binding,
                     invoke_fixture=invoke,witness_fixture=observed.get)
        def wait_event(predicate):
            # Allow disposable Git/SQLite I/O; no change to receipt or
            # readiness freshness. This deadline is only the test harness.
            deadline=time.monotonic()+15
            while time.monotonic()<deadline:
                rows=op.q.state()["events"]
                for row in rows:
                    if predicate(row):return row
                time.sleep(.02)
            self.fail("expected state not reached")
        with exclusive_home(self.home):
            op=Operator(self.home,fixture=True,fixture_sources=sources,
                        fixture_turn_end=self.adapter.ended,fixture_lifecycle_clear=lambda obs:True)
            self.assertIsInstance(op.dispatcher.adapter,SharedMV3Adapter)
            self.assertIs(op.dispatcher.adapter.queue,op.q)
            self.assertIsInstance(op.dispatcher.adapter.receipt_source,ReceiptSource)
            self.assertIs(op.dispatcher.adapter.receipt_source.queue,op.q)
            self.assertIs(op.dispatcher.queue,op.q)
            with patch.object(op,"poll_all"):
                with op.running():
                    op.q.pause(False)
                    wait_event(lambda row:row["id"]=="initial" and row["state"]=="DELIVERED")
                    self.checkpoint(1,"turn0")
                    self.assertEqual(op.q.turn_budget_status()["active"],1)
                    self.adapter.end("A5","initial","turn0")
                    resumed=wait_event(lambda row:row["id"].startswith(cc.LOCAL_RESUME_PREFIX)
                                      and row["state"]=="DELIVERED")
                    self.assertEqual(self.adapter.deliveries,["initial",resumed["id"]])
                    self.assertEqual(op.q.turn_budget_status()["active"],1)
                    self.assertFalse((self.home/"queue.sqlite3").exists())
            self.assertFalse(op._runtime_thread.is_alive())
        with self.assertRaises(ValueError):
            Operator(self.home,fixture_sources=sources,fixture_turn_end=self.adapter.ended,
                     fixture_lifecycle_clear=lambda obs:True)


    def test_operator_stop_fences_pending_authorization_and_releases_only_no_effect(self):
        self.ingest("initial","CC-3","A5","turn0")
        with exclusive_home(self.home):
            op=Operator(self.home,fixture=True,fixture_adapter=self.adapter,
                        fixture_turn_end=self.adapter.ended,fixture_lifecycle_clear=lambda obs:True)
            entered=threading.Event()
            refused=threading.Event()
            def stop_before_effect(claim,obs,authorize):
                page=op.render()
                self.assertNotIn('id="message"',page)
                self.assertNotIn('id="copy"',page)
                self.assertNotIn(claim["lease"],page)
                entered.set()
                op.stop.set()
                with self.assertRaises(ValueError):
                    op.action(dict(action="pause",value="0"))
                if not authorize():
                    refused.set()
                    return Delivery(obs.target,obs.generation,"NOT_SENT",True,claim["event_id"],claim["lease"])
                raise AssertionError("stop request failed to fence authorization")
            self.adapter.deliver=stop_before_effect
            with patch.object(op,"poll_all"):
                with op.running():
                    op.q.pause(False)
                    self.assertTrue(entered.wait(5))
                    self.assertTrue(refused.wait(5))
                self.assertFalse(op._runtime_thread.is_alive())
                self.assertTrue(op.q.state()["paused"])
                self.assertEqual(op.q.state()["events"][0]["state"],"QUEUED")
                self.assertEqual(op.q.turn_budget_status()["active"],0)
        self.assertEqual(self.adapter.deliveries,[])
