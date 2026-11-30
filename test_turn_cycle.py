"""Verify the repeated conductor/worker cycle and explicit release correlation."""
import tempfile,unittest
from pathlib import Path
from command_center import Queue,validate
from test_command_center import event,REPO

def v2(id,sender,recipient,corr,release=None,kind=None):
    e=event(id,sender,recipient,corr,release=release is not None)
    e.update(schema_version=2,release_correlation_id=release)
    if kind:e["type"]=kind
    return e

class CycleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.q=Queue(Path(self.temp.name)/"queue.db")
        for a in ("C","W"):self.q.register("P",a,"http://127.0.0.1:8765/fixture/"+a.lower(),True)
        self.q.pause(False)
    def tearDown(self):self.temp.cleanup()
    def ingest(self,e):return self.q.ingest(e,REPO)
    def deliver(self,id):
        a=self.q.claim(True);self.assertIsNotNone(a);self.assertEqual(a["event_id"],id)
        self.q.finish(a["event_id"],a["lease"],"SENT")
    def agent(self,id):return next(a for a in self.q.state()["agents"] if a["id"]==id)
    def test_three_successive_rounds(self):
        self.ingest(v2("task1","C","W","turn1"))
        self.deliver("task1")
        self.ingest(v2("report1","W","C","report-turn1","turn1"))
        self.deliver("report1")
        self.assertEqual(self.agent("C")["state"],"WORKING")
        self.ingest(v2("task2","C","W","turn2","report-turn1"))
        self.assertEqual(self.agent("C")["state"],"IDLE")
        self.deliver("task2")
        self.ingest(v2("report2","W","C","report-turn2","turn2"))
        self.deliver("report2")
        self.ingest(v2("task3","C","W","turn3","report-turn2"))
        self.deliver("task3")
        self.ingest(v2("report3","W","C","report-turn3","turn3"))
        self.deliver("report3")
        self.ingest(v2("done","C","W","closed","report-turn3","TURN_RELEASED"))
        self.assertEqual(self.agent("C")["state"],"IDLE")
        self.assertEqual(self.agent("W")["state"],"IDLE")
        self.assertIsNone(self.q.claim(True))
        self.assertEqual(self.q.state()["events"][0]["state"],"RECORDED")
    def test_wrong_release_does_not_unlock(self):
        self.ingest(v2("task1","C","W","turn1"));self.deliver("task1")
        self.ingest(v2("report1","W","C","new","old"))
        self.assertEqual(self.agent("W")["state"],"WORKING")
    def test_early_release_race(self):
        self.ingest(v2("task1","C","W","turn1"))
        a=self.q.claim(True)
        self.ingest(v2("report1","W","C","report-turn1","turn1"))
        self.q.finish(a["event_id"],a["lease"],"SENT")
        self.assertEqual(self.agent("W")["state"],"IDLE")
        self.deliver("report1")
    def test_standalone_release_never_notifies(self):
        self.ingest(v2("task1","C","W","turn1"));self.deliver("task1")
        self.ingest(v2("done","W","C","no-job","turn1","TURN_RELEASED"))
        self.assertEqual(self.agent("W")["state"],"IDLE")
        self.assertIsNone(self.q.claim(True))
    def test_diagnostic_reason_persisted(self):
        self.ingest(v2("task1","C","W","turn1"))
        a=self.q.claim(True)
        with self.assertRaises(ValueError):
            self.q.finish(a["event_id"],a["lease"],"NOT_SENT","arbitrary text")
        self.q.finish(a["event_id"],a["lease"],"NOT_SENT","EDITOR_NOT_EDITABLE")
        state=self.q.state()["events"][0]
        self.assertEqual(state["state"],"QUEUED")
        self.assertEqual(state["detail"],"EDITOR_NOT_EDITABLE")
    def test_delivery_cap(self):
        self.ingest(v2("task1","C","W","turn1"))
        a=self.q.claim(True,max_deliveries=1)
        self.assertIsNotNone(a)
        self.q.finish(a["event_id"],a["lease"],"SENT")
        self.ingest(v2("report1","W","C","report-turn1","turn1"))
        self.assertIsNone(self.q.claim(True,max_deliveries=1))
        self.assertIsNotNone(self.q.claim(True,max_deliveries=2))
    def test_invalid_release(self):
        e=v2("task","C","W","next","prev")
        e["release_turn"]=False
        with self.assertRaises(ValueError):validate(e,REPO)
        e=v2("done","C","W","next",None,"TURN_RELEASED")
        with self.assertRaises(ValueError):validate(e,REPO)
if __name__=="__main__":unittest.main(verbosity=2)
