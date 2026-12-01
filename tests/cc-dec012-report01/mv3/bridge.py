"""Isolated T03 setup/nonce/one-request loopback. No existing CC service changes."""
import argparse, hashlib, hmac, json, os, re, secrets, shutil, socket, tempfile, time, sqlite3, threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

def read(p): return json.loads(p.read_text(encoding="utf-8"))
def new(p,obj):
    with p.open("x",encoding="utf-8") as f: json.dump(obj,f)
def digest(n): return hashlib.sha256(n.encode("ascii")).hexdigest()
def valid_sha(v): return bool(re.fullmatch(r"[a-f0-9]{40}",v))
PROJECT="CC-DEC012-REPORT-01"
CONTRACT="a000fc6b9036476ef21370d2cc9cf42612b46cc0"
DIRECTIONS={"sr":("S","R"),"rs":("R","S")}
REPORT_SHA="5fbb91684467fa8c44ba59ab2374054fd6060502"
REPORT_BODY="ROUNDTRIP PASS_SCOPED; TARGET_BINDING PASS_SCOPED; ACK both directions and nonce hashes verified; reverse OS foreground 60 samples, 0 changes. D2 reverse acceptance and Queue wiring pending. MANUAL_ONLY; autonomous readiness UNKNOWN_BLOCKED. PWG undisturbed."
def payload(direction,reply_commit=None,reply_text=None):
    if direction=="sr" and reply_commit is None and reply_text is None:
        return REPORT_SHA,REPORT_BODY
    if direction=="rs" and isinstance(reply_commit,str) and valid_sha(reply_commit) and isinstance(reply_text,str) and 1<=len(reply_text)<=600 and reply_text==reply_text.strip() and all(ord(c)>=32 and ord(c)!=127 for c in reply_text) and not re.search(r"https?://|Bearer |token=",reply_text,re.I):
        return reply_commit,reply_text
    raise SystemExit("INVALID_MESSAGE_SCOPE")
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
ROUTE=re.compile(r"https://chatgpt\.com/c/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}")

def resolve_registered_route(registry,project,recipient):
    """Read the existing Queue.agents table. Never create a registry, change state or guess a route."""
    if not isinstance(project,str) or not ID.fullmatch(project) or not isinstance(recipient,str) or not ID.fullmatch(recipient):
        raise ValueError("INVALID_LOGICAL_TARGET")
    path=Path(registry).resolve(strict=True)
    c=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=2)
    try:
        rows=c.execute("SELECT url FROM agents WHERE project=? AND id=?",(project,recipient)).fetchall()
        if len(rows)!=1 or not isinstance(rows[0][0],str) or not ROUTE.fullmatch(rows[0][0]):
            raise ValueError("REGISTERED_ROUTE_UNAVAILABLE")
        url=rows[0][0]
        if c.execute("SELECT count(*) FROM agents WHERE url=?",(url,)).fetchone()[0]!=1:
            raise ValueError("REGISTERED_ROUTE_AMBIGUOUS")
        return url
    finally:
        c.close()

def route_matches(cfg):
    try:
        return (cfg["project"]==PROJECT and cfg["contract"]==CONTRACT and
                cfg["recipient"]==DIRECTIONS[cfg["direction"]][1] and
                resolve_registered_route(cfg["registry"],cfg["project"],cfg["recipient"])==cfg["url"])
    except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
        return False

def require_route(cfg):
    if not route_matches(cfg):raise SystemExit("REGISTERED_ROUTE_CHANGED_OR_UNAVAILABLE")

def prepare(source,registry,direction):
    if direction not in DIRECTIONS:raise SystemExit("INVALID_DIRECTION")
    recipient=DIRECTIONS[direction][1]
    url=resolve_registered_route(registry,PROJECT,recipient)
    contract=CONTRACT
    p=Path(tempfile.mkdtemp(prefix="cc-dec012-report-")); ext=p/"extension";ext.mkdir()
    with socket.socket() as s:
        s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    config=dict(url=url,contract=contract,project=PROJECT,recipient=recipient,direction=direction,registry=str(Path(registry).resolve(strict=True)),token=secrets.token_urlsafe(32),endpoint=f"http://127.0.0.1:{port}")
    for f in ("manifest.json","worker.js"): shutil.copyfile(source/f,ext/f)
    new(p/"local.json",config)
    browser_config={k:v for k,v in config.items() if k!="registry"}
    (ext/"config.js").write_text("const CFG="+json.dumps(browser_config)+";\n",encoding="utf-8")
    print(json.dumps({"directory":str(p),"extension":str(ext),"status":"PREPARED","project":PROJECT,"recipient":recipient,"direction":direction}),flush=True)

def nonce(p,reply_commit=None,reply_text=None):
    cfg=read(p/"local.json"); require_route(cfg)
    message_commit,body=payload(cfg["direction"],reply_commit,reply_text)
    message_sha256=hashlib.sha256(body.encode("utf-8")).hexdigest()
    if (p/"consumed.json").exists():raise SystemExit("ALREADY_CONSUMED")
    n=secrets.token_hex(16)
    new(p/"nonce.json",{"nonce":n,"digest":digest(n),"contract":cfg["contract"],"direction":cfg["direction"],"recipient":cfg["recipient"],"message_commit":message_commit,"body":body,"message_sha256":message_sha256})
    print(json.dumps({"nonce_sha256":digest(n),"message_commit":message_commit,"message_sha256":message_sha256,"status":"INTENT_REQUIRED"}),flush=True)

def serve(p,intent,expected):
    cfg=read(p/"local.json"); require_route(cfg); n=read(p/"nonce.json")
    if not valid_sha(intent) or not re.fullmatch(r"[a-f0-9]{64}",expected) or n["contract"]!=cfg["contract"] or n["direction"]!=cfg["direction"] or n["recipient"]!=cfg["recipient"] or n["digest"]!=expected or digest(n["nonce"])!=expected:
        raise SystemExit("INTENT_MISMATCH")
    message_commit,body=payload(cfg["direction"],n["message_commit"] if cfg["direction"]=="rs" else None,n["body"] if cfg["direction"]=="rs" else None)
    if message_commit!=n["message_commit"] or body!=n["body"] or hashlib.sha256(body.encode("utf-8")).hexdigest()!=n["message_sha256"]:
        raise SystemExit("MESSAGE_MISMATCH")
    new(p/"consumed.json",{"intent":intent,"digest":expected}) # never restart same T03 server
    taken=False; result=None; end=time.monotonic()+95
    route_rejected=False
    focus={"samples":0,"changes":0,"available":False}
    finished=threading.Event()
    def sample_foreground():
        if os.name!="nt":return
        try:
            import ctypes
            get=ctypes.windll.user32.GetForegroundWindow
            get.restype=ctypes.c_void_p
            last=None
            while not finished.is_set():
                current=get()
                if current:
                    if last is not None and current!=last:focus["changes"]+=1
                    focus["samples"]+=1
                    last=current
                    focus["available"]=True
                finished.wait(.05)
        except Exception:
            pass
    sampler=threading.Thread(target=sample_foreground,daemon=True)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def do_POST(self):
            nonlocal taken,result,route_rejected
            self.connection.settimeout(3)
            if not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+cfg["token"]):
                self.send_error(403);return
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=2048: raise ValueError()
                data=json.loads(self.rfile.read(size))
                if self.path=="/take" and data=={k:cfg[k] for k in ("project","recipient","direction")}:
                    reply={"request":None}
                    if not taken and not route_matches(cfg):
                        route_rejected=True
                    elif not taken and not route_rejected and time.monotonic()<end-8:
                        taken=True
                        reply={"request":{**{k:cfg[k] for k in ("project","recipient","direction","contract")},"intent":intent,"nonce":n["nonce"],"digest":expected,"message_commit":message_commit,"body":body,"message_sha256":n["message_sha256"],"deadline":int((time.time()+min(25,end-time.monotonic()-3))*1000)}}
                elif self.path=="/result" and taken and result is None and set(data)=={"result"}:
                    v=data["result"]
                    if not isinstance(v,dict) or set(v)!={"status","reason","compositionAttempted","sendInvoked","background"} or v["status"] not in ("INPUT_ACTION_CONFIRMED","NOT_SENT","UNCERTAIN") or not re.fullmatch(r"[A-Z0-9_]{1,90}",v["reason"]) or any(type(v[k]) not in (bool,type(None)) for k in ("compositionAttempted","sendInvoked","background")): raise ValueError()
                    if v["status"]=="INPUT_ACTION_CONFIRMED" and not all(v[k] is True for k in ("compositionAttempted","sendInvoked","background")): raise ValueError()
                    result=v;reply={"accepted":True}
                else: raise ValueError()
                response_bytes=json.dumps(reply).encode()
                self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(response_bytes)));self.end_headers();self.wfile.write(response_bytes)
            except (ValueError,TypeError,KeyError,OSError):
                try:self.send_error(400)
                except OSError:pass
    try:
        port=int(cfg["endpoint"].rsplit(":",1)[1])
        with HTTPServer(("127.0.0.1",port),Handler) as server:
            server.timeout=1
            sampler.start()
            print("REPORT01_ONE_SHOT_LISTENING",flush=True)
            while result is None and not route_rejected and time.monotonic()<end:server.handle_request()
        finished.set()
        if sampler.ident is not None:sampler.join(timeout=1)
        if result is None and route_rejected:
            result={"status":"NOT_SENT","reason":"REGISTERED_ROUTE_CHANGED_OR_UNAVAILABLE","compositionAttempted":False,"sendInvoked":False,"background":None}
        print(json.dumps({"taken":taken,"result":result,"status":result["status"] if result else "UNCERTAIN" if taken else "NOT_SENT","os_foreground_sample":focus}),flush=True)
    finally:
        finished.set()
        if sampler.ident is not None:sampler.join(timeout=1)
        (p/"nonce.json").unlink(missing_ok=True)
        print("NONCE_FILE_ABSENT="+str(not (p/"nonce.json").exists()),flush=True)
if __name__=="__main__":
    a=argparse.ArgumentParser();sub=a.add_subparsers(dest="cmd",required=True)
    q=sub.add_parser("prepare");q.add_argument("source",type=Path);q.add_argument("registry",type=Path);q.add_argument("direction",choices=DIRECTIONS)
    q=sub.add_parser("nonce");q.add_argument("directory",type=Path);q.add_argument("--reply-commit");q.add_argument("--reply-text")
    q=sub.add_parser("serve");q.add_argument("directory",type=Path);q.add_argument("intent");q.add_argument("digest")
    v=a.parse_args()
    if v.cmd=="prepare":prepare(v.source,v.registry,v.direction)
    elif v.cmd=="nonce":nonce(v.directory,v.reply_commit,v.reply_text)
    else:serve(v.directory,v.intent,v.digest)
