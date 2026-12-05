"""Build the V017 release candidate, without touching any installed extension.

A3's exact payload, plus controller sources from the same checkout.
The optional shared-controller bundle includes the explicit public source
dependency closure, checked against an immutable Git commit. Neither mode
is an installer or an authorization to deploy, reload or contact a service.
Local routes, pairing, credentials, Queue databases and browser profiles
are deliberately excluded. No network, browser or installation operation.
"""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
EXT = ROOT / "transports" / "mv3_passive"
PAYLOAD = {
    "manifest.json": "cbf8120e96bdfc7708dd144e6ce502e5b37cc942",
    "worker.js": "faecbfa0e39a8146389b737ae57f56b3dd1e2442",
    "transport.js": "5201bdd66f0cbb7c6abcf6f909fee66bf0d9df28",
    "temporary_tabs.js": "35bc7b886112356bffc2c32ae10ab5e7d0e4026c",
}
V016 = {
    "manifest.json": "95d95c6a7c0f75eff63d996fe0c3fa0167bda0e9",
    "worker.js": "aa1e7f1094bd09b2465e36c7a340fb09bf435b0d",
    "transport.js": "c865aa379f1daea8b04c1759b39508c2963cbbc5",
}
CONTROLLER = (
    "transports/mv3_passive/run_samewindow.py",
    "transports/mv3_passive/temporary_protocol.py",
    "transports/mv3_passive/run_temporary.py",
    "transports/mv3_passive/build_v017_candidate.py",
    "transports/mv3_passive/stage_v016.py",
    "transports/mv3_passive/stage_v017.py",
    "transports/mv3_passive/completion_scope.json",
    "transports/mv3_passive/completion_scope.cjs",
    "transports/mv3_passive/completion_snapshot.py",
    "transports/mv3_passive/completion_pin_reader.py",
    "transports/mv3_passive/completion_review.cjs",
    "transports/mv3_passive/completion_chain.cjs",
    "transports/mv3_passive/completion_audit.cjs",
)

# The legacy finite-pilot delta assumes the rest of the checkout is already
# present. SELF_HOSTING_FIRST needs an exact matching Queue/controller too.
# Explicit public allowlist: never discover or archive a host/config tree.
SHARED_CORE = (
    "Start-Command-Center.cmd",
    "OPERATOR.md",
    "agent_control.py",
    "agent_monitor.py",
    "cc_monitor_adapter.py",
    "cc_mv3_bridge.py",
    "cc_requests.py",
    "cc_receipt_source.py",
    "cc_shared_transport.py",
    "chat_lifecycle.py",
    "command_center.py",
    "cooperative.py",
    "COOPERATIVE.md",
    "context_telemetry.py",
    "generation_ingress.py",
    "generation_turns.py",
    "operator_panel.py",
    "actual_task_preview.py",
    "closed_coop_report.py",
    "recipient_preview.py",
    "resume_agent.py",
    "send_message.py",
    "self_address.py",
    "telemetry_reporting.py",
    "turn_budget.py",
    "transports/cc_a2.py",
    "transports/mv3_registered/bridge.py",
    "transports/mv3_roundtrip/bridge.py",
    "transports/mv3_passive/stage_shared_controller.py",
    # Inactive identity source, NOT an extension-payload member.
    "transports/mv3_passive/self_address.js",
)


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def source_pin(commit):
    if not isinstance(commit,str) or not re.fullmatch(r"[a-f0-9]{40}",commit):
        raise ValueError("EXACT_SOURCE_COMMIT_REQUIRED")
    actual=subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()
    if actual!=commit:
        raise ValueError("SOURCE_CHECKOUT_MISMATCH")
    return actual


def pinned_source(path,commit):
    candidate=ROOT/path
    if not candidate.is_file() or candidate.is_symlink() or candidate.resolve()!=candidate:
        raise ValueError("SOURCE_TYPE_MISMATCH:"+path)
    data=candidate.read_bytes()
    if commit is not None:
        pin=subprocess.check_output(["git","-C",str(ROOT),"rev-parse",commit+":"+path],
                                    text=True).strip()
        if git_blob(data)!=pin:
            raise ValueError("SOURCE_BLOB_MISMATCH:"+path)
    return data


def build(destination, *, shared_controller=False, source_commit=None):
    if shared_controller:
        source_commit=source_pin(source_commit)
    elif source_commit is not None:
        raise ValueError("SOURCE_COMMIT_REQUIRES_SHARED_CONTROLLER")
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("CANDIDATE_ALREADY_EXISTS")
    contents = {}
    for name, pin in PAYLOAD.items():
        data = pinned_source("transports/mv3_passive/"+name,source_commit)
        if git_blob(data) != pin:
            raise ValueError("V017_PAYLOAD_PIN_MISMATCH:" + name)
        contents["extension-payload/" + name] = data
    manifest = json.loads(contents["extension-payload/manifest.json"])
    if manifest["version"] != "0.1.7" or manifest["manifest_version"] != 3:
        raise ValueError("V017_MANIFEST_MISMATCH")
    for path in CONTROLLER + (SHARED_CORE if shared_controller else ()):
        contents["controller-delta/" + path] = pinned_source(path,source_commit)
    contents["DEPLOYMENT.md"] = pinned_source("tasks/CC-A4-V017-Deployment.md",source_commit)
    index = {
        "version": "0.1.7",
        "status": "CANDIDATE_NOT_DEPLOYABLE_LIVE",
        "controller": "FINITE_PILOT_CANDIDATE_NOT_RUNTIME_VERIFIED",
        "install_base_git_blobs": V016,
        "payload_git_blobs": PAYLOAD,
        "preserve_local": ["extension/routes.js", "extension/config.js", "local.json"],
        "sha256": {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()},
    }
    if shared_controller:
        index.update(source_commit=source_commit,
                     controller="SHARED_CORE_AND_FINITE_PILOT_NOT_LIVE_VERIFIED",
                     controller_mode="MANUAL_ONLY_AND_FIXTURE_ONLY",
                     controller_paths=list(CONTROLLER+SHARED_CORE),
                     archive_source_git_blobs={name:git_blob(data) for name,data in contents.items()})
    contents["release-index.json"] = (json.dumps(index, indent=2, sort_keys=True) + "\n").encode()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(contents.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 2, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    with zipfile.ZipFile(destination) as archive:
        if set(archive.namelist()) != set(contents) or archive.testzip() is not None:
            raise RuntimeError("CANDIDATE_ARCHIVE_INVALID")
        if any(archive.read(name) != data for name, data in contents.items()):
            raise RuntimeError("CANDIDATE_ARCHIVE_MISMATCH")
    print("V017_CANDIDATE_ARCHIVE_VERIFIED")
    print("SHA256=" + hashlib.sha256(destination.read_bytes()).hexdigest())
    print("PAYLOAD_FILES=" + str(len(PAYLOAD)))
    if shared_controller:
        print("SOURCE_COMMIT="+source_commit)
        print("CONTROLLER_FILES="+str(len(CONTROLLER+SHARED_CORE)))
    print("NO_INSTALL_OR_RELOAD")
    return index


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--shared-controller", action="store_true")
    parser.add_argument("--source-commit")
    args=parser.parse_args()
    build(args.destination,shared_controller=args.shared_controller,source_commit=args.source_commit)
