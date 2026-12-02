"""Disposable local Git fixtures only; no actual repository, network or browser."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from command_center import Queue
from transports.mv3_passive.completion_pin_reader import read_pinned_completion, review_pinned_completion, REPO

PROJECT = "CC-DYNAMIC-AB-V017"
PREFIX = "tests/cc-dynamic-ab-v017/"


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL).decode().strip()


def event(eid, sender, recipient, kind, prior, doc, pin):
    return dict(schema_version=2, project_id=PROJECT, task_id="AB", event_id=eid, correlation_id=eid+"-turn",
                sender=sender, recipient=recipient, type=kind, created_at="2026-12-01T18:00:00Z",
                document=dict(repository=REPO, commit=pin, path=PREFIX+doc),
                release_turn=prior is not None, release_correlation_id=prior, requires_user=False)


class PinReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        git(self.root, "init", "-q")
        git(self.root, "config", "user.name", "Fixture")
        git(self.root, "config", "user.email", "fixture@example.invalid")
        git(self.root, "remote", "add", "origin", "https://github.com/"+REPO)
        self.add("fixture.txt", "isolated fixture\n")
        task = self.add(PREFIX+"task-b.md", "synthetic input\n")
        e = event("v017-ab","A","B","TASK_ASSIGNED","v017-start-turn","task-b.md",task)
        sent = self.add(PREFIX+"event-ab.json", json.dumps(e))
        receipt = dict(project_id=PROJECT, task_id="AB", event_id=e["event_id"], correlation_id=e["correlation_id"],
                       sender=e["sender"], recipient=e["recipient"], document=e["document"],
                       receipt_source="NEW_CHAT_INPUT", manual_relay=False, attempt=1)
        received = self.add(PREFIX+"receipt-ab.json",json.dumps(receipt))
        next_doc = self.add(PREFIX+"reply-b.md","synthetic reply\n")
        release = event("v017-ba","B","A","REPORT_READY","v017-ab-turn","reply-b.md",next_doc)
        head = self.add(PREFIX+"event-ba.json",json.dumps(release))
        self.pins = [task,sent,received,next_doc,head]
        self.head = head

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, path, text):
        p = self.root/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(text,encoding="utf-8")
        git(self.root,"add","--",path)
        git(self.root,"commit","-qm","fixture "+path)
        return git(self.root,"rev-parse","HEAD")

    def read(self, head=None, pins=None, event_id="v017-ab"):
        return read_pinned_completion(self.root, head or self.head, event_id, pins or self.pins)

    def fixture_queue(self, reconcile=True, include_release=True):
        # Existing Queue implementation, isolated fixture URLs and simulated
        # settlement. No adapter, browser, server or actual send.
        q=Queue(self.root/"queue.sqlite3",reference_format="plain")
        for agent in ("CONTROL","A","B"):
            q.register(PROJECT,agent,"http://127.0.0.1:8765/fixture/"+agent.lower(),fixture=True)
        e=json.loads(git(self.root,"show",self.pins[1]+":"+PREFIX+"event-ab.json"))
        release=json.loads(git(self.root,"show",self.pins[4]+":"+PREFIX+"event-ba.json"))
        q.ingest(e,REPO)
        q.pause(False)
        job=q.claim(fixture=True,event_id="v017-ab")
        self.assertIsNotNone(job)
        q.finish(job["event_id"],job["lease"],"UNCERTAIN")
        q.pause(True)
        if include_release:
            q.ingest(release,REPO)
        if reconcile:
            q.reconcile("v017-ab","SENT")
        return q

    def review(self, q):
        return review_pinned_completion(self.root,self.head,q.path,"v017-ab",self.pins)

    def test_diagnostic_joins_existing_queue_and_pins(self):
        q=self.fixture_queue()
        before=q.path.read_bytes()
        result=self.review(q)
        self.assertEqual(result,dict(status="DIAGNOSTIC_EVIDENCE_CONSISTENT",event_id="v017-ab",
                                    event_commit=self.pins[1],receipt_commit=self.pins[2],release_commit=self.pins[4]))
        self.assertEqual(q.path.read_bytes(),before)
        self.assertEqual(git(self.root,"rev-parse","HEAD"),self.head)

    def test_diagnostic_rejects_uncertain_queue(self):
        q=self.fixture_queue(reconcile=False)
        before=q.path.read_bytes()
        self.assertEqual(self.review(q),dict(status="REVIEW_REQUIRED",stage="QUEUE",reason="DELIVERY_UNRECONCILED"))
        self.assertEqual(q.path.read_bytes(),before)

    def test_diagnostic_missing_release(self):
        q=self.fixture_queue(reconcile=False,include_release=False)
        self.assertEqual(self.review(q),dict(status="REVIEW_REQUIRED",reason="SNAPSHOT_INCOMPLETE"))

    def test_existing_controller_review_cli(self):
        q=self.fixture_queue()
        before=q.path.read_bytes()
        controller=Path(__file__).with_name("run_samewindow.py")
        proc=subprocess.run([sys.executable,str(controller),str(self.root),"review",str(self.root),
                             self.head,"v017-ab",*self.pins],capture_output=True,text=True,timeout=20)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["status"],"DIAGNOSTIC_EVIDENCE_CONSISTENT")
        self.assertEqual(q.path.read_bytes(),before)

    def test_exact_pinned_read_without_changes(self):
        before=git(self.root,"status","--porcelain")
        r=self.read()
        self.assertEqual(r["status"],"PINNED_OBSERVATIONS_READ")
        self.assertEqual([x["observedCommit"] for x in r["chain"]["records"]],self.pins)
        self.assertEqual(r["chain"]["records"][2]["file"]["data"]["receipt_source"],"NEW_CHAT_INPUT")
        self.assertEqual(git(self.root,"rev-parse","HEAD"),self.head)
        self.assertEqual(git(self.root,"status","--porcelain"),before)

    def test_unknown_scope(self):
        self.assertEqual(self.read(event_id="v018-ab")["reason"],"EVENT_OUT_OF_SCOPE")

    def test_no_final_transport(self):
        self.assertEqual(self.read(event_id="v017-finish")["reason"],"EVENT_OUT_OF_SCOPE")

    def test_legacy_scope_not_dynamic(self):
        self.assertEqual(self.read(event_id="v016-ab")["reason"],"PINNED_ADDITION_UNVERIFIED")

    def test_zero_pin_rejected(self):
        p=self.pins.copy();p[2]="0"*40
        self.assertEqual(self.read(pins=p)["reason"],"PIN_SET_INVALID")

    def test_wrong_origin_rejected(self):
        git(self.root,"remote","set-url","origin","https://github.com/other/repo")
        self.assertEqual(self.read()["reason"],"SOURCE_MISMATCH")

    def test_unknown_commit_rejected(self):
        p=self.pins.copy();p[2]="f"*40
        self.assertEqual(self.read(pins=p)["status"],"REVIEW_REQUIRED")

    def test_wrong_ancestry_rejected(self):
        p=self.pins.copy();p[2],p[3]=p[3],p[2]
        self.assertEqual(self.read(pins=p)["reason"],"CHAIN_ANCESTRY")

    def test_pin_after_trusted_head_rejected(self):
        self.assertEqual(self.read(head=self.pins[1])["status"],"REVIEW_REQUIRED")

    def test_changed_evidence_rejected(self):
        later=self.add(PREFIX+"receipt-ab.json","changed\n")
        self.assertEqual(self.read(head=later)["reason"],"EVIDENCE_CHANGED_AT_HEAD")

    def test_unrelated_later_commit_allowed(self):
        later=self.add("later.txt","unrelated\n")
        self.assertEqual(self.read(head=later)["status"],"PINNED_OBSERVATIONS_READ")

    def test_replacement_ref_rejected(self):
        git(self.root,"replace",self.pins[1],self.pins[0])
        self.assertEqual(self.read()["reason"],"REPLACEMENT_OBJECTS_PRESENT")


if __name__=="__main__":
    unittest.main()
