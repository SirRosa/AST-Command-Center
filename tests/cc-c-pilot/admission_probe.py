"""DEC-009 P01: actual public GitHub ingress, no live conversation or receipt.

Run only on the separately authorized isolated host. Production code stays
at the exact accepted baseline. This stage uses placeholder routes solely for
admission, not delivery, and removes all local credentials/state on exit.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

BASE = "95027a87411987c09004650536a99d02297dc97c"
SOURCE = "cc-pilot-dec009-p01"
PIN = "dfddbcf3d0b5219bc009e81c56a0a05e3d7b8a9b"
DOC = "196ef5ba1f0331852c98871c3e03ec92bf1b8ceb"
REPO = "SirRosa/AST-Command-Center"
PROJECT = "CC-DEC009-P01"
PREFIX = "tests/cc-c-pilot/p01/events"
EVENT = "p01-task"
MARKER = "CC-C-DEC009-P01:"+BASE

def require(ok):
    if not ok:
        raise ValueError("pilot invariant failed")

def env():
    out = {k:v for k,v in os.environ.items()
           if not k.upper().startswith(("GIT_", "GH_", "GITHUB_", "PYTHON"))}
    out.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never",
               GIT_ALLOW_PROTOCOL="https", PYTHONDONTWRITEBYTECODE="1")
    return out

def git(root,*args):
    p = subprocess.run(["git","-C",str(root),*args],env=env(),
                       capture_output=True,timeout=60,check=True)
    return p.stdout.decode("utf-8").strip()

def atomic_policy(home,grants):
    path=home/"agent-access.json"
    temp=home/"policy.tmp"
    with temp.open("x",encoding="utf-8") as f:
        json.dump({"version":1,"grants":grants},f)
    os.replace(temp,path)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--stage",required=True,type=Path)
    parser.add_argument("--authorized-admission-only",action="store_true")
    args=parser.parse_args()
    stage_name="PREFLIGHT"
    root=None
    try:
        require(os.name=="nt" and sys.version_info[:2]==(3,11)
                and args.authorized_admission_only)
        stage=args.stage.resolve(strict=True)
        require(stage.name=="cc-dec009-p01")
        require((stage/"cc-dec009.marker").read_text(encoding="ascii")==MARKER)
        code=stage/"checkout"
        require(git(code,"rev-parse","HEAD")==BASE)
        require(Path(git(code,"rev-parse","--show-toplevel")).resolve()==code.resolve())
        require(not git(code,"status","--porcelain","--untracked-files=all"))
        print(json.dumps({"phase":"START","pid":os.getpid(),"source_commit":PIN}),flush=True)
        with tempfile.TemporaryDirectory(prefix="admission-",dir=stage) as directory:
            root=Path(directory)
            os.environ["LOCALAPPDATA"]=str(root/"localappdata")
            sys.path.insert(0,str(code))
            from command_center import Queue
            from cc_requests import route_digest
            import agent_control as ac

            stage_name="PROVISION"
            home=root/"operator"
            home.mkdir()
            source=root/"source"
            source.mkdir()
            git(source,"init","-q")
            git(source,"remote","add","origin","https://github.com/"+REPO+".git")
            require(git(source,"remote","get-url","origin")=="https://github.com/"+REPO+".git")
            config={"sources":[{"project":PROJECT,"repository":REPO,"branch":SOURCE,
                     "event_directory":PREFIX,"checkout":str(source),
                     "allowed_event_ids":[EVENT]}],"voice_files":{},"max_deliveries":2}
            (home/"operator.json").write_text(json.dumps(config),encoding="utf-8")
            queue=Queue(home/ac.DB)
            credentials={}
            tokens=[]
            grants=[]
            # No listener or open browser. Hold a unique loopback address while
            # setting up the admission-only placeholder mapping.
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port=sock.getsockname()[1]
                routes={a:f"http://127.0.0.1:{port}/fixture/{a.lower()}" for a in ("C","W")}
                for a,role in (("C","coordinator"),("W","worker")):
                    queue.register(PROJECT,a,routes[a],fixture=True)
                    token=secrets.token_urlsafe(32)
                    tokens.append(token)
                    cred=root/(a+".credential")
                    with cred.open("x",encoding="ascii") as f: f.write(token)
                    credentials[a]=cred
                    grants.append(dict(project=PROJECT,agent=a,role=role,
                        token_sha256=hashlib.sha256(token.encode("ascii")).hexdigest(),
                        route_sha256=route_digest(routes[a]),expires_at=int(time.time())+600,
                        actions=["status","send"],recipients=["W"] if a=="C" else ["C"],
                        event_types=["TASK_ASSIGNED"] if a=="C" else ["REPORT_READY"]))
                atomic_policy(home,grants)
                def cli(actor,argv,expected):
                    with credentials[actor].open("rb") as secret:
                        proc=subprocess.run([sys.executable,"-B",str(code/"agent_control.py"),
                              "--home",str(home),*argv],stdin=secret,env=env(),
                              cwd=str(code),capture_output=True,timeout=90)
                    require(proc.returncode==(2 if expected=="REJECTED" else 0))
                    require(len(proc.stdout)<=262144 and not proc.stderr.strip())
                    raw=proc.stdout.decode("utf-8")
                    for private in [*tokens,*routes.values(),str(root),
                          *(g["token_sha256"] for g in grants),*(g["route_sha256"] for g in grants)]:
                        require(private not in raw)
                    result=json.loads(raw)
                    require(result["result"]==expected)
                    return result

                try:
                    stage_name="ACTUAL_GITHUB_ADMISSION"
                    args=["send","--recipient","W","--event-id",EVENT,
                          "--correlation-id","p01-turn1","--repository",REPO,
                          "--commit",PIN,"--path",PREFIX+"/"+EVENT+".json"]
                    first=cli("C",args,"ACCEPTED")
                    require(first["event_id"]==EVENT and first["queue_state"]=="QUEUED")
                    require(git(source,"rev-parse","refs/remotes/origin/"+SOURCE)==PIN)
                    duplicate=cli("C",args,"DUPLICATE")
                    require(duplicate["queue_state"]=="QUEUED")
                    status=cli("W",["status"],"FOUND")
                    require(status["mode"]=="MANUAL_ONLY" and status["readiness"]=="UNKNOWN"
                            and status["global_paused"] and status["project_id"]==PROJECT
                            and status["agent_id"]=="W")
                    require(len(status["events"])==1 and status["events"][0]["event_id"]==EVENT
                            and status["events"][0]["queue_state"]=="QUEUED")
                    cli("W",args,"REJECTED")
                    with queue.db() as c:
                        rows=c.execute("SELECT id,state,lease,body FROM events").fetchall()
                        require(len(rows)==1 and rows[0]["state"]=="QUEUED"
                                and rows[0]["lease"] is None)
                        e=json.loads(rows[0]["body"])
                        require(e["document"]["commit"]==DOC
                                and e["release_turn"] is False
                                and e["release_correlation_id"] is None)
                        require(all(row[0]=="IDLE" for row in c.execute("SELECT state FROM agents")))
                    print(json.dumps({"phase":"ADMISSION","source_head":PIN,
                        "document_commit":DOC,"accepted":first["result"],
                        "duplicate":duplicate["result"],"queue_state":"QUEUED",
                        "worker_scope":"PASS","manual_mode":True,
                        "receipt":"NOT_RUN","route_kind":"PLACEHOLDER_ONLY"}),flush=True)
                finally:
                    queue.pause(True)
                    atomic_policy(home,[])
                    cli("C",["status"],"REJECTED")
                    for path in credentials.values(): path.unlink(missing_ok=True)
            require(not any(path.exists() for path in credentials.values()))
        require(not root.exists())
        print(json.dumps({"result":"PASS_GITHUB_ADMISSION_SCOPED",
              "tested_code":BASE,"event_commit":PIN,"cleanup":"PASS",
              "manual_delivery":"NOT_RUN","real_agent_usage":"NOT_RUN",
              "real_readiness":"UNKNOWN","real_transport":"NOT_RUN",
              "credentials_revoked":True,"listener_started":False}),flush=True)
        return 0
    except Exception as exc:
        print(json.dumps({"result":"FAIL_OR_BLOCKED","stage":stage_name,
             "error_class":type(exc).__name__,"cleanup":"VERIFY_REQUIRED"}),flush=True)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
