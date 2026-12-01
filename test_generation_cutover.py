"""DEC-010: isolated managed fixture handoff; real Git objects and SQLite.
No browser action, real producer identity, transport or OS isolation.
"""
import dataclasses
import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import test_generation_turns as fixture
import command_center as cc
import chat_lifecycle as cl
import generation_ingress as gi
import generation_turns as gt
import generation_cutover as gc
import cc_requests as cr

P,W,C,OLD,TOKEN,REPO,CT=(fixture.P,fixture.W,fixture.C,fixture.OLD,
                            fixture.TOKEN,fixture.REPO,fixture.CT)
NEW="http://127.0.0.1:8765/fixture/w2"
NW="N"*43
NC="M"*43

class CutoverTests(unittest.TestCase):
    # Reuse setup/helpers, not prior accepted test methods.
    setUp=fixture.TurnTests.setUp
    git=fixture.TurnTests.git
    publish=fixture.TurnTests.publish
    make_grant=fixture.TurnTests.make_grant
    write_policy=fixture.TurnTests.write_policy
    write_source=fixture.TurnTests.write_source
    cli=fixture.TurnTests.cli
    reject=fixture.TurnTests.reject
    rows=fixture.TurnTests.rows
    receipts=fixture.TurnTests.receipts
    init_turns=fixture.TurnTests.init_turns
    event=fixture.TurnTests.event
    send=fixture.TurnTests.send
    claim=fixture.TurnTests.claim
    start=fixture.TurnTests.start
    finish=fixture.TurnTests.finish
    reconcile=fixture.TurnTests.reconcile
    release=fixture.TurnTests.release
    attempt=fixture.TurnTests.attempt
    states=fixture.TurnTests.states

    def params(self,cp,*,req="r2",gen="g2",prev="g1"):
        checkpoint={k:cp[k] for k in ("repository","commit","path")}
        boot=self.publish("bootstrap/"+req+".json",dict(schema_version=1,project=P,agent=W,
            request_id=req,generation=gen,predecessor=prev,role="worker",label="Successor",
            checkpoint=checkpoint,instruction=self.instruction))
        return dict(project=P,agent=W,request_id=req,generation=gen,predecessor=prev,
                    role="worker",label="Successor",bootstrap=boot,checkpoint=checkpoint,
                    managed_fixture=True)

    def prepare(self,args=None):
        return self.l.prepare(self.sources,**(args or self.args))

    def stage(self,url=NEW,req="r2"):
        return self.l.stage(req,url,operator_confirmed=True,managed_fixture=True)

    def approval(self,**changes):
        with self.q.db() as c:
            r=c.execute("SELECT manifest_digest FROM cl_generations WHERE request_id='r2'").fetchone()
        a=cl.FixtureApproval("r2","g1",cr.route_digest(OLD),cr.route_digest(NEW),r[0],"cp",
            old_inactive=True,old_retired=True,source_drained=True,no_conflict=True,
            successor_registered=True,bootstrap_completed=True,successor_inactive=True,
            no_draft=True,service_clear=True)
        return dataclasses.replace(a,**changes)

    def activate(self,approval=None):
        return self.l.activate(self.sources,"r2",NEW,approval or self.approval(),managed_fixture=True)

    def close(self):
        return gi.close_fixture(self.q,P,operator_confirmed=True)

    def state(self):
        with self.q.db() as c:
            p=gi.project_row(c,P)
            a=c.execute("SELECT url,state FROM agents WHERE project=? AND id=?",(P,W)).fetchone()
            return dict(epoch=p["epoch"],gate=p["gate"],route=a["url"],agent=a["state"],
                paused=c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0],
                grants=[dict(x) for x in c.execute("SELECT * FROM gi_grants ORDER BY credential_id")])

    def settled(self,*,early=False,queued=False):
        j=self.start()
        if not early:self.finish(j,"SENT")
        cp,res=self.release(j,"cp",kind="CHECKPOINT_READY")
        self.assertEqual(res[1]["result"],"ACCEPTED",res)
        if early:self.finish(j,"SENT")
        if queued:
            _,self.next=self.event("next")
            self.assertEqual(self.send(self.next)[1]["result"],"ACCEPTED")
        self.cp=cp
        self.args=self.params(cp)
        return j

    def staged(self,*,queued=False):
        j=self.settled(queued=queued)
        self.close()
        self.assertEqual(self.prepare()["state"],"PREPARED")
        self.assertEqual(self.stage()["state"],"STAGED")
        return j

    def fresh(self,*,only_c=False):
        newc=self.make_grant(NC,agent="C",role="coordinator",route_sha256=cr.route_digest(C),
                recipients=[W],event_types=["TASK_ASSIGNED","REPORT_READY","TURN_RELEASED"])
        neww=self.make_grant(NW,route_sha256=cr.route_digest(NEW))
        self.policy.extend([newc,neww]);self.write_policy()
        gi.approve_grant(self.q,newc,operator_confirmed=True)
        if not only_c:gi.approve_grant(self.q,neww,operator_confirmed=True)
        return neww,newc

    def test_exact_cutover_preserves_history_and_new_generation_claim(self):
        j=self.staged(queued=True)
        oldrows=self.rows();oldreceipts=self.receipts();oldattempt=self.attempt()
        self.assertEqual(self.state()["route"],OLD)
        self.assertEqual(self.activate()["state"],"ACTIVE")
        s=self.state()
        self.assertEqual((s["epoch"],s["gate"],s["route"],s["paused"]),(3,0,NEW,"1"))
        self.assertEqual(self.l.status("r1")["state"],"RETIRED")
        self.assertEqual(self.l.current_generation(P,W,cr.route_digest(NEW)),"g2")
        self.assertIsNone(self.l.current_generation(P,W,cr.route_digest(OLD)))
        self.assertEqual(self.rows(),oldrows);self.assertEqual(self.receipts(),oldreceipts)
        self.assertEqual(self.attempt(),oldattempt)
        self.assertTrue(all(g["revoked"] for g in s["grants"] if g["generation"]=="g1"))
        with self.q.db() as c:
            h=c.execute("SELECT * FROM gc_handoffs WHERE request_id='r2'").fetchone()
            self.assertEqual((h["attempt"],h["prepared_epoch"],h["completed_epoch"]),
                             (j["fixture_attempt"],2,3))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM agents WHERE project=? AND id=?",(P,W)).fetchone()[0],1)
            self.assertEqual(c.execute("SELECT resource FROM resource_requirements WHERE project=? AND agent=?",(P,W)).fetchone()[0],"resource-a")
            self.assertEqual(c.execute("SELECT state FROM cc_resume_intents WHERE project=? AND agent=? AND release_id=?",(P,W,"corr-task")).fetchone()[0],"INVALIDATED")
        self.q=cc.Queue(self.q.path);self.l=cl.ChatLifecycle(self.q,fixture=True)
        self.assertEqual(self.activate()["state"],"ACTIVE")
        self.assertEqual(self.state()["epoch"],3)
        with self.assertRaises(ValueError):gi.open_fixture(self.q,P,operator_confirmed=True)
        self.q.pause(False)
        self.assertIsNone(gt.claim_fixture(self.q,"next",NEW,operator_confirmed=True))
        self.q.pause(True)
        nw,nc=self.fresh(only_c=True)
        with self.assertRaises(ValueError):gi.open_fixture(self.q,P,operator_confirmed=True)
        self.assertEqual(self.state()["gate"],0)
        gi.approve_grant(self.q,nw,operator_confirmed=True)
        gi.open_fixture(self.q,P,operator_confirmed=True)
        self.reject(self.send(self.cp,j["fixture_attempt"],token=TOKEN))
        self.reject(self.send(self.cp,j["fixture_attempt"],token=NW))
        self.reject(self.send(self.next,token=CT))
        self.q.pause(False)
        self.assertIsNone(self.q.claim(True))
        new=gt.claim_fixture(self.q,"next",NEW,operator_confirmed=True)
        self.assertIsNotNone(new)
        self.assertNotEqual(new["fixture_attempt"],j["fixture_attempt"])
        with self.q.db() as c:
            t=c.execute("SELECT * FROM gt_attempts WHERE event_id='next'").fetchone()
            self.assertEqual((t["generation"],t["epoch"]),("g2",3))
        with self.assertRaises(ValueError):self.finish(j,"SENT")
        _,late=self.event("late",sender=W,release="corr-task",kind="CHECKPOINT_READY")
        self.reject(self.send(late,j["fixture_attempt"],token=NW))
        self.reject(self.send(late,new["fixture_attempt"],token=NW))
        self.finish(new,"SENT")
        _,rel=self.event("newrel",sender=W,release="corr-next",kind="TURN_RELEASED")
        self.assertEqual(self.send(rel,new["fixture_attempt"],token=NW)[1]["result"],"ACCEPTED")
        self.assertEqual(self.attempt(),oldattempt)
        self.assertEqual(self.l.current_generation(P,W,cr.route_digest(NEW)),"g2")

    def test_open_gate_and_missing_explicit_managed_flag_denied(self):
        self.settled()
        self.q.pause(True)
        with self.assertRaises(ValueError):self.prepare()
        self.close()
        with self.assertRaises(ValueError):self.prepare(dict(self.args,managed_fixture=False))
        self.prepare()
        with self.assertRaises(ValueError):
            self.l.stage("r2",NEW,operator_confirmed=True)
        self.stage()
        with self.assertRaises(ValueError):
            self.l.activate(self.sources,"r2",NEW,self.approval())
        self.assertEqual(self.state()["route"],OLD)

    def test_exact_checkpoint_pin_and_source_required(self):
        self.settled();self.close()
        later=self.publish("docs/later.md","later")
        # Same body at a later commit is not the admitted receipt pin.
        args=self.params(dict(self.cp,commit=later["commit"]),req="bad",gen="badgen")
        with self.assertRaises(ValueError):self.prepare(args)
        changed=dict(self.source,allowed_event_ids=["cp"])
        with self.assertRaises(ValueError):
            self.l.prepare([changed],**self.args)
        self.assertEqual(self.prepare()["state"],"PREPARED")

    def test_unadmitted_checkpoint_cannot_authorize(self):
        j=self.start();self.finish(j,"SENT")
        self.release(j) # TURN_RELEASED, not CHECKPOINT_READY
        _,cp=self.event("cp",sender=W,release="corr-task",kind="CHECKPOINT_READY")
        self.reject(self.send(cp,j["fixture_attempt"]))
        self.args=self.params(cp);self.close()
        self.assertEqual(cc.poll(self.q,self.source)["admission_required"],1)
        with self.assertRaises(ValueError):self.prepare()
        self.assertEqual(self.state()["route"],OLD)

    def test_close_with_early_checkpoint_allows_exact_settlement(self):
        j=self.start()
        cp,res=self.release(j,"cp",kind="CHECKPOINT_READY")
        self.assertEqual(res[1]["result"],"ACCEPTED")
        self.args=self.params(cp)
        self.close()
        with self.assertRaises(ValueError):self.prepare()
        self.assertEqual(self.states(),("DISPATCHING","DISPATCHING",1))
        self.finish(j,"SENT")
        self.assertEqual(self.states(),("IDLE","DELIVERED",0))
        self.prepare();self.stage()
        self.assertEqual(self.activate()["state"],"ACTIVE")

    def test_closed_uncertain_requires_exact_paused_reconciliation(self):
        j=self.start()
        cp,res=self.release(j,"cp",kind="CHECKPOINT_READY")
        self.assertEqual(res[1]["result"],"ACCEPTED")
        self.args=self.params(cp);self.close()
        self.finish(j,"NOT_SENT")
        self.assertEqual(self.states(),("UNCERTAIN","UNCERTAIN",1))
        with self.assertRaises(ValueError):self.prepare()
        with self.assertRaises(ValueError):self.reconcile(j,"NOT_SENT")
        self.reconcile(j,"SENT")
        self.prepare();self.stage()
        self.assertEqual(self.activate()["state"],"ACTIVE")

    def test_revoke_working_without_release_stays_closed_and_locked(self):
        j=self.start();self.finish(j,"SENT")
        gi.revoke_grant(self.q,self.grant,operator_confirmed=True)
        cp,res=self.release(j,"cp",kind="CHECKPOINT_READY")
        self.reject(res);self.args=self.params(cp)
        with self.assertRaises(ValueError):self.prepare()
        with self.assertRaises(ValueError):gi.open_fixture(self.q,P,operator_confirmed=True)
        with self.assertRaises(ValueError):self.reconcile(j,"SENT")
        with self.assertRaises(ValueError):self.reconcile(j,"NOT_SENT")
        self.assertEqual(self.states(),("WORKING","DELIVERED",1))
        self.assertEqual((self.state()["gate"],self.state()["route"]),(0,OLD))
        self.assertIsNone(self.attempt()["release_id"])

    def test_cutover_atomic_rollback_after_epoch_revocation_and_route(self):
        self.staged(queued=True)
        before=self.state();rows=self.rows();receipts=self.receipts();attempt=self.attempt()
        with self.q.db() as c:
            c.execute("""CREATE TRIGGER fixture_abort BEFORE UPDATE OF state ON cl_generations
              WHEN NEW.generation='g2' AND NEW.state='ACTIVE'
              BEGIN SELECT RAISE(ABORT,'rollback'); END""")
        with self.assertRaises(sqlite3.IntegrityError):self.activate()
        self.assertEqual(self.state(),before)
        self.assertEqual(self.rows(),rows);self.assertEqual(self.receipts(),receipts)
        self.assertEqual(self.attempt(),attempt)
        self.assertEqual(self.l.status("r2")["state"],"STAGED")
        with self.q.db() as c:
            self.assertIsNone(c.execute("SELECT completed_epoch FROM gc_handoffs WHERE request_id='r2'").fetchone()[0])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM log WHERE action='managed-cutover-fence'").fetchone()[0],0)
            c.execute("DROP TRIGGER fixture_abort")
        self.assertEqual(self.activate()["state"],"ACTIVE")

    def test_stale_epoch_during_git_verification(self):
        self.staged()
        original=cl.verify
        def race(*args,**kwargs):
            result=original(*args,**kwargs)
            self.close()
            return result
        with patch.object(cl,"verify",side_effect=race):
            with self.assertRaises(ValueError):self.activate()
        self.assertEqual((self.state()["epoch"],self.state()["route"]),(3,OLD))
        with self.assertRaises(ValueError):self.stage()
        self.assertEqual(self.l.cancel("r2",operator_confirmed_no_external_effect=True,managed_fixture=True)["state"],"CANCELLED")

    def test_uncertain_stage_blocks_reopen_restart_and_route_reuse(self):
        self.staged()
        self.l.mark_uncertain("r2",managed_fixture=True)
        self.q=cc.Queue(self.q.path);self.l=cl.ChatLifecycle(self.q,fixture=True)
        self.assertIsNone(self.l.current_generation(P,W,cr.route_digest(OLD)))
        with self.assertRaises(ValueError):self.activate()
        with self.assertRaises(ValueError):gi.open_fixture(self.q,P,operator_confirmed=True)
        with self.assertRaises(ValueError):self.l.cancel("r2",managed_fixture=True)
        self.assertEqual(self.l.cancel("r2",operator_confirmed_no_external_effect=True,managed_fixture=True)["state"],"CANCELLED")
        self.assertEqual(self.l.current_generation(P,W,cr.route_digest(OLD)),"g1")
        self.assertEqual(self.state()["gate"],0)
        args=self.params(self.cp,req="r3",gen="g3")
        self.prepare(args)
        with self.assertRaises(ValueError):self.stage(req="r3")

    def test_concurrent_cutover_once(self):
        self.staged()
        approval=self.approval()
        def one(_):
            try:return self.activate(approval)["state"]
            except ValueError:return "REJECTED"
        with ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(one,range(2)))
        self.assertIn("ACTIVE",result)
        self.assertEqual(self.state()["epoch"],3)
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM log WHERE action='managed-cutover-fence'").fetchone()[0],1)

    def test_fresh_grant_policy_removed_and_legacy_resume_denied(self):
        self.staged();self.activate()
        nw,nc=self.fresh()
        self.policy.remove(nw);self.write_policy()
        with self.assertRaises(ValueError):gi.open_fixture(self.q,P,operator_confirmed=True)
        self.assertEqual(self.state()["gate"],0)
        self.policy.append(nw);self.write_policy()
        gi.open_fixture(self.q,P,operator_confirmed=True)
        self.reject(self.cli(NW,"resume-status","--release-correlation-id","corr-task"))
        with self.assertRaises(ValueError):
            cr.inspect_resume(self.q,P,W,"corr-task")
        self.assertEqual(self.q.resume_targets(),[])

if __name__=="__main__":
    unittest.main()
