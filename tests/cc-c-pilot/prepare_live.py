"""DEC-009 P01 operator-only preparation for designated manual pilot routes.

No browser, listener, worker turn, receipt or delivery. Stage remains paused.
Only the C credential is issued at this step, local with a short expiration.
"""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

BASE = "95027a87411987c09004650536a99d02297dc97c"
SOURCE = "cc-pilot-dec009-p01"
PIN = "dfddbcf3d0b5219bc009e81c56a0a05e3d7b8a9b"
PROJECT = "CC-DEC009-P01"
REPO = "SirRosa/AST-Command-Center"
PREFIX = "tests/cc-c-pilot/p01/events"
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
    p=subprocess.run(["git","-C",str(root),*args],env=env(),
                     capture_output=True,timeout=60,check=True)
    return p.stdout.decode("utf-8").strip()

def policy(home,grants):
    tmp=home/"policy.tmp"
    with tmp.open("x",encoding="utf-8") as f:
        json.dump({"version":1,"grants":grants},f)
    os.replace(tmp,home/"agent-access.json")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--stage",required=True,type=Path)
    parser.add_argument("--authorized-designated-routes",action="store_true")
    args=parser.parse_args()
    home=None
    routefile=None
    credential=None
    phase="PREFLIGHT"
    try:
        require(os.name=="nt" and sys.version_info[:2]==(3,11)
                and args.authorized_designated_routes)
        stage=args.stage.resolve(strict=True)
        require(stage.name=="cc-dec009-p01" and
                (stage/"cc-dec009.marker").read_text(encoding="ascii")==MARKER)
        code=stage/"checkout"
        require(git(code,"rev-parse","HEAD")==BASE)
        require(Path(git(code,"rev-parse","--show-toplevel")).resolve()==code.resolve())
        require(not git(code,"status","--porcelain","--untracked-files=all"))
        clean=env()
        for k in list(os.environ):
            if k.upper().startswith(("GIT_", "GH_", "GITHUB_", "PYTHON")):
                del os.environ[k]
        os.environ.update(clean)
        os.environ["LOCALAPPDATA"]=str(stage/"localappdata")
        sys.path.insert(0,str(code))
        from command_center import Queue, CHAT, fetch_source, read_source_event
        from cc_requests import route_digest
        import agent_control as ac

        phase="REGISTER_DESIGNATED_ROUTES"
        routefile=stage/"routes.txt"
        rows=routefile.read_text(encoding="utf-8-sig").splitlines()
        require(len(rows)==2)
        routes={}
        for line in rows:
            role,sep,url=line.partition("=")
            require(sep and role in ("C","W") and role not in routes
                    and CHAT.fullmatch(url))
            routes[role]=url
        require(set(routes)=={"C","W"} and routes["C"]!=routes["W"])
        home=stage/"operator"
        home.mkdir()
        source=stage/"source"
        source.mkdir()
        git(source,"init","-q")
        git(source,"remote","add","origin","https://github.com/"+REPO+".git")
        config=dict(project=PROJECT,repository=REPO,branch=SOURCE,
                    event_directory=PREFIX,checkout=str(source),
                    allowed_event_ids=["p01-task"])
        (home/"operator.json").write_text(json.dumps({"sources":[config],
             "voice_files":{},"max_deliveries":2}),encoding="utf-8")
        q=Queue(home/ac.DB)
        for role in ("C","W"):
            q.register(PROJECT,role,routes[role],fixture=False)
        routefile.unlink()
        routefile=None
        phase="SOURCE_PIN"
        # This calls the unchanged production source verifier, not poll/ingest.
        context=fetch_source(config)
        require(context[-1]==PIN)
        event=read_source_event(context,PREFIX+"/p01-task.json",PIN)
        require(event["event_id"]=="p01-task" and event["project_id"]==PROJECT
                and event["sender"]=="C" and event["recipient"]=="W"
                and event["correlation_id"]=="p01-turn1" and not event["release_turn"])
        phase="PROVISION_C"
        token=secrets.token_urlsafe(32)
        expiry=int(time.time())+900
        credential=stage/"C.credential"
        with credential.open("x",encoding="ascii") as f:
            f.write(token)
        grant=dict(project=PROJECT,agent="C",role="coordinator",
                   token_sha256=hashlib.sha256(token.encode("ascii")).hexdigest(),
                   route_sha256=route_digest(routes["C"]),expires_at=expiry,
                   actions=["status","send"],recipients=["W"],
                   event_types=["TASK_ASSIGNED"])
        policy(home,[grant])
        # Actual scoped CLI read-only provisioning smoke. No task submission.
        with credential.open("rb") as secret:
            p=subprocess.run([sys.executable,"-B",str(code/"agent_control.py"),
                              "--home",str(home),"status"],stdin=secret,env=env(),
                             capture_output=True,timeout=30)
        require(p.returncode==0 and not p.stderr.strip())
        raw=p.stdout.decode("utf-8")
        require(all(private not in raw for private in [token,*routes.values(),
                    grant["token_sha256"],grant["route_sha256"],str(stage)]))
        result=json.loads(raw)
        require(result["result"]=="FOUND" and result["mode"]=="MANUAL_ONLY"
                and result["readiness"]=="UNKNOWN" and result["global_paused"]
                and result["agent_id"]=="C" and result["project_id"]==PROJECT
                and result["events"]==[]
                and {a["agent_id"] for a in result["agents"]}=={"C","W"}
                and all(a["queue_state"]=="IDLE" for a in result["agents"]))
        expires=datetime.datetime.fromtimestamp(expiry,datetime.timezone.utc).isoformat()
        state={"project":PROJECT,"owner":"CC-C","phase":"WAIT_C_ADMISSION",
               "code":BASE,"source_pin":PIN,"c_expires_at":expiry,
               "c_expires_utc":expires,"listener":False}
        with (stage/"pilot-state.json").open("x",encoding="utf-8") as f:
            json.dump(state,f,sort_keys=True)
        print(json.dumps({"result":"READY_FOR_C_ADMISSION","project":PROJECT,
              "code":BASE,"source_pin":PIN,"routes_registered":2,
              "paused":True,"events":0,"c_grant_expires_utc":expires,
              "worker_grant":"NOT_ISSUED","listener_started":False,
              "real_readiness":"UNKNOWN"},sort_keys=True),flush=True)
        return 0
    except Exception as exc:
        # Never output route, secret, policy, trace or local path.
        try:
            if home and (home/"agent-access.json").exists(): policy(home,[])
        except Exception:
            pass
        for path in (routefile,credential):
            if path:
                try: path.unlink(missing_ok=True)
                except Exception: pass
        print(json.dumps({"result":"FAIL_OR_BLOCKED","phase":phase,
                         "error_class":type(exc).__name__,"cleanup":"VERIFY_REQUIRED"}),
              flush=True)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
