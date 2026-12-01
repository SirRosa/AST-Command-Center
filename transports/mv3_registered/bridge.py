"""DEC-012 stable MV3 candidate; isolated explicit calls only, no production entrypoint.

Use the existing Queue registry and C2's Command/authorize seam. One install
configuration, per-document grants, one bounded command per broker instance.
No separate durable queue, registry, polling of chat outputs, or auto admission.
"""
from pathlib import Path
import argparse, hashlib, hmac, json, re, secrets, shutil, socket, threading, time, sys
from dataclasses import dataclass
from http.server import HTTPServer, BaseHTTPRequestHandler
# Explicit source-root import for an isolated pinned checkout, including -I CLI.
if __package__ in (None,""):sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from transports.mv3_roundtrip.bridge import resolve_registered_route, ID

BINDING=re.compile(r"[a-f0-9]{32}")
TOKEN=re.compile(r"[A-Za-z0-9_-]{32,100}")
ENDPOINT=re.compile(r"http://127\.0\.0\.1:([0-9]{4,5})")
MAX_PROMPT=8192
# Advisory observations never constitute authorization or actual readiness.
OBSERVATIONS=frozenset({"NO_GRANTED_TARGET","TARGET_FOREGROUND","TARGET_UNAVAILABLE",
    "DOCUMENT_CHANGED","PREFLIGHT_BLOCKED","POLL_REJECTED","BINDING_OBSERVED",
    "REQUEST_REJECTED","QUEUE_AUTHORIZATION_DENIED","RESULT_UNACKNOWLEDGED"})

def provision(source, directory):
    """Create once; never modify browser settings or overwrite an installation."""
    source=Path(source).resolve(strict=True)
    root=Path(directory)
    root.mkdir(exist_ok=False)
    ext=root/"extension";ext.mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    cfg={"endpoint":f"http://127.0.0.1:{port}","token":secrets.token_urlsafe(32)}
    for name in ("manifest.json","worker.js"):
        shutil.copyfile(source/name,ext/name)
    with (root/"local.json").open("x",encoding="utf-8") as f:json.dump(cfg,f)
    (ext/"config.js").write_text("const CFG="+json.dumps(cfg)+";\n",encoding="utf-8")
    return ext

@dataclass(frozen=True)
class Binding:
    binding: str
    expires_at: float

def _safe_result(v):
    return (type(v) is dict and set(v)=={"status","reason","compositionAttempted","sendInvoked","background"}
            and v["status"] in ("INPUT_ACTION_CONFIRMED","NOT_SENT","UNCERTAIN")
            and isinstance(v["reason"],str) and re.fullmatch(r"[A-Z0-9_]{1,90}",v["reason"])
            and all(type(v[k]) in (bool,type(None)) for k in ("compositionAttempted","sendInvoked","background"))
            and (v["status"]!="INPUT_ACTION_CONFIRMED" or
                 v["reason"]=="SEND_CLICK_RETURNED" and all(v[k] is True for k in ("compositionAttempted","sendInvoked","background")))
            and (v["status"]!="NOT_SENT" or v["compositionAttempted"] is False and v["sendInvoked"] is False))

# Fixed structural vocabulary only. Never accept a raw class, attribute,
# URL, draft content, HTML, or unknown string from the browser.
_INSPECT_TAGS={"P","DIV","SPAN","A","BR","B","STRONG","EM","I","CODE","PRE","UL","OL","LI","IMG","VIDEO","IFRAME","SVG","PATH","OTHER"}
_INSPECT_FLAGS={"HIDDEN_ATTR","NONEDITABLE_ATTR","ARIA_HIDDEN","INERT","DISPLAY_NONE","VISIBILITY_HIDDEN","OPACITY_ZERO","TRAILING_BREAK","PM_SEPARATOR","EMPTY_TEXT","LEAF","LAST_CHILD"}
def _safe_inspection(v):
    if (type(v) is not dict or set(v)!={"status","nodes","truncated","readback"} or v["readback"] not in ("MATCH","MISMATCH","UNSUPPORTED","NOT_AVAILABLE","NOT_REQUESTED") or v["status"] not in ("STRUCTURE_ONLY","COMPOSER_UNAVAILABLE","PRECONDITION_FAILED")
        or type(v["truncated"]) is not bool or type(v["nodes"]) is not list or len(v["nodes"])>64):return False
    if v["status"]!="STRUCTURE_ONLY" and (v["nodes"] or v["truncated"] or v["readback"]!="NOT_AVAILABLE"):return False
    for n in v["nodes"]:
        if (type(n) is not dict or set(n)!={"tag","parent","flags","depth"}
            or not isinstance(n["tag"],str) or n["tag"] not in _INSPECT_TAGS
            or not isinstance(n["parent"],str) or n["parent"] not in _INSPECT_TAGS|{"ROOT"}
            or type(n["depth"]) is not int or not 1<=n["depth"]<=12
            or type(n["flags"]) is not list or len(n["flags"])>len(_INSPECT_FLAGS)
            or not all(isinstance(x,str) and x in _INSPECT_FLAGS for x in n["flags"])
            or len(set(n["flags"]))!=len(n["flags"])):return False
    return True

class RegisteredSession:
    """One explicit, isolated broker. Open, wait for binding, invoke once, close.

    The browser grant alone is not READY. The caller retains Queue ownership and
    supplies its exact Command and authorize() callback. No auto-dispatch.
    """
    def __init__(self, installation, registry, project, recipient, *, timeout=95, diagnostic_only=False,expected_sha256=None):
        if not (type(timeout) in (int,float) and 1<=timeout<=95):
            raise ValueError("INVALID_TIMEOUT")
        self.registry=Path(registry).resolve(strict=True)
        self.project=project;self.recipient=recipient
        self.route=resolve_registered_route(self.registry,project,recipient)
        cfg=json.loads((Path(installation)/"local.json").read_text(encoding="utf-8"))
        match=ENDPOINT.fullmatch(cfg.get("endpoint",""))
        if not match or not 1024<=int(match[1])<=65535 or not TOKEN.fullmatch(cfg.get("token","")):
            raise ValueError("INVALID_LOCAL_CONFIG")
        self._token=cfg["token"];self.endpoint=cfg["endpoint"]
        self.cv=threading.Condition()
        self.timeout=timeout;self.binding=None;self.collision=False;self.used=False
        if type(diagnostic_only) is not bool:raise ValueError("INVALID_DIAGNOSTIC_MODE")
        self.diagnostic_only=diagnostic_only;self.inspection=None
        if expected_sha256 is not None and (not diagnostic_only or not isinstance(expected_sha256,str) or not re.fullmatch(r"[a-f0-9]{64}",expected_sha256)):
            raise ValueError("INVALID_EXPECTED_DIGEST")
        self.expected_sha256=expected_sha256
        self.inspection_deadline=time.monotonic()+timeout
        self.command=None;self.authorize=None;self.deadline=0
        self.taken=False;self.authorize_called=False;self.allowed=False;self.result=None;self.closed=False
        self._contacts=0;self._polls=0;self._observation="NO_BROKER_CONTACT";self._stage="WAIT_BINDING"
        owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def do_POST(self):
                self.connection.settimeout(3)
                if not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+owner._token):
                    self.send_error(403);return
                try:
                    size=int(self.headers.get("Content-Length","0"))
                    if not 0<size<=65536:raise ValueError()
                    data=json.loads(self.rfile.read(size))
                    if type(data) is not dict:raise ValueError()
                    answer=owner._handle(self.path,data)
                    body=json.dumps(answer,ensure_ascii=True).encode("utf-8")
                    self.send_response(200);self.send_header("Content-Type","application/json")
                    self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
                except (ValueError,TypeError,KeyError,OSError):
                    try:self.send_error(400)
                    except OSError:pass
        self.server=HTTPServer(("127.0.0.1",int(match[1])),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.1},daemon=True)
        self.thread.start()

    def _route_ok(self):
        try:return resolve_registered_route(self.registry,self.project,self.recipient)==self.route
        except Exception:return False

    def _handle(self,path,d):
        with self.cv:
            if self.closed:raise ValueError()
            now=time.monotonic()
            if path=="/target":
                if d!={}:raise ValueError()
                self._contacts+=1
                if self._observation=="NO_BROKER_CONTACT":self._observation="CONTACT_WITHOUT_BINDING"
                if self.diagnostic_only:
                    answer={"route":self.route if self.inspection is None and now<self.inspection_deadline and self._route_ok() else None,"mode":"draft_structure"}
                    if self.expected_sha256 is not None:answer["expected_sha256"]=self.expected_sha256
                    return answer
                return {"route":self.route if not self.collision and not self.taken and self._route_ok() else None}
            if path=="/observe":
                if set(d)!={"route","reason"} or d["route"]!=self.route or not isinstance(d["reason"],str) or d["reason"] not in OBSERVATIONS:raise ValueError()
                self._observation=d["reason"]
                return {"accepted":True}
            if self.diagnostic_only:
                if (path!="/inspect" or self.inspection is not None or now>=self.inspection_deadline or not self._route_ok()
                    or set(d)!={"route","binding","inspection"} or d["route"]!=self.route
                    or not isinstance(d["binding"],str) or not BINDING.fullmatch(d["binding"])
                    or not _safe_inspection(d["inspection"])):raise ValueError()
                if d["inspection"]["status"]=="STRUCTURE_ONLY":
                    if (self.expected_sha256 is None)!=(d["inspection"]["readback"]=="NOT_REQUESTED"):raise ValueError()
                    if d["inspection"]["readback"]=="NOT_AVAILABLE":raise ValueError()
                self.inspection=d["inspection"];self._stage="DRAFT_STRUCTURE_OBSERVED"
                self.cv.notify_all()
                return {"accepted":True}
            if path=="/poll":
                if set(d)!={"binding","route"} or not isinstance(d["binding"],str) or not BINDING.fullmatch(d["binding"]) or d["route"]!=self.route or not self._route_ok():raise ValueError()
                self._polls+=1;self._observation="BINDING_OBSERVED"
                if self.binding is None:
                    self.binding=Binding(d["binding"],now+75)
                    self._stage="BINDING_OBSERVED"
                elif self.binding.binding!=d["binding"]:
                    self.collision=True;self._stage="BINDING_COLLISION";self.cv.notify_all();return {"request":None}
                # Refresh observation before command; never extend an existing Queue arm.
                self.cv.notify_all()
                if self.command is None or self.collision or self.taken or now>=self.deadline:return {"request":None}
                if now>=self.binding.expires_at:return {"request":None}
                self.taken=True;self._stage="COMMAND_TAKEN"
                return {"request":{**self.command,"deadline":int((time.time()+min(25,self.deadline-now))*1000)}}
            if path not in ("/authorize","/result") or not self.taken or self.command is None:raise ValueError()
            fields={"binding","request_id"}|({"result"} if path=="/result" else set())
            if set(d)!=fields or d["binding"]!=self.command["binding"] or d["request_id"]!=self.command["request_id"]:raise ValueError()
            if path=="/authorize":
                if self.authorize_called:return {"allowed":False}
                self.authorize_called=True
                if not self.collision and now<self.deadline and now<self.binding.expires_at and self._route_ok():
                    try:self.allowed=self.authorize() is True
                    except Exception:self.allowed=False
                self._stage="AUTHORIZATION_GRANTED" if self.allowed else "AUTHORIZATION_DENIED"
                return {"allowed":self.allowed}
            v=d["result"]
            if self.result is not None or not _safe_result(v) or v["status"]=="INPUT_ACTION_CONFIRMED" and not self.allowed:raise ValueError()
            self.result=v;self._stage="RESULT_RECEIVED";self.cv.notify_all();return {"accepted":True}

    def diagnostics(self):
        """Bounded, redacted broker observations; no URL, prompt, binding or credentials."""
        with self.cv:
            return {"stage":self._stage,"observation":self._observation,
                    "contacts":self._contacts,"polls":self._polls,
                    "taken":self.taken,"authorization_called":self.authorize_called,
                    "authorization_granted":self.allowed if self.authorize_called else None,
                    "result_received":self.result is not None,
                    "transport_result":dict(self.result) if self.result is not None else None}

    def wait_for_inspection(self):
        if not self.diagnostic_only:raise RuntimeError("NOT_DIAGNOSTIC_MODE")
        with self.cv:
            while self.inspection is None and not self.closed and time.monotonic()<self.inspection_deadline:
                self.cv.wait(max(0,self.inspection_deadline-time.monotonic()))
            return self.inspection

    def wait_for_binding(self, timeout=60):
        if self.diagnostic_only:raise RuntimeError("DIAGNOSTIC_ONLY")
        if not 0<timeout<=95:raise ValueError("INVALID_BINDING_TIMEOUT")
        end=time.monotonic()+timeout
        with self.cv:
            while self.binding is None and not self.closed and not self.collision and time.monotonic()<end:
                self.cv.wait(max(0,end-time.monotonic()))
            if self.collision or self.closed or self.binding is None or self.binding.expires_at<=time.monotonic():return None
            return self.binding

    def invoke(self, cmd, authorize):
        """Compatible with CC-C2 MV3CCBridge.invoke(Command, authorize)."""
        with self.cv:
            if self.diagnostic_only:raise RuntimeError("DIAGNOSTIC_ONLY")
            if self.used or self.closed:raise RuntimeError("SESSION_CONSUMED")
            self.used=True
            if (self.binding is None or self.collision or self.binding.expires_at<=time.monotonic() or not self._route_ok()
                or cmd.binding!=self.binding.binding or cmd.target.project!=self.project or cmd.target.agent!=self.recipient or cmd.target.url!=self.route
                or not all(isinstance(s,str) and ID.fullmatch(s) for s in (cmd.event_id,cmd.correlation_id))
                or not isinstance(cmd.prompt,str) or not 0<len(cmd.prompt.encode("utf-8"))<=MAX_PROMPT
                or any(ord(c)<32 and c not in "\n\t" or ord(c)==127 for c in cmd.prompt) or not callable(authorize)):
                return {"taken":False,"result":None,"status":"NOT_SENT"}
            self._stage="COMMAND_READY"
            self.deadline=min(time.monotonic()+self.timeout,self.binding.expires_at)
            self.authorize=authorize
            self.command={"binding":cmd.binding,"route":self.route,"request_id":secrets.token_hex(16),
                          "project":self.project,"recipient":self.recipient,"event_id":cmd.event_id,
                          "correlation_id":cmd.correlation_id,"prompt":cmd.prompt,
                          "prompt_sha256":hashlib.sha256(cmd.prompt.encode("utf-8")).hexdigest()}
            while self.result is None and not self.closed and not self.collision and time.monotonic()<self.deadline:
                self.cv.wait(max(0,self.deadline-time.monotonic()))
            if self.result is not None and not self.collision:return {"taken":self.taken,"result":self.result,"status":self.result["status"]}
            self._stage="RESULT_TIMEOUT" if self.taken else "TAKE_TIMEOUT"
            return {"taken":self.taken,"result":None,"status":"UNCERTAIN" if self.taken else "NOT_SENT"}

    def close(self):
        with self.cv:
            self.closed=True;self.cv.notify_all()
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=2)
        self.command=None;self.authorize=None;self._token=None
    def __enter__(self):return self
    def __exit__(self,*args):self.close()

if __name__=="__main__":
    a=argparse.ArgumentParser(description="Provision one isolated unpacked extension; operator installs normally once")
    a.add_argument("directory",type=Path)
    v=a.parse_args()
    print(provision(Path(__file__).parent,v.directory))
