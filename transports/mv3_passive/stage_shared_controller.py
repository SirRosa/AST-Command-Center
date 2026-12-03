"""V017 shared-controller staging, not installation or activation.

Verify both public controller releases against independently supplied archive
SHA-256, full Git commit and the existing explicit builder allowlist. Prepare
fresh side-by-side code trees in an OS temporary directory only. No operator
home, database, configuration, grant, browser, dispatcher, or live update is
opened, copied, migrated, replaced or launched. Caller supplies trusted pins
from reviewed releases and a local trusted Git object database.
"""
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tempfile
import zipfile

from transports.mv3_passive.build_v017_candidate import (
    CONTROLLER, SHARED_CORE, PAYLOAD, V016, git_blob,
)
from transports.mv3_passive.stage_v017 import write_exclusive

_LIMIT = 32 * 1024 * 1024
_FILE_LIMIT = 2 * 1024 * 1024
_HEX40 = re.compile(r"[0-9a-f]{40}")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_PRESERVE = ["extension/routes.js", "extension/config.js", "local.json"]
_PREFIX = "controller-delta/"
_INDEX = "release-index.json"
# Earliest independently reviewed shared-controller closure (ff84b057).
# Later optional modules can be absent in an older complete rollback, but
# a reviewed commit containing only a few selected public files is not a
# runnable rollback release. Keep this baseline explicit.
_ROLLBACK_CORE = (
    "Start-Command-Center.cmd", "OPERATOR.md", "agent_control.py",
    "agent_monitor.py", "cc_monitor_adapter.py", "cc_mv3_bridge.py",
    "cc_requests.py", "chat_lifecycle.py", "command_center.py",
    "context_telemetry.py", "generation_ingress.py", "generation_turns.py",
    "operator_panel.py", "resume_agent.py", "send_message.py",
    "telemetry_reporting.py", "turn_budget.py", "transports/cc_a2.py",
    "transports/mv3_registered/bridge.py", "transports/mv3_roundtrip/bridge.py",
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


@dataclass(frozen=True)
class ReleasePin:
    # Must be independently obtained from reviewed release/CI evidence, never
    # inferred from the untrusted archive's self-description.
    commit: str
    archive_sha256: str


def _regular(path):
    p = Path(path).absolute()
    require(p.is_file() and not p.is_symlink() and p.resolve(strict=True) == p,
            "STAGING_SOURCE_NOT_REGULAR")
    require(stat.S_ISREG(p.stat().st_mode), "STAGING_SOURCE_NOT_REGULAR")
    return p


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _json_unique(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "DUPLICATE_INDEX_KEY")
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=pairs)


def _paths(paths):
    paths = tuple(paths)
    require(bool(paths) and all(isinstance(p, str) and
                re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", p)
                and all(part not in (".", "..") for part in PurePosixPath(p).parts)
                for p in paths), "INVALID_CONTROLLER_ALLOWLIST")
    require(len(paths) == len(set(paths)) and
            len(paths) == len({p.casefold() for p in paths}), "INVALID_CONTROLLER_ALLOWLIST")
    return paths


def _sources(paths):
    result = {_PREFIX + p: p for p in paths}
    result.update({"extension-payload/" + n: "transports/mv3_passive/" + n
                   for n in PAYLOAD})
    result["DEPLOYMENT.md"] = "tasks/CC-A4-V017-Deployment.md"
    return result


def _git(checkout, *args):
    # Read-only Git object access; no network, checkout, fetch or execution of
    # release code. Caller supplies trusted local object store.
    return subprocess.check_output(["git", "--no-replace-objects", "-C", str(checkout), *args],
                                   timeout=30, stderr=subprocess.DEVNULL)


def _git_pins(checkout, commit, paths):
    require(_git(checkout, "rev-parse", "--verify", commit + "^{commit}").decode().strip()
            == commit, "RELEASE_COMMIT_NOT_EXACT")
    raw = _git(checkout, "ls-tree", "-r", "-z", commit, "--", *paths)
    result = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, blob = meta.decode("ascii").split(" ")
        name = name.decode("utf-8")
        require(mode in ("100644", "100755") and kind == "blob"
                and _HEX40.fullmatch(blob) and name not in result,
                "RELEASE_GIT_FILE_TYPE")
        result[name] = blob
    require(set(result) == set(paths), "RELEASE_GIT_ALLOWLIST_MISMATCH")
    return result


def _verified_archive(archive, pin, checkout, paths):
    require(type(pin) is ReleasePin and isinstance(pin.commit, str)
            and _HEX40.fullmatch(pin.commit) and isinstance(pin.archive_sha256, str)
            and _HEX64.fullmatch(pin.archive_sha256), "INDEPENDENT_RELEASE_PIN_REQUIRED")
    file = _regular(archive)
    with file.open("rb") as stream:
        raw = stream.read(_LIMIT + 1)
    require(len(raw) <= _LIMIT and _sha(raw) == pin.archive_sha256,
            "RELEASE_ARCHIVE_SHA_MISMATCH")
    sources = _sources(paths)
    expected = set(sources)
    pins = _git_pins(checkout, pin.commit, tuple(sources.values()))
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos = z.infolist()
        names = [entry.filename for entry in infos]
        require(len(names) == len(set(names)) and set(names) == expected | {_INDEX},
                "RELEASE_ARCHIVE_ALLOWLIST_MISMATCH")
        require(all(not entry.is_dir() and entry.file_size <= _FILE_LIMIT
                    and stat.S_IFMT(entry.external_attr >> 16) in (0, stat.S_IFREG)
                    and not entry.flag_bits & 1 for entry in infos)
                and sum(entry.file_size for entry in infos) <= _LIMIT,
                "RELEASE_ARCHIVE_FILE_TYPE_OR_SIZE")
        index = _json_unique(z.read(_INDEX))
        require(type(index) is dict and index.get("source_commit") == pin.commit
                and index.get("version") == "0.1.7"
                and index.get("status") == "CANDIDATE_NOT_DEPLOYABLE_LIVE"
                and index.get("controller") == "SHARED_CORE_AND_FINITE_PILOT_NOT_LIVE_VERIFIED"
                and index.get("controller_mode") == "MANUAL_ONLY_AND_FIXTURE_ONLY"
                and index.get("payload_git_blobs") == PAYLOAD
                and index.get("install_base_git_blobs") == V016
                and index.get("preserve_local") == _PRESERVE,
                "RELEASE_INDEX_CONTRACT_MISMATCH")
        require(type(index.get("controller_paths")) is list
                and _paths(index["controller_paths"]) == paths,
                "RELEASE_CONTROLLER_PATHS_MISMATCH")
        hashes, blobs = index.get("sha256"), index.get("archive_source_git_blobs")
        require(type(hashes) is dict and type(blobs) is dict
                and set(hashes) == set(blobs) == expected, "RELEASE_INDEX_PIN_SET")
        data = {}
        for name, source in sources.items():
            value = z.read(name)
            actual = git_blob(value)
            require(_sha(value) == hashes[name] and actual == blobs[name] == pins[source],
                    "RELEASE_CONTENT_PIN_MISMATCH")
            if name.startswith("extension-payload/"):
                require(actual == PAYLOAD[name.split("/", 1)[1]], "RELEASE_PAYLOAD_PIN_MISMATCH")
            if name.startswith(_PREFIX):
                data[source] = value
    return data


def prepare_controller_release(candidate, rollback, *, candidate_pin, rollback_pin,
                               checkout, rollback_paths):
    """Prepare two immutable-by-contract public code trees, no active target.

    The current builder allowlist is authoritative for the candidate. A5 must
    supply the reviewed previous release's exact ordered allowlist; an older
    subset is permitted, unknown paths are not. A rollback tree is mandatory.
    No CLI, activation, self-update, database backup, or rollback execution.
    A5 must separately establish the actual installed previous release pin,
    exclusive stopped owner and schema compatibility before any activation.
    """
    checkout = Path(checkout).absolute()
    require(checkout.is_dir() and not checkout.is_symlink()
            and checkout.resolve(strict=True) == checkout, "TRUSTED_GIT_STORE_REQUIRED")
    require(not _git(checkout, "replace", "-l").strip(),
            "RELEASE_GIT_REPLACEMENTS_PRESENT")
    current = _paths(CONTROLLER + SHARED_CORE)
    previous = _paths(rollback_paths)
    require(set(previous) <= set(current), "UNREVIEWED_ROLLBACK_PATH")
    require(set(CONTROLLER + _ROLLBACK_CORE) <= set(previous), "ROLLBACK_CONTROLLER_INCOMPLETE")
    require(type(candidate_pin) is ReleasePin and type(rollback_pin) is ReleasePin
            and candidate_pin.commit != rollback_pin.commit
            and candidate_pin.archive_sha256 != rollback_pin.archive_sha256,
            "DISTINCT_ROLLBACK_RELEASE_REQUIRED")
    new = _verified_archive(candidate, candidate_pin, checkout, current)
    old = _verified_archive(rollback, rollback_pin, checkout, previous)
    # Both archives fully verified before any filesystem output. Fresh root
    # only; no path to a live target is accepted. A failed stage leaves no
    # completion plan, never automatically activates or deletes another tree.
    root = Path(tempfile.mkdtemp(prefix="cc-controller-release-")).resolve()
    for label, files in (("candidate", new), ("rollback", old)):
        base = root / label
        base.mkdir()
        for name, data in files.items():
            dst = base.joinpath(*PurePosixPath(name).parts)
            dst.parent.mkdir(parents=True, exist_ok=True)
            write_exclusive(dst, data)
        require(all(_regular(base.joinpath(*PurePosixPath(name).parts)).read_bytes() == data
                    for name, data in files.items()), "STAGED_CONTROLLER_READBACK_MISMATCH")
    plan = {
        "status": "STAGED_ONLY_NOT_ACTIVATED",
        "candidate": {"directory": "candidate", "commit": candidate_pin.commit,
                      "archive_sha256": candidate_pin.archive_sha256,
                      "files_sha256": {p: _sha(v) for p, v in new.items()}},
        "rollback": {"directory": "rollback", "commit": rollback_pin.commit,
                     "archive_sha256": rollback_pin.archive_sha256,
                     "files_sha256": {p: _sha(v) for p, v in old.items()}},
        "state_policy": {
            "operator_home": "PRESERVE_EXISTING_LOCATION_UNTOUCHED",
            "protected": ["operator-queue.sqlite3", "operator-queue.sqlite3-wal",
                          "operator-queue.sqlite3-shm", "operator.json",
                          "agent-access.json", "operator.lock", "source-checkouts",
                          "local-grants-and-pairing", "extension/routes.js",
                          "extension/config.js", "local.json"],
            "activation_requires": ["actual_authorization", "verify_installed_previous_pin",
                                    "pause_and_join_exclusive_owner", "verify_no_uncertain_effect",
                                    "verified_consistent_state_backup_and_schema_compatibility",
                                    "single_owner_same_operator_home"],
            "rollback_requires": ["actual_authorization", "pause_and_join_exclusive_owner",
                                  "verify_current_code_pin_and_state_compatibility",
                                  "no_automatic_database_restore_or_event_replay"],
        },
    }
    # Publish completion only after a fully flushed/read-back plan. A disk
    # failure during the write leaves only a pending file, never a valid
    # completion marker. Both paths are inside our exclusive fresh root.
    pending = root / "release-plan.pending"
    complete = root / "release-plan.json"
    plan_bytes = (json.dumps(plan, sort_keys=True, indent=2) + "\n").encode()
    write_exclusive(pending, plan_bytes)
    require(_regular(pending).read_bytes() == plan_bytes and not complete.exists(),
            "STAGING_PLAN_READBACK_MISMATCH")
    os.rename(pending, complete)
    return root
