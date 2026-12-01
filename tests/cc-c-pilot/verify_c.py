"""DEC-009 P01 operator-only verification of C's actual scoped submission.

This step never claims, sends or marks delivery. All grants are revoked before
waiting for the operator's fresh manual readiness confirmation.
"""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

BASE="95027a87411987c09004650536a99d02297dc97c"
PIN="dfddbcf3d0b5219bc009e81c56a0a05e3d7b8a9b"
DOC="196ef5ba1f0331852c98871c3e03ec92bf1b8ceb"
PROJECT="CC-DEC009-P01"
EVENT_PATH="tests/cc-c-pilot/p01/events/p01-task.json"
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

def atomic_json(path,obj):
    tmp=path.with_name(path.name+".next")
    with tmp.open("x",encoding="utf-8") as f: json.dump(obj,f,sort_keys=True)
    os.replace(tmp,path)

def main():
    phase="PREFLIGHT"
    try:
        require(os.name=="nt" and sys.version_info[:2]==(3,11))
        stage=Path(__file__).resolve().parent
        require(stage.name=="cc-dec009-p01" and
                (stage/"cc-dec009.marker").read_text(encoding="ascii")==MARKER)
        home=stage/"operator"
        require(home.is_dir() and (home/"operator-queue.sqlite3").is_file())
        state=json.loads((stage/"pilot-state.json").read_text(encoding="utf-8"))
        require(state["phase"]=="WAIT_C_ADMISSION" and state["code"]==BASE
                and state["source_pin"]==PIN and state["project"]==PROJECT)
        code=stage/"checkout"
        require(git(code,"rev-parse","HEAD")==BASE and
                not git(code,"status","--porcelain","--untracked-files=all"))
        phase="VERIFY_C_ADMISSION"
        receipt=json.loads((stage/"C-admission.json").read_text(encoding="utf-8"))
        require(receipt==dict(result="ACCEPTED",event_id="p01-task",queue_state="QUEUED",
                              cli_exit=0,source_pin=PIN,pid=28176))
        source=stage/"source"
        require(git(source,"rev-parse","refs/remotes/origin/cc-pilot-dec009-p01")==PIN)
        event=json.loads(git(source,"show",PIN+":"+EVENT_PATH))
        require(event["schema_version"]==2 and event["project_id"]==PROJECT and
                event["sender"]=="C" and event["recipient"]=="W" and
                event["correlation_id"]=="p01-turn1" and event["event_id"]=="p01-task"
                and event["type"]=="TASK_ASSIGNED" and event["document"]["commit"]==DOC
                and not event["release_turn"] and event["release_correlation_id"] is None)
        with sqlite3.connect(home/"operator-queue.sqlite3",timeout=10) as c:
            c.row_factory=sqlite3.Row
            c.execute("BEGIN IMMEDIATE")
            rows=c.execute("SELECT id,project,recipient,state,lease,body FROM events").fetchall()
            require(len(rows)==1 and rows[0]["id"]=="p01-task" and
                    rows[0]["project"]==PROJECT and rows[0]["recipient"]=="W"
                    and rows[0]["state"]=="QUEUED" and rows[0]["lease"] is None
                    and json.loads(rows[0]["body"])==event)
            agents=[tuple(row) for row in c.execute("SELECT project,id,state,correlation FROM agents ORDER BY id")]
            require(agents==[(PROJECT,"C","IDLE",None),(PROJECT,"W","IDLE",None)])
            require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1"
                    and not c.execute("SELECT 1 FROM resource_locks").fetchone())
            require([tuple(row) for row in c.execute("SELECT event,action FROM log ORDER BY seq")]
                    ==[("p01-task","ingest:QUEUED")])
            phase="REVOKE_C"
            # External policy file is separate from SQLite; no atomicity claim.
            # Queue stays paused, and policy revocation precedes any next step.
            atomic_json(home/"agent-access.json",{"version":1,"grants":[]})
            (stage/"C.credential").unlink(missing_ok=True)
            require(not (stage/"C.credential").exists() and
                    not (stage/"W.credential").exists() and
                    json.loads((home/"agent-access.json").read_text(encoding="utf-8"))=={"version":1,"grants":[]})
        state.update(phase="WAIT_W_MANUAL_READY",c_revoked=True,
                     task_state="QUEUED",manual_receipt=False,listener=False)
        atomic_json(stage/"pilot-state.json",state)
        print(json.dumps(dict(result="C_ADMISSION_VERIFIED",event_id="p01-task",
             queue_state="QUEUED",source_pin=PIN,receipt_pid=receipt["pid"],
             c_revoked=True,active_grants=0,credentials_remaining=0,
             paused=True,manual_receipt="NOT_RUN",phase=state["phase"])))
        return 0
    except Exception as exc:
        print(json.dumps(dict(result="FAIL_OR_BLOCKED",phase=phase,
                              error_class=type(exc).__name__)))
        return 2

if __name__=="__main__":
    raise SystemExit(main())
