"""Verify independent projects and shared resource ownership."""
import tempfile,unittest
from pathlib import Path
from command_center import Queue
from test_command_center import event,REPO

class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.q=Queue(Path(self.temp.name)/"q.db")
        for project in ("P","Q"):
            for agent in ("C","W"):
                self.q.register(project,agent,"http://127.0.0.1:8765/fixture/"+project.lower()+agent.lower(),True)
    def tearDown(self):self.temp.cleanup()
    def task(self,project,event_id,corr):
        e=event(event_id,"C","W",corr)
        e["project_id"]=project
        self.q.ingest(e,REPO)
    def report(self,project,event_id,corr,release=True):
        e=event(event_id,"W","C",corr,release=release)
        e["project_id"]=project
        self.q.ingest(e,REPO)
    def complete(self,job,outcome="SENT"):
        self.q.finish(job["event_id"],job["lease"],outcome)
    def test_project_pause_is_independent(self):
        self.task("P","e1","p1");self.task("Q","e2","q1")
        self.q.pause_project("P",True);self.q.pause(False)
        a=self.q.claim(True);self.assertEqual(a["event_id"],"e2");self.complete(a)
        self.assertIsNone(self.q.claim(True))
        self.q.pause_project("P",False);self.assertEqual(self.q.claim(True)["event_id"],"e1")
    def test_cross_project_exclusion(self):
        self.q.require_resource("P","W","UNREAL");self.q.require_resource("Q","W","UNREAL")
        self.task("P","e1","p1");self.task("Q","e2","q1");self.q.pause(False)
        a=self.q.claim(True);self.complete(a);self.assertIsNone(self.q.claim(True))
        self.report("P","wrong","other");self.assertEqual(len(self.q.state()["resource_locks"]),1)
        self.report("P","checkpoint","p1",False);self.assertEqual(len(self.q.state()["resource_locks"]),1)
        self.report("P","release","p1");self.assertEqual(len(self.q.state()["resource_locks"]),0)
        self.assertEqual(self.q.claim(True)["event_id"],"e2")
    def test_not_sent_releases_lock(self):
        self.q.require_resource("P","W","UNREAL");self.task("P","e1","p1");self.q.pause(False)
        self.complete(self.q.claim(True),"NOT_SENT");self.assertEqual(self.q.state()["resource_locks"],[])
    def test_uncertain_keeps_lock_through_restart(self):
        self.q.require_resource("P","W","UNREAL");self.task("P","e1","p1");self.q.pause(False)
        self.q.claim(True);self.q.recover()
        self.assertEqual(len(self.q.state()["resource_locks"]),1)
        self.q.reconcile("e1","NOT_SENT")
        self.assertEqual(self.q.state()["resource_locks"],[])
    def test_resource_edit_requires_paused_idle(self):
        self.q.pause(False)
        with self.assertRaises(ValueError):self.q.require_resource("P","W","UNREAL")
        self.task("P","e1","p1");self.complete(self.q.claim(True));self.q.pause(True)
        with self.assertRaises(ValueError):self.q.require_resource("P","W","UNREAL")
if __name__=="__main__":unittest.main(verbosity=2)
