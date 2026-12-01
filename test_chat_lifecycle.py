"""DEC-006 isolated fixture. Real local Git objects and SQLite transactions.
No browser, real chat, service access or network: only the origin URL check is
stubbed so the configured trusted source uses a disposable local remote.
"""
import contextlib
import dataclasses
import hashlib
import json
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import agent_control as ac
import command_center as cc
import chat_lifecycle as cl
import cc_requests as cr
from agent_monitor import Observation,Target

REPO="Fixture/Lifecycle"
OLD="http://127.0.0.1:8765/fixture/w1"
NEW="http://127.0.0.1:8765/fixture/w2"
OTHER="http://127.0.0.1:8765/fixture/other"
C="http://127.0.0.1:8765/fixture/c"
LIVE="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
P="P"
W="W"

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.repo=self.root/"source"
        self.repo.mkdir()
        self.git("init","-b","main")
        self.git("config","user.email","fixture@example.invalid")
        self.git("config","user.name","Fixture")
        self.instruction=self.publish_file("docs/task.md","Fixture instructions")
        self.checkout=self.root/"checkout"
        cc.git(self.root,"clone",str(self.repo),str(self.checkout))
        self.sources=[dict(checkout=str(self.checkout),repository=REPO,project=P,branch="main",event_directory="events")]
        original=cc.git
        def git_fixture(path,*args):
            if args==("remote","get-url","origin"):
                return "https://github.com/"+REPO+".git"
            return original(path,*args)
        p=patch.object(cc,"git",side_effect=git_fixture)
        p.start()
        self.addCleanup(p.stop)
        self.home=self.root/"operator"
        self.home.mkdir()
        self.q=cc.Queue(self.home/ac.DB)
        for a,u in ((W,OLD),("C",C),("Other",OTHER)):
            self.q.register(P,a,u,True)
        self.l=cl.ChatLifecycle(self.q,fixture=True)
        self.initial=self.manifest("r1","g1",None,None,label="W generation 1")
        self.l.adopt(self.sources,project=P,agent=W,request_id="r1",generation="g1",
                     role="worker",label="W generation 1",bootstrap=self.initial,
                     expected_route_digest=cr.route_digest(OLD),operator_confirmed=True)

    def git(self,*args):
        return cc.git(self.repo,*args)

    def publish_file(self,path,data):
        f=self.repo/path
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(data if isinstance(data,str) else json.dumps(data),encoding="utf-8")
        self.git("add",path)
        self.git("commit","-m","fixture "+path)
        return dict(repository=REPO,commit=self.git("rev-parse","HEAD"),path=path)

    def event(self,id,*,sender="C",recipient=W,corr="turn1",release=None,kind="TASK_ASSIGNED",task="T"):
        body=dict(schema_version=2,event_id=id,project_id=P,sender=sender,recipient=recipient,
                  type=kind,task_id=task,correlation_id=corr,release_correlation_id=release,
                  release_turn=release is not None,requires_user=False,
                  created_at="2026-12-01T00:00:00Z",document=self.instruction)
        ref=self.publish_file("events/"+id+".json",body)
        args=dict(project=P,sender=sender,recipient=recipient,event_id=id,correlation_id=corr,
                  release_correlation_id=release,**ref)
        return body,ref,args

    def manifest(self,req,gen,prev,cp,*,label="Worker",role="worker",agent=W,**changes):
        m=dict(schema_version=1,project=P,agent=agent,request_id=req,generation=gen,
               predecessor=prev,role=role,label=label,checkpoint=cp,instruction=self.instruction)
        m.update(changes)
        return self.publish_file("bootstrap/"+req+".json",m)

    def start_turn(self,*,id="task1",corr="turn1",url=OLD):
        self.q.pause(False)
        _,_,args=self.event(id,corr=corr)
        cr.send(self.q,self.sources,**args)
        job=self.q.claim(True,available={url})
        self.assertEqual(job["event_id"],id)
        self.q.finish(id,job["lease"],"SENT")
        return job

    def checkpoint(self,*,id="cp1",release="turn1",corr="report1",resume=False):
        e,ref,args=self.event(id,sender=W,recipient="C",corr=corr,release=release,kind="CHECKPOINT_READY")
        if resume:
            result=cr.reserve_resume(self.q,self.sources,**args)
            self.assertEqual(result["resume_state"],"PENDING_APPROVAL",result)
        else:
            cr.send(self.q,self.sources,**args)
        return e,ref,args

    def setup_handoff(self,*,resume=False,promoted=False,stage=True):
        self.start_turn()
        self.cp,self.cp_ref,self.cp_args=self.checkpoint(resume=resume or promoted)
        if promoted:
            obs=Observation(Target(P,W,OLD),"READY",time.monotonic(),"fixture-document",
                            True,True,True,True)
            self.promoted=self.q.promote_resume(obs,lifecycle_clear=True)
            self.assertIsNotNone(self.promoted)
        self.q.pause(True)
        self.boot=self.manifest("r2","g2","g1",self.cp_ref,label="W generation 2")
        self.args=dict(project=P,agent=W,request_id="r2",generation="g2",predecessor="g1",
                       role="worker",label="W generation 2",bootstrap=self.boot,checkpoint=self.cp_ref)
        self.assertEqual(self.l.prepare(self.sources,**self.args)["state"],"PREPARED")
        if stage:
            self.assertEqual(self.l.stage("r2",NEW,operator_confirmed=True)["state"],"STAGED")
        return self.approval()

    def approval(self,**changes):
        with self.q.db() as c:
            r=c.execute("SELECT manifest_digest FROM cl_generations WHERE request_id='r2'").fetchone()
        a=cl.FixtureApproval("r2","g1",cr.route_digest(OLD),cr.route_digest(NEW),r[0],"cp1",
                             old_inactive=True,old_retired=True,source_drained=True,no_conflict=True,
                             successor_registered=True,bootstrap_completed=True,
                             successor_inactive=True,no_draft=True,service_clear=True)
        return dataclasses.replace(a,**changes)

    def route(self):
        with self.q.db() as c:
            return c.execute("SELECT url FROM agents WHERE project=? AND id=?",(P,W)).fetchone()[0]

    def rows(self):
        with self.q.db() as c:
            return {r["id"]:dict(r) for r in c.execute("SELECT * FROM events")}

    def generation(self,url):
        with self.q.db() as c:
            return cl.resolve_generation(c,P,W,cr.route_digest(url))

    def activate(self,approval=None):
        return self.l.activate(self.sources,"r2",NEW,approval or self.approval())

    def test_atomic_cutover_preserves_history_ordinary_queue_and_role(self):
        self.setup_handoff()
        e,ref,args=self.event("next",corr="turn2")
        cr.send(self.q,self.sources,**args)
        self.q.require_resource(P,W,"R")
        before=self.rows()
        self.assertEqual(self.generation(OLD),"g1")
        self.assertIsNone(self.generation(NEW))
        self.assertEqual(self.activate()["state"],"ACTIVE")
        self.assertEqual(self.route(),NEW)
        self.assertEqual(self.generation(NEW),"g2")
        self.assertIsNone(self.generation(OLD))
        self.assertEqual(self.l.status("r1")["state"],"RETIRED")
        self.assertEqual(self.rows(),before)
        self.assertTrue(self.q.state()["paused"])
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM agents WHERE project=? AND id=?",(P,W)).fetchone()[0],1)
            self.assertEqual(c.execute("SELECT resource FROM resource_requirements WHERE project=? AND agent=?",(P,W)).fetchone()[0],"R")
        self.q.pause(False)
        job=self.q.claim(True,available={NEW})
        self.assertEqual((job["url"],job["event_id"]),(NEW,"next"))
        self.q.finish(job["event_id"],job["lease"],"SENT")

    def test_duplicate_prepare_stage_activate_and_restart(self):
        self.setup_handoff()
        self.l=cl.ChatLifecycle(cc.Queue(self.q.path),fixture=True)
        self.assertEqual(self.l.prepare(self.sources,**self.args)["state"],"STAGED")
        self.assertEqual(self.l.stage("r2",NEW,operator_confirmed=True)["state"],"STAGED")
        a=self.approval()
        self.assertEqual(self.activate(a),self.activate(a))
        self.l=cl.ChatLifecycle(cc.Queue(self.q.path),fixture=True)
        self.assertEqual(self.generation(NEW),"g2")
        self.assertEqual(self.l.prepare(self.sources,**self.args)["state"],"ACTIVE")
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM log WHERE action='lifecycle-handoff'").fetchone()[0],1)

    def test_conflicting_pending_generation_or_request(self):
        self.setup_handoff(stage=False)
        bootstrap=self.manifest("r3","g3","g1",self.cp_ref)
        with self.assertRaises(ValueError):
            self.l.prepare(self.sources,**dict(self.args,request_id="r3",generation="g3",label="Worker",bootstrap=bootstrap))
        with self.assertRaises(ValueError):
            self.l.prepare(self.sources,**dict(self.args,label="wrong"))
        self.assertEqual(self.route(),OLD)

    def test_duplicate_route_and_real_url_rejected(self):
        self.setup_handoff(stage=False)
        for route in (OLD,OTHER,LIVE,"http://127.0.0.1:99999/fixture/x"):
            with self.subTest(route=route),self.assertRaises(ValueError):
                self.l.stage("r2",route,operator_confirmed=True)
        self.l.stage("r2",NEW,operator_confirmed=True)
        with self.assertRaises(ValueError):
            self.l.stage("r2","http://127.0.0.1:8765/fixture/changed",operator_confirmed=True)
        self.q.register(P,"Conflict",NEW,True)
        with self.assertRaises(ValueError):
            self.activate()
        self.assertEqual(self.route(),OLD)

    def test_actual_old_grant_rejected_new_grant_accepted(self):
        self.setup_handoff()
        (self.home/ac.CONFIG).write_text(json.dumps({"sources":self.sources}),encoding="utf-8")
        oldtoken="A"*43
        newtoken="B"*43
        def grant(token,url):
            return dict(token_sha256=hashlib.sha256(token.encode()).hexdigest(),project=P,agent=W,
                        role="worker",route_sha256=cr.route_digest(url),expires_at=int(time.time())+600,
                        actions=["status"],recipients=["C"],event_types=["REPORT_READY"])
        old,new=grant(oldtoken,OLD),grant(newtoken,NEW)
        (self.home/ac.POLICY).write_text(json.dumps({"version":1,"grants":[old,new]}),encoding="utf-8")
        oldq=ac.ScopedQueue(self.home,old["token_sha256"],old,"status")
        newq=ac.ScopedQueue(self.home,new["token_sha256"],new,"status")
        with oldq.db() as c:
            self.assertEqual(cl.resolve_generation(c,P,W,old["route_sha256"]),"g1")
        with self.assertRaises(ValueError):
            with newq.db(): pass
        self.activate()
        with self.assertRaises(ValueError):
            with oldq.db(): pass
        with newq.db() as c:
            self.assertEqual(cl.resolve_generation(c,P,W,new["route_sha256"]),"g2")

    def test_pending_resume_invalidated_and_cannot_rebind(self):
        self.setup_handoff(resume=True)
        self.activate()
        r=cr.inspect_resume(self.q,P,W,"turn1")
        self.assertEqual((r["resume_state"],r["reason"]),("INVALIDATED","HANDOFF"))
        duplicate=cr.reserve_resume(self.q,self.sources,**self.cp_args)
        self.assertEqual(duplicate["resume_state"],"INVALIDATED")
        self.assertEqual(self.route(),NEW)

    def test_promoted_resume_cancelled_not_deleted(self):
        self.setup_handoff(promoted=True)
        before=self.rows()[self.promoted]
        self.assertEqual(before["state"],"QUEUED")
        self.activate()
        after=self.rows()[self.promoted]
        self.assertEqual(after["state"],"CANCELLED")
        self.assertEqual(after["body"],before["body"])
        self.assertEqual(after["digest"],before["digest"])
        self.assertEqual(cr.inspect_resume(self.q,P,W,"turn1")["resume_state"],"CANCELLED")
        self.assertEqual(cr.reserve_resume(self.q,self.sources,**self.cp_args)["resume_state"],"CANCELLED")

    def test_unregistered_old_checkpoint_gets_resume_tombstone(self):
        self.setup_handoff()
        self.activate()
        late=cr.reserve_resume(self.q,self.sources,**self.cp_args)
        self.assertEqual((late["result"],late["resume_state"],late["reason"]),("REJECTED","INVALIDATED","HANDOFF"))

    def test_incomplete_approval_and_wrong_binding_rejected(self):
        self.setup_handoff()
        for bad in (dict(old_inactive=False),dict(old_retired=False),dict(source_drained=False),
                    dict(no_conflict=False),dict(successor_registered=False),
                    dict(bootstrap_completed=False),dict(successor_inactive=False),
                    dict(no_draft=False),dict(service_clear=False),
                    dict(old_route_digest=cr.route_digest(OTHER)),dict(checkpoint_id="wrong"),
                    dict(bootstrap_digest="a"*64),dict(successor_route_digest=cr.route_digest(OTHER))):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                self.activate(self.approval(**bad))
        self.assertEqual(self.route(),OLD)

    def test_no_cutover_working_unknown_uncertain_or_unpaused(self):
        self.setup_handoff()
        for state in ("WORKING","UNKNOWN","UNCERTAIN","DISPATCHING","BLOCKED"):
            with self.q.db() as c:
                c.execute("UPDATE agents SET state=? WHERE project=? AND id=?",(state,P,W))
            with self.subTest(state=state),self.assertRaises(ValueError):
                self.activate()
        with self.q.db() as c:
            c.execute("UPDATE agents SET state='IDLE' WHERE project=? AND id=?",(P,W))
        self.q.pause(False)
        with self.assertRaises(ValueError):
            self.activate()
        self.assertEqual(self.route(),OLD)

    def test_no_cutover_resource_lock_or_unsettled_lease(self):
        self.setup_handoff()
        with self.q.db() as c:
            c.execute("INSERT INTO resource_locks VALUES('R',?,?,?)",(P,W,"turn1"))
        with self.assertRaises(ValueError):
            self.activate()
        with self.q.db() as c:
            c.execute("DELETE FROM resource_locks")
            c.execute("UPDATE events SET lease='synthetic' WHERE id='cp1'")
        with self.assertRaises(ValueError):
            self.activate()
        with self.q.db() as c:
            c.execute("UPDATE events SET lease=NULL,state='UNCERTAIN' WHERE id='cp1'")
        with self.assertRaises(ValueError):
            self.activate()
        self.assertEqual(self.route(),OLD)

    def test_newer_activity_invalidates_old_checkpoint(self):
        self.setup_handoff()
        self.start_turn(id="task2",corr="turn2")
        self.checkpoint(id="cp2",release="turn2",corr="report2")
        self.q.pause(True)
        with self.assertRaises(ValueError):
            self.activate()
        self.assertEqual(self.route(),OLD)

    def test_atomic_rollback_after_resume_cancel_and_route_update(self):
        self.setup_handoff(promoted=True)
        before=self.rows()
        with self.q.db() as c:
            c.execute("""CREATE TRIGGER fixture_abort BEFORE UPDATE OF state ON cl_generations
                      WHEN NEW.state='ACTIVE' AND NEW.generation='g2'
                      BEGIN SELECT RAISE(ABORT,'fixture rollback'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.activate()
        self.assertEqual(self.rows(),before)
        self.assertEqual(self.route(),OLD)
        self.assertEqual(self.generation(OLD),"g1")
        self.assertEqual(self.l.status("r2")["state"],"STAGED")
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT state FROM cc_resume_intents WHERE promoted_event=?",(self.promoted,)).fetchone()[0],"PROMOTED")
            c.execute("DROP TRIGGER fixture_abort")
        self.assertEqual(self.activate()["state"],"ACTIVE")

    def test_uncertain_persists_restart_and_needs_reconciliation(self):
        self.setup_handoff()
        self.l.mark_uncertain("r2")
        self.l=cl.ChatLifecycle(cc.Queue(self.q.path),fixture=True)
        self.assertIsNone(self.generation(OLD))
        self.assertIsNone(self.generation(NEW))
        self.assertTrue(self.q.state()["paused"])
        with self.assertRaises(ValueError):
            self.activate()
        with self.assertRaises(ValueError):
            self.l.cancel("r2")
        self.assertEqual(self.l.cancel("r2",operator_confirmed_no_external_effect=True)["state"],"CANCELLED")
        self.assertEqual(self.generation(OLD),"g1")
        bootstrap=self.manifest("r3","g3","g1",self.cp_ref)
        self.l.prepare(self.sources,**dict(self.args,request_id="r3",generation="g3",label="Worker",bootstrap=bootstrap))
        with self.assertRaises(ValueError):
            self.l.stage("r3",NEW,operator_confirmed=True)

    def test_retired_route_cannot_be_recycled_or_cancelled(self):
        self.setup_handoff()
        self.activate()
        with self.assertRaises(ValueError):
            self.l.cancel("r2",operator_confirmed_no_external_effect=True)
        self.start_turn(id="task2",corr="turn2",url=NEW)
        _,cp,_=self.checkpoint(id="cp2",release="turn2",corr="report2")
        self.q.pause(True)
        b=self.manifest("r3","g3","g2",cp)
        self.l.prepare(self.sources,project=P,agent=W,request_id="r3",generation="g3",predecessor="g2",
                       role="worker",label="Worker",bootstrap=b,checkpoint=cp)
        with self.assertRaises(ValueError):
            self.l.stage("r3",OLD,operator_confirmed=True)

    def test_manifest_and_checkpoint_verification_fail_closed(self):
        self.setup_handoff(stage=False)
        # Exact pinned event cannot be silently rewritten after preparation.
        rewritten=dict(self.cp,correlation_id="changed")
        self.publish_file(self.cp_ref["path"],rewritten)
        self.l.stage("r2",NEW,operator_confirmed=True)
        with self.assertRaises(ValueError):
            self.activate()
        self.assertEqual(self.route(),OLD)

    def test_invalid_ref_and_untrusted_source(self):
        self.setup_handoff(stage=False)
        for bad in (dict(self.boot,commit="a"*40),dict(self.boot,path="../private"),dict(self.boot,repository="Elsewhere/Repo")):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                self.l.prepare(self.sources,**dict(self.args,bootstrap=bad))
        with self.assertRaises(ValueError):
            self.l.prepare([],**self.args)

    def test_generation_resolver_readonly_and_mismatch(self):
        with self.q.db() as c:
            n=c.total_changes
            self.assertEqual(cl.resolve_generation(c,P,W,cr.route_digest(OLD)),"g1")
            self.assertIsNone(cl.resolve_generation(c,P,W,cr.route_digest(NEW)))
            self.assertIsNone(cl.resolve_generation(c,"Other",W,cr.route_digest(OLD)))
            self.assertIsNone(cl.resolve_generation(c,P,"Other",cr.route_digest(OTHER)))
            self.assertIsNone(cl.resolve_generation(c,P,W,"not-digest"))
            self.assertEqual(c.total_changes,n)
            c.execute("UPDATE agents SET url=? WHERE project=? AND id=?",(NEW,P,W))
            self.assertIsNone(cl.resolve_generation(c,P,W,cr.route_digest(NEW)))
        empty=cc.Queue(self.root/"uninitialized-lifecycle.sqlite")
        with empty.db() as c:
            self.assertIsNone(cl.resolve_generation(c,P,W,cr.route_digest(OLD)))
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='cl_generations'").fetchone())

    def test_fixture_only_initial_operator_binding(self):
        with self.assertRaises(ValueError):
            cl.ChatLifecycle(self.q)
        b=self.manifest("real","real-gen",None,None,agent="Real")
        self.q.register(P,"Real",LIVE)
        with self.assertRaises(ValueError):
            self.l.adopt(self.sources,project=P,agent="Real",request_id="real",generation="real-gen",
                         role="worker",label="Worker",bootstrap=b,expected_route_digest=cr.route_digest(LIVE),
                         operator_confirmed=True)
        self.assertIsNone(self.l.current_generation(P,"Real",cr.route_digest(LIVE)))

    def test_outputs_redacted_and_single_database(self):
        self.setup_handoff()
        result=self.activate()
        encoded=json.dumps(result)
        for secret in (OLD,NEW,cr.route_digest(OLD),cr.route_digest(NEW),str(self.root),
                       self.boot["path"],self.boot["commit"]):
            self.assertNotIn(secret,encoded)
        self.assertEqual([x.name for x in self.home.iterdir()],[ac.DB])

    def test_concurrent_activation_exactly_once(self):
        self.setup_handoff()
        a=self.approval()
        # Git fetch outside DB may collide on the same tracking ref; a failed
        # concurrent verification is a safe rejection. Never repeat the effect.
        def one(_):
            try:return self.activate(a)["state"]
            except ValueError:return "REJECTED"
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(one,range(2)))
        self.assertIn("ACTIVE",outcomes)
        self.assertEqual(self.generation(NEW),"g2")
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM log WHERE action='lifecycle-handoff'").fetchone()[0],1)


if __name__=="__main__":
    unittest.main()
