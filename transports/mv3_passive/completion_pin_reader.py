"""Collect immutable completion evidence from an already trusted Git checkout.

Reuse Command Center Git and regular-file readers. No fetch, checkout, Queue
mutation, browser, transport, permission or close authorization. The caller
must independently obtain the trusted head from the approved repository
source: a commit string supplied by an agent is NOT a trusted head.
"""
import json
import re
import subprocess
from pathlib import Path

import command_center as cc
from generation_ingress import regular_blob, unique_pairs
from transports.mv3_passive.completion_snapshot import read_completion_snapshot

_CONTRACT = json.loads(Path(__file__).with_name("completion_scope.json").read_text(encoding="utf-8"))
REPO = _CONTRACT["repository"]
_SHA = re.compile(r"[a-f0-9]{40}")
_MAX_JSON = 16384


def _sha(value):
    return isinstance(value, str) and _SHA.fullmatch(value) and value != "0" * 40


def _scope(event_id):
    if not isinstance(event_id, str):
        return None
    for p in _CONTRACT["projects"]:
        for phase in _CONTRACT["phases"]:
            if event_id != p["generation"] + "-" + phase["id"] or phase["next"] is None:
                continue
            next_phase = next(x for x in _CONTRACT["phases"] if x["id"] == phase["next"])
            names = (phase["document"], phase["eventFile"], phase["receipt"],
                     next_phase["document"], next_phase["eventFile"])
            return [p["prefix"] + name for name in names]
    return None


def read_pinned_completion(checkout, trusted_head, event_id, pins):
    """Read exactly five pinned additions and their ancestry; no remote I/O.

    trusted_head must already be independently established; this function
    checks local objects against that pin, not remote authentication.
    """
    def fail(reason):
        return {"status": "REVIEW_REQUIRED", "reason": reason}

    paths = _scope(event_id)
    if paths is None:
        return fail("EVENT_OUT_OF_SCOPE")
    if (not _sha(trusted_head) or not isinstance(pins, (tuple, list)) or len(pins) != 5
            or not all(_sha(x) for x in pins) or len(set(pins)) != 5):
        return fail("PIN_SET_INVALID")
    try:
        root = Path(checkout).resolve(strict=True)
        if not root.is_dir():
            return fail("SOURCE_UNAVAILABLE")
        # No user-supplied repo URL or branch/ref expansion. Local provenance
        # still depends on the independently trusted head and checkout.
        origin = cc.git(root, "remote", "get-url", "origin").rstrip("/")
        if origin not in ("https://github.com/" + REPO, "https://github.com/" + REPO + ".git"):
            return fail("SOURCE_MISMATCH")
        if cc.git(root, "replace", "-l"):
            return fail("REPLACEMENT_OBJECTS_PRESENT")
        if (cc.git(root, "cat-file", "-t", trusted_head) != "commit"
                or cc.git(root, "rev-parse", trusted_head + "^{commit}") != trusted_head):
            return fail("HEAD_UNVERIFIED")
        records = []
        for i, (pin, path) in enumerate(zip(pins, paths)):
            if (cc.git(root, "cat-file", "-t", pin) != "commit"
                    or cc.git(root, "rev-parse", pin + "^{commit}") != pin):
                return fail("PIN_NOT_COMMIT")
            cc.git(root, "merge-base", "--is-ancestor", pin, trusted_head)
            lineage = cc.git(root, "rev-list", "--parents", "-n", "1", pin).split()
            if len(lineage) != 2 or lineage[0] != pin or not _sha(lineage[1]):
                return fail("PARENT_AMBIGUOUS")
            if i and lineage[1] != pins[i-1]:
                return fail("CHAIN_ANCESTRY")
            delta = cc.git(root, "diff-tree", "--no-commit-id", "--name-status", "-r", "--no-renames",
                           lineage[1], pin)
            if delta != "A\t" + path:
                return fail("PINNED_ADDITION_UNVERIFIED")
            blob = regular_blob(root, pin, path)
            # If a later revision edits/deletes the evidence, do not treat
            # the historical pin as the current immutable evidence chain.
            if regular_blob(root, trusted_head, path) != blob:
                return fail("EVIDENCE_CHANGED_AT_HEAD")
            file = {"path": path, "blob": blob}
            if path.endswith(".json"):
                size = int(cc.git(root, "cat-file", "-s", pin + ":" + path))
                if not 0 < size <= _MAX_JSON:
                    return fail("EVIDENCE_SIZE")
                body = json.loads(cc.git(root, "show", pin + ":" + path), object_pairs_hook=unique_pairs)
                if not isinstance(body, dict):
                    return fail("EVIDENCE_BODY")
                if i in (1, 4):
                    cc.validate(body, REPO)
                file["data"] = body
            records.append({
                "repository": REPO, "requestedCommit": pin, "observedCommit": pin,
                "parents": [lineage[1]], "changedFiles": [{"path": path, "status": "added", "blob": blob}],
                "file": file,
            })
        return {"status": "PINNED_OBSERVATIONS_READ", "chain": {"event_id": event_id, "records": records}}
    except (OSError, ValueError, TypeError, KeyError, OverflowError, subprocess.SubprocessError):
        return fail("SOURCE_READ_UNVERIFIED")


def collect_completion_review_inputs(checkout, trusted_head, database, event_id, pins):
    """Prepare existing reviewCompletion inputs, not a close decision."""
    read = read_pinned_completion(checkout, trusted_head, event_id, pins)
    if read["status"] != "PINNED_OBSERVATIONS_READ":
        return read
    snapshot = read_completion_snapshot(database, event_id)
    if snapshot["status"] != "SNAPSHOT_OBSERVED":
        return {"status": "REVIEW_REQUIRED", "reason": snapshot["reason"]}
    return {"status": "REVIEW_INPUTS_OBSERVED", "chain": read["chain"], "snapshotResult": snapshot}


def review_pinned_completion(checkout, trusted_head, database, event_id, pins):
    """Run the existing data-only diagnostic; never authorize close or send."""
    observed = collect_completion_review_inputs(checkout, trusted_head, database, event_id, pins)
    if observed["status"] != "REVIEW_INPUTS_OBSERVED":
        return observed
    # Fixed local program; no shell, user-supplied executable, service access
    # or untrusted code evaluation. Pass observations as JSON on stdin.
    program = """const fs=require('node:fs');
const {reviewCompletion}=require('./completion_review.cjs');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(reviewCompletion(input.chain,input.snapshotResult)));"""
    try:
        proc = subprocess.run(["node", "-e", program], cwd=Path(__file__).resolve().parent,
                              input=json.dumps(observed), capture_output=True,
                              text=True, timeout=10, check=True)
        result = json.loads(proc.stdout, object_pairs_hook=unique_pairs)
        if not isinstance(result, dict):
            raise ValueError("REVIEW_OUTPUT")
        if result.get("status") == "DIAGNOSTIC_EVIDENCE_CONSISTENT":
            expected = {"status": "DIAGNOSTIC_EVIDENCE_CONSISTENT", "event_id": event_id,
                        "event_commit": pins[1], "receipt_commit": pins[2], "release_commit": pins[4]}
            if result == expected:
                return result
        elif (set(result) == {"status", "stage", "reason"} and result.get("status") == "REVIEW_REQUIRED"
              and result.get("stage") in ("CHAIN", "SNAPSHOT", "QUEUE", "JOIN")
              and isinstance(result.get("reason"), str) and re.fullmatch(r"[A-Z_]{1,80}", result["reason"])):
            return result
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        pass
    return {"status": "REVIEW_REQUIRED", "reason": "DIAGNOSTIC_UNVERIFIED"}
