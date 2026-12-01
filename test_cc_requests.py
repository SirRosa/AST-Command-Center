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


if __name__ == "__main__":
    unittest.main(verbosity=2)
