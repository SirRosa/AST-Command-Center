"""P01: claim exactly one task after operator confirms W manually ready.

No browser or send. Keep the existing queue paused between operator steps.
Never print the lease or destination route; only the synthetic task prompt.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

BASE="95027a87411987c09004650536a99d02297dc97c"
PIN="dfddbcf3d0b5219bc009e81c56a0a05e3d7b8a9b"
DOC="196ef5ba1f0331852c98871c3e03ec92bf1b8ceb"
PROJECT="CC-DEC009-P01"
MARKER="CC-C-DEC009-P01:"+BASE

def require(ok):
    if not ok: raise ValueError("pilot invariant failed")

def git(root,*args):
    env={k:v for k,v in os.environ.items()
         if not k.upper().startswith(("GIT_","GH_","GITHUB_","PYTHON"))}
    env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0",GCM_INTERACTIVE="Never",
               GIT_ALLOW_PROTOCOL="https",GIT_OPTIONAL_LOCKS="0")
    return subprocess.run(["git","-C",str(root),*args],env=env,
        capture_output=True,check=True,timeout=30).stdout.decode("utf-8").strip()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--operator-w-ready",action="store_true")
    args=parser.parse_args()
    q=None
    phase="PREFLIGHT"
    try:
        require(args.operator_w_ready and os.name=="nt" and sys.version_info[:2]==(3,11))
        stage=Path(__file__).resolve().parent
        require(stage.name=="cc-dec009-p01" and
                (stage/"cc-dec009.marker").read_text(encoding="ascii")==MARKER)
        home=stage/"operator"
        require((home/"operator-queue.sqlite3").is_file())
        state=json.loads((stage/"pilot-state.json").read_text(encoding="utf-8"))
        require(state["phase"]=="WAIT_W_MANUAL_READY" and state["code"]==BASE
                and state["source_pin"]==PIN and state["project"]==PROJECT
                and state["c_revoked"] is True)
        require(json.loads((home/"agent-access.json").read_text(encoding="utf-8"))=={"version":1,"grants":[]}
                and not list(stage.glob("*.credential")))
        code=stage/"checkout"
        require(git(code,"rev-parse","HEAD")==BASE and not git(code,"status","--porcelain","--untracked-files=all"))
        os.environ["LOCALAPPDATA"]=str(stage/"localappdata")
        sys.path.insert(0,str(code))
        from command_center import Queue, CHAT, prompt
        q=Queue(home/"operator-queue.sqlite3")
        with q.db() as c:
            require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1")
            rows=c.execute("SELECT id,project,recipient,state,lease,body FROM events").fetchall()
            require(len(rows)==1 and rows[0]["id"]=="p01-task" and rows[0]["project"]==PROJECT
                    and rows[0]["recipient"]=="W" and rows[0]["state"]=="QUEUED" and rows[0]["lease"] is None)
            event=json.loads(rows[0]["body"])
            require(event["correlation_id"]=="p01-turn1" and event["document"]["commit"]==DOC
                    and event["document"]["path"]=="tests/cc-c-pilot/p01/task.md"
                    and event["type"]=="TASK_ASSIGNED" and event["sender"]=="C"
                    and not event["release_turn"])
            route=c.execute("SELECT url,state FROM agents WHERE project=? AND id='W'",(PROJECT,)).fetchone()
            require(route and route["state"]=="IDLE" and CHAT.fullmatch(route["url"]))
            url=route["url"]
        phase="MANUAL_CLAIM"
        q.pause(False)
        try:
            job=q.claim(fixture=False,available={url},max_deliveries=2,event_id="p01-task")
        finally:
            q.pause(True)
        require(job and job["event_id"]=="p01-task" and job["project"]==PROJECT
                and job["url"]==url and job["prompt"]==prompt(event) and not job.get("local_resume"))
        with q.db() as c:
            row=c.execute("SELECT state,lease FROM events WHERE id='p01-task'").fetchone()
            require(row["state"]=="DISPATCHING" and row["lease"]==job["lease"])
            w=c.execute("SELECT state,correlation FROM agents WHERE project=? AND id='W'",(PROJECT,)).fetchone()
            require(tuple(w)==("DISPATCHING","p01-turn1"))
            require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1")
        state.update(phase="WAIT_W_MANUAL_RECEIPT",task_state="DISPATCHING",
                     operator_w_ready=True,claim_at=int(time.time()),manual_receipt=False,listener=False)
        tmp=stage/"pilot-state.json.next"
        with tmp.open("x",encoding="utf-8") as f: json.dump(state,f,sort_keys=True)
        os.replace(tmp,stage/"pilot-state.json")
        print(json.dumps({"result":"TASK_RESERVED_FOR_MANUAL_RELAY","event_id":"p01-task",
             "queue_state":"DISPATCHING","paused":True,"active_grants":0,"manual_receipt":"NOT_RUN",
             "prompt":job["prompt"]},ensure_ascii=True))
        return 0
    except Exception as exc:
        if q:
            try: q.pause(True)
            except Exception: pass
        print(json.dumps({"result":"FAIL_OR_BLOCKED","phase":phase,"error_class":type(exc).__name__}))
        return 2

if __name__=="__main__":
    raise SystemExit(main())
