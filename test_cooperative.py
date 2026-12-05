"""Real local Git commits and the actual Queue; no browser or live sends."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import command_center as cc
import cooperative as coop

ROUTE="https://chatgpt.com/c/11111111-1111-1111-1111-111111111111"
SENDER_ROUTE="https://chatgpt.com/c/22222222-2222-2222-2222-222222222222"

class CoopTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.repo=self.root/"git"
        self.repo.mkdir()
        self.git("init","-b","work/test")
        self.git("config","user.name","CC offline test")
        self.git("config","user.email","cc-test@example.invalid")
        self.document=self.commit("tasks/task.txt","offline task")
        self.source={"checkout":str(self.repo),"project":"CC","repository":"example/CC","branch":"work/test","event_directory":"events"}
        self.clock=100.0
        self.addCleanup(patch.stopall)
        patch("cooperative.time.monotonic",side_effect=lambda:self.clock).start()
        patch("command_center.fetch_source",side_effect=lambda source:self.context()).start()
        self.q=cc.Queue(self.root/"queue.sqlite3")
        self.q.register("CC","Sender",SENDER_ROUTE)
        self.q.register("CC","Agent",ROUTE)
        self.q.enable_turn_budget(6)
        self.q.set_turn_role("CC","Sender","conductor")
        self.q.set_turn_role("CC","Agent","executor")
        coop.enable(self.q,self.source)
        self.q.pause(False)

    def git(self,*args):
        return subprocess.check_output(["git","-C",str(self.repo),*args],stderr=subprocess.DEVNULL).decode().strip()

    def commit(self,path,content):
        p=self.repo/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(content,encoding="utf-8")
        self.git("add","--",path)
        self.git("commit","-m","test "+path)
        return self.git("rev-parse","HEAD")

    def context(self):
        return self.repo,"example/CC","CC","events",None,self.git("rev-parse","HEAD")

    def event(self,n):
        e={"schema_version":2,"event_id":"event-"+str(n),"project_id":"CC",
           "sender":"Sender","recipient":"Agent","type":"TASK_ASSIGNED","task_id":"task-"+str(n),
           "correlation_id":"corr-"+str(n),"created_at":"2026-12-05T00:00:0"+str(n)+"Z",
           "document":{"repository":"example/CC","commit":self.document,"path":"tasks/task.txt"},
           "release_turn":False,"release_correlation_id":None,"requires_user":False}
        self.commit("events/"+e["event_id"]+".json",json.dumps(e))
        return e

    def report(self,status,n=None,ready=False,filename=None,**extra):
        r={"agent":"Agent","project":"CC","task_id":None if n is None else "task-"+str(n),
           "correlation":None if n is None else "corr-"+str(n),"status":status,"READY":ready}
        r.update(extra)
        return self.commit("status/Agent/"+("initial" if n is None else "task-"+str(n))+"/"+(filename or status)+".json",json.dumps(r))

    def poll(self):
        return cc.poll(self.q,self.source)

    def claim(self):
        return self.q.claim(available={ROUTE})

    def test_complete_cycle_and_one_claim(self):
        self.event(1)
        self.event(2)
        self.poll()
        self.assertIsNone(self.claim())
        self.report("READY",ready=True)
        self.assertEqual(self.poll()["cooperative"],{"READY":1})
        self.clock=114.999
        self.assertIsNone(self.claim())
        self.clock=115.0
        job=self.claim()
        self.assertEqual(job["event_id"],"event-1")
        self.assertIsNone(self.claim())
        self.report("ODEBRANE",1)
        self.assertEqual(self.poll()["cooperative"],{"ODEBRANE":1})
        self.assertEqual(self.q.state()["agents"][0]["state"],"WORKING")
        result=self.commit("results/result.txt","real offline result")
        self.report("GOTOWE",1,True,result_commit=result,result_path="results/result.txt")
        self.assertEqual(self.poll()["cooperative"],{"GOTOWE":1})
        self.clock=129.99
        self.poll()
        self.assertIsNone(self.claim())
        self.clock=130.0
        self.poll()
        job2=self.claim()
        self.assertEqual(job2["event_id"],"event-2")
        self.assertIsNone(self.claim())
        self.assertEqual(self.poll()["cooperative"],{})
        self.assertEqual(self.q.turn_budget_status()["active"],1)

    def test_wrong_report_and_mutated_history_fail_closed(self):
        self.event(1)
        self.report("READY",ready=True)
        self.poll()
        self.clock=116
        self.report("ODEBRANE",2)
        self.assertEqual(self.poll()["cooperative"],{"MISMATCH":1})
        self.assertIsNone(self.claim())
        self.report("READY",ready=True,filename="second")
        self.poll()
        self.clock=132
        self.report("READY",ready=False,filename="second")
        with self.assertRaises(ValueError):
            self.poll()
        self.assertIsNone(self.claim())

    def test_restart_rearms_delay(self):
        self.event(1)
        self.report("READY",ready=True)
        self.poll()
        self.clock=118
        self.q=cc.Queue(self.root/"queue.sqlite3")
        self.assertIsNone(self.claim())
        self.poll()
        self.assertIsNone(self.claim())
        self.clock=133
        self.assertEqual(self.claim()["event_id"],"event-1")

    def test_uncertain_not_reconciled_by_cooperative_receipt(self):
        self.event(1)
        self.report("READY",ready=True)
        self.poll()
        self.clock=115
        job=self.claim()
        self.q.finish(job["event_id"],job["lease"],"UNCERTAIN")
        self.report("ODEBRANE",1)
        self.assertEqual(self.poll()["cooperative"],{"MISMATCH":1})
        self.assertTrue(self.q.state()["paused"])
        self.assertEqual(self.q.state()["agents"][0]["state"],"UNCERTAIN")

    def test_ready_false_releases_without_next_claim(self):
        self.event(1)
        self.event(2)
        self.report("READY",ready=True)
        self.poll()
        self.clock=115
        job=self.claim()
        self.q.finish(job["event_id"],job["lease"],"SENT")
        self.report("ODEBRANE",1)
        self.poll()
        result=self.commit("results/result.txt","offline result")
        self.report("GOTOWE",1,False,result_commit=result,result_path="results/result.txt")
        self.poll()
        self.clock=130
        self.poll()
        self.assertIsNone(self.claim())
        self.assertEqual(self.q.turn_budget_status()["active"],0)

    def test_ready_stale_and_service_latch(self):
        self.event(1)
        self.report("READY",ready=True)
        self.poll()
        self.clock=146
        self.assertIsNone(self.claim())
        self.poll()
        self.q.record_service_limit()
        self.assertIsNone(self.claim())

    def test_explicit_revocation_requires_fresh_ready(self):
        self.event(1)
        self.report("READY",ready=True)
        self.poll()
        self.clock=116
        self.report("READY",ready=False,filename="revoke")
        self.assertEqual(self.poll()["cooperative"],{"NOT_READY":1})
        self.assertIsNone(self.claim())
        self.report("READY",ready=True,filename="new")
        self.poll()
        self.clock=130.999
        self.assertIsNone(self.claim())
        self.clock=131
        self.assertEqual(self.claim()["event_id"],"event-1")

    def test_blocker_retains_resources_and_old_result_rejected(self):
        self.q.pause(True)
        self.q.require_resource("CC","Agent","build")
        self.q.pause(False)
        self.event(1)
        self.event(2)
        self.report("READY",ready=True)
        self.poll()
        self.clock=115
        self.assertEqual(self.claim()["event_id"],"event-1")
        self.report("ODEBRANE",1)
        self.poll()
        self.report("BLOKER",1,reason="offline concrete blocker")
        self.assertEqual(self.poll()["cooperative"],{"BLOKER":1})
        self.clock=135
        self.poll()
        self.assertIsNone(self.claim())
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        self.assertEqual(len(self.q.state()["resource_locks"]),1)
        self.report("GOTOWE",1,True,result_commit=self.document,result_path="tasks/task.txt")
        self.assertEqual(self.poll()["cooperative"],{"MISMATCH":1})
        result=self.commit("results/result.txt","resolved")
        self.report("GOTOWE",1,True,filename="resolved",result_commit=result,result_path="results/result.txt")
        self.assertEqual(self.poll()["cooperative"],{"GOTOWE":1})
        self.clock=150
        self.poll()
        self.assertEqual(len(self.q.state()["resource_locks"]),0)
        self.assertEqual(self.claim()["event_id"],"event-2")

    def test_no_effect_consumes_ready(self):
        self.event(1)
        self.report("READY",ready=True)
        self.poll()
        self.clock=115
        job=self.claim()
        self.q.finish(job["event_id"],job["lease"],"NOT_SENT")
        with self.q.db() as c:
            c.execute("UPDATE events SET retry_after=0 WHERE id=?",("event-1",))
        self.poll()
        self.assertIsNone(self.claim())
        self.report("READY",ready=True,filename="retry")
        self.poll()
        self.clock=130
        self.assertEqual(self.claim()["event_id"],"event-1")

    def test_failed_fetch_fences_previous_ready(self):
        self.event(1)
        self.report("READY",ready=True)
        self.poll()
        self.clock=115
        with patch("command_center.fetch_source",side_effect=ValueError("test fetch failure")):
            with self.assertRaises(ValueError):
                self.poll()
        self.assertIsNone(self.claim())
        self.poll()
        self.assertEqual(self.claim()["event_id"],"event-1")

    def test_render_shows_report_and_gate(self):
        from operator_panel import Operator
        op=Operator(self.root/"operator")
        op.q=self.q
        op.config["sources"]=[self.source]
        self.event(1)
        self.report("READY",ready=True)
        self.poll()
        before=op.render()
        self.assertIn("oczekuje na świeże READY i 15 s",before)
        self.assertIn("Raporty kooperacyjne GitHub",before)
        self.assertIn("https://github.com/example/CC/blob/",before)
        self.clock=115
        after=op.render()
        self.assertIn("Zdarzenie: event-1",after)
        self.assertNotIn("oczekuje na świeże READY i 15 s",after)

if __name__=="__main__":
    unittest.main()
