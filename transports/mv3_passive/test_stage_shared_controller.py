"""Focused offline tests of the existing V017 public-code staging contract.

Real disposable Git objects and ZIPs, synthetic public bytes; never a host
installation, live database, browser or deployment. No release build.
"""
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

from transports.mv3_passive import stage_shared_controller as stage


def sha(data):
    return hashlib.sha256(data).hexdigest()


class ControllerStagingTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.repo = self.root / "source"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "CC staging fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.current = stage.CONTROLLER + stage.SHARED_CORE
        self.previous = tuple(p for p in self.current if p != "self_address.py")
        self.assertNotEqual(self.previous, self.current)
        # Real Git object pins for synthetic public extension/source bytes.
        self.payload = {p: stage.git_blob(("fixture payload " + p).encode())
                        for p in stage.PAYLOAD}
        self.base = dict(stage.V016)
        p = patch.object(stage, "PAYLOAD", self.payload)
        p.start()
        self.addCleanup(p.stop)
        for name, source in stage._sources(self.previous).items():
            data = (("fixture payload " + name.split("/", 1)[1])
                    if name.startswith("extension-payload/") else
                    "old public file " + source).encode()
            self.write(source, data)
        self.old = self.commit("old exact public release")
        self.write("self_address.py", b"new public identity module")
        self.write("operator_panel.py", b"new public operator")
        self.new = self.commit("new exact public release")
        self.candidate, self.new_pin = self.archive("candidate.zip", self.new, self.current)
        self.rollback, self.old_pin = self.archive("rollback.zip", self.old, self.previous)
        # Simulated external state is deliberately NOT passed to staging.
        self.home = self.root / "operator-home"
        self.home.mkdir()
        self.protected = {"operator-queue.sqlite3": b"fixture database",
                          "operator-queue.sqlite3-wal": b"fixture WAL",
                          "operator.json": b"fixture configuration",
                          "agent-access.json": b"fixture grant",
                          "operator.lock": b"fixture owner"}
        for name, data in self.protected.items():
            (self.home / name).write_bytes(data)
        self.scratch = self.root / "scratch"
        self.scratch.mkdir()
        real_mkdtemp = tempfile.mkdtemp
        p = patch.object(stage.tempfile, "mkdtemp", side_effect=lambda **kw:
                         real_mkdtemp(dir=self.scratch, **kw))
        p.start()
        self.addCleanup(p.stop)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args],
                                       stderr=subprocess.DEVNULL)

    def write(self, name, data):
        p = self.repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def commit(self, title):
        self.git("add", ".")
        self.git("commit", "-qm", title)
        return self.git("rev-parse", "HEAD").decode().strip()

    def archive(self, name, commit, paths, mutate=None):
        data = {n: self.git("show", commit + ":" + p)
                for n, p in stage._sources(paths).items()}
        index = dict(version="0.1.7", status="CANDIDATE_NOT_DEPLOYABLE_LIVE",
                     controller="SHARED_CORE_AND_FINITE_PILOT_NOT_LIVE_VERIFIED",
                     controller_mode="MANUAL_ONLY_AND_FIXTURE_ONLY",
                     source_commit=commit, controller_paths=list(paths),
                     payload_git_blobs=self.payload, install_base_git_blobs=self.base,
                     preserve_local=["extension/routes.js", "extension/config.js", "local.json"],
                     sha256={k: sha(v) for k, v in data.items()},
                     archive_source_git_blobs={k: stage.git_blob(v) for k, v in data.items()})
        extras = []
        if mutate:
            mutate(data, index, extras)
        path = self.root / name
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for n, v in data.items():
                z.writestr(n, v)
            z.writestr("release-index.json", json.dumps(index))
            for n, v in extras:
                z.writestr(n, v)
        return path, stage.ReleasePin(commit, sha(path.read_bytes()))

    def prepare(self, **kw):
        args = dict(candidate=self.candidate, rollback=self.rollback,
                    candidate_pin=self.new_pin, rollback_pin=self.old_pin,
                    checkout=self.repo, rollback_paths=self.previous)
        return stage.prepare_controller_release(**{**args, **kw})

    def assert_no_stage(self):
        self.assertEqual(list(self.scratch.iterdir()), [])
        self.assertEqual({p.name: p.read_bytes() for p in self.home.iterdir()}, self.protected)

    def test_exact_dual_release_and_state_continuity(self):
        result = self.prepare()
        self.assertEqual(result.parent, self.scratch)
        self.assertEqual({p.name for p in result.iterdir()},
                         {"candidate", "rollback", "release-plan.json"})
        plan = json.loads((result / "release-plan.json").read_text())
        self.assertEqual(plan["status"], "STAGED_ONLY_NOT_ACTIVATED")
        for label, paths, pin in (("candidate", self.current, self.new_pin),
                                  ("rollback", self.previous, self.old_pin)):
            expected = {p: self.git("show", pin.commit + ":" + p) for p in paths}
            actual = {p.relative_to(result / label).as_posix(): p.read_bytes()
                      for p in (result / label).rglob("*") if p.is_file()}
            self.assertEqual(actual, expected)
            self.assertEqual(plan[label]["commit"], pin.commit)
            self.assertEqual(plan[label]["archive_sha256"], pin.archive_sha256)
            self.assertEqual(plan[label]["files_sha256"], {k: sha(v) for k, v in actual.items()})
        self.assertFalse((result / "rollback/self_address.py").exists())
        self.assertIn("no_automatic_database_restore_or_event_replay",
                      plan["state_policy"]["rollback_requires"])
        self.assertEqual({p.name: p.read_bytes() for p in self.home.iterdir()}, self.protected)

    def test_wrong_archive_digest_and_same_release_denied(self):
        with self.assertRaisesRegex(ValueError, "SHA_MISMATCH"):
            self.prepare(candidate_pin=stage.ReleasePin(self.new, "0"*64))
        with self.assertRaisesRegex(ValueError, "DISTINCT_ROLLBACK"):
            self.prepare(rollback=self.candidate, rollback_pin=self.new_pin,
                         rollback_paths=self.current)
        self.assert_no_stage()

    def test_self_consistent_forged_index_does_not_replace_git_pin(self):
        def mutate(data, index, extras):
            n = "controller-delta/operator_panel.py"
            data[n] = b"wrong public source"
            index["sha256"][n] = sha(data[n])
            index["archive_source_git_blobs"][n] = stage.git_blob(data[n])
        path, pin = self.archive("forged.zip", self.new, self.current, mutate)
        with self.assertRaisesRegex(ValueError, "CONTENT_PIN_MISMATCH"):
            self.prepare(candidate=path, candidate_pin=pin)
        self.assert_no_stage()

    def test_unknown_private_and_traversal_paths_denied(self):
        for i, name in enumerate(("controller-delta/operator.json", "../outside.py",
                                  "controller-delta/OPERATOR.md/extra")):
            path, pin = self.archive("extra%d.zip" % i, self.new, self.current,
                                     lambda d, ix, e: e.append((name, b"unexpected")))
            with self.assertRaisesRegex(ValueError, "ALLOWLIST_MISMATCH"):
                self.prepare(candidate=path, candidate_pin=pin)
        with self.assertRaisesRegex(ValueError, "UNREVIEWED_ROLLBACK_PATH"):
            self.prepare(rollback_paths=self.previous + ("operator.json",))
        self.assert_no_stage()

    def test_duplicate_and_symlink_archive_members_denied(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            path, pin = self.archive("duplicate.zip", self.new, self.current,
                lambda d, ix, e: e.append(("controller-delta/operator_panel.py", b"duplicate")))
        with self.assertRaisesRegex(ValueError, "ALLOWLIST_MISMATCH"):
            self.prepare(candidate=path, candidate_pin=pin)
        def mutate(data, index, extras):
            name = "controller-delta/operator_panel.py"
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            extras.append((info, data.pop(name)))
        path, pin = self.archive("symlink.zip", self.new, self.current, mutate)
        with self.assertRaisesRegex(ValueError, "FILE_TYPE_OR_SIZE"):
            self.prepare(candidate=path, candidate_pin=pin)
        self.assert_no_stage()

    def test_replacement_objects_reject_before_staging(self):
        # A local replacement ref must not redefine an independently
        # reviewed immutable commit, even in a disposable object store.
        self.git("replace",self.new,self.old)
        with self.assertRaisesRegex(ValueError,"RELEASE_GIT_REPLACEMENTS_PRESENT"):
            self.prepare()
        self.assert_no_stage()

    def test_bad_rollback_rejects_before_any_output(self):
        path, pin = self.archive("bad-old.zip", self.old, self.previous,
            lambda d, ix, e: ix.update(source_commit=self.new))
        with self.assertRaisesRegex(ValueError, "INDEX_CONTRACT"):
            self.prepare(rollback=path, rollback_pin=pin)
        with self.assertRaisesRegex(ValueError, "ALLOWLIST_MISMATCH"):
            self.prepare(rollback_paths=self.current)
        self.assert_no_stage()

    def test_incomplete_rollback_denied_even_with_exact_git_pins(self):
        paths = ("OPERATOR.md",)
        path, pin = self.archive("incomplete-old.zip", self.old, paths)
        with self.assertRaisesRegex(ValueError, "ROLLBACK_CONTROLLER_INCOMPLETE"):
            self.prepare(rollback=path, rollback_pin=pin, rollback_paths=paths)
        self.assert_no_stage()

    def test_failed_write_leaves_no_completion_plan(self):
        original = stage.write_exclusive
        def fail_plan(path, data):
            if path.name == "release-plan.pending":
                original(path, data[:17])
                raise OSError("fixture disk failure after partial write")
            original(path, data)
        with patch.object(stage, "write_exclusive", side_effect=fail_plan):
            with self.assertRaises(OSError):
                self.prepare()
        roots = list(self.scratch.iterdir())
        self.assertEqual(len(roots), 1)
        self.assertFalse((roots[0] / "release-plan.json").exists())
        self.assertTrue((roots[0] / "release-plan.pending").is_file())
        self.assertEqual({p.name: p.read_bytes() for p in self.home.iterdir()}, self.protected)


if __name__ == "__main__":
    unittest.main()
