"""P01: verify the actual W report and release, revoke all grants. No delivery."""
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
REPORT_PIN="6f878222787cf00402989144f5cdec342fd304e1"
REPORT_DOC="466b9f74464adfc362afe89ca94a947178146c77"
REPORT_PATH="tests/cc-c-pilot/p01/events/p01-report.json"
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
        require(state["phase"]=="WAIT_W_REPORT" and state["code"]==BASE
                and state["source_pin"]==PIN and state["project"]==PROJECT
                and state["manual_receipt"] is True and state["c_revoked"] is True)
        code=stage/"checkout"
        require(git(code,"rev-parse","HEAD")==BASE and
                not git(code,"status","--porcelain","--untracked-files=all"))
        phase="VERIFY_W_REPORT"
        receipt=json.loads((stage/"W-admission.json").read_text(encoding="utf-8"))
        require(receipt==dict(result="ACCEPTED",event_id="p01-report",queue_state="QUEUED",
                              cli_exit=0,event_commit=REPORT_PIN,document_commit=REPORT_DOC,
                              release_correlation_id="p01-turn1",worker_state="IDLE",pid=14348))
        ack=json.loads((stage/"W-task-ack.json").read_text(encoding="utf-8"))
        require(ack["event_id"]=="p01-task" and ack["correlation_id"]=="p01-turn1"
                and ack["operator_confirmed"] is True and ack["evidence"]=="USER_MANUAL_ACK")
        source=stage/"source"
        require(git(source,"rev-parse","refs/remotes/origin/cc-pilot-dec009-p01")==REPORT_PIN)
        task=json.loads(git(source,"show",PIN+":"+EVENT_PATH))
        report=json.loads(git(source,"show",REPORT_PIN+":"+REPORT_PATH))
        require(task["document"]["commit"]==DOC and task["correlation_id"]=="p01-turn1"
                and report["schema_version"]==2 and report["project_id"]==PROJECT
                and report["sender"]=="W" and report["recipient"]=="C"
                and report["event_id"]=="p01-report" and report["task_id"]=="P01"
                and report["correlation_id"]=="p01-report1" and report["release_correlation_id"]=="p01-turn1"
                and report["type"]=="REPORT_READY" and report["release_turn"] is True
                and report["requires_user"] is False
                and report["document"]["commit"]==REPORT_DOC
                and report["document"]["path"]=="tests/cc-c-pilot/p01/report.md")
        require(git(source,"show",REPORT_DOC+":tests/cc-c-pilot/p01/report.md")=="# P01 report\n\nInputs: 12, 8, 21\nResult: 41")
        with sqlite3.connect(home/"operator-queue.sqlite3",timeout=10) as c:
            c.row_factory=sqlite3.Row
            c.execute("BEGIN IMMEDIATE")
            rows=c.execute("SELECT id,project,recipient,state,lease,body FROM events ORDER BY seq").fetchall()
            require(len(rows)==2)
            for row,event,delivery in zip(rows,(task,report),("DELIVERED","QUEUED")):
                require(row["id"]==event["event_id"] and row["project"]==PROJECT
                        and row["recipient"]==event["recipient"] and row["state"]==delivery
                        and row["lease"] is None and json.loads(row["body"])==event)
            agents=[tuple(row) for row in c.execute("SELECT project,id,state,correlation FROM agents ORDER BY id")]
            require(agents==[(PROJECT,"C","IDLE",None),(PROJECT,"W","IDLE",None)])
            require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1"
                    and not c.execute("SELECT 1 FROM resource_locks").fetchone())
            logs=[tuple(row) for row in c.execute("SELECT event,action FROM log ORDER BY seq")]
            require(logs[0]==("p01-task","ingest:QUEUED")
                    and logs[-1]==("p01-report","ingest:QUEUED")
                    and ("p01-task","SENT") in logs
                    and sum(1 for event,action in logs if action=="SENT")==1)
            phase="REVOKE_W"
            atomic_json(home/"agent-access.json",{"version":1,"grants":[]})
            (stage/"W.credential").unlink(missing_ok=True)
            require(not list(stage.glob("*.credential"))
                    and json.loads((home/"agent-access.json").read_text(encoding="utf-8"))=={"version":1,"grants":[]})
        state.update(phase="WAIT_C_MANUAL_READY",w_revoked=True,report_state="QUEUED",
                     report_pin=REPORT_PIN,report_doc=REPORT_DOC,report_receipt=False,listener=False)
        atomic_json(stage/"pilot-state.json",state)
        print(json.dumps(dict(result="W_REPORT_AND_RELEASE_VERIFIED",event_id="p01-report",
             queue_state="QUEUED",task_state="DELIVERED",worker_state="IDLE",
             release_correlation_id="p01-turn1",report_commit=REPORT_DOC,event_commit=REPORT_PIN,
             receipt_pid=receipt["pid"],w_revoked=True,active_grants=0,credentials_remaining=0,
             paused=True,report_receipt="NOT_RUN",phase=state["phase"])))
        return 0
    except Exception as exc:
        print(json.dumps(dict(result="FAIL_OR_BLOCKED",phase=phase,error_class=type(exc).__name__)))
        return 2

if __name__=="__main__":
    raise SystemExit(main())
