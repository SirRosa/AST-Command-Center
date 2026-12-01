"""P01: record operator-attested final report receipt, verify terminal queue, never send."""
import argparse
import datetime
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
    parser.add_argument("--operator-c-received-and-verified",action="store_true")
    args=parser.parse_args()
    phase="PREFLIGHT"
    try:
        require(args.operator_c_received_and_verified and os.name=="nt" and sys.version_info[:2]==(3,11))
        stage=Path(__file__).resolve().parent
        require(stage.name=="cc-dec009-p01" and
                (stage/"cc-dec009.marker").read_text(encoding="ascii")==MARKER)
        home=stage/"operator"
        require((home/"operator-queue.sqlite3").is_file())
        state=json.loads((stage/"pilot-state.json").read_text(encoding="utf-8"))
        require(state["phase"]=="WAIT_C_MANUAL_RECEIPT" and state["code"]==BASE
                and state["source_pin"]==PIN and state["project"]==PROJECT
                and state["c_revoked"] is True and state["w_revoked"] is True
                and state["manual_receipt"] is True and state["report_receipt"] is False
                and state["operator_c_ready"] is True and state["report_state"]=="DISPATCHING"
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
                and report["correlation_id"]=="p01-report1" and report["release_correlation_id"]=="p01-turn1")
        require(git(source,"show",REPORT_DOC+":tests/cc-c-pilot/p01/report.md")=="# P01 report\n\nInputs: 12, 8, 21\nResult: 41")
        os.environ["LOCALAPPDATA"]=str(stage/"localappdata")
        sys.path.insert(0,str(code))
        from command_center import Queue, CHAT
        q=Queue(home/"operator-queue.sqlite3")
        phase="VERIFY_REPORT_RESERVATION"
        with q.db() as c:
            require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1")
            rows=c.execute("SELECT id,project,recipient,state,lease,body FROM events ORDER BY seq").fetchall()
            require(len(rows)==2)
            for row,event,delivery in zip(rows,(task,report),("DELIVERED","DISPATCHING")):
                require(row["id"]==event["event_id"] and row["project"]==PROJECT
                        and row["recipient"]==event["recipient"] and row["state"]==delivery
                        and json.loads(row["body"])==event)
            require(rows[0]["lease"] is None and rows[1]["lease"])
            lease=rows[1]["lease"]
            agents=[tuple(row) for row in c.execute("SELECT id,state,correlation FROM agents WHERE project=? ORDER BY id",(PROJECT,))]
            require(agents==[("C","DISPATCHING","p01-report1"),("W","IDLE",None)])
            require(not c.execute("SELECT 1 FROM resource_locks").fetchone())
        phase="RECORD_OPERATOR_ACK"
        ack={"event_id":"p01-report","correlation_id":"p01-report1",
             "operator_confirmed":True,"operator_attested_c_verification":"PASS",
             "evidence":"USER_MANUAL_ACK","at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat()}
        with (stage/"C-report-ack.json").open("x",encoding="utf-8") as f: json.dump(ack,f,sort_keys=True)
        q.finish("p01-report",lease,"SENT")
        phase="FINAL_VERIFY"
        with q.db() as c:
            require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1")
            rows=[tuple(row) for row in c.execute("SELECT id,state,lease FROM events ORDER BY seq")]
            require(rows==[("p01-task","DELIVERED",None),("p01-report","DELIVERED",None)])
            agents=[tuple(row) for row in c.execute("SELECT id,state,correlation FROM agents WHERE project=? ORDER BY id",(PROJECT,))]
            require(agents==[("C","WORKING","p01-report1"),("W","IDLE",None)])
            require(not c.execute("SELECT 1 FROM resource_locks").fetchone())
            sent=[row[0] for row in c.execute("SELECT event FROM log WHERE action='SENT' ORDER BY seq")]
            require(sent==["p01-task","p01-report"])
        require(json.loads((home/"agent-access.json").read_text(encoding="utf-8"))=={"version":1,"grants":[]}
                and not list(stage.glob("*.credential")))
        # No manufactured C release event; its final receipt is acknowledged,
        # but the legacy queue retains WORKING until a separate release arrives.
        state.update(phase="COMPLETE_PENDING_CLEANUP",report_state="DELIVERED",
                     report_receipt=True,c_verified="PASS_OPERATOR_ATTESTED",listener=False)
        tmp=stage/"pilot-state.json.next"
        with tmp.open("x",encoding="utf-8") as f: json.dump(state,f,sort_keys=True)
        os.replace(tmp,stage/"pilot-state.json")
        print(json.dumps({"result":"MANUAL_ROUNDTRIP_VERIFIED","task_state":"DELIVERED",
              "report_state":"DELIVERED","sent_receipts":2,"worker_state":"IDLE",
              "coordinator_state":"WORKING","coordinator_release":"NOT_REQUESTED",
              "report_receipt":"PASS_OPERATOR_ATTESTED","c_verification":"PASS_OPERATOR_ATTESTED",
              "active_grants":0,"credentials_remaining":0,"active_leases":0,"resource_locks":0,
              "paused":True,"listener_started":False,"phase":state["phase"]},sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps({"result":"FAIL_OR_BLOCKED","phase":phase,"error_class":type(exc).__name__}))
        return 2

if __name__=="__main__":
    raise SystemExit(main())
