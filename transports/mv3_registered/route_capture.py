"""Explicit one-click capture of a selected conversation address.

Separate short-lived local operation on the existing installation's port.
No Queue writes, no automatic logical identity inference or admission, no
browser history/content access, no message delivery. Confirm the selected
agent independently before using the existing Queue.register API.
"""
from pathlib import Path
import argparse, hmac, json, secrets, sys, threading, time
from dataclasses import dataclass, field
from http.server import HTTPServer, BaseHTTPRequestHandler
if __package__ in (None,""):sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from transports.mv3_roundtrip.bridge import ID, ROUTE
from transports.mv3_registered.bridge import ENDPOINT, TOKEN

@dataclass(frozen=True)
class CapturedRoute:
    project: str
    agent: str
    route: str = field(repr=False)

class CaptureSession:
    def __init__(self, installation, project, agent, *, timeout=60):
        if not all(isinstance(s,str) and ID.fullmatch(s) for s in (project,agent)):
            raise ValueError("INVALID_LOGICAL_ID")
        if type(timeout) not in (int,float) or not 1<=timeout<=95:raise ValueError("INVALID_TIMEOUT")
        cfg=json.loads((Path(installation)/"local.json").read_text(encoding="utf-8"))
        m=ENDPOINT.fullmatch(cfg.get("endpoint",""))
        if not m or not 1024<=int(m[1])<=65535 or not TOKEN.fullmatch(cfg.get("token","")):
            raise ValueError("INVALID_LOCAL_CONFIG")
        self.project=project;self.agent=agent;self._token=cfg["token"];self._ticket=secrets.token_hex(16)
        self.cv=threading.Condition();self.deadline=time.monotonic()+timeout
        self.result=None;self.closed=False;owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def do_POST(self):
                self.connection.settimeout(3)
                if not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+owner._token):
                    self.send_error(403);return
                try:
                    size=int(self.headers.get("Content-Length","0"))
                    if not 0<size<=2048:raise ValueError()
                    d=json.loads(self.rfile.read(size))
                    if type(d) is not dict:raise ValueError()
                    answer=owner._handle(self.path,d)
                    body=json.dumps(answer,ensure_ascii=True).encode("utf-8")
                    self.send_response(200);self.send_header("Content-Type","application/json")
                    self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(body)))
                    self.end_headers();self.wfile.write(body)
                except (ValueError,TypeError,KeyError,OSError):
                    try:self.send_error(400)
                    except OSError:pass
        self.server=HTTPServer(("127.0.0.1",int(m[1])),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={"poll_interval":.1},daemon=True)
        self.thread.start()
    def _handle(self,path,d):
        with self.cv:
            available=not self.closed and self.result is None and time.monotonic()<self.deadline
            if path=="/capture_request" and d=={}:
                return {"capture":{"ticket":self._ticket,"project":self.project,"agent":self.agent} if available else None}
            if path!="/capture" or not available or set(d)!={"ticket","route"}:raise ValueError()
            if not isinstance(d["ticket"],str) or not hmac.compare_digest(d["ticket"],self._ticket) or not isinstance(d["route"],str) or not ROUTE.fullmatch(d["route"]):raise ValueError()
            self.result=CapturedRoute(self.project,self.agent,d["route"])
            self.cv.notify_all()
            return {"accepted":True}
    def wait(self):
        with self.cv:
            while self.result is None and not self.closed and time.monotonic()<self.deadline:
                self.cv.wait(max(0,self.deadline-time.monotonic()))
            return self.result
    def close(self):
        with self.cv:self.closed=True;self.cv.notify_all()
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=2)
        self._token=None;self._ticket=None
    def __enter__(self):return self
    def __exit__(self,*args):self.close()

def main():
    a=argparse.ArgumentParser(description="Capture one operator-selected chat address locally; no registry write")
    a.add_argument("installation",type=Path)
    a.add_argument("project");a.add_argument("agent")
    a.add_argument("output",type=Path,help="new private local candidate file (not a registry or GitHub file)")
    a.add_argument("--timeout",type=float,default=60)
    v=a.parse_args()
    if v.output.exists():raise SystemExit("OUTPUT_ALREADY_EXISTS")
    with CaptureSession(v.installation,v.project,v.agent,timeout=v.timeout) as session:
        print("CAPTURE_WAITING_FOR_OPERATOR_SELECTION",flush=True)
        candidate=session.wait()
    if candidate is None:raise SystemExit("CAPTURE_TIMEOUT")
    with v.output.open("x",encoding="utf-8") as f:
        json.dump({"project":candidate.project,"agent":candidate.agent,"route":candidate.route,
                   "identity":"OPERATOR_SELECTION_REQUIRES_CONFIRMATION","registered":False},f)
    print("CAPTURED_LOCAL_CANDIDATE_IDENTITY_UNVERIFIED_NO_REGISTRATION",flush=True)

if __name__=="__main__":main()
