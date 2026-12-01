"""MV3 fixture-only RPC port for the accepted CC-A2 adapter.

No persistent dispatch queue, CDP, real conversation permission or arbitrary JS.
One bounded in-memory request; Queue remains the durable owner of claim/recovery.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
from pathlib import Path
import re
import secrets
import threading
import time

from transports.cc_a2 import Target, _SCRIPT

_MAX_BODY = 32768


class MV3Port:
    def __init__(self, targets, timeout=1.5):
        targets = tuple(targets)
        if not targets or not all(isinstance(t, Target) and t.valid() for t in targets):
            raise ValueError("fixture targets only")
        if len({t.url for t in targets}) != len(targets):
            raise ValueError("duplicate registered URL")
        if not 0 < timeout <= 5:
            raise ValueError("invalid bounded RPC timeout")
        self.targets = {t.url: t for t in targets}
        self.timeout = timeout
        self._token = secrets.token_urlsafe(32)
        self._condition = threading.Condition()
        self._request = None
        self._closed = False
        port = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if not hmac.compare_digest(self.headers.get("Authorization", ""),
                                           "Bearer " + port._token):
                    self.send_error(403)
                    return
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= _MAX_BODY:
                        raise ValueError()
                    self.connection.settimeout(2)
                    data = json.loads(self.rfile.read(size))
                    if not isinstance(data, dict):
                        raise ValueError()
                    if self.path == "/take" and data == {}:
                        reply = port._take()
                    elif self.path == "/result" and set(data) == {"id", "value"}:
                        reply = {"accepted": port._result(data["id"], data["value"])}
                    else:
                        raise ValueError()
                    body = json.dumps(reply, separators=(",", ":")).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except (ValueError, TypeError, OSError):
                    try:
                        self.send_error(400)
                    except OSError:
                        pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def endpoint(self):
        return "http://127.0.0.1:" + str(self._server.server_port)

    def prepare_extension(self, directory):
        """Generate an ephemeral unpacked extension, never modify an installed profile.
        Script is fixed from the accepted fixture adapter, not supplied by HTTP callers.
        """
        p = Path(directory)
        p.mkdir()  # refuse to overwrite any existing extension
        source = Path(__file__).with_name("mv3")
        for name in ("manifest.json", "worker.js"):
            (p / name).write_bytes((source / name).read_bytes())
        config = {"endpoint": self.endpoint, "token": self._token,
                  "targets": [{"url": t.url, "project": t.project, "agent": t.agent}
                              for t in self.targets.values()]}
        (p / "config.js").write_text("const CONFIG = " + json.dumps(config) + ";\n", encoding="utf-8")
        (p / "fixture.js").write_text(
            'const runFixture = (a) => { if (Date.now() >= a.rpcDeadline) '
            'return a.action === "deliver" ? {outcome:"NOT_SENT",reason:"STATE_CHANGED"} '
            ': {state:"UNKNOWN",reason:"TAB_NOT_READY"}; return (' + _SCRIPT + ')(a); };\n',
            encoding="utf-8")
        return p

    def _take(self):
        with self._condition:
            end = time.monotonic() + 0.6
            while not self._closed:
                r = self._request
                if r and not r["taken"] and time.monotonic() < r["expires"]:
                    r["taken"] = True  # never hand the same operation out twice
                    return {"request": r["wire"]}
                remaining = end - time.monotonic()
                if remaining <= 0:
                    break
                self._condition.wait(remaining)
            return {"request": None}

    def _result(self, request_id, value):
        with self._condition:
            r = self._request
            if (not r or r["wire"]["id"] != request_id or not r["taken"] or
                    r["done"] or time.monotonic() >= r["expires"] or self._closed):
                return False
            if not isinstance(value, dict):
                return False
            # Fixed bounded fields only, never raw page data.
            if set(value) - {"state", "outcome", "reason", "instance", "revision"}:
                return False
            if any(not isinstance(v, str) or len(v) > 160 for v in value.values()):
                return False
            r["done"], r["value"] = True, value
            self._condition.notify_all()
            return True

    def __call__(self, url, script, args):
        target = self.targets.get(url)
        if (script != _SCRIPT or target is None or not isinstance(args, dict) or
                (args.get("url"), args.get("project"), args.get("agent")) !=
                (url, target.project, target.agent)):
            raise ValueError("unregistered fixture RPC")
        action = args.get("action")
        fields = {"url", "project", "agent", "action"}
        if action == "deliver":
            fields |= {"instance", "revision", "event", "prompt"}
        elif action != "observe":
            raise ValueError("unsupported operation")
        if set(args) != fields or not all(isinstance(v, str) for v in args.values()):
            raise ValueError("invalid operation fields")
        if action == "deliver" and (not args["prompt"] or len(args["prompt"]) > 8192 or
                                    not re.fullmatch(r"[A-Za-z0-9._-]{1,96}", args["event"])):
            raise ValueError("invalid fixture delivery")
        with self._condition:
            if self._closed or self._request is not None:
                raise RuntimeError("port unavailable or concurrent RPC")
            wire = {"id": secrets.token_hex(16), "args": dict(args),
                    "deadline": int((time.time() + self.timeout) * 1000)}
            r = {"wire": wire, "expires": time.monotonic() + self.timeout,
                 "taken": False, "done": False, "value": None}
            self._request = r
            self._condition.notify_all()
            try:
                while not self._closed and not r["done"]:
                    remaining = r["expires"] - time.monotonic()
                    if remaining <= 0:
                        break
                    self._condition.wait(remaining)
                if not r["done"]:
                    # An invoked delivery might already have happened. Adapter maps
                    # this exception to UNCERTAIN. Never automatically resend.
                    raise TimeoutError("fixture RPC completion unavailable")
                return r["value"]
            finally:
                self._request = None
                self._condition.notify_all()

    def close(self):
        with self._condition:
            self._closed = True
            self._condition.notify_all()
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=3)
