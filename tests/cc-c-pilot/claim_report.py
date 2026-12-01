"""P01: claim exactly one report after explicit operator confirmation C ready. Never send."""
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
REPORT_PIN="6f878222787cf00402989144f5cdec342fd304e1"
REPORT_DOC="466b9f74464adfc362afe89ca94a947178146c77"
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
    parser.add_argument("--operator-c-ready",action="store_true")
    args=parser.parse_args()
    q=None
    phase="PREFLIGHT"
    try:
        require(args.operator_c_ready and os.name=="nt" and sys.version_info[:2]==(3,11))
        stage=Path(__file__).resolve().parent
        require(stage.name=="cc-dec009-p01" and
                (stage/"cc-dec009.marker").read_text(encoding="ascii")==MARKER)
        home=stage/"operator"
        require((home/"operator-queue.sqlite3").is_file())
        state=json.loads((stage/"pilot-state.json").read_text(encoding="utf-8"))
        require(state["phase"]=="WAIT_C_MANUAL_READY" and state["code"]==BASE
                and state["source_pin"]==PIN and state["project"]==PROJECT
                and state["c_revoked"] is True and state["w_revoked"] is True
                and state["manual_receipt"] is True and state["report_receipt"] is False
                and state["report_pin"]==REPORT_PIN and state["report_doc"]==REPORT_DOC)
        require(json.loads((home/"agent-access.json").read_text(encoding="utf-8"))=={"version":1,"grants":[]}
                and not list(stage.glob("*.credential")))
        code=stage/"checkout"
        require(git(code,"rev-parse","HEAD")==BASE and not git(code,"status","--porcelain","--untracked-files=all"))
        source=stage/"source"
        require(git(source,"rev-parse","refs/remotes/origin/cc-pilot-dec009-p01")==REPORT_PIN)
        task=json.loads(git(source,"show",PIN+":tests/cc-c-pilot/p01/events/p01-task.json"))
        report=json.loads(git(source,"show",REPORT_PIN+":tests/cc-c-pilot/p01/events/p01-report.json"))
        require(report["document"]["commit"]==REPORT_DOC and report["event_id"]=="p01-report"
                and report["recipient"]=="C" and report["sender"]=="W"
                and report["correlation_id"]=="p01-report1" and report["release_correlation_id"]=="p01-turn1"
                and report["type"]=="REPORT_READY" and report["release_turn"] is True)
        os.environ["LOCALAPPDATA"]=str(stage/"localappdata")
        sys.path.insert(0,str(code))
        from command_center import Queue, CHAT, prompt
        q=Queue(home/"operator-queue.sqlite3")
        with q.db() as c:
            require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1")
            rows=c.execute("SELECT id,project,recipient,state,lease,body FROM events ORDER BY seq").fetchall()
            require(len(rows)==2)
            for row,event,delivery in zip(rows,(task,report),("DELIVERED","QUEUED")):
                require(row["id"]==event["event_id"] and row["project"]==PROJECT
                        and row["recipient"]==event["recipient"] and row["state"]==delivery
                        and row["lease"] is None and json.loads(row["body"])==event)
            routes=c.execute("SELECT id,url,state,correlation FROM agents WHERE project=? ORDER BY id",(PROJECT,)).fetchall()
            require(len(routes)==2 and [tuple(a)[0] for a in routes]==["C","W"]
                    and all(a["state"]=="IDLE" and a["correlation"] is None and CHAT.fullmatch(a["url"]) for a in routes))
            require(not c.execute("SELECT 1 FROM resource_locks").fetchone())
            url=routes[0]["url"]
        phase="MANUAL_CLAIM"
        q.pause(False)
        try:
            job=q.claim(fixture=False,available={url},max_deliveries=2,event_id="p01-report")
        finally:
            q.pause(True)
        require(job and job["event_id"]=="p01-report" and job["project"]==PROJECT
                and job["url"]==url and job["prompt"]==prompt(report) and not job.get("local_resume"))
        with q.db() as c:
            row=c.execute("SELECT state,lease FROM events WHERE id='p01-report'").fetchone()
            require(row["state"]=="DISPATCHING" and row["lease"]==job["lease"])
            agent=c.execute("SELECT state,correlation FROM agents WHERE project=? AND id='C'",(PROJECT,)).fetchone()
            require(tuple(agent)==("DISPATCHING","p01-report1"))
            require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1")
        state.update(phase="WAIT_C_MANUAL_RECEIPT",report_state="DISPATCHING",
                     operator_c_ready=True,report_claim_at=int(time.time()),report_receipt=False,listener=False)
        tmp=stage/"pilot-state.json.next"
        with tmp.open("x",encoding="utf-8") as f: json.dump(state,f,sort_keys=True)
        os.replace(tmp,stage/"pilot-state.json")
        print(json.dumps({"result":"REPORT_RESERVED_FOR_MANUAL_RELAY","event_id":"p01-report",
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
