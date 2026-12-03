"""New receipt source only: real disposable Git objects and Queue, no browser."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import command_center as cc
from agent_monitor import Target, Observation
from cc_shared_transport import ReceiptExpectation
from cc_receipt_source import ReceiptSource, InputWitness, sha256
from cc_requests import reserve_resume
from turn_budget import bind_fixture_claim

P="RECEIPT-FIXTURE"
REPO="Fixture/Receipt"
W="http://127.0.0.1:8765/fixture/w"
C="http://127.0.0.1:8765/fixture/c"
def event(eid,s,r,corr,doc,kind="TASK_ASSIGNED",release=None):
    return dict(schema_version=2,event_id=eid,project_id=P,sender=s,recipient=r,
        type=kind,task_id="T",correlation_id=corr,created_at="2026-12-03T00:00:00Z",
        document=dict(repository=REPO,commit=doc,path="docs/task.md"),
        release_turn=release is not None,release_correlation_id=release,requires_user=False)

class ReceiptTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root=Path(td.name)
        self.repo=root/"source";self.repo.mkdir()
        self.git("init","-b","main")
        self.git("config","user.name","Receipt Fixture")
        self.git("config","user.email","receipt@example.invalid")
        self.doc=self.publish("docs/task.md","Task")
        self.e=event("task","C","W","turn0",self.doc)
        self.publish("events/task.json",self.e)
        checkout=root/"checkout"
        cc.git(root,"clone",str(self.repo),str(checkout))
        original=cc.git
        def fixture_git(path,*args):
            if args==("remote","get-url","origin"):
                return "https://github.com/"+REPO
            return original(path,*args)
        p=patch.object(cc,"git",side_effect=fixture_git);p.start();self.addCleanup(p.stop)
        self.sources=[dict(checkout=str(checkout),repository=REPO,project=P,branch="main",event_directory="events")]
        self.q=cc.Queue(root/"queue.sqlite",reference_format="plain")
        self.q.register(P,"W",W,True);self.q.register(P,"C",C,True)
        self.q.set_turn_role(P,"W","executor");self.q.set_turn_role(P,"C","conductor")
        self.q.enable_turn_budget(6);self.q.pause(False)
        self.q.ingest(self.e,REPO)
        self.target=Target(P,"W",W)
        self.job=self.q.claim(True,available={W},event_id="task")
        with self.q.db() as c:
            self.assertTrue(bind_fixture_claim(c,self.job,self.target,"w1"))
        self.witnesses={}
        self.reader=ReceiptSource(self.q,self.sources,witness_reader=self.witnesses.get)

    def git(self,*args):return cc.git(self.repo,*args)
    def publish(self,path,value):
        f=self.repo/path;f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(value if isinstance(value,str) else json.dumps(value),encoding="utf-8")
        self.git("add","--",path);self.git("commit","-qm","fixture "+path)
        return self.git("rev-parse","HEAD")

    def obs(self):
        return Observation(self.target,"READY",time.monotonic(),"w1",True,True,True,True)

    def prepare(self):
        p=self.reader.prepare(self.job,self.obs())
        self.assertIsNotNone(p)
        x=ReceiptExpectation(self.target,"w1",self.job["event_id"],p.correlation_id,
                             self.job["lease"],sha256(self.job["prompt"]),time.monotonic())
        return p,x

    def body(self,p):
        e=self.e
        return dict(**{k:e[k] for k in ("project_id","task_id","event_id","correlation_id","sender","recipient","document")},
            receipt_source="NEW_CHAT_INPUT",manual_relay=False,attempt=1,
            generation_sha256=sha256(p.generation),prompt_sha256=p.prompt_sha256)

    def record(self,p,x,**changes):
        body=self.body(p);body.update(changes)
        commit=self.publish(p.receipt_path,body)
        self.witnesses[p.event_id]=InputWitness(x.target,x.generation,x.event_id,x.correlation_id,
            x.lease,x.prompt_sha256,time.monotonic(),commit,True,False)
        return commit

    def test_exact_receipt_and_adapter_bridge_no_queue_mutation(self):
        p,x=self.prepare()
        commit=self.record(p,x)
        before=self.q.state()
        result=self.reader.review(p,x)
        self.assertEqual((result.status,result.receipt_commit),("RECEIPT_VERIFIED",commit))
        receipt=self.reader.fixture_receipt(p,x)
        self.assertTrue(receipt.verified)
        self.assertEqual(receipt.lease,x.lease)
        self.assertEqual(self.q.state(),before)
        self.assertEqual(self.q.turn_budget_status()["active"],1)

    def test_cooperative_match_without_independent_source_is_unknown(self):
        p,x=self.prepare();self.record(p,x)
        self.witnesses.clear()
        result=self.reader.review(p,x)
        self.assertEqual((result.status,result.cooperative_match),("UNKNOWN",True))
        self.assertIsNone(self.reader.fixture_receipt(p,x))

    def test_manual_relay_and_other_recipient_rejected(self):
        p,x=self.prepare();self.record(p,x,manual_relay=True,recipient="C")
        result=self.reader.review(p,x)
        self.assertEqual((result.status,result.cooperative_match),("UNKNOWN",False))

    def test_receipt_rewrite_even_restored_rejected(self):
        p,x=self.prepare();self.record(p,x)
        b=self.body(p)
        self.publish(p.receipt_path,dict(b,recipient="C"))
        self.publish(p.receipt_path,b)
        self.assertFalse(self.reader.review(p,x).cooperative_match)

    def test_prior_receipt_rejected_before_authorization(self):
        self.publish("receipts/task.json",{"old":True})
        self.assertIsNone(self.reader.prepare(self.job,self.obs()))

    def test_generation_or_lease_witness_mismatch(self):
        p,x=self.prepare();self.record(p,x)
        self.witnesses[p.event_id]=replace(self.witnesses[p.event_id],generation="old")
        r=self.reader.review(p,x)
        self.assertEqual((r.status,r.cooperative_match),("UNKNOWN",True))
        self.assertEqual(self.reader.review(p,replace(x,lease="f"*48)).status,"UNKNOWN")

    def test_duplicate_keys_rejected(self):
        p,x=self.prepare()
        s=json.dumps(self.body(p))
        self.publish(p.receipt_path,s[:-1]+',"attempt":1}')
        self.assertFalse(self.reader.review(p,x).cooperative_match)

    def test_uncertain_same_reservation_read_only_and_settled_rejected(self):
        p,x=self.prepare();self.record(p,x)
        self.q.finish(p.event_id,p.lease,"UNCERTAIN","INPUT_ACTION_CONFIRMED")
        self.assertEqual(self.reader.review(p,x).status,"RECEIPT_VERIFIED")
        self.assertTrue(self.q.state()["paused"])
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        self.q.reconcile(p.event_id,"SENT")  # explicit test controller, not receipt source
        self.assertEqual(self.reader.review(p,x).status,"UNKNOWN")

    def test_stale_independent_observation_and_manual_relay_rejected(self):
        p,x=self.prepare();self.record(p,x)
        w=self.witnesses[p.event_id]
        for bad in (replace(w,observed_at=x.authorized_at-1),
                    replace(w,observed_at=time.monotonic()-60),
                    replace(w,observed_transport_input=False),
                    replace(w,manual_relay=True)):
            self.witnesses[p.event_id]=bad
            r=self.reader.review(p,x)
            self.assertEqual((r.status,r.cooperative_match),("UNKNOWN",True))

    def test_independent_source_failure_is_unknown(self):
        p,x=self.prepare();self.record(p,x)
        def unavailable(*args):
            raise RuntimeError("fixture source unavailable")
        reader=ReceiptSource(self.q,self.sources,witness_reader=unavailable)
        r=reader.review(p,x)
        self.assertEqual((r.status,r.cooperative_match,r.reason),
                         ("UNKNOWN",True,"INDEPENDENT_INPUT_SOURCE_UNAVAILABLE"))
        reader=ReceiptSource(self.q,self.sources,generation_reader=unavailable)
        self.assertIsNone(reader.prepare(self.job,self.obs()))

    def test_real_route_without_independent_generation_source_is_unknown(self):
        with tempfile.TemporaryDirectory() as td:
            q=cc.Queue(Path(td)/"q.db",reference_format="plain")
            target=Target(P,"W","https://chatgpt.com/c/00000000-0000-0000-0000-000000000001")
            q.register(P,"W",target.url);q.register(P,"C",C,True)
            q.set_turn_role(P,"W","executor");q.set_turn_role(P,"C","conductor")
            q.enable_turn_budget(6);q.pause(False);q.ingest(self.e,REPO)
            job=q.claim(False,available={target.url},event_id="task")
            self.assertIsNotNone(job)  # local claim only, no browser/transport
            obs=Observation(target,"READY",time.monotonic(),"unknown",True,True,True,True)
            self.assertIsNone(ReceiptSource(q,self.sources).prepare(job,obs))

    def test_local_resume_uses_pinned_checkpoint_not_public_local_event(self):
        self.q.finish("task",self.job["lease"],"SENT")
        cp=event("cp","W","C","report1",self.doc,"CHECKPOINT_READY","turn0")
        self.publish("events/cp.json",cp)
        with patch("cc_requests.verified_event",return_value=cp):
            self.assertEqual(reserve_resume(self.q,[],repository=REPO)["result"],"ACCEPTED")
        self.q.confirm_turn_end(P,"W","turn0",operator_confirmed_inactive=True)
        eid=self.q.promote_resume(self.obs(),lifecycle_clear=True)
        self.assertIsNotNone(eid)
        self.job=self.q.claim(True,available={W},event_id=eid,resume_observation=self.obs(),
                              resume_lifecycle_clear=True)
        self.assertIsNotNone(self.job)
        with self.q.db() as c:
            self.assertTrue(bind_fixture_claim(c,self.job,self.target,"w1"))
            self.e=json.loads(c.execute("SELECT body FROM events WHERE id=?",(eid,)).fetchone()[0])
        p,x=self.prepare()
        self.assertEqual(p.source_event_id,"cp")
        self.assertTrue(self.q.authorize_resume(self.job,self.obs(),lifecycle_clear=True))
        self.record(p,x)
        self.assertEqual(self.reader.review(p,x).status,"RECEIPT_VERIFIED")

if __name__=="__main__":
    unittest.main()
