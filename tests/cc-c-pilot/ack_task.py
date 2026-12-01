"""P01: operator-confirmed W receipt, then issue one bounded report grant. No send."""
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

BASE="95027a87411987c09004650536a99d02297dc97c"
PIN="dfddbcf3d0b5219bc009e81c56a0a05e3d7b8a9b"
DOC="196ef5ba1f0331852c98871c3e03ec92bf1b8ceb"
PROJECT="CC-DEC009-P01"
SOURCE="cc-pilot-dec009-p01"
REPO="SirRosa/AST-Command-Center"
PREFIX="tests/cc-c-pilot/p01"
MARKER="CC-C-DEC009-P01:"+BASE

def require(ok):
    if not ok: raise ValueError("pilot invariant failed")

def env():
    out={k:v for k,v in os.environ.items()
         if not k.upper().startswith(("GIT_","GH_","GITHUB_","PYTHON"))}
    out.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0",GCM_INTERACTIVE="Never",
               GIT_ALLOW_PROTOCOL="https",GIT_OPTIONAL_LOCKS="0",PYTHONDONTWRITEBYTECODE="1")
    return out

def git(root,*args):
    return subprocess.run(["git","-C",str(root),*args],env=env(),
        capture_output=True,check=True,timeout=60).stdout.decode("utf-8").strip()

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def atomic(path,obj):
    tmp=path.with_name(path.name+".next")
    with tmp.open("x",encoding="utf-8") as f: json.dump(obj,f,sort_keys=True)
    os.replace(tmp,path)

def preflight():
    require(os.name=="nt" and sys.version_info[:2]==(3,11))
    stage=Path(__file__).resolve().parent
    require(stage.name=="cc-dec009-p01" and
            (stage/"cc-dec009.marker").read_text(encoding="ascii")==MARKER)
    home=stage/"operator"
    require((home/"operator-queue.sqlite3").is_file())
    state=read(stage/"pilot-state.json")
    require(state["code"]==BASE and state["source_pin"]==PIN and state["project"]==PROJECT)
    code=stage/"checkout"
    require(Path(git(code,"rev-parse","--show-toplevel")).resolve()==code.resolve()
            and git(code,"rev-parse","HEAD")==BASE
            and not git(code,"status","--porcelain","--untracked-files=all"))
    clean=env()
    for k in list(os.environ):
        if k.upper().startswith(("GIT_","GH_","GITHUB_","PYTHON")):
            del os.environ[k]
    os.environ.update(clean)
    os.environ["LOCALAPPDATA"]=str(stage/"localappdata")
    sys.path.insert(0,str(code))
    return stage,home,state,code

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--operator-w-received",action="store_true")
    args=parser.parse_args()
    phase="PREFLIGHT"
    home=None
    credential=None
    try:
        require(args.operator_w_received)
        stage,home,state,code=preflight()
        require(state["phase"]=="WAIT_W_MANUAL_RECEIPT" and state["operator_w_ready"] is True
                and state["manual_receipt"] is False and state["c_revoked"] is True)
        require(read(home/"agent-access.json")=={"version":1,"grants":[]} and not list(stage.glob("*.credential")))
        from command_center import Queue, CHAT, fetch_source, read_source_event
        from cc_requests import route_digest
        q=Queue(home/"operator-queue.sqlite3")
        cfg=read(home/"operator.json")
        require(len(cfg["sources"])==1)
        src=cfg["sources"][0]
        require(src==dict(project=PROJECT,repository=REPO,branch=SOURCE,
                     event_directory=PREFIX+"/events",checkout=str(stage/"source"),allowed_event_ids=["p01-task"]))
        context=fetch_source(src)
        require(context[-1]==PIN)
        event=read_source_event(context,PREFIX+"/events/p01-task.json",PIN)
        phase="VERIFY_RESERVED_TASK"
        with q.db() as c:
            require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1")
            rows=c.execute("SELECT * FROM events").fetchall()
            require(len(rows)==1 and rows[0]["id"]=="p01-task" and rows[0]["project"]==PROJECT
                    and rows[0]["recipient"]=="W" and rows[0]["state"]=="DISPATCHING"
                    and rows[0]["lease"] and not rows[0]["local_resume"]
                    and json.loads(rows[0]["body"])==event
                    and event["correlation_id"]=="p01-turn1" and event["document"]["commit"]==DOC)
            lease=rows[0]["lease"]
            agents=c.execute("SELECT id,state,correlation,url FROM agents WHERE project=? ORDER BY id",(PROJECT,)).fetchall()
            require(len(agents)==2 and [tuple(a)[:3] for a in agents]==[("C","IDLE",None),("W","DISPATCHING","p01-turn1")])
            require(all(CHAT.fullmatch(a["url"]) for a in agents))
            require(not c.execute("SELECT 1 FROM resource_locks").fetchone())
            route=agents[1]["url"]
        phase="OPERATOR_RECEIPT"
        # Durable nonsecret operator attestation, never inferred from Git.
        ack={"event_id":"p01-task","correlation_id":"p01-turn1","operator_confirmed":True,
             "evidence":"USER_MANUAL_ACK","at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat()}
        with (stage/"W-task-ack.json").open("x",encoding="utf-8") as f: json.dump(ack,f,sort_keys=True)
        q.finish("p01-task",lease,"SENT")
        with q.db() as c:
            row=c.execute("SELECT state,lease FROM events WHERE id='p01-task'").fetchone()
            w=c.execute("SELECT state,correlation FROM agents WHERE project=? AND id='W'",(PROJECT,)).fetchone()
            require(tuple(row)==("DELIVERED",None) and tuple(w)==("WORKING","p01-turn1")
                    and c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1")
        state.update(phase="W_RECEIPT_RECORDED",manual_receipt=True,task_state="DELIVERED")
        atomic(stage/"pilot-state.json",state)
        phase="W_GRANT"
        src["allowed_event_ids"]=["p01-task","p01-report"]
        atomic(home/"operator.json",cfg)
        token=secrets.token_urlsafe(32)
        expiry=int(time.time())+900
        credential=stage/"W.credential"
        with credential.open("x",encoding="ascii") as f: f.write(token)
        grant=dict(project=PROJECT,agent="W",role="worker",
                   token_sha256=hashlib.sha256(token.encode("ascii")).hexdigest(),
                   route_sha256=route_digest(route),expires_at=expiry,
                   actions=["status","send"],recipients=["C"],event_types=["REPORT_READY"])
        atomic(home/"agent-access.json",{"version":1,"grants":[grant]})
        with credential.open("rb") as secret:
            p=subprocess.run([sys.executable,"-B",str(code/"agent_control.py"),"--home",str(home),"status"],
                           stdin=secret,env=env(),capture_output=True,timeout=30)
        require(p.returncode==0 and not p.stderr.strip())
        raw=p.stdout.decode("utf-8")
        require(all(private not in raw for private in [token,route,grant["token_sha256"],grant["route_sha256"],str(stage)]))
        result=json.loads(raw)
        require(result["result"]=="FOUND" and result["mode"]=="MANUAL_ONLY" and result["readiness"]=="UNKNOWN"
                and result["global_paused"] and result["agent_id"]=="W" and result["project_id"]==PROJECT
                and len(result["agents"])==1 and result["agents"][0]["queue_state"]=="WORKING"
                and len(result["events"])==1 and result["events"][0]["event_id"]=="p01-task"
                and result["events"][0]["queue_state"]=="DELIVERED")
        expires=datetime.datetime.fromtimestamp(expiry,datetime.timezone.utc).isoformat()
        state.update(phase="WAIT_W_REPORT",w_expires_at=expiry,w_expires_utc=expires,listener=False)
        atomic(stage/"pilot-state.json",state)
        print(json.dumps(dict(result="W_RECEIPT_RECORDED_GRANT_READY",task_state="DELIVERED",worker_state="WORKING",
             correlation_id="p01-turn1",receipt="OPERATOR_CONFIRMED",w_grant_expires_utc=expires,
             active_grants=1,paused=True,listener=False,readiness="UNKNOWN"),sort_keys=True))
        return 0
    except Exception as exc:
        # Receipt, once recorded, must not be replayed. Revoke partial grant.
        try:
            if home and (home/"agent-access.json").exists(): atomic(home/"agent-access.json",{"version":1,"grants":[]})
            if credential: credential.unlink(missing_ok=True)
        except Exception: pass
        print(json.dumps(dict(result="FAIL_OR_BLOCKED",phase=phase,error_class=type(exc).__name__)))
        return 2

if __name__=="__main__":
    raise SystemExit(main())
