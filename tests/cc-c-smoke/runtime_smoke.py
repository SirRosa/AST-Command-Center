"""DEC-007 disposable Windows ReMCP smoke. Execute only after separate authorization.

No actual chat, no real GitHub fetch, no browser/dispatcher/monitor or live route.
The subprocess uses the genuine agent_control CLI, with a narrowly scoped local
Git fixture origin assertion and injected read-only fixture generation resolver.
"""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlencode

REPO = "Fixture/CC-Smoke"
PROJECT = "CC-SMOKE"
OTHER = "CC-SMOKE-OTHER"
HEX = re.compile(r"[0-9a-f]{40}")
STEPS = []
STAGE = "PREFLIGHT"

# No user credentials/configuration or network Git protocols for fixture Git.
def git_env():
    env = {k:v for k,v in os.environ.items()
           if not k.upper().startswith(("GIT_", "GH_", "GITHUB_", "PYTHON"))}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="file",
               GIT_OPTIONAL_LOCKS="0", PYTHONDONTWRITEBYTECODE="1")
    return env


def need(ok):
    if not ok:
        raise RuntimeError("SMOKE_ASSERTION")


def git(path,*args):
    p=subprocess.run(["git","-C",str(path),*args],env=git_env(),
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30,check=True)
    return p.stdout.decode("utf-8").strip()


def mark(label):
    global STAGE
    STEPS.append(label)
    STAGE=label


def atomic_policy(home, grants):
    temp=home/("policy-"+secrets.token_hex(8)+".tmp")
    with temp.open("x",encoding="utf-8") as f:
        json.dump({"version":1,"grants":grants},f)
    os.replace(temp,home/"agent-access.json")


def write_fixture_event(repo, doc, name, sender, recipient, correlation, kind, release=None):
    e=dict(schema_version=2,event_id=name,project_id=PROJECT,sender=sender,
           recipient=recipient,type=kind,task_id="T",correlation_id=correlation,
           created_at="2026-12-01T00:00:00Z",release_turn=release is not None,
           release_correlation_id=release,requires_user=False,
           document=dict(repository=REPO,commit=doc,path="docs/task.md"))
    rel="events/"+name+".json"
    (repo/rel).write_text(json.dumps(e),encoding="utf-8")
    git(repo,"add",rel)
    git(repo,"commit","-m",name)
    args=["send","--recipient",recipient,"--event-id",name,"--correlation-id",correlation,
          "--repository",REPO,"--commit",git(repo,"rev-parse","HEAD"),"--path",rel]
    if release:
        args += ["--release-correlation-id",release]
    return args


# This code runs in a separate Python process. Only remote identity lookup for
# the single disposable local checkout is substituted. Fetch, ancestry, blob,
# document verification, CLI auth, SQLite, validation and dedup are real.
CHILD = r"""
import sys
from pathlib import Path
code,root,run_id,port,mode,*args=sys.argv[1:]
root=Path(root).resolve()
home=root/"operator"
checkout=root/"source"
origin=root/"origin"
if not (root.name.startswith("cc-dec007-smoke-"+run_id+"-")
        and (root/"cc-smoke.marker").read_text(encoding="ascii")=="DEC-007-FIXTURE:"+run_id
        and home.is_dir() and checkout.is_dir() and origin.is_dir()):
    raise SystemExit(2)
sys.path.insert(0,code)
import command_center as cc
import agent_control as ac
from cc_requests import route_digest
from unittest.mock import patch
actual=cc.git
def fixture_git(path,*argv):
    if Path(path).resolve()!=checkout.resolve():
        raise ValueError("outside fixture checkout")
    if argv==("remote","get-url","origin"):
        observed=actual(path,*argv)
        if Path(observed).resolve()!=origin.resolve():
            raise ValueError("unexpected fixture origin")
        return "https://github.com/Fixture/CC-Smoke.git"
    return actual(path,*argv)
def fixture_resolver(c,p,a,d):
    if not c.in_transaction or p!="CC-SMOKE" or a not in ("C","W"):
        return None
    expected=route_digest("http://127.0.0.1:"+port+"/fixture/"+a.lower())
    if d!=expected:
        return None
    row=c.execute("SELECT url FROM agents WHERE project=? AND id=?",(p,a)).fetchone()
    if row is None or route_digest(row["url"])!=expected:
        return None
    return "G-"+a
with patch.object(cc,"git",side_effect=fixture_git):
    raise SystemExit(ac.main(["--home",str(home),*args],
                             generation_resolver=fixture_resolver if mode=="fixture" else None))
"""


def run(code_root,root,run_id):
    global STAGE
    sys.path.insert(0,str(code_root))
    import command_center as cc
    import agent_control as ac
    from operator_panel import Operator, make_server, exclusive_home
    from cc_requests import route_digest
    from context_telemetry import Telemetry

    home=root/"operator"
    origin=root/"origin"
    origin.mkdir()
    git(origin,"init","-b","main")
    git(origin,"config","user.name","CC Smoke Fixture")
    git(origin,"config","user.email","fixture@example.invalid")
    git(origin,"config","commit.gpgsign","false")
    (origin/"docs").mkdir()
    (origin/"docs"/"task.md").write_text("Synthetic smoke task.",encoding="utf-8")
    git(origin,"add",".")
    git(origin,"commit","-m","fixture document")
    doc=git(origin,"rev-parse","HEAD")
    (origin/"events").mkdir()
    task=write_fixture_event(origin,doc,"task","C","W","turn1","TASK_ASSIGNED")
    git(root,"clone","--no-tags",str(origin),str(root/"source"))
    mark("LOCAL_GIT_FIXTURE")

    with exclusive_home(home):
        op=Operator(home,fixture=True)
        q=op.q
        op.config={"sources":[dict(project=PROJECT,repository=REPO,branch="main",
                      event_directory="events",checkout=str(root/"source"),
                      allowed_event_ids=["task","report"])],
                   "voice_files":{},"max_deliveries":2}
        op.save()
        # Real panel server bound only to loopback with OS-assigned ephemeral
        # port. Do not start its production main(), polling, monitor, or UI.
        with make_server(op,0) as server:
            port=server.server_port
            need(port not in (8765,8876))
            print(json.dumps({"phase":"FIXTURE_PORT","run_id":run_id,"port":port}),flush=True)
            routes={a:f"http://127.0.0.1:{port}/fixture/{a.lower()}" for a in ("C","W","X")}
            for p,a in ((PROJECT,"C"),(PROJECT,"W"),(OTHER,"X")):
                q.register(p,a,routes[a],fixture=True)
            t=Telemetry(home/ac.DB)
            for p,a,role in ((PROJECT,"C","coordinator"),(PROJECT,"W","worker"),(OTHER,"X","worker")):
                t.register_generation(p,a,"G-"+a,role=role,model="fixture",
                                      mode="fixture",work_kind="smoke")
            credential_files={}
            grants=[]
            tokens=[]
            for p,a,role in ((PROJECT,"C","coordinator"),(PROJECT,"W","worker"),(OTHER,"X","worker")):
                token=secrets.token_urlsafe(32)
                tokens.append(token)
                path=root/(a+".credential")
                with path.open("x",encoding="ascii") as f: f.write(token)
                credential_files[a]=path
                grants.append(dict(project=p,agent=a,role=role,
                    token_sha256=hashlib.sha256(token.encode("ascii")).hexdigest(),
                    route_sha256=route_digest(routes[a]),expires_at=int(time.time())+600,
                    actions=["status","send","telemetry-report","telemetry-checkpoint",
                             "telemetry-status","telemetry-history"],
                    recipients=["W"] if a=="C" else ["C"] if a=="W" else [],
                    event_types=["TASK_ASSIGNED"] if a=="C" else ["REPORT_READY"]))
            atomic_policy(home,grants)
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            mark("FIXTURE_PROVISIONED")

            def cli(actor,args,expected,*,mode="fixture"):
                with credential_files[actor].open("rb") as secret:
                    proc=subprocess.run([sys.executable,"-I","-B","-c",CHILD,
                       str(code_root),str(root),run_id,str(port),mode,*args],
                       stdin=secret,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                       env=git_env(),timeout=60)
                # Raw stdout/stderr are never displayed or persisted, even on failure.
                need(proc.returncode==(2 if expected=="REJECTED" else 0))
                need(len(proc.stdout)<=262144 and not proc.stderr.strip())
                obj=json.loads(proc.stdout.decode("utf-8"))
                need(isinstance(obj,dict) and obj.get("result")==expected)
                for private in [*tokens,*routes.values(),str(root),*(g["token_sha256"] for g in grants),
                                *(g["route_sha256"] for g in grants),op.csrf]:
                    need(private not in proc.stdout.decode("utf-8"))
                return obj

            def request(method,fields=None):
                connection=http.client.HTTPConnection("127.0.0.1",port,timeout=10)
                try:
                    headers={}
                    body=None
                    if fields is not None:
                        headers={"Origin":f"http://127.0.0.1:{port}",
                                 "Content-Type":"application/x-www-form-urlencoded"}
                        body=urlencode({"csrf":op.csrf,**fields})
                    connection.request(method,"/",body,headers)
                    response=connection.getresponse()
                    response.read() # synthetic panel HTML, never log it
                    need(response.status==200)
                finally:
                    connection.close()

            def state(id):
                with q.db() as c:
                    row=c.execute("SELECT state FROM events WHERE id=?",(id,)).fetchone()
                    return row[0] if row else None

            def manual_fixture_ack(event):
                # Synthetic manual receipt, not proof of actual message delivery.
                request("POST",dict(action="claim",ready="yes",event=event))
                need(state(event)=="DISPATCHING")
                with q.db() as c:
                    row=c.execute("SELECT lease FROM events WHERE id=?",(event,)).fetchone()
                    lease=row["lease"]
                request("POST",dict(action="finish",checked="yes",event=event,lease=lease,outcome="SENT"))
                need(state(event)=="DELIVERED")

            try:
                STAGE="SCOPED_STATUS"
                request("GET")
                c=cli("C",["status"],"FOUND")
                w=cli("W",["status"],"FOUND")
                need(c["mode"]==w["mode"]=="MANUAL_ONLY" and w["readiness"]=="UNKNOWN")
                need(c["global_paused"] and w["global_paused"])
                need({a["agent_id"] for a in c["agents"]}=={"C","W"})
                need([a["agent_id"] for a in w["agents"]]==["W"])
                mark("SCOPED_STATUS")

                STAGE="UNADOPTED_GENERATION"
                # An actual default lifecycle resolver has no adopted route in
                # this isolated DB. Even though telemetry G-W exists, deny.
                cli("W",["telemetry-status"],"REJECTED",mode="default")
                cli("X",["telemetry-status"],"REJECTED")
                mark("UNADOPTED_GENERATION_DENIED")

                STAGE="MANUAL_QUEUE"
                need(cli("C",task,"ACCEPTED")["queue_state"]=="QUEUED")
                need(cli("C",task,"DUPLICATE")["queue_state"]=="QUEUED")
                need(q.claim(fixture=True) is None)
                request("POST",dict(action="pause",value="0"))
                manual_fixture_ack("task")
                need(cli("W",["status"],"FOUND")["agents"][0]["queue_state"]=="WORKING")
                report=write_fixture_event(origin,doc,"report","W","C","report1","REPORT_READY","turn1")
                # This same existing queue records the release, no chat involved.
                need(cli("W",report,"ACCEPTED")["queue_state"]=="QUEUED")
                need(cli("W",["status"],"FOUND")["agents"][0]["queue_state"]=="IDLE")
                manual_fixture_ack("report")
                request("POST",dict(action="pause",value="1"))
                mark("MANUAL_QUEUE_FIXTURE")

                STAGE="TELEMETRY"
                report_args=["telemetry-report","--sequence","1","--metric","tool_calls=2:PARTIAL"]
                cp=["telemetry-checkpoint","--sequence","2","--reason","TIME_CHECKPOINT",
                    "--metric","tool_calls=3:PARTIAL","--metric","assistant_messages=UNKNOWN"]
                need(cli("W",report_args,"ACCEPTED")["source"]=="AGENT_REPORT")
                cli("W",cp,"ACCEPTED")
                cli("W",cp,"DUPLICATE")
                snap=cli("C",["telemetry-status","--agent","W"],"FOUND")
                need(snap["generation_id"]=="G-W" and snap["context_usage"]=="UNKNOWN")
                need(snap["metrics"]["tool_calls"]["sources"]["AGENT_REPORT"]["value"]==3)
                need(snap["metrics"]["assistant_messages"]["state"]=="UNKNOWN")
                hist=cli("W",["telemetry-history"],"FOUND")
                need(len(hist["items"])==1 and hist["items"][0]["assessor"]=="AGENT")
                mark("TELEMETRY_FIXTURE")

                STAGE="DENIALS"
                cli("W",["telemetry-status","--agent","C"],"REJECTED")
                cli("C",["telemetry-status","--agent","X"],"REJECTED")
                cli("W",["telemetry-report","--sequence","3","--metric","context_usage=50:FULL_GENERATION"],"REJECTED")
                cli("W",["telemetry-report","--sequence","3","--generation","G-C"],"REJECTED")
                # Explicit test-only mutation in this unique disposable DB.
                # Not a real lifecycle cutover, never change actual route.
                with q.db() as c:
                    c.execute("UPDATE agents SET url=? WHERE project=? AND id='W'",
                              (f"http://127.0.0.1:{port}/fixture/w-stale",PROJECT))
                cli("W",["status"],"REJECTED")
                cli("W",["telemetry-status"],"REJECTED")
                cli("W",["telemetry-report","--sequence","3","--metric","tool_calls=4:PARTIAL"],"REJECTED")
                atomic_policy(home,[g for g in grants if g["agent"]!="C"])
                cli("C",["status"],"REJECTED")
                need(t.snapshot(PROJECT,"W","G-W")["metrics"]["tool_calls"]["sources"]["AGENT_REPORT"]["value"]==3)
                need(q.state()["paused"] and not q.state()["resource_locks"])
                need(state("task")==state("report")=="DELIVERED")
                need(len(q.state()["events"])==2)
                mark("SCOPE_STALE_ROUTE_REVOCATION_DENIED")
            finally:
                # Best effort each cleanup action even if another fails.
                try:
                    q.pause(True)
                    atomic_policy(home,[])
                finally:
                    try:
                        server.shutdown()
                        thread.join(timeout=10)
                        need(not thread.is_alive())
                    finally:
                        for path in credential_files.values():
                            path.unlink(missing_ok=True)
        need(server.socket.fileno()==-1)
        mark("REVOKED_STOPPED_CREDENTIALS_REMOVED")


def main():
    global STAGE
    parser=argparse.ArgumentParser()
    parser.add_argument("--code-root",required=True,type=Path)
    parser.add_argument("--expected-commit",required=True)
    parser.add_argument("--authorize-fixture-run",action="store_true")
    args=parser.parse_args()
    run_id=secrets.token_hex(8)
    try:
        need(os.name=="nt" and args.authorize_fixture_run)
        need(sys.version_info[:2]==(3,11))
        code_root=args.code_root.resolve(strict=True)
        need(HEX.fullmatch(args.expected_commit) is not None)
        need(Path(git(code_root,"rev-parse","--show-toplevel")).resolve()==code_root)
        need(git(code_root,"rev-parse","HEAD")==args.expected_commit)
        need(not git(code_root,"status","--porcelain","--untracked-files=all"))
        required=("agent_control.py","telemetry_reporting.py","context_telemetry.py",
                  "chat_lifecycle.py","command_center.py","operator_panel.py","cc_requests.py")
        need(all((code_root/p).is_file() for p in required))
        need(set(git(code_root,"ls-files","--",*required).splitlines())==set(required))
        mark("PINNED_CLEAN_WINDOWS_CHECKOUT")
        # A nonsecret recovery handle, emitted before allocation, lets the
        # operator identify only this run's temp directory after interruption.
        print(json.dumps({"phase":"START","run_id":run_id,"pid":os.getpid()}),flush=True)
        with tempfile.TemporaryDirectory(prefix="cc-dec007-smoke-"+run_id+"-") as directory:
            root=Path(directory).resolve()
            (root/"cc-smoke.marker").write_text("DEC-007-FIXTURE:"+run_id,encoding="ascii")
            os.environ["LOCALAPPDATA"]=str(root/"localappdata")
            run(code_root,root,run_id)
        need(not root.exists())
        mark("TEMP_ROOT_REMOVED")
        print(json.dumps(dict(result="PASS_SCOPED_FIXTURE",run_id=run_id,tested_sha=args.expected_commit,
             checks=STEPS,real_readiness="UNKNOWN",real_transport="NOT_RUN",
             real_calibration="NOT_RUN",cleanup="PASS"),sort_keys=True))
        return 0
    except Exception as exc:
        # Fixed stage and exception class only; do not dump secrets, paths,
        # command lines, traceback, panel HTML or child output.
        print(json.dumps(dict(result="FAIL_OR_BLOCKED",run_id=run_id,stage=STAGE,checks=STEPS,
                              error_class=type(exc).__name__,cleanup="VERIFY_REQUIRED",
                              real_transport="NOT_RUN"),sort_keys=True))
        return 2


if __name__=="__main__":
    raise SystemExit(main())
