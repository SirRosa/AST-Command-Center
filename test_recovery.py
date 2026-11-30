"""Verify durable notifications and late release reconciliation."""
import tempfile,unittest,wave
from pathlib import Path
from command_center import Queue,play_notices
from test_command_center import event,REPO

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.home=Path(self.temp.name)
        self.q=Queue(self.home/"q.db")
        for a in ("C","W"):
            self.q.register("P",a,"http://127.0.0.1:8765/fixture/"+a.lower(),True)
    def tearDown(self):self.temp.cleanup()
    def test_release_before_reconcile(self):
        self.q.require_resource("P","W","UNREAL")
        self.q.ingest(event(),REPO);self.q.pause(False)
        a=self.q.claim(True)
        self.q.finish(a["event_id"],a["lease"],"UNCERTAIN")
        self.q.ingest(event("e2","W","C"),REPO)
        self.q.pause(True)
        with self.assertRaises(ValueError):self.q.reconcile("e1","NOT_SENT")
        self.q.reconcile("e1","SENT")
        self.assertEqual(next(x for x in self.q.state()["agents"] if x["id"]=="W")["state"],"IDLE")
        self.assertEqual(self.q.state()["resource_locks"],[])
    def test_notice_deduplicated_after_restart(self):
        self.q.ingest(event(requires=True),REPO)
        self.assertEqual(self.q.pending_notices(),[("e1","BLOCKED")])
        self.q.acknowledge_notice("e1","BLOCKED")
        self.assertEqual(Queue(self.home/"q.db").pending_notices(),[])
    def test_voice_file_mock_no_audio(self):
        p=self.home/"voice.wav"
        with wave.open(str(p),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b"\0"*1600)
        self.q.ingest(event(requires=True),REPO)
        calls=[]
        play_notices(self.q,{"BLOCKED":str(p)},player=calls.append)
        play_notices(self.q,{"BLOCKED":str(p)},player=calls.append)
        self.assertEqual(calls,[p])
    def test_report_notice_manual_only(self):
        self.q.ingest(event("e2","W","C"),REPO)
        self.assertEqual(self.q.pending_notices(),[])
        self.assertEqual(self.q.pending_notices(True),[("e2","REPORT_READY")])
if __name__=="__main__":unittest.main(verbosity=2)
