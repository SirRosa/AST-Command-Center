"""Read-only projection of an existing Command Center Queue, scoped to A/B.

No Queue.claim, mutations, readiness inference, chat access, or dispatch.
The bounded loopback server uses the existing local installation pairing.
"""
import argparse,hashlib,hmac,json,re,sqlite3,time
from pathlib import Path
from http.server import HTTPServer,BaseHTTPRequestHandler
ID=re.compile(r"[A-Z][A-Z0-9]{0,7}")
PROJECT=re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
ROUTE=re.compile(r"https://chatgpt\.com/c/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}")
HASH=re.compile(r"[a-f0-9]{64}")
TOKEN=re.compile(r"[A-Za-z0-9_-]{32,100}")
ENDPOINT=re.compile(r"http://127\.0\.0\.1:([0-9]{4,5})")
STATES={"IDLE","WORKING","DISPATCHING","UNCERTAIN"}
def require(ok):
    if not ok:raise ValueError("INVALID_VIEW_REQUEST")
def digest(route):
    return hashlib.sha256(route.encode("utf-8")).hexdigest()
def project_view(db,project,allowlist,request):
    require(isinstance(project,str) and PROJECT.fullmatch(project))
    require(type(allowlist) is dict and 1<=len(allowlist)<=16 and all(isinstance(k,str) and ID.fullmatch(k) and isinstance(v,str) and ROUTE.fullmatch(v) for k,v in allowlist.items()) and len(set(allowlist.values()))==len(allowlist))
    require(type(request) is dict and set(request)=={"schema","agents"} and type(request["schema"]) is int and request["schema"]==1 and type(request["agents"]) is list and len(request["agents"])==len(allowlist))
    expected={k:digest(v) for k,v in allowlist.items()}
    for a in request["agents"]:
        require(type(a) is dict and set(a)=={"id","route_sha256"} and isinstance(a["id"],str) and a["id"] in expected and isinstance(a["route_sha256"],str) and HASH.fullmatch(a["route_sha256"]) and hmac.compare_digest(a["route_sha256"],expected[a["id"]]))
        del expected[a["id"]]
    require(not expected)
    uri=Path(db).resolve(strict=True).as_uri()+"?mode=ro"
    c=sqlite3.connect(uri,uri=True,timeout=2)
    try:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        paused=c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()
        require(paused and paused[0] in ("0","1"))
        pp=c.execute("SELECT 1 FROM project_pauses WHERE project=?",(project,)).fetchone() is not None
        agents=[]
        for id,route in sorted(allowlist.items()):
            row=c.execute("SELECT url,state FROM agents WHERE project=? AND id=?",(project,id)).fetchone()
            require(row and row[0]==route and row[1] in STATES)
            counts=dict(c.execute("SELECT state,COUNT(*) FROM events WHERE project=? AND recipient=? AND state IN ('QUEUED','BLOCKED','UNCERTAIN') GROUP BY state",(project,id)))
            agents.append(dict(id=id,route_sha256=digest(route),state=row[1],queued=counts.get("QUEUED",0),blocked=counts.get("BLOCKED",0),uncertain=counts.get("UNCERTAIN",0)))
        return dict(schema=1,paused=paused[0]=="1",project_paused=pp,agents=agents)
    finally:c.close()
class ViewServer(HTTPServer):
    def __init__(self,endpoint,token,db,project,allowlist):
        match=ENDPOINT.fullmatch(endpoint)
        require(match and (int(match[1])==0 or 1024<=int(match[1])<=65535) and TOKEN.fullmatch(token))
        self.expected_host="127.0.0.1:"+match[1]
        self.token=token;self.db=db;self.project=project;self.allowlist=dict(allowlist);self.accepted=0
        super().__init__(("127.0.0.1",int(match[1])),Handler)
        self.timeout=.25
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def reply(self,status,data):
        body=json.dumps(data,ensure_ascii=True,separators=(",",":")).encode()
        self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def do_POST(self):
        self.connection.settimeout(2)
        if self.headers.get("Host")!=self.server.expected_host or not hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+self.server.token):
            self.reply(403,{"error":"forbidden"});return
        if self.path!="/passive-view":self.reply(404,{"error":"not found"});return
        try:
            n=int(self.headers.get("Content-Length","0"));require(0<n<=8192)
            result=project_view(self.server.db,self.server.project,self.server.allowlist,json.loads(self.rfile.read(n)))
            self.reply(200,result);self.server.accepted+=1
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error):
            try:self.reply(400,{"error":"unavailable"})
            except OSError:pass
def serve(installation,db,project,routes,seconds):
    require(type(seconds) is int and 1<=seconds<=90)
    cfg=json.loads((installation/"local.json").read_text(encoding="utf-8"))
    local=json.loads(routes.read_text(encoding="utf-8"))
    require(type(local) is list and len(local)==2 and all(type(x) is dict and set(x)=={"id","route"} for x in local))
    allowlist={x["id"]:x["route"] for x in local}
    require(set(allowlist)=={"A","B"})
    expected={"schema":1,"agents":[{"id":k,"route_sha256":digest(v)} for k,v in sorted(allowlist.items())]}
    project_view(db,project,allowlist,expected)
    deadline=time.monotonic()+seconds
    with ViewServer(cfg["endpoint"],cfg["token"],db,project,allowlist) as server:
        print("PASSIVE_QUEUE_VIEW_LISTENING_READ_ONLY",flush=True)
        while time.monotonic()<deadline and server.accepted<1:server.handle_request()
        print("PASSIVE_QUEUE_VIEW_SAMPLE_RECEIVED" if server.accepted else "PASSIVE_QUEUE_VIEW_NO_SAMPLE",flush=True)
        return 0 if server.accepted else 2
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("installation",type=Path);p.add_argument("database",type=Path);p.add_argument("project");p.add_argument("routes",type=Path);p.add_argument("--seconds",type=int,default=60)
    a=p.parse_args()
    raise SystemExit(serve(a.installation,a.database,a.project,a.routes,a.seconds))
