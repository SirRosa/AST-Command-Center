"""One bounded real two-role cycle over GitHub + official Codex exec.

Run only from the isolated CC-A clone. Host git (not the model) publishes
validated, synthetic reports. No private session IDs or raw traces in Git.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

from transports.codex_exec import Blocked, Uncertain, auth, binary, overrides, quota, run_turn

BRANCH="work/cc-a-transport"
REPO="SirRosa/AST-Command-Center"
ROOT=Path("transports/evidence/cc-a-codex-01")
PROJECT="CC-A-CODEX-01"

def git(root, *args):
    env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never")
    p=subprocess.run(["git",*args],cwd=root,env=env,capture_output=True,
                     encoding="utf-8",timeout=30)
    if p.returncode:
        raise Blocked("git operation failed: "+args[0])
    return p.stdout.strip()

def verify(root):
    if git(root,"branch","--show-current")!=BRANCH:
        raise Blocked("wrong branch")
    if git(root,"remote","get-url","origin") not in (
        "https://github.com/"+REPO+".git","https://github.com/"+REPO):
        raise Blocked("wrong remote")
    if git(root,"status","--porcelain"):
        raise Blocked("dirty isolated checkout")
    head=git(root,"rev-parse","HEAD")
    if git(root,"ls-remote","--heads","origin","refs/heads/"+BRANCH).split()[0]!=head:
        raise Blocked("remote head differs")
    if (root/ROOT).exists():
        raise Blocked("bounded run already exists; reconcile instead of retrying")

def publish(root, path, body):
    path=ROOT/path
    full=root/path
    full.parent.mkdir(parents=True,exist_ok=True)
    with full.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(body,f,ensure_ascii=True,indent=2,sort_keys=True)
        f.write("\n")
    git(root,"add","--",path.as_posix())
    git(root,"commit","-m","CC-A proof: "+path.name,"--",path.as_posix())
    head=git(root,"rev-parse","HEAD")
    git(root,"push","origin","HEAD:refs/heads/"+BRANCH)
    if git(root,"ls-remote","--heads","origin","refs/heads/"+BRANCH).split()[0]!=head:
        raise Uncertain("GitHub head not confirmed")
    print("PUBLISHED",path.as_posix(),head,flush=True)
    return head

def read_commit(root, path, sha):
    # The SHA was checked against GitHub immediately after publication.
    return json.loads(git(root,"show",sha+":"+(ROOT/path).as_posix()))

def event(run, name, sender, recipient, kind, correlation, release, doc, sha):
    return {"schema_version":2,"event_id":run+"-"+name,"project_id":PROJECT,
            "sender":sender,"recipient":recipient,"type":kind,"task_id":run,
            "correlation_id":correlation,"release_turn":release is not None,
            "release_correlation_id":release,"created_at":datetime.now(timezone.utc).isoformat(),
            "requires_user":False,"document":{"repository":REPO,"commit":sha,
            "path":(ROOT/doc).as_posix()}}

def parse_message(message, expected, result_key):
    try: obj=json.loads(message)
    except ValueError: raise Uncertain("agent did not return strict JSON") from None
    if not isinstance(obj,dict) or set(obj)!=set(expected)|{result_key}:
        raise Uncertain("unexpected report schema")
    for key,value in expected.items():
        if type(obj[key]) is not type(value) or obj[key]!=value:
            raise Uncertain("unexpected report correlation or release")
    if result_key=="answer":
        if type(obj[result_key]) is not int or not -1000<=obj[result_key]<=1000:
            raise Uncertain("invalid answer")
    elif type(obj[result_key]) is not bool:
        raise Uncertain("invalid acceptance")
    return obj

def cycle(root, workspace, exe, runner=run_turn):
    verify(root)
    auth(exe,workspace)
    print("PREFLIGHT",quota(exe,workspace,overrides()),flush=True)
    run="cc-a-"+uuid.uuid4().hex
    worker_corr=run+"-worker"
    conductor_corr=run+"-conductor"
    task={"run_id":run,"correlation_id":worker_corr,"question":"Compute 6 times 9."}
    sha=publish(root,Path("task.json"),task)
    publish(root,Path("events/task.json"),event(run,"task","C","W","TASK_ASSIGNED",
            worker_corr,None,Path("task.json"),sha))
    actual=read_commit(root,Path("task.json"),sha)
    expected={"run_id":run,"release_correlation_id":worker_corr,"release_turn":True}
    prompt=("You are isolated logical worker W. No tools, no files, no network. "
            "Return only a JSON object with the given fields plus integer answer; "
            "no markdown. Compute the task below.\nTask: "+json.dumps(actual)+
            "\nFields: "+json.dumps(expected))
    w=runner(exe,workspace,prompt)
    report=parse_message(w["message"],expected,"answer")
    report_sha=publish(root,Path("report.json"),report)
    publish(root,Path("events/report.json"),event(run,"report","W","C","REPORT_READY",
            conductor_corr,worker_corr,Path("report.json"),report_sha))
    actual_report=read_commit(root,Path("report.json"),report_sha)
    expected_c={"run_id":run,"release_correlation_id":conductor_corr,"release_turn":True}
    prompt=("You are isolated logical conductor C. No tools, no files, no network. "
            "Verify the worker answer independently. Return only a JSON object "
            "with the given fields plus boolean accepted; no markdown.\nTask: "+
            json.dumps(actual)+"\nReport: "+json.dumps(actual_report)+
            "\nFields: "+json.dumps(expected_c))
    c=runner(exe,workspace,prompt)
    final=parse_message(c["message"],expected_c,"accepted")
    if w["thread"]==c["thread"] or report["answer"]!=54 or final["accepted"] is not True:
        raise Uncertain("independent result not confirmed")
    final["distinct_threads"]=True
    final_sha=publish(root,Path("final.json"),final)
    publish(root,Path("events/release.json"),event(run,"release","C","W","TURN_RELEASED",
            run+"-closed",conductor_corr,Path("final.json"),final_sha))
    if runner is run_turn:
        print("PASS_SCOPED: two ephemeral Codex threads, GitHub task/report/release",flush=True)
    else:
        print("FIXTURE PASS: mocked Codex roles; isolated Git task/report/release",flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe",required=True)
    parser.add_argument("--workspace",required=True,type=Path)
    parser.add_argument("--live",action="store_true",help="explicitly run two model turns")
    args=parser.parse_args()
    exe=binary(args.exe)
    workspace=args.workspace.resolve()
    if not workspace.is_dir() or any(workspace.iterdir()):
        raise Blocked("dedicated empty workspace required")
    if args.live:
        cycle(Path(__file__).resolve().parents[1],workspace,exe)
    else:
        auth(exe,workspace)
        print("PREFLIGHT",quota(exe,workspace,overrides()),flush=True)

if __name__=="__main__":
    try: main()
    except (Blocked,Uncertain) as e:
        print(type(e).__name__.upper()+": "+str(e),file=sys.stderr,flush=True)
        sys.exit(2)
    except (OSError,ValueError,subprocess.SubprocessError,IndexError):
        print("BLOCKED_OR_UNCERTAIN: local preflight or process failure; no retry",
              file=sys.stderr,flush=True)
        sys.exit(2)
