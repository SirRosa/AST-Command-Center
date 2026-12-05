"""Offline fixture tests; only temporary Git repos and SQLite, no transport."""
import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import command_center as cc
from cc_requests import send, reserve_resume, inspect_resume, TTL_SECONDS
from send_message import main as send_main
from resume_agent import main as resume_main

REPO = "Fixture/Command-Center"


def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args],
                                   stderr=subprocess.DEVNULL, text=True).strip()


class RequestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "source"
        self.repo.mkdir()
        git(self.repo, "init", "-b", "main")
        git(self.repo, "config", "user.email", "fixture@example.invalid")
        git(self.repo, "config", "user.name", "Fixture")
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "task.md").write_text("Fixture", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "document")
        self.doc = git(self.repo, "rev-parse", "HEAD")
        (self.repo / "events").mkdir()
        self.checkout = self.root / "checkout"
        git(self.root, "clone", str(self.repo), str(self.checkout))
        self.source = dict(checkout=str(self.checkout), repository=REPO,
                           project="P", branch="main", event_directory="events")
        self.sources = [self.source]
        self.q = cc.Queue(self.root / "queue.sqlite3")
        for a in ("C", "W"):
            self.q.register("P", a, "http://127.0.0.1:8765/fixture/"+a.lower(), True)
        (self.root / "config.json").write_text(json.dumps({"sources": self.sources}), encoding="utf-8")
        original = cc.git

        def fixture_git(path, *args):
            # Only substitute the remote URL check; fetch, ancestry, object and
            # blob checks execute real Git against the temporary local remote.
            if args == ("remote", "get-url", "origin"):
                return "https://github.com/" + REPO + ".git"
            return original(path, *args)

        self.git_patch = patch.object(cc, "git", side_effect=fixture_git)
        self.git_patch.start()
        self.addCleanup(self.git_patch.stop)

    def publish(self, event_id, sender="C", recipient="W", correlation="turn1",
                release=None, kind="TASK_ASSIGNED", task="T", user=False, **changes):
        e = dict(schema_version=2, event_id=event_id, project_id="P",
                 sender=sender, recipient=recipient, type=kind, task_id=task,
                 correlation_id=correlation, release_turn=release is not None,
                 release_correlation_id=release, requires_user=user,
                 created_at="2026-12-01T00:00:00Z",
                 document=dict(repository=REPO, commit=self.doc, path="docs/task.md"))
        e.update(changes)
        path = "events/" + event_id + ".json"
        (self.repo / path).write_text(json.dumps(e), encoding="utf-8")
        git(self.repo, "add", path)
        git(self.repo, "commit", "-m", event_id)
        return dict(project="P", sender=sender, recipient=recipient, event_id=event_id,
                    correlation_id=correlation, release_correlation_id=release,
                    repository=REPO, commit=git(self.repo, "rev-parse", "HEAD"), path=path)

    def start_turn(self):
        self.q.pause(False)
        task = self.publish("task")
        self.assertEqual(send(self.q, self.sources, **task)["result"], "ACCEPTED")
        job = self.q.claim(True)
        self.assertEqual(job["event_id"], "task")
        self.q.finish(job["event_id"], job["lease"], "SENT")
        return task

    def checkpoint(self, event_id="cp", **kwargs):
        options = dict(sender="W", recipient="C", correlation="report1",
                       release="turn1", kind="CHECKPOINT_READY")
        options.update(kwargs)
        return self.publish(event_id, **options)

    def status(self, now=101):
        return inspect_resume(self.q, "P", "W", "turn1", now=now)

    def cli(self, entry, args):
        output = io.StringIO()
        with patch("sys.argv", ["fixture.py", "--home", str(self.root)]+args):
            with contextlib.redirect_stdout(output):
                try:
                    code = entry()
                except SystemExit as exc:
                    code = exc.code
        return code, json.loads(output.getvalue())

    def argv(self, ref):
        return [v for k, val in ref.items() if val is not None
                for v in ("--"+k.replace("_", "-"), val)]

    def test_cli_then_poll_one_row(self):
        ref = self.publish("task")
        code, result = self.cli(send_main, self.argv(ref))
        self.assertEqual((code, result["result"]), (0, "ACCEPTED"))
        self.assertEqual(result["queue_state"], "QUEUED")
        self.assertEqual(cc.poll(self.q, self.source)["duplicates"], 1)
        self.assertEqual(len(self.q.state()["events"]), 1)

    def test_poll_then_cli_one_row(self):
        ref = self.publish("task")
        self.assertEqual(cc.poll(self.q, self.source)["accepted"], 1)
        self.assertEqual(self.cli(send_main, self.argv(ref))[1]["result"], "DUPLICATE")
        self.assertEqual(len(self.q.state()["events"]), 1)

    def test_wrong_recipient_sender_correlation_and_source(self):
        ref = self.publish("task")
        for key, wrong in (("recipient","C"), ("sender","W"), ("correlation_id","wrong"),
                           ("release_correlation_id","wrong"), ("project","Other"),
                           ("repository","Other/Repo"), ("event_id","other"),
                           ("commit","a"*40), ("path","../secret")):
            with self.subTest(key=key):
                code, result = self.cli(send_main, self.argv(dict(ref, **{key:wrong})))
                self.assertEqual((code, result["result"]), (2, "REJECTED"))
        self.assertEqual(self.q.state()["events"], [])

    def test_wrong_origin_and_allowlist(self):
        ref = self.publish("task")
        with patch.object(cc, "git", side_effect=lambda *a: "https://github.com/Other/Repo"):
            self.assertEqual(self.cli(send_main, self.argv(ref))[0], 2)
        restricted = dict(self.source, allowed_event_ids=["other"])
        with self.assertRaises(ValueError):
            send(self.q, [restricted], **ref)

    def test_changed_immutable_event_rejected(self):
        ref = self.publish("task")
        path = self.repo / ref["path"]
        e = json.loads(path.read_text(encoding="utf-8"))
        e["correlation_id"] = "changed"
        path.write_text(json.dumps(e), encoding="utf-8")
        git(self.repo, "add", ref["path"])
        git(self.repo, "commit", "-m", "rewrite")
        with self.assertRaises(ValueError):
            send(self.q, self.sources, **ref)

    def test_unregistered_target(self):
        ref = self.publish("task", recipient="Unknown")
        with self.assertRaises(ValueError):
            send(self.q, self.sources, **ref)

    def test_pause_and_busy_preserved(self):
        self.start_turn()
        self.q.pause(True)
        ref = self.publish("next", correlation="turn2")
        self.assertEqual(send(self.q, self.sources, **ref)["queue_state"], "QUEUED")
        self.assertIsNone(self.q.claim(True))
        self.q.pause(False)
        self.assertIsNone(self.q.claim(True))
        self.q.pause_project("P", True)
        self.assertIsNone(self.q.claim(True))

    def test_resume_cli_duplicate_restart_no_dispatch(self):
        self.start_turn()
        ref = self.checkpoint()
        self.assertEqual(cc.poll(self.q, self.source)["accepted"], 1)
        code, result = self.cli(resume_main, ["reserve"]+self.argv(ref))
        self.assertEqual((code, result["result"], result["resume_state"]),
                         (0, "ACCEPTED", "PENDING_APPROVAL"))
        q = cc.Queue(self.root / "queue.sqlite3")
        q.recover()
        result = reserve_resume(q, self.sources, **ref)
        self.assertEqual(result["result"], "DUPLICATE")
        self.assertTrue(q.state()["paused"])
        q.pause(False)
        job = q.claim(True)
        self.assertEqual(job["event_id"], "cp")  # report to conductor, not resume
        q.finish(job["event_id"], job["lease"], "SENT")
        self.assertIsNone(q.claim(True))
        self.assertEqual(len(q.state()["events"]), 2)

    def test_second_checkpoint_same_turn_rejected(self):
        self.start_turn()
        ref = self.checkpoint()
        self.assertEqual(reserve_resume(self.q, self.sources, now=100, **ref)["result"], "ACCEPTED")
        ref2 = self.checkpoint("cp2", correlation="report2")
        self.assertEqual(reserve_resume(self.q, self.sources, now=101, **ref2)["result"], "REJECTED")
        self.assertEqual(self.status()["resume_state"], "INVALIDATED")

    def test_expiry_duplicate_does_not_extend(self):
        self.start_turn()
        ref = self.checkpoint()
        reserve_resume(self.q, self.sources, now=100, **ref)
        self.assertEqual(reserve_resume(self.q, self.sources, now=100+TTL_SECONDS-1, **ref)["result"],
                         "DUPLICATE")
        self.assertEqual(self.status(now=100+TTL_SECONDS)["reason"], "EXPIRED")
        self.assertEqual(reserve_resume(self.q, self.sources, now=100+TTL_SECONDS+1, **ref)["resume_state"],
                         "INVALIDATED")

    def test_pending_decision_takes_priority(self):
        self.start_turn()
        send(self.q, self.sources, **self.publish("decision", correlation="turn2"))
        result = reserve_resume(self.q, self.sources, now=100, **self.checkpoint())
        self.assertEqual(result["result"], "REJECTED")
        self.assertEqual(self.q.claim(True)["event_id"], "decision")

    def test_newer_decision_invalidates(self):
        self.start_turn()
        reserve_resume(self.q, self.sources, now=100, **self.checkpoint())
        send(self.q, self.sources, **self.publish("decision", correlation="turn2"))
        self.assertEqual(self.status()["resume_state"], "INVALIDATED")
        # Existing FIFO preserves the earlier checkpoint to the conductor;
        # no synthetic resume competes with the ordinary decision.
        self.assertEqual(self.q.claim(True)["event_id"], "cp")

    def test_manual_cancel_and_tombstone(self):
        self.start_turn()
        ref = self.checkpoint()
        code, result = self.cli(resume_main, ["cancel","--project","P","--agent","W",
            "--release-correlation-id","turn1","--reason","MANUAL_RESUME"])
        self.assertEqual((code, result["reason"]), (0, "MANUAL_RESUME"))
        self.assertEqual(reserve_resume(self.q, self.sources, **ref)["result"], "REJECTED")

    def test_service_limit_cancel_survives_restart(self):
        self.start_turn()
        ref = self.checkpoint()
        reserve_resume(self.q, self.sources, now=100, **ref)
        inspect_resume(self.q, "P", "W", "turn1", cancel="SERVICE_LIMIT", now=101)
        q = cc.Queue(self.root / "queue.sqlite3")
        self.assertEqual(reserve_resume(q, self.sources, now=102, **ref)["reason"], "SERVICE_LIMIT")

    def test_blocked_or_waiting_never_resumes(self):
        self.start_turn()
        ref = self.checkpoint(user=True)
        with self.assertRaises(ValueError):
            reserve_resume(self.q, self.sources, now=100, **ref)
        ref = self.checkpoint("block", kind="BLOCKED")
        with self.assertRaises(ValueError):
            reserve_resume(self.q, self.sources, now=100, **ref)

    def test_noncheckpoint_and_wrong_release(self):
        self.start_turn()
        ref = self.checkpoint(kind="REPORT_READY")
        with self.assertRaises(ValueError):
            reserve_resume(self.q, self.sources, now=100, **ref)
        ref = self.checkpoint("badrelease", release="old")
        self.assertEqual(reserve_resume(self.q, self.sources, now=100, **ref)["reason"],
                         "TURN_NOT_CONFIRMED")
        self.assertEqual(next(a for a in self.q.state()["agents"] if a["id"]=="W")["state"], "WORKING")

    def test_mapping_change_invalidates(self):
        self.start_turn()
        reserve_resume(self.q, self.sources, now=100, **self.checkpoint())
        with self.q.db() as c:
            c.execute("UPDATE agents SET url=? WHERE project='P' AND id='W'",
                      ("http://127.0.0.1:8765/fixture/new",))
        self.assertEqual(self.status()["reason"], "ROUTING_CHANGED")

    def test_cancel_reasons_and_no_secret_echo(self):
        code, result = self.cli(resume_main, ["cancel","--project","P","--agent","W",
            "--release-correlation-id","turn1","--reason","SECRET_VALUE"])
        self.assertEqual(code, 2)
        self.assertNotIn("SECRET_VALUE", json.dumps(result))

    def test_wrong_task_does_not_release(self):
        self.start_turn()
        ref = self.checkpoint(task="Different")
        self.assertEqual(reserve_resume(self.q, self.sources, **ref)["reason"], "TASK_MISMATCH")
        self.assertEqual(len(self.q.state()["events"]), 1)
        self.assertEqual(next(a for a in self.q.state()["agents"] if a["id"]=="W")["state"], "WORKING")

    def test_project_pause_without_busy(self):
        self.q.pause(False)
        self.q.pause_project("P", True)
        ref = self.publish("task")
        self.assertEqual(send(self.q, self.sources, **ref)["queue_state"], "QUEUED")
        self.assertIsNone(self.q.claim(True))
        self.q.pause_project("P", False)
        self.assertEqual(self.q.claim(True)["event_id"], "task")

    def test_missing_document_and_ambiguous_source(self):
        ref = self.publish("task", document=dict(repository=REPO, commit=self.doc, path="docs/missing.md"))
        code, result = self.cli(send_main, self.argv(ref))
        self.assertEqual((code,result["result"]), (2,"REJECTED"))
        with self.assertRaises(ValueError):
            send(self.q, self.sources+self.sources, **ref)
        self.assertEqual(self.q.state()["events"], [])

    def test_handoff_cancellation_is_permanent(self):
        self.start_turn()
        ref = self.checkpoint()
        self.assertEqual(reserve_resume(self.q, self.sources, now=100, **ref)["result"], "ACCEPTED")
        inspect_resume(self.q, "P", "W", "turn1", cancel="HANDOFF", now=101)
        self.assertEqual(reserve_resume(self.q, self.sources, now=102, **ref)["resume_state"], "INVALIDATED")
        self.assertEqual(self.status()["reason"], "HANDOFF")

    def test_uncertain_turn_never_resumes(self):
        self.q.pause(False)
        send(self.q, self.sources, **self.publish("task"))
        job = self.q.claim(True)
        self.q.finish(job["event_id"], job["lease"], "UNCERTAIN")
        ref = self.checkpoint()
        result = reserve_resume(self.q, self.sources, **ref)
        self.assertEqual(result["reason"], "TURN_NOT_CONFIRMED")
        self.assertIsNone(self.q.claim(True))



class PromotionTests(unittest.TestCase):
    """Pure fixture evidence for DEC-002; no live adapter, no host access."""

    def setUp(self):
        from types import SimpleNamespace
        self.ns = SimpleNamespace
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "queue.sqlite3"
        self.q = cc.Queue(self.db)
        self.url = "http://127.0.0.1:8765/fixture/w"
        self.q.register("P", "W", self.url, True)
        self.q.register("P", "C", "http://127.0.0.1:8765/fixture/c", True)
        self.q.pause(False)
        self.q.ingest(self.event("task", "C", "W", "turn1"), REPO)
        job = self.q.claim(True)
        self.q.finish(job["event_id"], job["lease"], "SENT")
        self.cp = self.event("cp", "W", "C", "report1", release="turn1", kind="CHECKPOINT_READY")
        self.assertEqual(self.reserve()["result"], "ACCEPTED")

    def event(self, id, sender, recipient, corr, release=None, kind="TASK_ASSIGNED"):
        return dict(schema_version=2,event_id=id,project_id="P",sender=sender,recipient=recipient,
                    type=kind,task_id="T",correlation_id=corr,created_at="2026-12-01T00:00:00Z",
                    document=dict(repository=REPO,commit="a"*40,path="docs/task.md"),
                    release_turn=release is not None,release_correlation_id=release,requires_user=False)

    def reserve(self):
        # The accepted request tests separately exercise real Git verification.
        with patch("cc_requests.verified_event", return_value=self.cp):
            return reserve_resume(self.q, [], repository=REPO)

    def obs(self, generation="fixture:1", **changes):
        import time
        fields = dict(target=self.ns(project="P",agent="W",url=self.url),
                      generation=generation,state="READY",observed_at=time.monotonic(),
                      identity_verified=True,turn_inactive=True,send_enabled=True,service_unrestricted=True)
        fields.update(changes)
        return self.ns(**fields)

    def promote(self, obs=None, clear=True):
        return self.q.promote_resume(obs or self.obs(), lifecycle_clear=clear)

    def claim(self, obs=None, clear=True, id=None):
        return self.q.claim(True, available={self.url}, event_id=id,
                            resume_observation=obs or self.obs(),resume_lifecycle_clear=clear)

    def authorize(self, job, obs=None, clear=True):
        if obs is None:
            import time
            with self.q.db() as c:
                row=c.execute("SELECT claim_at FROM cc_resume_intents WHERE promoted_event=?",(job["event_id"],)).fetchone()
            # Windows monotonic() can remain at the same tick across a claim.
            # Wait for a genuinely newer fixture observation, not a weaker guard.
            if row is not None and row[0] is not None:
                until=time.monotonic()+1
                while time.monotonic()<=row[0] and time.monotonic()<until:time.sleep(.001)
            obs=self.obs()
        return self.q.authorize_resume(job,obs,lifecycle_clear=clear)

    def state(self,id):
        with self.q.db() as c:
            return dict(c.execute("SELECT * FROM events WHERE id=?",(id,)).fetchone())

    def status(self, cancel=None):
        return inspect_resume(self.q,"P","W","turn1",cancel=cancel)

    def decision(self):
        self.q.ingest(self.event("decision","C","W","turn2"),REPO)

    def expire(self):
        with self.q.db() as c:
            c.execute("UPDATE cc_resume_intents SET expires=0")

    def test_promote_claim_authorize_delivery_one_shot(self):
        id=self.promote()
        self.assertTrue(id.startswith(cc.LOCAL_RESUME_PREFIX))
        self.assertEqual(self.promote(),id)
        row=self.state(id)
        e=json.loads(row["body"])
        self.assertEqual((row["local_resume"],e["type"],e["sender"],e["recipient"]),(1,"RESUME_LOCAL","W","W"))
        self.assertNotEqual(e["correlation_id"],"turn1")
        self.assertNotEqual(e["correlation_id"],id)
        self.assertEqual(e["document"],self.cp["document"])
        job=self.claim(id=id)
        self.assertTrue(job["local_resume"])
        self.assertIn("Kontynuuj",job["prompt"])
        self.assertIn("/blob/"+"a"*40+"/docs/task.md",job["prompt"])
        self.assertTrue(self.authorize(job))
        self.assertFalse(self.authorize(job))
        self.q.finish(id,job["lease"],"SENT")
        self.assertEqual(self.state(id)["state"],"DELIVERED")
        self.assertEqual(self.status()["resume_state"],"DELIVERED")
        self.assertEqual(self.reserve()["result"],"DUPLICATE")
        self.assertIsNone(self.promote())
        self.q.ingest(self.event("nextcp","W","C","report2",release=e["correlation_id"],kind="CHECKPOINT_READY"),REPO)
        self.assertEqual(next(a for a in self.q.state()["agents"] if a["id"]=="W")["state"],"IDLE")
        self.assertIsNone(self.promote())  # no new intent registered

    def test_concurrent_promotion(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        barrier=Barrier(4)
        def run(_):
            barrier.wait(timeout=10)
            return self.promote()
        with ThreadPoolExecutor(max_workers=4) as pool:
            ids=list(pool.map(run,range(4)))
        self.assertIsNotNone(ids[0])
        self.assertEqual(len(set(ids)),1)
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM events WHERE local_resume=1").fetchone()[0],1)

    def test_restart_promoted_no_duplicate(self):
        id=self.promote()
        self.q=cc.Queue(self.db)
        self.q.recover()
        self.assertIsNone(self.promote())
        self.assertIsNone(self.claim())
        self.q.pause(False)
        self.assertEqual(self.promote(),id)
        self.assertEqual(self.claim(id=id)["event_id"],id)

    def test_manual_only_no_resume_claim(self):
        id=self.promote()
        self.assertIsNone(self.q.claim(True,available={self.url},event_id=id))
        self.assertIsNone(self.q.claim(False,event_id=id))
        self.assertIsNone(self.claim(clear=False,id=id))
        self.assertEqual(self.state(id)["state"],"QUEUED")
        self.assertEqual(self.q.claim(True)["event_id"],"cp")

    def test_no_ready_or_lifecycle_clearance(self):
        import time
        self.assertIsNone(self.q.promote_resume(None,lifecycle_clear=True))
        self.assertIsNone(self.promote(clear=False))
        for obs in (self.obs(state="BUSY"),self.obs(state="UNKNOWN"),self.obs(service_unrestricted=False),
                    self.obs(identity_verified=False),self.obs(turn_inactive=False),self.obs(send_enabled=False),
                    self.obs(observed_at=time.monotonic()-10),self.obs(observed_at=time.monotonic()+10),
                    self.obs(target=self.ns(project="P",agent="W",url="http://127.0.0.1:8765/fixture/wrong"))):
            self.assertIsNone(self.promote(obs))
        self.assertIsNone(self.q.promote_resume(self.obs(),lifecycle_clear=True,max_age=float("inf")))
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM events WHERE local_resume=1").fetchone()[0],0)

    def test_live_route_denied_even_with_positive_observation(self):
        live="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
        with self.q.db() as c:
            c.execute("UPDATE agents SET url=? WHERE project='P' AND id='W'",(live,))
            from cc_requests import route_digest
            c.execute("UPDATE cc_resume_intents SET route_digest=?",(route_digest(live),))
        self.url=live
        self.assertIsNone(self.promote())

    def test_public_ingest_cannot_spoof_internal_namespace(self):
        id=self.promote()
        internal=json.loads(self.state(id)["body"])
        with self.assertRaises(ValueError):
            self.q.ingest(internal,REPO)
        with self.assertRaises(ValueError):
            self.q.ingest(self.event(id,"C","W","turn3"),REPO)
        with self.assertRaises(ValueError):
            self.q.ingest(self.event("fake","C","W",internal["correlation_id"]),REPO)
        self.assertEqual(self.state(id)["state"],"QUEUED")

    def test_decision_after_promotion_priority(self):
        id=self.promote()
        self.decision()
        self.assertIsNone(self.claim(id=id))
        ordinary=self.claim()
        self.assertEqual(ordinary["event_id"],"decision")
        self.assertNotIn("local_resume",ordinary)
        self.assertIsNone(self.promote())
        self.assertIn(self.status()["resume_state"],("INVALIDATED","CANCELLED"))
        self.assertEqual(self.state(id)["state"],"CANCELLED")

    def test_decision_between_claim_and_effect(self):
        id=self.promote()
        job=self.claim(id=id)
        self.decision()
        self.assertFalse(self.authorize(job))
        self.q.finish(id,job["lease"],"NOT_SENT")
        self.assertEqual(self.state(id)["state"],"CANCELLED")
        self.assertEqual(self.claim()["event_id"],"decision")

    def test_decision_after_authorization_uncertain(self):
        id=self.promote()
        job=self.claim(id=id)
        self.assertTrue(self.authorize(job))
        self.decision()
        self.q.finish(id,job["lease"],"UNCERTAIN")
        self.assertEqual(self.state(id)["state"],"UNCERTAIN")
        self.assertIsNone(self.claim())
        self.q.pause(True)
        self.q.reconcile(id,"NOT_SENT")  # operator verified no effect
        self.assertEqual(self.state(id)["state"],"CANCELLED")
        self.q.pause(False)
        self.assertEqual(self.claim()["event_id"],"decision")

    def test_global_project_pause_at_boundaries(self):
        self.q.pause(True)
        self.assertIsNone(self.promote())
        self.q.pause(False)
        self.q.pause_project("P",True)
        self.assertIsNone(self.promote())
        self.q.pause_project("P",False)
        id=self.promote()
        self.q.pause(True)
        self.assertIsNone(self.claim(id=id))
        self.q.pause(False)
        self.q.pause_project("P",True)
        self.assertIsNone(self.claim(id=id))
        self.q.pause_project("P",False)
        job=self.claim(id=id)
        self.q.pause_project("P",True)
        self.assertFalse(self.authorize(job))
        self.q.finish(id,job["lease"],"NOT_SENT")
        self.assertEqual(self.state(id)["state"],"CANCELLED")

    def test_cancel_before_claim(self):
        id=self.promote()
        self.status("MANUAL_RESUME")
        self.assertEqual(self.state(id)["state"],"CANCELLED")
        self.assertIsNone(self.claim(id=id))
        self.assertIsNone(self.promote())

    def test_cancel_between_claim_and_effect(self):
        id=self.promote()
        job=self.claim(id=id)
        self.status("HANDOFF")
        self.assertEqual(self.state(id)["state"],"DISPATCHING")
        self.assertFalse(self.authorize(job))
        self.q.finish(id,job["lease"],"NOT_SENT")
        self.assertEqual(self.state(id)["state"],"CANCELLED")
        self.assertIsNone(self.promote())

    def test_expiry_before_promotion(self):
        self.expire()
        self.assertIsNone(self.promote())
        self.assertEqual(self.status()["reason"],"EXPIRED")

    def test_expiry_before_claim(self):
        id=self.promote()
        self.expire()
        self.assertIsNone(self.claim(id=id))
        self.assertEqual(self.state(id)["state"],"CANCELLED")

    def test_expiry_before_effect(self):
        id=self.promote()
        job=self.claim(id=id)
        self.expire()
        self.assertFalse(self.authorize(job))
        self.q.finish(id,job["lease"],"NOT_SENT")
        self.assertEqual(self.state(id)["state"],"CANCELLED")

    def test_generation_change_before_claim(self):
        id=self.promote()
        self.assertIsNone(self.claim(self.obs("fixture:2"),id=id))
        self.assertEqual(self.state(id)["state"],"CANCELLED")

    def test_generation_change_before_effect(self):
        id=self.promote()
        job=self.claim(id=id)
        self.assertFalse(self.authorize(job,self.obs("fixture:2")))
        self.q.finish(id,job["lease"],"NOT_SENT")
        self.assertEqual(self.state(id)["state"],"CANCELLED")

    def test_mapping_change_before_claim(self):
        id=self.promote()
        with self.q.db() as c:
            c.execute("UPDATE agents SET url=? WHERE project='P' AND id='W'",
                      ("http://127.0.0.1:8765/fixture/new",))
        self.url="http://127.0.0.1:8765/fixture/new"
        self.assertIsNone(self.claim(id=id))
        self.assertEqual(self.state(id)["state"],"CANCELLED")

    def test_service_limit_before_effect(self):
        id=self.promote()
        job=self.claim(id=id)
        self.assertFalse(self.authorize(job,self.obs(service_unrestricted=False)))
        self.status("SERVICE_LIMIT")
        self.q.finish(id,job["lease"],"NOT_SENT")
        self.assertEqual(self.state(id)["state"],"CANCELLED")
        self.assertIsNone(self.promote())

    def test_stale_ready_rejected_before_effect(self):
        import time
        id=self.promote()
        job=self.claim(id=id)
        self.assertFalse(self.authorize(job,self.obs(observed_at=time.monotonic()-10)))
        self.assertFalse(self.authorize(job,clear=False))
        self.q.finish(id,job["lease"],"NOT_SENT")
        self.assertEqual(self.state(id)["state"],"CANCELLED")

    def test_wrong_lease_and_prompt_no_authorization(self):
        id=self.promote()
        job=self.claim(id=id)
        self.assertFalse(self.authorize(dict(job,lease="bad")))
        self.assertFalse(self.authorize(dict(job,prompt="forged")))
        self.assertTrue(self.authorize(job))
        self.q.finish(id,job["lease"],"SENT")

    def test_sent_without_authorization_uncertain(self):
        id=self.promote()
        job=self.claim(id=id)
        self.q.finish(id,job["lease"],"SENT")
        self.assertEqual(self.state(id)["state"],"UNCERTAIN")
        self.assertIsNone(self.promote())
        self.assertIsNone(self.claim())

    def test_restart_after_authorization_uncertain(self):
        id=self.promote()
        job=self.claim(id=id)
        self.assertTrue(self.authorize(job))
        self.q=cc.Queue(self.db)
        self.q.recover()
        self.assertEqual(self.state(id)["state"],"UNCERTAIN")
        self.assertEqual(self.status()["resume_state"],"UNCERTAIN")
        self.status("CANCELLED")
        self.assertEqual(self.state(id)["state"],"UNCERTAIN")
        self.assertIsNone(self.promote())
        self.q.reconcile(id,"NOT_SENT")
        self.assertEqual(self.state(id)["state"],"CANCELLED")
        self.q.pause(False)
        self.assertIsNone(self.promote())
        self.assertIsNone(self.claim())

    def test_prior_turn_not_confirmed_at_promotion(self):
        with self.q.db() as c:
            c.execute("UPDATE events SET state='UNCERTAIN' WHERE id='task'")
        self.assertIsNone(self.promote())
        self.assertIn(self.status()["reason"],("PENDING_INBOUND","CHECKPOINT_UNVERIFIED"))

    def test_resource_guard_still_enforced(self):
        self.q.pause(True)
        self.q.require_resource("P","W","UE")
        self.q.require_resource("P","C","UE")
        self.q.pause(False)
        id=self.promote()
        cp=self.q.claim(True,available={"http://127.0.0.1:8765/fixture/c"})
        self.q.finish(cp["event_id"],cp["lease"],"SENT")
        self.assertIsNone(self.claim(id=id))
        self.q.ingest(self.event("releaseC","C","W","doneC",release="report1",kind="TURN_RELEASED"),REPO)
        self.assertIsNone(self.claim(id=id)) # newer inbound release conservatively supersedes intent



    def test_preclaim_observation_cannot_authorize(self):
        obs=self.obs()
        id=self.promote(obs)
        job=self.claim(obs,id=id)
        self.assertIsNotNone(job)
        self.assertFalse(self.authorize(job,obs))
        self.assertTrue(self.authorize(job))
        self.q.finish(id,job["lease"],"SENT")

    def test_resume_target_discovery_and_pause(self):
        self.assertEqual(self.q.resume_targets(),[dict(project="P",agent="W",url=self.url)])
        self.q.pause(True)
        self.assertEqual(self.q.resume_targets(),[])
        self.q.pause(False)
        self.q.pause_project("P",True)
        self.assertEqual(self.q.resume_targets(),[])
        self.q.pause_project("P",False)
        id=self.promote()
        self.assertEqual(self.q.resume_targets(),[dict(project="P",agent="W",url=self.url)])
        job=self.claim(id=id)
        self.assertEqual(self.q.resume_targets(),[])
        self.q.finish(id,job["lease"],"NOT_SENT")
        self.assertEqual(self.q.resume_targets(),[])

    def test_upgrade_accepted_metadata_schema(self):
        # Reconstruct the prior schema using real SQLite; no loss of existing intent.
        with self.q.db() as c:
            c.execute("DROP INDEX cc_resume_promoted_event")
            c.execute("""CREATE TABLE previous_intents(
                project TEXT NOT NULL, agent TEXT NOT NULL, release_id TEXT NOT NULL,
                checkpoint TEXT, checkpoint_seq INTEGER, route_digest TEXT,
                created REAL NOT NULL, expires REAL NOT NULL, state TEXT NOT NULL, reason TEXT,
                PRIMARY KEY(project,agent,release_id), UNIQUE(checkpoint))""")
            c.execute("""INSERT INTO previous_intents SELECT project,agent,release_id,checkpoint,checkpoint_seq,
                         route_digest,created,expires,state,reason FROM cc_resume_intents""")
            c.execute("DROP TABLE cc_resume_intents")
            c.execute("ALTER TABLE previous_intents RENAME TO cc_resume_intents")
        self.q=cc.Queue(self.db)
        self.assertEqual(self.q.resume_targets(),[dict(project="P",agent="W",url=self.url)])
        id=self.promote()
        self.assertIsNotNone(id)
        job=self.claim(id=id)
        self.assertTrue(self.authorize(job))
        self.q.finish(id,job["lease"],"SENT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
