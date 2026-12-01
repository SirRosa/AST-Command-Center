"""Finite same-window test controller lifecycle, actual Queue DB, no browser effects."""
from pathlib import Path
import tempfile,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from command_center import Queue
from transports.mv3_passive.run_samewindow import (
    PROJECT,REPO,ORDER,SCOPE,setup,scoped_event,check_receipt,reconcile_prior,safe_state,write)
from cc_mv3_bridge import MV3CCBridge

A="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
B="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002"
def event(id):
    s,r,t,c,release,p=SCOPE[id]
    return dict(schema_version=2,event_id=id,project_id=PROJECT,sender=s,recipient=r,type=t,task_id="AB",correlation_id=c,created_at="2026-12-01T00:00:00Z",document=dict(repository=REPO,commit="a"*40,path=p),release_turn=release is not None,release_correlation_id=release,requires_user=False)
def receipt(e):
    return dict(project_id=PROJECT,task_id="AB",event_id=e["event_id"],correlation_id=e["correlation_id"],sender=e["sender"],recipient=e["recipient"],document=e["document"],receipt_source="NEW_CHAT_INPUT",manual_relay=False,attempt=1)
class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.tmp=Path(tmp.name);self.root=self.tmp/"test"
        p=self.tmp/"routes.json";write(p,[{"id":"A","route":A},{"id":"B","route":B}]);setup(self.root,p)
        self.q=Queue(self.root/"queue.sqlite3",reference_format="plain")
    def fixture_attempt(self,e):
        p=self.root/e["event_id"];p.mkdir()
        self.q.pause(False)
        a=self.q.claim(available={A if e["recipient"]=="A" else B},event_id=e["event_id"],max_deliveries=3)
        self.assertIsNotNone(a)
        self.q.pause(True);self.q.finish(a["event_id"],a["lease"],"UNCERTAIN","TRANSPORT_RESULT")
        write(p/"result.json",dict(input_status="INPUT_ACTION_CONFIRMED",persisted_event_state="UNCERTAIN"))
    def test_single_queue_roundtrip_release(self):
        first=event(ORDER[0]);self.q.ingest(first,REPO)
        for i in range(3):
            previous=event(ORDER[i]);self.fixture_attempt(previous)
            p=self.tmp/("receipt-"+str(i)+".json");write(p,receipt(previous))
            reconcile_prior(self.q,self.root,event(ORDER[i+1]),p)
        state=safe_state(self.q)
        self.assertTrue(state["paused"])
        self.assertEqual({e["id"]:e["state"] for e in state["events"]},{**dict.fromkeys(ORDER[:-1],"DELIVERED"),ORDER[-1]:"RECORDED"})
        self.assertTrue(all(a["state"]=="IDLE" for a in state["agents"]))
    def test_wrong_receipt_cannot_release(self):
        first=event(ORDER[0]);self.q.ingest(first,REPO);self.fixture_attempt(first)
        bad=receipt(first);bad["manual_relay"]=True
        p=self.tmp/"bad.json";write(p,bad)
        with self.assertRaises(RuntimeError):reconcile_prior(self.q,self.root,event(ORDER[1]),p)
        self.assertEqual(self.q.state()["events"][0]["state"],"UNCERTAIN")
    def test_wrong_scope_rejected(self):
        e=event(ORDER[0]);e["recipient"]="B"
        p=self.tmp/"wrong.json";write(p,e)
        with self.assertRaises(RuntimeError):scoped_event(p)
    def test_adapter_default_cap_unchanged_and_bounded(self):
        self.assertEqual(MV3CCBridge(self.q).delivery_cap,1)
        self.assertEqual(MV3CCBridge(self.q,delivery_cap=3).delivery_cap,3)
        for cap in (0,4,True,None):
            with self.assertRaises(ValueError):MV3CCBridge(self.q,delivery_cap=cap)
if __name__=="__main__":unittest.main(verbosity=2)
