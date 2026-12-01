"""DEC-008: actual scoped CLI, Git pins and SQLite on isolated Windows fixtures.
Only the Git origin URL assertion is stubbed for a disposable local remote.
No browser, real credentials, remote mutation or actual chat.
"""
import contextlib
import hashlib
import io
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import agent_control as ac
import command_center as cc
import cc_requests as cr
import chat_lifecycle as cl
import generation_ingress as gi

P="P"
W="W"
REPO="Fixture/Ingress"
OLD="http://127.0.0.1:8765/fixture/w"
C="http://127.0.0.1:8765/fixture/c"
LIVE="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
TOKEN="A"*43
NEXT="B"*43

class IngressTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.repo=self.root/"source"
        self.repo.mkdir()
        self.git("init","-b","main")
        self.git("config","user.email","fixture@example.invalid")
        self.git("config","user.name","Fixture")
        self.instruction=self.publish("docs/task.md","Fixture")
        self.checkout=self.root/"checkout"
        cc.git(self.root,"clone",str(self.repo),str(self.checkout))
        self.source=dict(project=P,repository=REPO,branch="main",
                         checkout=str(self.checkout),event_directory="events")
        self.sources=[self.source]
        original=cc.git
        def local_git(path,*args):
            if args==("remote","get-url","origin"):
                return "https://github.com/"+REPO+".git"
            return original(path,*args)
        p=patch.object(cc,"git",side_effect=local_git)
        p.start()
        self.addCleanup(p.stop)
        self.home=self.root/"operator"
        self.home.mkdir()
        self.q=cc.Queue(self.home/ac.DB)
        self.q.register(P,W,OLD,True)
        self.q.register(P,"C",C,True)
        self.l=cl.ChatLifecycle(self.q,fixture=True)
        self.bootstrap=self.publish("bootstrap/r1.json",dict(schema_version=1,project=P,agent=W,
            request_id="r1",generation="g1",predecessor=None,role="worker",label="Worker",
            checkpoint=None,instruction=self.instruction))
        self.l.adopt(self.sources,project=P,agent=W,request_id="r1",generation="g1",
                     role="worker",label="Worker",bootstrap=self.bootstrap,
                     expected_route_digest=cr.route_digest(OLD),operator_confirmed=True)
        self.grant=self.make_grant(TOKEN)
        self.policy=[self.grant]
        self.write_policy()
        self.write_source()

    def git(self,*args):
        return cc.git(self.repo,*args)

    def publish(self,path,body):
        f=self.repo/path
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(body if isinstance(body,str) else json.dumps(body),encoding="utf-8")
        self.git("add",path)
        self.git("commit","-m","fixture "+path)
        return dict(repository=REPO,commit=self.git("rev-parse","HEAD"),path=path)

    def event(self,id="report",*,kind="REPORT_READY",corr=None,release=None,requires=False):
        e=dict(schema_version=2,event_id=id,project_id=P,sender=W,recipient="C",
               type=kind,task_id="T",correlation_id=corr or "corr-"+id,
               created_at="2026-12-01T00:00:00Z",document=self.instruction,
               release_turn=release is not None,release_correlation_id=release,requires_user=requires)
        ref=self.publish("events/"+id+".json",e)
        return e,dict(project=P,sender=W,recipient="C",event_id=id,
                      correlation_id=e["correlation_id"],release_correlation_id=release,**ref)

    def make_grant(self,token,**changes):
        g=dict(token_sha256=hashlib.sha256(token.encode()).hexdigest(),project=P,agent=W,
               role="worker",route_sha256=cr.route_digest(OLD),expires_at=int(time.time())+600,
               actions=["status","send","reserve","resume-status","cancel-resume"],
               recipients=["C"],event_types=["REPORT_READY","CHECKPOINT_READY","TURN_RELEASED","BLOCKED"])
        g.update(changes)
        return g

    def write_policy(self):
        (self.home/ac.POLICY).write_text(json.dumps({"version":1,"grants":self.policy}),encoding="utf-8")

    def write_source(self,source=None):
        (self.home/ac.CONFIG).write_text(json.dumps({"sources":[source or self.source]}),encoding="utf-8")

    def enable(self,*,open=True):
        gi.enable_fixture(self.q,self.source,operator_confirmed=True)
        gi.approve_grant(self.q,self.grant,operator_confirmed=True)
        if open:gi.open_fixture(self.q,P,operator_confirmed=True)

    def cli(self,token,*args):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            try:code=ac.main(["--home",str(self.home),*args],stdin=io.StringIO(token+"\n"))
            except SystemExit as exc:code=exc.code
        return code,json.loads(out.getvalue())

    def send(self,ref,token=TOKEN,action="send"):
        args=[action]
        for k in ("recipient","event_id","correlation_id","repository","commit","path","release_correlation_id"):
            if ref[k] is not None:args.extend(["--"+k.replace("_","-"),ref[k]])
        return self.cli(token,*args)

    def reject(self,result):
        self.assertEqual(result[0],2,result)
        self.assertEqual(result[1]["result"],"REJECTED")

    def rows(self):
        with self.q.db() as c:
            return [dict(r) for r in c.execute("SELECT * FROM events ORDER BY seq")]

    def receipts(self):
        with self.q.db() as c:
            return [dict(r) for r in c.execute("SELECT * FROM gi_receipts ORDER BY admission_seq")]

    def test_scoped_exact_admission_receipt_and_dedup(self):
        self.enable()
        e,ref=self.event()
        self.assertEqual(self.send(ref),(0,dict(result="ACCEPTED",event_id="report",queue_state="QUEUED")))
        self.assertEqual(self.send(ref)[1]["result"],"DUPLICATE")
        row=self.rows()[0]; receipt=self.receipts()[0]
        self.assertEqual((receipt["generation"],receipt["epoch"],receipt["commit_sha"],receipt["body_digest"],receipt["admission_seq"]),
                         ("g1",1,ref["commit"],row["digest"],row["seq"]))
        self.assertEqual(receipt["blob_sha"],self.git("rev-parse",ref["commit"]+":"+ref["path"]))
        self.assertEqual(receipt["source_digest"],gi.source_digest(self.source))
        self.assertEqual(receipt["route_digest"],cr.route_digest(OLD))
        self.assertNotIn(TOKEN,json.dumps(receipt))
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM log WHERE event='report'").fetchone()[0],1)
        self.assertEqual(self.q.pending_notices(True),[])

    def test_delayed_poll_is_discovery_only_even_after_restart(self):
        self.enable()
        e,ref=self.event()
        before=cc.poll(self.q,self.source)
        self.assertEqual((before["accepted"],before["admission_required"]),(0,1))
        self.assertEqual(self.rows(),[])
        self.q=cc.Queue(self.q.path)
        self.assertEqual(cc.poll(self.q,self.source)["admission_required"],1)
        self.assertEqual(self.send(ref)[1]["result"],"ACCEPTED")
        self.publish("docs/later.md","later")
        p=cc.poll(self.q,self.source)
        self.assertEqual((p["accepted"],p["duplicates"],p["admission_required"]),(0,1,0))
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(len(self.receipts()),1)

    def test_raw_and_legacy_entry_cannot_bypass(self):
        self.enable()
        e,ref=self.event()
        with self.assertRaises(ValueError):self.q.ingest(e,REPO)
        with self.assertRaises(ValueError):cr.send(self.q,self.sources,**ref)
        q=ac.ScopedQueue(self.home,self.grant["token_sha256"],self.grant,"send")
        with self.assertRaises(ValueError):q.ingest(e,REPO)
        self.assertEqual(self.rows(),[])
        self.assertEqual(self.receipts(),[])
        self.assertEqual(cc.poll(self.q,self.source)["admission_required"],1)

    def test_closed_gate_stale_epoch_and_no_downgrade(self):
        self.enable(open=False)
        _,ref=self.event()
        self.reject(self.send(ref))
        gi.open_fixture(self.q,P,operator_confirmed=True)
        gi.close_fixture(self.q,P,operator_confirmed=True)
        self.reject(self.send(ref))
        with self.assertRaises(ValueError):gi.open_fixture(self.q,P,operator_confirmed=True)
        with self.assertRaises(ValueError):gi.approve_grant(self.q,self.grant,operator_confirmed=True)
        new=self.make_grant(NEXT)
        self.policy.append(new);self.write_policy()
        gi.approve_grant(self.q,new,operator_confirmed=True)
        gi.open_fixture(self.q,P,operator_confirmed=True)
        self.reject(self.send(ref))
        self.assertEqual(self.send(ref,NEXT)[1]["result"],"ACCEPTED")
        self.assertEqual(self.receipts()[0]["epoch"],2)
        with self.assertRaises(ValueError):gi.enable_fixture(self.q,self.source,operator_confirmed=True)

    def test_revocation_before_new_policy_and_after_old_retry(self):
        self.enable()
        _,first=self.event("first")
        self.assertEqual(self.send(first)[1]["result"],"ACCEPTED")
        gi.revoke_grant(self.q,self.grant,operator_confirmed=True)
        self.reject(self.send(first))
        _,second=self.event("second")
        self.reject(self.send(second))
        new=self.make_grant(NEXT)
        self.policy.append(new);self.write_policy()
        gi.approve_grant(self.q,new,operator_confirmed=True)
        gi.open_fixture(self.q,P,operator_confirmed=True)
        self.reject(self.send(second))
        self.reject(self.send(first,NEXT)) # never re-attribute the old receipt
        self.assertEqual(self.send(second,NEXT)[1]["result"],"ACCEPTED")
        self.assertEqual([x["epoch"] for x in self.receipts()],[1,2])

    def test_unknown_grant_and_grant_scope_change(self):
        self.enable()
        _,ref=self.event()
        unknown=self.make_grant(NEXT)
        self.policy.append(unknown);self.write_policy()
        self.reject(self.send(ref,NEXT))
        self.policy[0]=dict(self.grant,expires_at=self.grant["expires_at"]+600)
        self.write_policy()
        self.reject(self.send(ref))
        self.assertEqual(self.rows(),[])

    def test_unknown_generation_and_route_mismatch(self):
        self.enable()
        _,ref=self.event()
        with self.q.db() as c:c.execute("UPDATE cl_generations SET state='RETIRED' WHERE generation='g1'")
        self.reject(self.send(ref))
        with self.q.db() as c:
            c.execute("UPDATE cl_generations SET state='ACTIVE' WHERE generation='g1'")
            c.execute("UPDATE agents SET url=? WHERE project=? AND id=?",
                      ("http://127.0.0.1:8765/fixture/drift",P,W))
        self.reject(self.send(ref))
        self.assertEqual(self.rows(),[])

    def test_revocation_during_verified_git_fetch(self):
        self.enable()
        _,ref=self.event()
        actual=gi.verify_pin
        def race(*args):
            result=actual(*args)
            gi.revoke_grant(self.q,self.grant,operator_confirmed=True)
            return result
        with patch.object(gi,"verify_pin",side_effect=race):
            self.reject(self.send(ref))
        self.assertEqual(self.rows(),[])
        self.assertEqual(self.receipts(),[])

    def test_conflicting_body_and_changed_pin(self):
        self.enable()
        e,ref=self.event()
        self.assertEqual(self.send(ref)[1]["result"],"ACCEPTED")
        other=self.publish("docs/later.md","new commit")
        self.reject(self.send(dict(ref,commit=other["commit"]))) # explicit pin differs
        modified=dict(e,task_id="changed")
        new=self.publish(ref["path"],modified)
        self.reject(self.send(dict(ref,commit=new["commit"]))) # same ID new body
        self.reject(self.send(ref)) # old blob no longer at trusted HEAD
        p=cc.poll(self.q,self.source)
        self.assertEqual((p["accepted"],p["rejected"]),(0,1))
        self.assertEqual(len(self.receipts()),1)
        self.assertEqual(json.loads(self.rows()[0]["body"]),e)

    def test_transaction_rollback_even_after_receipt_written(self):
        self.enable()
        _,ref=self.event()
        with self.q.db() as c:
            c.execute("""CREATE TRIGGER fixture_abort BEFORE INSERT ON log
                      WHEN NEW.event='report' BEGIN SELECT RAISE(ABORT,'rollback'); END""")
        self.reject(self.send(ref))
        self.assertEqual(self.rows(),[])
        self.assertEqual(self.receipts(),[])
        with self.q.db() as c:c.execute("DROP TRIGGER fixture_abort")
        self.assertEqual(self.send(ref)[1]["result"],"ACCEPTED")

    def test_immutable_receipt(self):
        self.enable()
        _,ref=self.event()
        self.send(ref)
        for sql in ("UPDATE gi_receipts SET epoch=9","DELETE FROM gi_receipts"):
            with self.subTest(sql=sql),self.assertRaises(sqlite3.IntegrityError):
                with self.q.db() as c:c.execute(sql)
        self.assertEqual(self.receipts()[0]["epoch"],1)

    def test_source_pins_and_config_mismatch(self):
        self.enable()
        _,ref=self.event()
        for bad in (dict(ref,commit="a"*40),dict(ref,path="events/other.json"),
                    dict(ref,correlation_id="wrong"),dict(ref,repository="Elsewhere/Repo")):
            with self.subTest(bad=bad),self.reject_context():
                self.reject(self.send(bad))
        changed=dict(self.source,allowed_event_ids=["report"])
        self.write_source(changed)
        self.reject(self.send(ref))
        self.assertEqual(cc.poll(self.q,changed)["rejected"],1)
        self.write_source()
        self.assertEqual(self.send(ref)[1]["result"],"ACCEPTED")

    @contextlib.contextmanager
    def reject_context(self):
        yield

    def test_duplicate_json_keys_rejected(self):
        self.enable()
        e,ref=self.event()
        raw=json.dumps(e)[:-1]+',"event_id":"report"}'
        changed=self.publish(ref["path"],raw)
        self.reject(self.send(dict(ref,commit=changed["commit"])))
        self.assertEqual(self.rows(),[])

    def test_managed_release_and_turn_operations_blocked(self):
        self.enable()
        _,normal=self.event("normal")
        self.assertEqual(self.send(normal)[1]["result"],"ACCEPTED")
        for id,kind,release,requires in (("cp","CHECKPOINT_READY","old-turn",False),
            ("rel","TURN_RELEASED","old-turn",False),("block","BLOCKED",None,True),
            ("release-report","REPORT_READY","old-turn",False)):
            e,ref=self.event(id,kind=kind,release=release,requires=requires)
            self.reject(self.send(ref))
            if kind=="CHECKPOINT_READY":
                self.reject(self.send(ref,action="reserve"))
                with self.assertRaises(ValueError):cr.reserve_resume(self.q,self.sources,**ref)
        self.assertEqual(len(self.rows()),1)
        self.q.pause(False)
        self.assertIsNone(self.q.claim(True))
        self.assertEqual(self.q.state()["targets"],[])
        self.assertEqual(self.q.resume_targets(),[])
        self.assertEqual(self.q.pending_notices(True),[])
        self.q.pause(True)
        with self.assertRaises(ValueError):cr.inspect_resume(self.q,P,W,"old-turn",cancel="HANDOFF")
        with self.assertRaises(ValueError):self.q.register(P,"NEW","http://127.0.0.1:8765/fixture/new",True)
        with self.assertRaises(ValueError):
            self.l.adopt(self.sources,project=P,agent=W,request_id="r1",generation="g1",
                         role="worker",label="Worker",bootstrap=self.bootstrap,
                         expected_route_digest=cr.route_digest(OLD),operator_confirmed=True)

    def test_finish_and_reconcile_fail_closed_even_on_inconsistent_rows(self):
        self.enable()
        _,ref=self.event()
        self.send(ref)
        with self.q.db() as c:
            c.execute("UPDATE events SET state='DISPATCHING',lease='fixture-lease' WHERE id='report'")
        with self.assertRaises(ValueError):self.q.finish("report","fixture-lease","SENT")
        with self.assertRaises(ValueError):self.q.recover()
        with self.q.db() as c:
            c.execute("UPDATE events SET state='UNCERTAIN',lease=NULL WHERE id='report'")
            c.execute("UPDATE agents SET state='UNCERTAIN' WHERE project=? AND id='C'",(P,))
        with self.assertRaises(ValueError):self.q.reconcile("report","SENT")
        self.assertEqual(self.rows()[0]["state"],"UNCERTAIN")

    def test_legacy_history_preserved_and_other_project_unaffected(self):
        e,ref=self.event("historical")
        self.assertEqual(cc.poll(self.q,self.source)["accepted"],1)
        self.assertNotIn("admission_required",cc.poll(self.q,self.source))
        before=self.rows()
        self.enable()
        self.assertEqual(self.rows(),before)
        self.assertEqual(self.receipts(),[])
        self.assertEqual(cc.poll(self.q,self.source)["duplicates"],1)
        self.reject(self.send(ref)) # no invented receipt for legacy history
        self.q.register("OTHER","A","http://127.0.0.1:8765/fixture/a",True)
        self.q.register("OTHER","B","http://127.0.0.1:8765/fixture/b",True)
        legacy=dict(e,event_id="other",project_id="OTHER",sender="A",recipient="B",
                    correlation_id="other-turn",schema_version=1)
        del legacy["release_correlation_id"]
        self.assertTrue(self.q.ingest(legacy,REPO))
        self.q.pause(False)
        job=self.q.claim(True)
        self.assertEqual(job["event_id"],"other")
        self.q.finish("other",job["lease"],"SENT")

    def test_optin_requires_fixture_and_quiescence(self):
        self.q.register("REAL","A",LIVE)
        with self.assertRaises(ValueError):gi.enable_fixture(self.q,dict(self.source,project="REAL"),operator_confirmed=True)
        with self.assertRaises(ValueError):gi.enable_fixture(self.q,self.source)
        self.q.pause(False)
        with self.assertRaises(ValueError):gi.enable_fixture(self.q,self.source,operator_confirmed=True)
        self.q.pause(True)
        with self.q.db() as c:c.execute("UPDATE agents SET state='WORKING' WHERE project=? AND id=?",(P,W))
        with self.assertRaises(ValueError):gi.enable_fixture(self.q,self.source,operator_confirmed=True)
        with self.q.db() as c:self.assertFalse(gi.managed(c,P))

    def test_managed_marker_without_metadata_never_falls_back(self):
        self.enable()
        e,ref=self.event()
        with self.q.db() as c:c.execute("DELETE FROM gi_projects WHERE project=?",(P,))
        self.reject(self.send(ref))
        with self.assertRaises(ValueError):self.q.ingest(e,REPO)
        self.assertEqual(self.rows(),[])

if __name__=="__main__":
    unittest.main()
