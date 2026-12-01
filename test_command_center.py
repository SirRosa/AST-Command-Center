import tempfile,unittest,copy,json
from pathlib import Path
from command_center import Queue,validate,prompt

REPO="SirRosa/AST-Command-Center"
def event(id="e1",sender="C",recipient="W",corr="run1",release=True,requires=False):
    return dict(schema_version=1,event_id=id,project_id="P",sender=sender,recipient=recipient,type="TASK_ASSIGNED" if sender=="C" else "REPORT_READY",task_id="T",correlation_id=corr,created_at="2026-11-30T00:00:00Z",document=dict(repository=REPO,commit="a"*40,path="docs/task.md"),release_turn=release,requires_user=requires)

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/"q.db";self.q=Queue(self.path)
        self.q.register("P","C","http://127.0.0.1:8765/fixture/c",True)
        self.q.register("P","W","http://127.0.0.1:8765/fixture/w",True)
    def tearDown(self):self.temp.cleanup()
    def test_plain_reference_preserves_exact_fields_and_default(self):
        e=event()
        e["document"]["path"]="docs/exact path & notes.md"
        validate(e,REPO)
        self.assertIn("https://github.com/"+REPO,prompt(e))
        q=Queue(self.path,reference_format="plain")
        expected=prompt(e,reference_format="plain")
        self.assertNotIn("https://",expected)
        self.assertIn("repozytorium: "+REPO+"; commit: "+"a"*40+"; ścieżka: docs/exact path & notes.md",expected)
        q.ingest(e,REPO);q.pause(False);a=q.claim(True)
        self.assertEqual(a["prompt"],expected)
        self.assertEqual(q.render_prompt(e),expected)
        self.assertEqual(self.q.render_prompt(e),prompt(e))
        with self.assertRaises(ValueError):Queue(self.path,reference_format="invalid")
        with self.assertRaises(ValueError):prompt(e,reference_format="invalid")
    def test_paused_default(self):
        self.q.ingest(event(),REPO);self.assertIsNone(self.q.claim(True))
    def test_loop_and_release(self):
        self.q.pause(False);self.q.ingest(event(),REPO);a=self.q.claim(True)
        self.assertIn("github.com/"+REPO,a["prompt"]);self.q.finish(a["event_id"],a["lease"],"SENT")
        self.q.ingest(event("e2","C","W","run2"),REPO)
        self.assertIsNone(self.q.claim(True))
        self.q.ingest(event("e3","W","C"),REPO)
        b=self.q.claim(True);self.assertEqual(b["event_id"],"e2")
    def test_checkpoint_does_not_release(self):
        self.q.pause(False);self.q.ingest(event(),REPO);a=self.q.claim(True);self.q.finish(a["event_id"],a["lease"],"SENT")
        self.q.ingest(event("e2","W","C",release=False),REPO)
        self.assertEqual(next(a for a in self.q.state()["agents"] if a["id"]=="W")["state"],"WORKING")
    def test_wrong_correlation(self):
        self.q.pause(False);self.q.ingest(event(),REPO);a=self.q.claim(True);self.q.finish(a["event_id"],a["lease"],"SENT")
        self.q.ingest(event("e2","W","C","other"),REPO)
        self.assertEqual(next(a for a in self.q.state()["agents"] if a["id"]=="W")["state"],"WORKING")
    def test_dedup_and_conflict(self):
        self.assertTrue(self.q.ingest(event(),REPO));self.assertFalse(self.q.ingest(event(),REPO))
        with self.assertRaises(ValueError):self.q.ingest(event(corr="changed"),REPO)
    def test_uncertain_never_retry(self):
        self.q.pause(False);self.q.ingest(event(),REPO);a=self.q.claim(True);self.q.finish(a["event_id"],a["lease"],"UNCERTAIN");self.assertIsNone(self.q.claim(True))
    def test_restart(self):
        self.q.pause(False);self.q.ingest(event(),REPO);a=self.q.claim(True)
        q=Queue(self.path);q.recover();q.pause(False);self.assertIsNone(q.claim(True));self.assertEqual(q.state()["events"][0]["state"],"UNCERTAIN")
    def test_not_sent_retry(self):
        self.q.pause(False);self.q.ingest(event(),REPO);a=self.q.claim(True);self.q.finish(a["event_id"],a["lease"],"NOT_SENT")
        self.assertIsNone(self.q.claim(True))
        with self.q.db() as c:c.execute("UPDATE events SET retry_after=0")
        self.assertEqual(self.q.claim(True)["event_id"],"e1")
    def test_wrong_lease(self):
        self.q.pause(False);self.q.ingest(event(),REPO);a=self.q.claim(True)
        with self.assertRaises(ValueError):self.q.finish("e1","bad","SENT")
    def test_user_block(self):
        self.q.pause(False);self.q.ingest(event(requires=True),REPO);self.assertIsNone(self.q.claim(True))
    def test_release_before_transport_ack(self):
        self.q.pause(False);self.q.ingest(event(),REPO);a=self.q.claim(True)
        self.q.ingest(event("e2","W","C"),REPO)
        self.q.finish(a["event_id"],a["lease"],"SENT")
        self.assertEqual(next(x for x in self.q.state()["agents"] if x["id"]=="W")["state"],"IDLE")
    def test_old_release_does_not_unlock_new_delivery(self):
        self.q.pause(False);self.q.ingest(event("old","W","C"),REPO)
        self.q.ingest(event(),REPO);a=self.q.claim(True)
        self.q.finish(a["event_id"],a["lease"],"SENT")
        b=self.q.claim(True);self.q.finish(b["event_id"],b["lease"],"SENT")
        self.assertEqual(next(x for x in self.q.state()["agents"] if x["id"]=="W")["state"],"WORKING")
    def test_bad_path(self):
        e=event();e["document"]["path"]="../secret"
        with self.assertRaises(ValueError):self.q.ingest(e,REPO)
    def test_bad_repo(self):
        e=event();e["document"]["repository"]="Other/Repo"
        with self.assertRaises(ValueError):self.q.ingest(e,REPO)
    def test_unregistered(self):
        with self.assertRaises(ValueError):self.q.ingest(event(recipient="unknown"),REPO)

if __name__=="__main__":unittest.main(verbosity=2)
