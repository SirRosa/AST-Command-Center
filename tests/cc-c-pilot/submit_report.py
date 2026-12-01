"""P01 worker: submit exactly one pinned synthetic report through scoped CLI."""
import argparse
import re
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
    parser.add_argument("--commit",required=True)
    args=parser.parse_args()
    phase="PREFLIGHT"
    try:
        require(re.fullmatch(r"[a-f0-9]{40}",args.commit))
        stage,home,state,code=preflight()
        require(state["phase"]=="WAIT_W_REPORT" and state["manual_receipt"] is True
                and state["task_state"]=="DELIVERED" and time.time()<state["w_expires_at"])
        from command_center import fetch_source, read_source_event
        cfg=read(home/"operator.json")
        require(len(cfg["sources"])==1)
        src=cfg["sources"][0]
        require(src==dict(project=PROJECT,repository=REPO,branch=SOURCE,
                     event_directory=PREFIX+"/events",checkout=str(stage/"source"),
                     allowed_event_ids=["p01-task","p01-report"]))
        phase="VERIFY_REPORT_SOURCE"
        context=fetch_source(src)
        require(context[-1]==args.commit)
        path=PREFIX+"/events/p01-report.json"
        old=read_source_event(context,PREFIX+"/events/p01-task.json",PIN)
        require(old["document"]["commit"]==DOC)
        e=read_source_event(context,path,args.commit)
        require(e["schema_version"]==2 and e["project_id"]==PROJECT and e["sender"]=="W"
                and e["recipient"]=="C" and e["event_id"]=="p01-report" and e["task_id"]=="P01"
                and e["correlation_id"]=="p01-report1" and e["release_correlation_id"]=="p01-turn1"
                and e["type"]=="REPORT_READY" and e["release_turn"] is True and e["requires_user"] is False)
        report=e["document"]["commit"]
        report_path=PREFIX+"/report.md"
        source=stage/"source"
        require(e["document"]["path"]==report_path)
        require(set(git(source,"diff","--name-only",PIN,args.commit).splitlines())=={report_path,path})
        git(source,"merge-base","--is-ancestor",PIN,report)
        require(git(source,"rev-parse",report+":"+report_path)==git(source,"rev-parse",args.commit+":"+report_path))
        require(git(source,"show",report+":"+report_path)=="# P01 report\n\nInputs: 12, 8, 21\nResult: 41")
        phase="SCOPED_REPORT_SUBMISSION"
        def cli(argv):
            with (stage/"W.credential").open("rb") as secret:
                p=subprocess.run([sys.executable,"-B",str(code/"agent_control.py"),"--home",str(home),*argv],
                               stdin=secret,env=env(),capture_output=True,timeout=90)
            require(p.returncode==0 and not p.stderr.strip())
            return json.loads(p.stdout.decode("utf-8"))
        result=cli(["send","--recipient","C","--event-id","p01-report","--correlation-id","p01-report1",
                "--release-correlation-id","p01-turn1","--repository",REPO,"--commit",args.commit,"--path",path])
        require(result["result"] in ("ACCEPTED","DUPLICATE") and result["event_id"]=="p01-report"
                and result["queue_state"]=="QUEUED")
        status=cli(["status"])
        require(status["result"]=="FOUND" and status["agent_id"]=="W" and status["global_paused"]
                and status["readiness"]=="UNKNOWN" and len(status["agents"])==1
                and status["agents"][0]["queue_state"]=="IDLE"
                and {a["event_id"]:a["queue_state"] for a in status["events"]}=={"p01-task":"DELIVERED","p01-report":"QUEUED"})
        output=dict(result=result["result"],event_id="p01-report",queue_state="QUEUED",cli_exit=0,
                    event_commit=args.commit,document_commit=report,release_correlation_id="p01-turn1",
                    worker_state="IDLE",pid=os.getpid())
        receipt=stage/"W-admission.json"
        if not receipt.exists():
            with receipt.open("x",encoding="utf-8") as f: json.dump(output,f,sort_keys=True)
        print(json.dumps(output,sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps(dict(result="FAIL_OR_BLOCKED",phase=phase,error_class=type(exc).__name__)))
        return 2

if __name__=="__main__":
    raise SystemExit(main())
