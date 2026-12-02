"""Build the V017 release candidate, without touching any installed extension.

A3's exact payload, plus controller sources from the same checkout.
The resulting archive is a distribution candidate, not an installer.
Local routes, pairing, credentials, Queue databases and browser profiles
are deliberately excluded. No network, browser or installation operation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
EXT = ROOT / "transports" / "mv3_passive"
PAYLOAD = {
    "manifest.json": "cbf8120e96bdfc7708dd144e6ce502e5b37cc942",
    "worker.js": "faecbfa0e39a8146389b737ae57f56b3dd1e2442",
    "transport.js": "5201bdd66f0cbb7c6abcf6f909fee66bf0d9df28",
    "temporary_tabs.js": "12a9a6f75a929ba9213fd206e4db5ae309e46f59",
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

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def build(destination):
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("CANDIDATE_ALREADY_EXISTS")
    contents = {}
    for name, pin in PAYLOAD.items():
        data = (EXT / name).read_bytes()
        if git_blob(data) != pin:
            raise ValueError("V017_PAYLOAD_PIN_MISMATCH:" + name)
        contents["extension-payload/" + name] = data
    manifest = json.loads(contents["extension-payload/manifest.json"])
    if manifest["version"] != "0.1.7" or manifest["manifest_version"] != 3:
        raise ValueError("V017_MANIFEST_MISMATCH")
    for path in CONTROLLER:
        contents["controller-delta/" + path] = (ROOT / path).read_bytes()
    contents["DEPLOYMENT.md"] = (ROOT / "tasks" / "CC-A4-V017-Deployment.md").read_bytes()
    index = {
        "version": "0.1.7",
        "status": "CANDIDATE_NOT_DEPLOYABLE_LIVE",
        "controller": "FINITE_PILOT_CANDIDATE_NOT_RUNTIME_VERIFIED",
        "install_base_git_blobs": V016,
        "payload_git_blobs": PAYLOAD,
        "preserve_local": ["extension/routes.js", "extension/config.js", "local.json"],
        "sha256": {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()},
    }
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
    print("NO_INSTALL_OR_RELOAD")
    return index


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    build(parser.parse_args().destination)
