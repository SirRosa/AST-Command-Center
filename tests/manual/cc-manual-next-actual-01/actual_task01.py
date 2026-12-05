"""DEC-014 one actual assignment CLI proof; no earlier acceptance replay."""
import argparse
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import json

# Only reuse owned-process verification utilities, not the earlier test.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"cc-operator-pinned-start-01"))
from pinned_start01 import snapshot, digest, source_snapshot, check, git, listeners, lock_available, request, shutdown_form

PIN="62f91663ba8240ab1d9a3234d88983f5fa19c31c"
EVENT="CC-MANUAL-NEXT-ACTUAL-01"
LINK="https://github.com/SirRosa/AST-Command-Center/blob/5b54f3e697ae61b36fbf15c911e1c7ef17838c84/tasks/"+EVENT+".md"


def emit(event,**fields):
    print(json.dumps({"actual_task01":event,**fields},sort_keys=True),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--candidate",type=Path,required=True)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--tested-sha",required=True)
    a=parser.parse_args()
    check(os.name=="nt" and sys.version_info[:2]==(3,11),"Windows Python 3.11 required")
    root=a.candidate.resolve(strict=True)
    source=a.source.resolve(strict=True)
    check(root!=source and root not in source.parents and source not in root.parents,
          "source not separate")
    check(git(root,"rev-parse","HEAD")==a.tested_sha,"candidate pin mismatch")
    check(not git(root,"status","--porcelain","--untracked-files=all","--ignored"),"candidate not clean")
    check(git(source,"rev-parse","HEAD")==PIN,"source pin mismatch")
    check(not git(source,"status","--porcelain","--untracked-files=all"),"source not clean")
    original=source_snapshot(source)
    emit("PREFLIGHT",candidate=a.tested_sha,source_pin=PIN,source_digest=original)
    with tempfile.TemporaryDirectory(prefix="cc-report-read-01-") as work:
        home=Path(work).resolve()/"home"
        cmd=[sys.executable,"-E","-s","-B","-u",str(root/"operator_panel.py"),
             "--home",str(home),"--port","0","--actual-task-checkout",str(source),
             "--actual-task-pin"]
        # One negative admission check; the process must exit before home,
        # lock, import or listener creation. Not a second panel start.
        rejected=subprocess.run(cmd+["0"*40],cwd=root,capture_output=True,timeout=15)
        combined=rejected.stdout+rejected.stderr
        check(rejected.returncode!=0 and b"Actual task requires exact pin" in combined
              and b"ACTUAL_TASK_IMPORTED" not in combined and b"PAUSED" not in combined
              and not home.exists(),"wrong pin not rejected before effects")
        check(source_snapshot(source)==original,"negative changed source")
        emit("WRONG_PIN_REJECTED",exit_code=rejected.returncode,home_created=False,
             confirmed=False,listener_started=False)
        proc=subprocess.Popen(cmd+[PIN],cwd=root,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        emit("START",pid=proc.pid,home_fresh=True,port_argument=0)
        lines=queue.Queue()

        def drain():
            for line in proc.stdout:
                lines.put(line.decode("utf-8",errors="replace").strip())
            lines.put(None)

        thread=threading.Thread(target=drain,daemon=True)
        thread.start()
        success=False
        try:
            first=lines.get(timeout=60)
            check(first=="ACTUAL_TASK_IMPORTED "+PIN,"missing actual task import before readiness")
            second=lines.get(timeout=20)
            match=re.search(r"PAUSED.*http://127\.0\.0\.1:(\d+)/",second or "")
            check(match is not None,"missing CLI readiness")
            port=int(match.group(1))
            owned=[(f"127.0.0.1:{port}",proc.pid)]
            check(port not in (0,8765,8876) and proc.poll() is None
                  and listeners(port)==owned,"listener ownership mismatch")
            lock=home/"operator.lock"
            db=home/"operator-queue.sqlite3"
            check(lock.is_file() and db.is_file() and not (home/"operator.json").exists()
                  and not lock_available(lock),"isolation failed")
            before=snapshot(db)
            check(dict(before["settings"]).get("paused")=="1"
                  and all(not before[name] for name in ("agents","events","log","cc_turn_reservations",
                                                        "resource_locks","resource_requirements","notices")),
                  "unexpected own Queue")
            status,page=request(port,"GET")
            check(status==200 and "Globalnie: PAUSED" in page and "Runtime: MANUAL_ONLY" in page,
                  "not ready manual-only")
            check(page.count('id="actual-task-preview"')==1 and 'id="closed-coop-report"' not in page
                  and 'id="recipient-preview"' not in page,"unexpected projection")
            section=page.split('<section id="actual-task-preview">',1)[1].split("</section>",1)[0]
            for value in ("<strong>PRZYDZIELONE</strong>","TASK_ASSIGNED v2",
                          "Projekt: CC","Nadawca: CC-4","Odbiorca logiczny: CC-A6",
                          "Zdarzenie: "+EVENT,"Zadanie: "+EVENT,"Korelacja: "+EVENT+"-T1",
                          'href="'+LINK+'"',"READY: <strong>BRAK POTWIERDZENIA</strong>",
                          "ODEBRANE: <strong>BRAK POTWIERDZENIA</strong>",
                          "GOTOWE: <strong>BRAK POTWIERDZENIA</strong>"):
                check(value in section,"missing actual assignment field")
            check("ready=false" not in section and "chatgpt.com/c/" not in page
                  and "SENT" not in section and "<form" not in section
                  and "<button" not in section,"false status or effect control")
            check(re.findall(r'name="action" value="([^"]+)"',page)==["shutdown"],
                  "mutating forms visible")
            form=shutdown_form(page)
            after=snapshot(db)
            check(after==before and not (home/"operator.json").exists()
                  and source_snapshot(source)==original,"read changed state")
            emit("HTTP_PROJECTED",status=200,imports=1,sections=1,recipient="CC-A6",
                 sender="CC-4",event_id=EVENT,correlation=EVENT+"-T1",document_link=LINK,
                 assigned="PRZYDZIELONE",ready="BRAK POTWIERDZENIA",
                 receipt="BRAK POTWIERDZENIA",terminal="BRAK POTWIERDZENIA",
                 queue_before=digest(before),queue_after=digest(after),
                 config_absent=True,source_unchanged=True,actions=["shutdown"])
            check(proc.poll() is None and listeners(port)==owned,"ownership lost")
            status,reply=request(port,"POST",form)
            check(status==200 and "Zatrzymywanie panelu." in reply,"shutdown refused")
            code=proc.wait(timeout=20)
            thread.join(timeout=3)
            check(code==0 and not thread.is_alive(),"unclean exit")
            rest=[]
            while not lines.empty():
                rest.append(lines.get_nowait())
            check(rest==[None],"unexpected extra child output")
            check(not listeners(port) and lock_available(lock),"listener/lock not released")
            final=snapshot(db)
            check(final==before and not (home/"operator.json").exists()
                  and source_snapshot(source)==original,"state changed after shutdown")
            emit("RELEASED",exit_code=code,listener_released=True,lock_reacquired=True,
                 queue_final=digest(final),source_final=original,config_absent=True)
            success=True
        finally:
            if proc.poll() is None:
                emit("STOP",reason="own child cleanup only")
                proc.terminate()
                proc.wait(timeout=10)
            proc.stdout.close()
        check(success,"cycle not completed")
    emit("PASS",verdict="ACTUAL_TASK_READONLY_PASS_SCOPED",starts=1,imports=1,
         wrong_pin_rejected=1,get=1,shutdown=1,temp_cleaned=True)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        emit("FAIL",error_type=type(exc).__name__,reason=str(exc) if isinstance(exc,RuntimeError) else "scoped failure")
        sys.exit(1)
