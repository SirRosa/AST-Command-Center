"""Actual Queue/Git data fixtures, no browser/HTTP transport/paired host."""
import json
import threading
from pathlib import Path
import tempfile
import unittest

from cc_mv3_bridge import Attempt
from command_center import Queue
from transports.mv3_passive.run_samewindow import ScopedSession
from transports.mv3_passive.temporary_protocol import TemporaryFixtureProtocol, PROJECT
from transports.mv3_passive.test_completion_pin_reader import PinReaderTests, PREFIX, REPO, git


class FixtureHarness:
    def __init__(self, owner):
        self.owner=owner
        # Reuse the existing disposable Git evidence fixture, not a live repo.
        self.git=PinReaderTests()
        self.git.setUp()
        owner.addCleanup(self.git.tearDown)
        self.root=Path(tempfile.mkdtemp(dir=self.git.root))
        self.q=Queue(self.root/"queue.sqlite3",reference_format="plain")
        for a in ("CONTROL","A","B"):
            self.q.register(PROJECT,a,"http://127.0.0.1:8765/fixture/"+a.lower(),fixture=True)
        self.event=json.loads(git(self.git.root,"show",self.git.pins[1]+":"+PREFIX+"event-ab.json"))
        self.release=json.loads(git(self.git.root,"show",self.git.pins[4]+":"+PREFIX+"event-ba.json"))
        self.q.ingest(self.event,REPO)
        self.protocol=TemporaryFixtureProtocol(self.root,"v017-ab",self.git.root,self.git.head,self.git.pins)
        # Direct existing _handle tests only. Never invoke RegisteredSession
        # construction, start a server, or perform browser operations.
        self.session=object.__new__(ScopedSession)
        self.session.cv=threading.Condition()
        self.session.closed=False
        self.session.project=PROJECT
        self.session.recipient="B"
        self.session.route="http://127.0.0.1:8765/fixture/b"
        self.session.offered=False
        self.session._contacts=0
        self.session.temporary_fixture=self.protocol

    def rpc(self,path,data=None):
        return self.session._handle(path,{} if data is None else data)

    def simulate_input(self):
        self.q.pause(False)
        claim=self.q.claim(fixture=True,event_id="v017-ab")
        self.owner.assertIsNotNone(claim)
        self.q.finish(claim["event_id"],claim["lease"],"UNCERTAIN","TRANSPORT_RESULT")
        self.q.pause(True)
        self.owner.assertTrue(self.protocol.record_fixture_input(
            Attempt("UNCERTAIN","INPUT_ACTION_CONFIRMED","TRANSPORT_RESULT")))

    def reconcile(self):
        self.q.ingest(self.release,REPO)
        self.q.reconcile("v017-ab","SENT")


class EndpointTests(unittest.TestCase):
    def setUp(self):
        self.f=FixtureHarness(self)

    def test_exact_finite_fixture_cycle(self):
        f=self.f
        before=f.q.path.read_bytes()
        offer=f.rpc("/temporary-offer")
        self.assertEqual(offer["event_id"],"v017-ab")
        self.assertEqual(f.q.path.read_bytes(),before)
        self.assertTrue(f.session.offered)
        self.assertEqual(f.rpc("/temporary-offer"),{})
        self.assertEqual(f.rpc("/temporary-close"),{})
        f.simulate_input()
        self.assertEqual(f.rpc("/temporary-close"),{})
        f.reconcile()
        before=f.q.path.read_bytes()
        proof=f.rpc("/temporary-close")
        self.assertEqual(proof["receipt_commit"],f.git.pins[2])
        self.assertEqual(proof["release_commit"],f.git.pins[4])
        self.assertEqual(proof["nonce"],offer["nonce"])
        self.assertEqual(f.rpc("/temporary-close"),{})
        self.assertEqual(f.rpc("/temporary-closed",{"event_id":"v017-ab","nonce":offer["nonce"]}),{"accepted":True})
        self.assertEqual(f.q.path.read_bytes(),before)
        self.assertTrue((f.root/"temporary-owner.json").exists())
        self.assertTrue((f.root/"temporary-closed-ack.json").exists())
        self.assertEqual(f.rpc("/temporary-offer"),{})
        self.assertEqual(f.rpc("/temporary-closed",{"event_id":"v017-ab","nonce":offer["nonce"]}),{"accepted":False})

    def test_default_session_denies_all_temporary_endpoints(self):
        del self.f.session.temporary_fixture
        for path in ("/temporary-offer","/temporary-close"):
            self.assertEqual(self.f.rpc(path),{})
        self.assertEqual(self.f.rpc("/temporary-closed"),{"accepted":False})

    def test_fixture_cannot_use_legacy_transport(self):
        with self.assertRaises(ValueError):
            self.f.rpc("/test-target")
        with self.assertRaises(ValueError):
            self.f.rpc("/authorize")

    def test_no_offer_while_queue_unpaused(self):
        self.f.q.pause(False)
        self.assertEqual(self.f.rpc("/temporary-offer"),{})
        self.assertFalse((self.f.root/"temporary-owner.json").exists())

    def test_no_offer_when_route_not_fixture(self):
        with self.f.q.db() as c:
            c.execute("UPDATE agents SET url='https://chatgpt.com/c/00000000-0000-0000-0000-000000000001' WHERE id='B'")
        self.assertEqual(self.f.rpc("/temporary-offer"),{})

    def test_wrong_session_target_denied(self):
        self.f.session.recipient="A"
        self.assertEqual(self.f.rpc("/temporary-offer"),{})

    def test_restart_tombstone_blocks(self):
        f=self.f
        self.assertTrue(f.rpc("/temporary-offer"))
        p=TemporaryFixtureProtocol(f.root,"v017-ab",f.git.root,f.git.head,f.git.pins)
        self.assertEqual(p.handle("/temporary-offer",{}),{})
        self.assertEqual(p.handle("/temporary-close",{}),{})

    def test_bad_ack_before_close(self):
        f=self.f
        offer=f.rpc("/temporary-offer")
        self.assertEqual(f.rpc("/temporary-closed",{"event_id":"v017-ab","nonce":offer["nonce"]}),{"accepted":False})
        self.assertFalse((f.root/"temporary-closed-ack.json").exists())

    def test_ack_wrong_nonce_after_close(self):
        f=self.f
        f.rpc("/temporary-offer");f.simulate_input();f.reconcile()
        self.assertTrue(f.rpc("/temporary-close"))
        self.assertEqual(f.rpc("/temporary-closed",{"event_id":"v017-ab","nonce":"0"*32}),{"accepted":False})
        self.assertFalse((f.root/"temporary-closed-ack.json").exists())

    def test_no_close_with_wrong_pins(self):
        f=self.f
        f.rpc("/temporary-offer");f.simulate_input();f.reconcile()
        f.protocol.pins=tuple(["f"*40]+list(f.protocol.pins[1:]))
        self.assertEqual(f.rpc("/temporary-close"),{})
        self.assertFalse((f.root/"temporary-close-issued.json").exists())

    def test_no_close_after_project_pause(self):
        f=self.f
        f.rpc("/temporary-offer");f.simulate_input();f.reconcile()
        f.q.pause_project(PROJECT,True)
        self.assertEqual(f.rpc("/temporary-close"),{})

    def test_no_close_after_owner_marker_tamper(self):
        f=self.f
        f.rpc("/temporary-offer");f.simulate_input();f.reconcile()
        (f.root/"temporary-owner.json").write_text("{}",encoding="utf-8")
        self.assertEqual(f.rpc("/temporary-close"),{})


if __name__=="__main__":
    unittest.main()
