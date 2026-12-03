"""DEC-006 one-shot visual harness. Run only with a coordinated human viewer.
No production startup, browser launch, transport, polling or external requests.
The candidate checkout is a separate, exact, clean temporary Git checkout.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

CANDIDATE = "fafc1390f594c2b446018a691f4a1de9372da1f1"
MAX_SECONDS = 300
FIXTURE = "tests/fixtures/cc-operator-02"
PINS = {
    "manifest.json": "8e1cdca8025a53f25cac253f12d1baf92bd0dc14",
    "receipt.json": "692ae9b548c6b0cb44bfc17c16571fedffb65ea8",
    "result.txt": "87523dd7a0632907d61799465827c3f08825fa47",
    "terminal.json": "ebcf7380b19d0424ab413f2eb51020e92eba6dee",
}
COMMITS = (
    "ae1ba35b17c5a7c10b1da592da556fc709921c86",
    "7dd0b87ece88b006b4da5b4b097bdbc88e05d0be",
    "0aca70a595912c6b670b0491172e29c2a2a1e71f",
)


class IsolationError(RuntimeError):
    pass


def require(ok, message):
    if not ok:
        raise IsolationError(message)


def evidence(event, **fields):
    # No lease values, CSRF, HTML, external conversation URLs or credentials.
    print(json.dumps({"vis01": event, **fields}, ensure_ascii=True, sort_keys=True),
          flush=True)


def check_checkout(path):
    require(sys.flags.isolated and sys.dont_write_bytecode,
            "launch with Python -I -B")
    require(path.is_absolute(), "explicit absolute candidate path required")
    # Require the agreed temporary layout BEFORE invoking Git or reading code.
    temp = Path(tempfile.gettempdir()).resolve()
    root = path.resolve(strict=True)
    require(root.name == "candidate" and root.parent.parent == temp
            and root.parent.name.startswith("cc-vis01-source-"),
            "candidate must be a dedicated fresh temp checkout")
    require(root.is_dir() and (root / ".git").is_dir()
            and root != Path(__file__).resolve().parent,
            "separate candidate checkout required")
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}

    def git(*args):
        return subprocess.run(
            ["git", "--no-optional-locks", "-C", str(root), *args],
            env=env, check=True, capture_output=True, text=True, timeout=15
        ).stdout.strip()

    require(Path(git("rev-parse", "--show-toplevel")).resolve() == root,
            "unexpected Git worktree")
    require(git("rev-parse", "HEAD") == CANDIDATE, "candidate SHA mismatch")
    require(not git("status", "--porcelain", "--untracked-files=all", "--ignored"),
            "candidate checkout is not pristine")
    evidence("CANDIDATE", sha=CANDIDATE, checkout=str(root), clean=True)
    return root


def prepare(root, work):
    # Import the exact existing code, not modules from the package checkout.
    sys.path.insert(0, str(root))
    from operator_panel import Operator, make_server
    from recipient_preview import FixturePreview, Pin, Record, git_blob
    from test_operator_panel import event, Operator01, REPO

    local = work / "fixture"
    local.mkdir()
    for name, blob in PINS.items():
        data = (root / FIXTURE / name).read_bytes()
        require(git_blob(data) == blob, "fixture blob mismatch: " + name)
        (local / name).write_bytes(data)
    manifest = json.loads((local / "manifest.json").read_text(encoding="utf-8"))
    require(manifest["task_id"] == "PILOT-ACK-0312-K7M4"
            and manifest["recipient"] == "CC-E1"
            and manifest["repository"] == "SirRosa/AST-Command-Center",
            "fixture manifest identity mismatch")
    entries = manifest["pins"]
    require(tuple(x["kind"] for x in entries) == ("receipt", "result", "terminal")
            and tuple(x["file"] for x in entries) == ("receipt.json", "result.txt", "terminal.json")
            and tuple(x["commit"] for x in entries) == COMMITS
            and all(x["blob"] == PINS[x["file"]] for x in entries),
            "fixture manifest sequence/pins mismatch")
    pins = tuple(Pin(x["kind"], x["commit"], x["blob"]) for x in entries)
    records = tuple(Record(p.kind, p.commit, (local / x["file"]).read_bytes())
                    for p, x in zip(pins, entries))
    fixture = FixturePreview(manifest["task_id"], manifest["recipient"],
                             manifest["repository"], pins, records)

    home = work / "home"
    require(not home.exists(), "fixture home is not fresh")
    op = Operator(home, fixture=True, recipient_preview=fixture)
    q = op.q
    # Reproduce existing A5 visual seed, not the test or real E1 pilot.
    urls = {"C":"http://127.0.0.1:12345/fixture/c",
            "W":"http://127.0.0.1:12345/fixture/w"}
    for agent, url in urls.items():
        q.register("P", agent, url, True)
    q.set_turn_role("P", "C", "conductor")
    q.set_turn_role("P", "W", "executor")
    q.enable_turn_budget(1)
    q.ingest(event("fixture-one", "C", "W", "fixture-turn"), REPO)
    q.ingest(event("fixture-two", "W", "C", "fixture-next"), REPO)
    q.pause(False)
    require(q.claim(fixture=True, event_id="fixture-one",
                    available={urls["W"]}) is not None, "fixture claim missing")

    def isolated():
        return (op.home == home and q.path == home / "operator-queue.sqlite3"
                and op.config_path == home / "operator.json"
                and not op.config_path.exists() and op.fixture is True
                and not op._fixture_dispatch and op._runtime_thread is None
                and op.runtime_status() == "MANUAL_ONLY"
                and op.dispatcher.adapter is None
                and op.config == {"sources": [], "voice_files": {}})

    require(isolated(), "fixture operator isolation not established")
    state = q.state()
    require({e["id"]:e["state"] for e in state["events"]}
            == {"fixture-one":"DISPATCHING", "fixture-two":"QUEUED"}
            and q.turn_budget_status()["active"] == 1,
            "unexpected fixture seed")
    with q.db() as c:
        c.execute("PRAGMA query_only=ON")
        require({r[0] for r in c.execute("SELECT url FROM agents")} == set(urls.values()),
                "unexpected fixture routes")

    # Same complete semantic snapshot used in the accepted DEC-005 tests.
    def snapshot():
        return Operator01.snapshot(SimpleNamespace(op=op))

    return op, make_server, snapshot, isolated


def digest(state):
    return hashlib.sha256(json.dumps(state, sort_keys=True, ensure_ascii=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def serve(op, make_server, snapshot, isolated):
    before = snapshot()
    before_digest = digest(before)
    stop = threading.Event()
    lock = threading.RLock()
    counts = {"root_attempts": 0, "root_200": 0, "after_get_checked": 0,
              "post_attempts": 0}
    violations = []

    def violation(reason):
        with lock:
            if reason not in violations:
                violations.append(reason)
                evidence("STOP", reason=reason)
            stop.set()

    def forbid(name):
        def blocked(*args, **kwargs):
            violation("unexpected effect: " + name)
            raise IsolationError("effect forbidden in visual harness")
        return blocked

    # Instance-local wrapper: unchanged make_server/GET renderer, no POST
    # delegation, no production routes, no new HTTP endpoint.
    with make_server(op, 0) as server:
        require(server.server_address[0] == "127.0.0.1"
                and server.server_port not in (0, 8765, 8876),
                "unexpected bind address or reserved port")
        server.timeout = 0.25
        server.daemon_threads = False  # join only our own handlers on close
        server.block_on_close = True
        Original = server.RequestHandlerClass

        class ReadOnly(Original):
            def setup(self):
                self.request.settimeout(5)
                super().setup()

            def do_GET(self):
                if not self.host_ok():
                    violation("unexpected Host")
                    return self.respond(403, "VIS-01 stopped")
                if self.path == "/":
                    with lock:
                        if stop.is_set() or counts["root_attempts"] != 0:
                            violation("extra root GET")
                            return self.respond(409, "VIS-01 stopped")
                        counts["root_attempts"] += 1
                    try:
                        # Call the exact candidate's root GET and render.
                        super().do_GET()
                        after_get = snapshot()
                        unchanged = after_get == before and isolated()
                        if not unchanged:
                            violation("fixture state changed after GET")
                        with lock:
                            counts["after_get_checked"] += 1
                        evidence("AFTER_GET", unchanged=unchanged,
                                 sha256=digest(after_get))
                    except Exception:
                        violation("root GET failed")
                        raise
                    return
                # Normal Chrome may request the existing script or favicon.
                if self.path in ("/copy.js", "/favicon.ico"):
                    if counts["root_attempts"] != 1 or stop.is_set():
                        violation("asset request outside admitted root")
                        return self.respond(409, "VIS-01 stopped")
                    return super().do_GET()
                violation("unexpected GET path")
                return self.respond(403, "VIS-01 stopped")

            def respond(self, code, body, content_type="text/html; charset=utf-8"):
                super().respond(code, body, content_type)
                if self.path == "/" and self.command == "GET" and code == 200:
                    with lock:
                        counts["root_200"] += 1

            def do_POST(self):
                with lock:
                    counts["post_attempts"] += 1
                violation("POST attempted; not forwarded to panel")
                self.close_connection = True
                return self.respond(405, "VIS-01 read-only")

            def send_error(self, code, message=None, explain=None):
                violation("unexpected HTTP method or malformed request")
                return super().send_error(code, message, explain)

        server.RequestHandlerClass = ReadOnly

        def request_error(request, client_address):
            violation("unexpected request handler failure")

        server.handle_error = request_error
        # Defense in depth: no effect methods may be called after fixture seed.
        with ExitStack() as stack:
            for name in (
                "operator_panel.poll", "operator_panel.subprocess.run",
                "operator_panel.play_notices", "agent_monitor.Monitor.tick",
                "webbrowser.open", "cc_shared_transport.SharedMV3Adapter.observe",
                "cc_shared_transport.SharedMV3Adapter.deliver",
                "cc_mv3_bridge.MV3CCBridge.dispatch_once",
            ):
                stack.enter_context(patch(name, side_effect=forbid(name)))
            for method in ("ingest", "claim", "finish", "reconcile", "release_resources",
                           "confirm_turn_end", "pause", "reserve_manual_turn"):
                stack.enter_context(patch.object(op.q, method, side_effect=forbid("Queue."+method)))
            for method in ("action", "_action", "poll_all", "running", "monitor",
                           "prepare_shutdown", "source", "save"):
                stack.enter_context(patch.object(op, method, side_effect=forbid("Operator."+method)))
            require(isolated() and snapshot() == before, "isolation lost before listening")
            evidence("ISOLATION", home=str(op.home), db=str(op.q.path),
                     bind="127.0.0.1", port=server.server_port, pid=os.getpid(),
                     fixture=True, fresh_home=True, sources=0, voice=0,
                     dispatch=False, runtime_thread=False, polling=False,
                     production_access=False, fixture_pins=PINS,
                     before_sha256=before_digest)
            evidence("OPEN_URL", url=f"http://127.0.0.1:{server.server_port}/",
                     max_seconds=MAX_SECONDS)
            deadline = time.monotonic() + MAX_SECONDS
            try:
                while not stop.is_set() and time.monotonic() < deadline:
                    server.handle_request()
            except KeyboardInterrupt:
                evidence("OWN_CONSOLE_STOP")
            except Exception:
                violation("listener failed")
            finally:
                # Close and join our own listener/handlers BEFORE final readback.
                server.server_close()
                after = snapshot()
                unchanged = after == before and isolated()
                if not unchanged:
                    violation("fixture state changed at close")
                evidence("CLOSED", **counts, unchanged=unchanged,
                         before_sha256=before_digest, after_sha256=digest(after),
                         violations=violations, own_listener_closed=True)
            # Do not return from finally: errors must never be swallowed.
            if violations:
                return 2
            if (counts["root_attempts"] != 1 or counts["root_200"] != 1
                    or counts["after_get_checked"] != 1):
                evidence("NOT_RUN", reason="one successful root GET/readback not established")
                return 3
            evidence("HARNESS_PASS_SCOPED", human_and_visual="D2_REVIEW_REQUIRED")
            return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, required=True)
    args = parser.parse_args()
    try:
        root = check_checkout(args.checkout)
        # Auto-generated unique namespace; never accept an external DB/home.
        with tempfile.TemporaryDirectory(prefix="cc-vis01-home-") as work:
            op, make_server, snapshot, isolated = prepare(root, Path(work))
            result = serve(op, make_server, snapshot, isolated)
        evidence("TEMP_CLEANED", own_fixture_only=True)
        return result
    except IsolationError as exc:
        evidence("STOP", reason=str(exc))
        return 2
    except Exception as exc:
        evidence("STOP", reason=type(exc).__name__)
        return 2


if __name__ == "__main__":
    sys.exit(main())
