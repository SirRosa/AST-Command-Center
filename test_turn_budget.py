"""Targeted global budget tests; no live browser, service or paired host."""
import contextlib
import io
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from command_center import Queue, main as cli
from agent_monitor import Monitor, Observation, Target
from chat_lifecycle import safe_boundary
from cc_requests import reserve_resume

REPO="Fixture/Budget"


def event(eid, project, sender, recipient, correlation, *, release=None, task="T", kind=None):
    return dict(schema_version=2,event_id=eid,project_id=project,sender=sender,recipient=recipient,
                type=kind or ("TURN_RELEASED" if release else "TASK_ASSIGNED"),task_id=task,
                correlation_id=correlation,created_at="2026-12-01T00:00:00Z",
                document=dict(repository=REPO,commit="a"*40,path="docs/task.md"),
                release_turn=release is not None,release_correlation_id=release,requires_user=False)


class BudgetTests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path=Path(td.name)/"q.db"
        self.q=Queue(self.path)
        self.urls={}
        for project in ("P","Q"):
            self.register(project,"S",None)
        for project,agent,role in (
                ("P","D1","conductor"),("Q","D2","conductor"),
                ("P","W1","executor"),("P","W2","executor"),("Q","W3","executor"),
                ("Q","W4","executor"),("Q","W5","executor"),
                ("P","T1","tester"),("Q","T2","tester")):
            self.register(project,agent,role)
        self.q.enable_turn_budget()
        self.q.pause(False)

    def register(self,p,a,role):
        url=f"http://127.0.0.1:8765/fixture/{p.lower()}-{a.lower()}"
        self.urls[p,a]=url
        self.q.register(p,a,url,True)
        if role:
            self.q.set_turn_role(p,a,role)

    def enqueue(self,p,a,eid=None,corr=None):
        eid=eid or "job-"+p+"-"+a
        self.q.ingest(event(eid,p,"S",a,corr or "turn-"+eid),REPO)
        return eid

    def claim(self,p,a,eid=None,q=None):
        return (q or self.q).claim(True,available={self.urls[p,a]},event_id=eid)

    def start(self,p,a):
        eid=self.enqueue(p,a)
        job=self.claim(p,a,eid)
        self.assertIsNotNone(job)
        self.q.finish(eid,job["lease"],"SENT")
        return eid,"turn-"+eid

    def end(self,p,a,corr,*,eid="release",task="T",confirm=True):
        self.q.ingest(event(eid,p,a,"S","report-"+eid,release=corr,task=task),REPO)
        if confirm:
            self.q.confirm_turn_end(p,a,corr,operator_confirmed_inactive=True)

    def states(self):
        return self.q.turn_budget_status()

    def test_six_global_and_role_limits_cross_project(self):
        self.start("P","D1")
        eid=self.enqueue("Q","D2")
        self.assertIsNone(self.claim("Q","D2",eid))
        self.start("P","W1")
        self.start("P","W2")
        self.start("Q","W3")
        self.start("Q","W4")
        eid=self.enqueue("Q","W5")
        self.assertIsNone(self.claim("Q","W5",eid))
        self.start("P","T1")
        eid=self.enqueue("Q","T2")
        self.assertIsNone(self.claim("Q","T2",eid))
        self.assertEqual(self.states()["active"],6)
        self.assertEqual(self.states()["roles"],{"conductor":1,"executor":4,"tester":1})
        self.assertEqual(next(x for x in self.q.state()["events"] if x["id"]==eid)["state"],"QUEUED")
        self.end("P","W1","turn-job-P-W1")
        self.assertIsNotNone(self.claim("Q","W5","job-Q-W5"))
        self.assertEqual(self.states()["active"],6)

    def test_exact_release_not_logical_idle_or_elapsed_time(self):
        self.q.pause(True)
        self.q.require_resource("P","W1","shared")
        self.q.require_resource("Q","W3","shared")
        self.q.pause(False)
        eid,corr=self.start("P","W1")
        self.end("P","W1",corr,eid="wrong-task",task="different",confirm=False)
        with self.assertRaises(ValueError):
            self.q.confirm_turn_end("P","W1",corr,operator_confirmed_inactive=True)
        self.end("P","W1",corr,eid="right-task",confirm=False)
        self.assertEqual(self.states()["active"],1)
        self.assertNotIn(self.urls["P","W1"],self.q.state()["targets"])
        self.assertEqual(self.q.state()["turn_budget"]["active"],1)
        self.assertEqual(next(a for a in self.q.state()["agents"] if a["id"]=="W1")["state"],"IDLE")
        self.assertEqual(len(self.q.state()["resource_locks"]),1)
        another=self.enqueue("Q","W3")
        self.assertIsNone(self.claim("Q","W3",another))
        self.q.pause(True)
        with self.q.db() as c:
            with self.assertRaises(ValueError):
                safe_boundary(c,"P","W1")
        with self.assertRaises(ValueError):
            self.q.confirm_turn_end("P","W1",corr)
        self.q.confirm_turn_end("P","W1",corr,operator_confirmed_inactive=True)
        self.assertEqual(self.states()["active"],0)
        self.assertEqual(self.q.state()["resource_locks"],[])
        self.q.pause(False)
        self.assertIsNotNone(self.claim("Q","W3",another))

    def test_early_release_conflict_and_reconciliation(self):
        eid=self.enqueue("P","W1")
        job=self.claim("P","W1",eid)
        self.end("P","W1","turn-"+eid,confirm=False)
        self.q.finish(eid,job["lease"],"NOT_SENT")
        self.assertEqual(self.states()["active"],1)
        self.assertEqual(next(x for x in self.q.state()["events"] if x["id"]==eid)["state"],"UNCERTAIN")
        self.q.pause(True)
        with self.assertRaises(ValueError):
            self.q.reconcile(eid,"NOT_SENT")
        self.q.reconcile(eid,"SENT")
        self.assertEqual(self.states()["active"],1)
        self.q.confirm_turn_end("P","W1","turn-"+eid,operator_confirmed_inactive=True)
        self.assertEqual(self.states()["active"],0)

    def test_uncertainty_atomically_pauses_and_fences_other_project(self):
        eid=self.enqueue("P","W1")
        job=self.claim("P","W1",eid)
        self.q.finish(eid,job["lease"],"UNCERTAIN","TRANSPORT_RESULT")
        # No Monitor post-finish pause was called. The transaction itself
        # must have closed admission for every project.
        self.assertTrue(self.q.state()["paused"])
        other=self.enqueue("Q","W3")
        self.assertIsNone(self.claim("Q","W3",other))
        self.q.pause(False)
        self.assertIsNone(self.claim("Q","W3",other))
        with self.assertRaises(ValueError):
            self.q.reserve_manual_turn("Q","D2","T","manual-q",operator_confirmed=True)
        self.q.pause(True)
        self.q.reconcile(eid,"SENT")
        self.assertTrue(self.q.state()["paused"])
        self.assertEqual(self.states()["active"],1)
        self.q.pause(False)
        self.assertIsNotNone(self.claim("Q","W3",other))

    def test_restart_uncertain_and_positive_no_effect(self):
        eid=self.enqueue("P","W1")
        job=self.claim("P","W1",eid)
        q=Queue(self.path);q.recover()
        self.assertTrue(q.state()["paused"])
        self.assertEqual(q.turn_budget_status()["active"],1)
        self.assertTrue(q.turn_budget_status()["consistent"])
        q.pause(False)
        self.assertIsNone(self.claim("P","W1",eid,q=q))
        q.pause(True);q.reconcile(eid,"NOT_SENT")
        self.assertEqual(q.turn_budget_status()["active"],0)
        q.pause(False)
        job2=self.claim("P","W1",eid,q=q)
        self.assertIsNotNone(job2)
        self.assertNotEqual(job2["lease"],job["lease"])
        q.finish(eid,job2["lease"],"NOT_SENT")
        self.assertEqual(q.turn_budget_status()["active"],0)

    def test_manual_prestart_competes_for_same_slot_and_survives_restart(self):
        self.q.reserve_manual_turn("P","D1","T","manual-1",operator_confirmed=True)
        e=self.enqueue("Q","D2")
        self.assertIsNone(self.claim("Q","D2",e))
        with self.assertRaises(ValueError):
            self.q.reserve_manual_turn("P","D1","T","manual-2",operator_confirmed=True)
        self.q=Queue(self.path);self.q.recover()
        self.assertEqual(self.states()["active"],1)
        self.end("P","D1","manual-1",confirm=False)
        self.assertEqual(self.states()["active"],1)
        self.q.confirm_turn_end("P","D1","manual-1",operator_confirmed_inactive=True)
        self.q.pause(False)
        self.assertIsNotNone(self.claim("Q","D2",e))

    def test_manual_no_effect_requires_pause_and_exact_confirmation(self):
        self.q.reserve_manual_turn("P","W1","T","m",operator_confirmed=True)
        with self.assertRaises(ValueError):
            self.q.cancel_manual_turn("P","W1","m",operator_confirmed_no_effect=True)
        self.q.pause(True)
        with self.assertRaises(ValueError):
            self.q.cancel_manual_turn("P","W1","m")
        self.q.cancel_manual_turn("P","W1","m",operator_confirmed_no_effect=True)
        self.assertEqual(self.states()["active"],0)
        self.q.pause(False)
        with self.assertRaises(ValueError):
            self.q.reserve_manual_turn("P","W1","T","m",operator_confirmed=True)

    def test_atomic_manual_claim_race_same_global_slot(self):
        self.q.pause(True);self.q.enable_turn_budget(1);self.q.pause(False)
        eid=self.enqueue("P","W1")
        barrier=threading.Barrier(2)
        def queued():
            q=Queue(self.path);barrier.wait(timeout=5)
            return self.claim("P","W1",eid,q=q) is not None
        def manual():
            q=Queue(self.path);barrier.wait(timeout=5)
            try:
                q.reserve_manual_turn("Q","W3","T","manual-race",operator_confirmed=True)
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(2) as pool:
            a=pool.submit(queued);b=pool.submit(manual)
            self.assertEqual(sum((a.result(timeout=15),b.result(timeout=15))),1)
        self.assertEqual(self.states()["active"],1)
        self.assertTrue(self.states()["consistent"])

    def test_service_pause_persists_and_fences_preexisting_lease(self):
        eid=self.enqueue("P","W1")
        j=self.claim("P","W1",eid)
        target=Target("P","W1",self.urls["P","W1"])
        monitor=Monitor(self.q)
        self.assertTrue(monitor._lease_valid(j,target))
        self.q.record_service_limit()
        self.assertFalse(monitor._lease_valid(j,target))
        self.assertEqual(self.states()["active"],1)
        q=Queue(self.path);q.recover()
        self.assertTrue(q.turn_budget_status()["service_limit_latched"])
        with self.assertRaises(ValueError):q.pause(False)
        with self.assertRaises(ValueError):q.clear_service_limit()
        q.clear_service_limit(operator_confirmed=True)
        self.assertTrue(q.state()["paused"])
        q.pause(False)
        self.assertTrue(q.turn_budget_status()["active"])
        self.assertIsNone(self.claim("P","W1",eid,q=q))

    def test_trusted_observation_latches_limit_not_unknown(self):
        target=Target("P","W1",self.urls["P","W1"])
        class Adapter:
            state="UNKNOWN"
            def observe(self,t):
                return Observation(t,self.state,time.monotonic(),"fixture",identity_verified=True)
        a=Adapter();monitor=Monitor(self.q,a,fixture=True)
        monitor._observe(target)
        self.assertFalse(self.states()["service_limit_latched"])
        a.state="SERVICE_LIMIT"
        monitor._observe(target)
        self.assertTrue(self.states()["service_limit_latched"])
        self.assertTrue(self.q.state()["paused"])

    def test_no_role_or_unaccounted_activity_fails_closed(self):
        self.q.ingest(event("no-role","P","W1","S","unassigned"),REPO)
        self.assertIsNone(self.claim("P","S","no-role"))
        eid=self.enqueue("P","W1")
        # A stale writer's ordinary active-state write is rejected directly.
        with self.assertRaises(sqlite3.IntegrityError):
            with self.q.db() as c:
                c.execute("UPDATE agents SET state='WORKING',correlation='untracked' WHERE project='Q' AND id='W3'")
        # A deliberately inconsistent legacy resource still fences discovery.
        with self.q.db() as c:
            c.execute("INSERT INTO resource_locks VALUES('untracked','Q','W3','untracked')")
        self.assertFalse(self.states()["consistent"])
        self.assertIsNone(self.claim("P","W1",eid))

    def test_cli_requires_exact_existing_db_and_explicit_activation(self):
        missing=self.path.parent/"missing.sqlite3"
        def invoke(*args):
            with patch("sys.argv",["command_center.py",*args]),contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()):
                cli()
                return out.getvalue()
        with self.assertRaises(SystemExit):
            invoke("--home",str(self.path.parent),"budget-status")
        with self.assertRaises(SystemExit):
            invoke("--queue-db",str(missing),"budget-status")
        self.assertFalse(missing.exists())
        self.assertFalse((self.path.parent/"queue.sqlite3").exists())
        self.q.pause(True)
        with self.assertRaises(ValueError):
            invoke("--queue-db",str(self.path),"budget-enable","--max-active","3")
        invoke("--queue-db",str(self.path),"budget-enable","--max-active","3","--confirmed")
        self.assertEqual(self.q.turn_budget_status()["cap"],3)
        self.assertEqual(json.loads(invoke("--queue-db",str(self.path),"budget-status"))["cap"],3)

    def test_untracked_resource_fences_claim(self):
        eid=self.enqueue("P","W1")
        with self.q.db() as c:
            c.execute("INSERT INTO resource_locks VALUES('stale','Q','W3','untracked')")
        self.assertFalse(self.states()["consistent"])
        self.assertIsNone(self.claim("P","W1",eid))
        self.q.recover()
        self.assertTrue(self.q.state()["paused"])
        self.assertEqual(len(self.q.state()["resource_locks"]),1)
        with self.assertRaises(ValueError):
            self.q.enable_turn_budget(5)

    def test_concurrent_upgrade_preserves_prior_active_reservation(self):
        self.q.reserve_manual_turn("P","W1","T","prior",operator_confirmed=True)
        # Reconstruct the prior schema version in the isolated fixture,
        # preserving the actual reservation, then race two schema openings.
        with self.q.db() as c:
            # Drop only the new fixture triggers referring to the new field
            # to reconstruct the exact older schema. Not a real DB operation.
            names=[row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'cc_budget_%'")]
            for name in names:
                self.assertIn(name,{"cc_budget_event_insert","cc_budget_event_update","cc_budget_agent_insert","cc_budget_agent_update",
                                    "cc_budget_resource_delete","cc_budget_service_insert","cc_budget_service_update",
                                    "cc_budget_uncertain_insert","cc_budget_uncertain_update"})
                c.execute("DROP TRIGGER "+name)
            c.execute("DROP INDEX cc_turn_handoff_request")
            c.execute("ALTER TABLE cc_turn_reservations DROP COLUMN handoff_request")
        barrier=threading.Barrier(2)
        def reopen():
            barrier.wait(timeout=5)
            return Queue(self.path).turn_budget_status()
        with ThreadPoolExecutor(2) as pool:
            a=pool.submit(reopen);b=pool.submit(reopen)
            results=(a.result(timeout=15),b.result(timeout=15))
        for status in results:
            self.assertTrue(status["consistent"])
            self.assertEqual(status["active"],1)
            self.assertEqual(status["reservations"][0]["correlation"],"prior")
            self.assertIsNone(status["reservations"][0]["handoff_request"])

    def test_stale_writer_cannot_create_unbudgeted_dispatch_or_clear_service_pause(self):
        eid=self.enqueue("P","W1")
        with self.assertRaisesRegex(sqlite3.IntegrityError,"active event requires"):
            with self.q.db() as c:
                c.execute("UPDATE events SET state='DISPATCHING',lease='stale',claim_seq=1 WHERE id=?",(eid,))
        self.assertEqual(next(x for x in self.q.state()["events"] if x["id"]==eid)["state"],"QUEUED")
        self.assertEqual(self.states()["active"],0)
        self.q.record_service_limit()
        with self.assertRaisesRegex(sqlite3.IntegrityError,"service limit latched"):
            with self.q.db() as c:
                c.execute("UPDATE settings SET value='0' WHERE key='paused'")
        self.assertTrue(self.q.state()["paused"])
        self.assertTrue(self.states()["service_limit_latched"])

    def test_old_release_cannot_drop_resource_while_reservation_active(self):
        self.q.pause(True)
        self.q.require_resource("P","W1","UE")
        self.q.pause(False)
        eid,corr=self.start("P","W1")
        self.end("P","W1",corr,confirm=False)
        with self.assertRaisesRegex(sqlite3.IntegrityError,"resource still reserved"):
            with self.q.db() as c:
                c.execute("DELETE FROM resource_locks WHERE project='P' AND agent='W1'")
        self.assertEqual(len(self.q.state()["resource_locks"]),1)
        self.q.confirm_turn_end("P","W1",corr,operator_confirmed_inactive=True)
        self.assertEqual(self.q.state()["resource_locks"],[])

    def test_resume_uses_same_reservation_and_waits_for_confirmed_end(self):
        eid,corr=self.start("P","W1")
        cp=event("checkpoint","P","W1","S","report-cp",release=corr,kind="CHECKPOINT_READY")
        with patch("cc_requests.verified_event",return_value=cp):
            accepted=reserve_resume(self.q,[],repository=REPO)
        self.assertEqual(accepted["result"],"ACCEPTED")
        target=Target("P","W1",self.urls["P","W1"])
        def obs():return Observation(target,"READY",time.monotonic(),"fixture",True,True,True,True)
        rid=self.q.promote_resume(obs(),lifecycle_clear=True)
        self.assertIsNotNone(rid)
        self.assertIsNone(self.q.claim(True,{target.url},event_id=rid,resume_observation=obs(),resume_lifecycle_clear=True))
        self.q.confirm_turn_end("P","W1",corr,operator_confirmed_inactive=True)
        job=self.q.claim(True,{target.url},event_id=rid,resume_observation=obs(),resume_lifecycle_clear=True)
        self.assertIsNotNone(job)
        self.assertEqual(self.states()["active"],1)
        self.assertTrue(self.q.authorize_resume(job,obs(),lifecycle_clear=True))
        self.q.finish(rid,job["lease"],"SENT")
        with self.q.db() as c:
            rc=json.loads(c.execute("SELECT body FROM events WHERE id=?",(rid,)).fetchone()[0])["correlation_id"]
        self.end("P","W1",rc,eid="resume-release")
        self.assertEqual(self.states()["active"],0)


# Reuse exact existing Git/admission helpers, not their previously accepted
# test methods. Exercise the new budget at the managed turn boundary.
import test_generation_turns as managed_fixture

class ManagedBudgetTests(unittest.TestCase):
    setUp=managed_fixture.TurnTests.setUp
    git=managed_fixture.TurnTests.git
    publish=managed_fixture.TurnTests.publish
    make_grant=managed_fixture.TurnTests.make_grant
    write_policy=managed_fixture.TurnTests.write_policy
    write_source=managed_fixture.TurnTests.write_source
    cli=managed_fixture.TurnTests.cli
    init_turns=managed_fixture.TurnTests.init_turns
    event=managed_fixture.TurnTests.event
    send=managed_fixture.TurnTests.send
    claim=managed_fixture.TurnTests.claim
    finish=managed_fixture.TurnTests.finish
    release=managed_fixture.TurnTests.release
    states=managed_fixture.TurnTests.states

    def test_pinned_managed_release_still_holds_reservation_and_resource(self):
        self.init_turns()
        self.q.set_turn_role("P","C","conductor")
        self.q.set_turn_role("P","W","executor")
        self.q.enable_turn_budget(1)
        _,ref=self.event("task")
        self.assertEqual(self.send(ref)[1]["result"],"ACCEPTED")
        self.q.pause(False)
        j=self.claim()
        self.assertIsNotNone(j)
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        _,res=self.release(j)
        self.assertEqual(res[1]["result"],"ACCEPTED")
        self.finish(j,"SENT")
        self.assertEqual(self.states(),("IDLE","DELIVERED",1))
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        self.q.confirm_turn_end("P","W","corr-task",operator_confirmed_inactive=True)
        self.assertEqual(self.states(),("IDLE","DELIVERED",0))
        self.assertEqual(self.q.turn_budget_status()["active"],0)


if __name__=="__main__":
    unittest.main(verbosity=2)
