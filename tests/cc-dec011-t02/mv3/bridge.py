"""Isolated T02 setup/nonce/one-request loopback. No existing CC service changes."""
import argparse, hashlib, hmac, json, os, re, secrets, shutil, socket, tempfile, time
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

def read(p): return json.loads(p.read_text(encoding="utf-8"))
def new(p,obj):
    with p.open("x",encoding="utf-8") as f: json.dump(obj,f)
def digest(n): return hashlib.sha256(n.encode("ascii")).hexdigest()
def valid_sha(v): return bool(re.fullmatch(r"[a-f0-9]{40}",v))
def prepare(source,url,contract):
    if not re.fullmatch(r"https://chatgpt\.com/c/[a-f0-9-]{36}",url) or not valid_sha(contract):
        raise SystemExit("INVALID_TARGET_OR_CONTRACT")
    p=Path(tempfile.mkdtemp(prefix="cc-dec011-t02-")); ext=p/"extension";ext.mkdir()
    with socket.socket() as s:
        s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    config=dict(url=url,contract=contract,token=secrets.token_urlsafe(32),endpoint=f"http://127.0.0.1:{port}")
    for f in ("manifest.json","worker.js"): shutil.copyfile(source/f,ext/f)
    new(p/"local.json",config)
    (ext/"config.js").write_text("const CFG="+json.dumps(config)+";\n",encoding="utf-8")
    print(json.dumps({"directory":str(p),"extension":str(ext),"status":"PREPARED"}),flush=True)

def nonce(p):
    cfg=read(p/"local.json"); n=secrets.token_hex(16)
    new(p/"nonce.json",{"nonce":n,"digest":digest(n),"contract":cfg["contract"]})
    print(json.dumps({"nonce_sha256":digest(n),"status":"INTENT_REQUIRED"}),flush=True)

def serve(p,intent,expected):
    cfg=read(p/"local.json"); n=read(p/"nonce.json")
    if not valid_sha(intent) or not re.fullmatch(r"[a-f0-9]{64}",expected) or n["contract"]!=cfg["contract"] or n["digest"]!=expected or digest(n["nonce"])!=expected:
        raise SystemExit("INTENT_MISMATCH")
    new(p/"consumed.json",{"intent":intent,"digest":expected}) # never restart same T02 server
    taken=False; result=None; end=time.monotonic()+95
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def do_POST(self):
            nonlocal taken,result
            self.connection.settimeout(3)
            if not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+cfg["token"]):
                self.send_error(403);return
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=2048: raise ValueError()
                data=json.loads(self.rfile.read(size))
                if self.path=="/take" and data=={}:
                    reply={"request":None}
                    if not taken and time.monotonic()<end-8:
                        taken=True
                        reply={"request":{"project":"CC-DEC011-T02","contract":cfg["contract"],"intent":intent,"nonce":n["nonce"],"digest":expected,"deadline":int((time.time()+min(25,end-time.monotonic()-3))*1000)}}
                elif self.path=="/result" and taken and result is None and set(data)=={"result"}:
                    v=data["result"]
                    if not isinstance(v,dict) or set(v)!={"status","reason","compositionAttempted","sendInvoked","background"} or v["status"] not in ("INPUT_ACTION_CONFIRMED","NOT_SENT","UNCERTAIN") or not re.fullmatch(r"[A-Z0-9_]{1,90}",v["reason"]) or any(type(v[k]) not in (bool,type(None)) for k in ("compositionAttempted","sendInvoked","background")): raise ValueError()
                    if v["status"]=="INPUT_ACTION_CONFIRMED" and not all(v[k] is True for k in ("compositionAttempted","sendInvoked","background")): raise ValueError()
                    result=v;reply={"accepted":True}
                else: raise ValueError()
                body=json.dumps(reply).encode()
                self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
            except (ValueError,TypeError,KeyError,OSError):
                try:self.send_error(400)
                except OSError:pass
    try:
        port=int(cfg["endpoint"].rsplit(":",1)[1])
        with HTTPServer(("127.0.0.1",port),Handler) as server:
            server.timeout=1
            print("T02_ONE_SHOT_LISTENING",flush=True)
            while result is None and time.monotonic()<end:server.handle_request()
        print(json.dumps({"taken":taken,"result":result,"status":result["status"] if result else "UNCERTAIN" if taken else "NOT_SENT"}),flush=True)
    finally:
        (p/"nonce.json").unlink(missing_ok=True)
        print("NONCE_FILE_ABSENT="+str(not (p/"nonce.json").exists()),flush=True)
if __name__=="__main__":
    a=argparse.ArgumentParser();sub=a.add_subparsers(dest="cmd",required=True)
    q=sub.add_parser("prepare");q.add_argument("source",type=Path);q.add_argument("url");q.add_argument("contract")
    q=sub.add_parser("nonce");q.add_argument("directory",type=Path)
    q=sub.add_parser("serve");q.add_argument("directory",type=Path);q.add_argument("intent");q.add_argument("digest")
    v=a.parse_args()
    if v.cmd=="prepare":prepare(v.source,v.url,v.contract)
    elif v.cmd=="nonce":nonce(v.directory)
    else:serve(v.directory,v.intent,v.digest)
