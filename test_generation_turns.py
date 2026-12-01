"""DEC-009 controlled fixture tests. No actual transport or host operations."""
import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import test_generation_ingress as fixture
import generation_turns as gt
import generation_ingress as gi
import command_center as cc
import cc_requests as cr

P,W,C,OLD,TOKEN,REPO=fixture.P,fixture.W,fixture.C,fixture.OLD,fixture.TOKEN,fixture.REPO
CT="C"*43

class TurnTests(unittest.TestCase):
    # Reuse setup/helpers, not the previously accepted test methods.
    setUp=fixture.IngressTests.setUp
    git=fixture.IngressTests.git
    publish=fixture.IngressTests.publish
    make_grant=fixture.IngressTests.make_grant
    write_policy=fixture.IngressTests.write_policy
    write_source=fixture.IngressTests.write_source
    cli=fixture.IngressTests.cli
    reject=fixture.IngressTests.reject
    rows=fixture.IngressTests.rows
    receipts=fixture.IngressTests.receipts

    def init_turns(self):
        boot=self.publish("bootstrap/c1.json",dict(schema_version=1,project=P,agent="C",
            request_id="c1",generation="gc",predecessor=None,role="coordinator",label="Coordinator",
            checkpoint=None,instruction=self.instruction))
        self.l.adopt(self.sources,project=P,agent="C",request_id="c1",generation="gc",
            role="coordinator",label="Coordinator",bootstrap=boot,
            expected_route_digest=cr.route_digest(C),operator_confirmed=True)
        self.cg=self.make_grant(CT,agent="C",role="coordinator",route_sha256=cr.route_digest(C),
            recipients=[W],event_types=["TASK_ASSIGNED","REPORT_READY","TURN_RELEASED"])
        self.policy.append(self.cg);self.write_policy()
        gi.enable_fixture(self.q,self.source,operator_confirmed=True)
        gt.enable_fixture(self.q,P,operator_confirmed=True)
        for g in self.policy:gi.approve_grant(self.q,g,operator_confirmed=True)
        gi.open_fixture(self.q,P,operator_confirmed=True)
        self.q.require_resource(P,W,"resource-a")

    def event(self,id,*,sender="C",corr=None,release=None,task="task",kind=None):
        recipient=W if sender=="C" else "C"
        e=dict(schema_version=2,event_id=id,project_id=P,sender=sender,recipient=recipient,
            type=kind or ("TURN_RELEASED" if release else "TASK_ASSIGNED" if sender=="C" else "REPORT_READY"),
            task_id=task,correlation_id=corr or "corr-"+id,created_at="2026-12-01T00:00:00Z",
            document=self.instruction,release_turn=release is not None,release_correlation_id=release,requires_user=False)
        ref=self.publish("events/"+id+".json",e)
        return e,dict(project=P,sender=sender,recipient=recipient,event_id=id,
            correlation_id=e["correlation_id"],release_correlation_id=release,**ref)

    def send(self,ref,attempt=None,token=None):
        args=["send"]
        for k in ("recipient","event_id","correlation_id","repository","commit","path","release_correlation_id"):
            if ref[k] is not None:args.extend(["--"+k.replace("_","-"),ref[k]])
        if attempt is not None:args.extend(["--fixture-attempt",attempt])
        return self.cli(token or (CT if ref["sender"]=="C" else TOKEN),*args)

    def claim(self,id="task"):
        return gt.claim_fixture(self.q,id,OLD,operator_confirmed=True)

    def start(self):
        self.init_turns()
        _,ref=self.event("task")
        self.assertEqual(self.send(ref)[1]["result"],"ACCEPTED")
        self.q.pause(False)
        j=self.claim()
        self.assertIsNotNone(j)
        return j

    def finish(self,j,outcome):
        gt.finish_fixture(self.q,j["event_id"],j["lease"],j["fixture_attempt"],outcome,operator_confirmed=True)

    def reconcile(self,j,outcome):
        gt.reconcile_fixture(self.q,j["event_id"],j["fixture_attempt"],outcome,operator_confirmed=True)

    def release(self,j,id="rel",**kwargs):
        _,ref=self.event(id,sender=W,release="corr-task",**kwargs)
        return ref,self.send(ref,j["fixture_attempt"])

    def attempt(self):
        with self.q.db() as c:return dict(c.execute("SELECT * FROM gt_attempts WHERE event_id='task'").fetchone())

    def states(self):
        with self.q.db() as c:
            a=c.execute("SELECT state,correlation FROM agents WHERE project=? AND id=?",(P,W)).fetchone()
            e=c.execute("SELECT state FROM events WHERE id='task'").fetchone()
            locks=c.execute("SELECT COUNT(*) FROM resource_locks WHERE project=?",(P,)).fetchone()[0]
        return a["state"],e["state"],locks

    def test_exact_claim_and_early_release_then_sent(self):
        j=self.start()
        t=self.attempt()
        self.assertEqual((t["generation"],t["correlation"],t["task"],t["attempt"]),
            ("g1","corr-task","task",j["fixture_attempt"]))
        self.assertEqual(t["lease_digest"],gt.hash_lease(j["lease"]))
        self.assertNotIn(j["lease"],json.dumps(t))
        ref,res=self.release(j)
        self.assertEqual(res[1]["result"],"ACCEPTED")
        self.assertEqual(self.states(),("DISPATCHING","DISPATCHING",1))
        self.assertEqual(self.attempt()["release_id"],"rel")
        self.finish(j,"SENT")
        self.assertEqual(self.states(),("IDLE","DELIVERED",0))
        self.assertEqual(self.attempt()["phase"],"RELEASED")
        self.assertEqual(self.send(ref,j["fixture_attempt"])[1]["result"],"DUPLICATE")
        self.reject(self.send(ref,"0"*48))
        self.assertIsNone(self.claim())

    def test_sent_then_release_and_duplicate(self):
        j=self.start();self.finish(j,"SENT")
        self.assertEqual(self.states(),("WORKING","DELIVERED",1))
        ref,res=self.release(j)
        self.assertEqual(res[1]["result"],"ACCEPTED")
        self.assertEqual(self.states(),("IDLE","DELIVERED",0))
        self.assertEqual(self.send(ref,j["fixture_attempt"])[1]["result"],"DUPLICATE")
        _,res=self.release(j,"rel2")
        self.reject(res)

    def test_early_release_conflicts_with_not_sent(self):
        j=self.start();self.release(j);self.finish(j,"NOT_SENT")
        self.assertEqual(self.states(),("UNCERTAIN","UNCERTAIN",1))
        self.assertTrue(self.q.state()["paused"])
        with self.assertRaises(ValueError):self.reconcile(j,"NOT_SENT")
        self.reconcile(j,"SENT")
        self.assertEqual(self.states(),("IDLE","DELIVERED",0))

    def test_not_sent_without_release_is_terminal_no_retry(self):
        j=self.start();self.finish(j,"NOT_SENT")
        self.assertEqual(self.states(),("IDLE","CANCELLED",0))
        self.assertEqual(self.attempt()["phase"],"CANCELLED")
        self.assertIsNone(self.claim())
        _,res=self.release(j);self.reject(res)
        _,same=self.event("replacement",corr="corr-task")
        self.reject(self.send(same))

    def test_uncertain_release_then_manual_reconcile(self):
        j=self.start();self.finish(j,"UNCERTAIN")
        self.assertEqual(self.states(),("UNCERTAIN","UNCERTAIN",1))
        ref,res=self.release(j);self.assertEqual(res[1]["result"],"ACCEPTED")
        self.assertEqual(self.states(),("UNCERTAIN","UNCERTAIN",1))
        self.q.pause(False)
        self.assertIsNone(self.claim())
        with self.assertRaises(ValueError):self.reconcile(j,"SENT")
        self.q.pause(True);self.reconcile(j,"SENT")
        self.assertEqual(self.states(),("IDLE","DELIVERED",0))

    def test_uncertain_without_release_reconcile_not_sent(self):
        j=self.start();self.finish(j,"UNCERTAIN");self.reconcile(j,"NOT_SENT")
        self.assertEqual(self.states(),("IDLE","CANCELLED",0))
        self.assertIsNone(self.claim())
        self.reject(self.release(j)[1])

    def test_wrong_attempt_correlation_task_and_sender(self):
        j=self.start()
        _,ref=self.event("rel",sender=W,release="corr-task")
        self.reject(self.send(ref))
        self.reject(self.send(ref,"f"*48))
        _,wrong=self.event("wrong",sender=W,release="other-corr")
        self.reject(self.send(wrong,j["fixture_attempt"]))
        _,wrong=self.event("wrongtask",sender=W,release="corr-task",task="another")
        self.reject(self.send(wrong,j["fixture_attempt"]))
        _,wrong=self.event("wrongactor",sender="C",release="corr-task")
        self.reject(self.send(wrong,j["fixture_attempt"]))
        with self.assertRaises(ValueError):
            gt.finish_fixture(self.q,"task",j["lease"],"0"*48,"SENT",operator_confirmed=True)
        with self.assertRaises(ValueError):
            gt.finish_fixture(self.q,"task","wrong",j["fixture_attempt"],"SENT",operator_confirmed=True)
        self.assertEqual(self.states(),("DISPATCHING","DISPATCHING",1))
        self.assertIsNone(self.attempt()["release_id"])

    def test_restart_recovers_exact_attempt_and_early_release(self):
        j=self.start();self.release(j)
        self.q=cc.Queue(self.q.path);self.q.recover()
        self.assertEqual(self.states(),("UNCERTAIN","UNCERTAIN",1))
        self.assertEqual(self.attempt()["attempt"],j["fixture_attempt"])
        self.assertEqual(self.attempt()["release_id"],"rel")
        self.reconcile(j,"SENT")
        self.assertEqual(self.states(),("IDLE","DELIVERED",0))

    def test_revoke_during_release_verification(self):
        j=self.start()
        _,ref=self.event("rel",sender=W,release="corr-task")
        actual=gi.verify_pin
        def race(*args):
            result=actual(*args)
            gi.revoke_grant(self.q,self.grant,operator_confirmed=True)
            return result
        with patch.object(gi,"verify_pin",side_effect=race):
            self.reject(self.send(ref,j["fixture_attempt"]))
        self.assertIsNone(self.attempt()["release_id"])
        self.reject(self.send(ref,j["fixture_attempt"]))
        self.finish(j,"NOT_SENT")
        self.assertEqual(self.states(),("IDLE","CANCELLED",0))

    def test_wrong_generation_even_with_new_local_grant(self):
        j=self.start()
        # Simulated inconsistent administrative drift, NOT a supported cutover.
        with self.q.db() as c:
            c.execute("UPDATE cl_generations SET state='RETIRED' WHERE generation='g1'")
            row=dict(c.execute("SELECT * FROM cl_generations WHERE generation='g1'").fetchone())
            c.execute("UPDATE cl_generations SET route_digest=NULL WHERE generation='g1'")
            row.update(generation="g2",request_id="r2",state="ACTIVE")
            c.execute("INSERT INTO cl_generations VALUES("+",".join("?" for _ in row)+")",tuple(row.values()))
            c.execute("UPDATE gi_grants SET generation='g2' WHERE agent=? AND project=?",(W,P))
        self.reject(self.release(j)[1])
        self.assertIsNone(self.attempt()["release_id"])
        with self.assertRaises(ValueError):self.finish(j,"SENT")
        self.assertEqual(self.states(),("DISPATCHING","DISPATCHING",1))

    def test_atomic_release_rollback_after_state_and_receipt(self):
        j=self.start();self.finish(j,"SENT")
        _,ref=self.event("rel",sender=W,release="corr-task")
        with self.q.db() as c:
            c.execute("""CREATE TRIGGER fixture_abort BEFORE INSERT ON log
                WHEN NEW.event='rel' AND NEW.action='ingest:RECORDED'
                BEGIN SELECT RAISE(ABORT,'rollback'); END""")
        self.reject(self.send(ref,j["fixture_attempt"]))
        self.assertEqual(self.states(),("WORKING","DELIVERED",1))
        self.assertEqual(len(self.receipts()),1)
        self.assertIsNone(self.attempt()["release_id"])
        with self.q.db() as c:c.execute("DROP TRIGGER fixture_abort")
        self.assertEqual(self.send(ref,j["fixture_attempt"])[1]["result"],"ACCEPTED")
        self.assertEqual(self.states(),("IDLE","DELIVERED",0))

    def test_claim_race_exactly_one_and_rollback(self):
        self.init_turns();_,ref=self.event("task");self.send(ref)
        self.q.pause(False)
        with self.q.db() as c:
            c.execute("""CREATE TRIGGER fixture_abort BEFORE INSERT ON resource_locks
                BEGIN SELECT RAISE(ABORT,'rollback'); END""")
        with self.assertRaises(sqlite3.IntegrityError):self.claim()
        self.assertEqual(self.states(),("IDLE","QUEUED",0))
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM gt_attempts").fetchone()[0],0)
            c.execute("DROP TRIGGER fixture_abort")
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=list(pool.map(lambda _:self.claim(),range(2)))
        self.assertEqual(sum(j is not None for j in jobs),1)
        self.assertEqual(self.states(),("DISPATCHING","DISPATCHING",1))

    def test_generic_dispatch_poll_and_resume_cutover_remain_blocked(self):
        self.init_turns();_,ref=self.event("task");self.send(ref)
        self.q.pause(False)
        self.assertIsNone(self.q.claim(True))
        self.assertIsNone(self.q.claim(False))
        j=self.claim()
        e,ref=self.event("rel",sender=W,release="corr-task")
        self.assertEqual(cc.poll(self.q,self.source)["admission_required"],1)
        with self.assertRaises(ValueError):self.q.ingest(e,REPO)
        with self.assertRaises(ValueError):self.q.finish("task",j["lease"],"SENT")
        self.finish(j,"NOT_SENT")
        self.q.pause(True)
        with self.assertRaises(ValueError):cr.inspect_resume(self.q,P,W,"corr-task")
        with self.assertRaises(ValueError):
            self.l.adopt(self.sources,project=P,agent=W,request_id="r1",generation="g1",
                role="worker",label="Worker",bootstrap=self.bootstrap,
                expected_route_digest=cr.route_digest(OLD),operator_confirmed=True)

    def test_legacy_history_never_claimed_in_turn_mode(self):
        e,ref=self.event("legacy")
        self.q.ingest(e,REPO)
        self.init_turns();self.q.pause(False)
        self.assertIsNone(self.claim("legacy"))
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(self.rows()[0]["state"],"QUEUED")

if __name__=="__main__":
    unittest.main()
