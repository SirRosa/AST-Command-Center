"""DEC-013 one actual Windows CLI launch; no old suite, no mock panel."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
from urllib.parse import parse_qs, urlencode

# Reuse only the ordinary owned-process / HTTP / lock primitives.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"cc-operator-release-01"))
from release01 import check, git, listeners, lock_available, request, shutdown_form

FINAL="5ed344bdf3a44296ae13bd0b88f8b533d763d813"
RESULT="https://github.com/SirRosa/AST-Command-Center/blob/12be181d1c0a925463608f2ce2268a480a6969fd/pilot/cc-coop-report-01/status/CC-E1/result.txt"


def emit(event,**fields):
    print(json.dumps({"pinned_start01":event,**fields},sort_keys=True),flush=True)


def snapshot(db):
    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True,timeout=10)) as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        tables=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {name:[list(r) for r in c.execute('SELECT * FROM "'+name+'" ORDER BY rowid')]
                for name in tables}


def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def source_snapshot(root):
    # No record contents leave the process. Include actual checkout bytes
    # (all tracked files) and the Git refs/config; no index or Git writes.
    def raw(*args):
        return subprocess.run(["git","--no-optional-locks","-C",str(root),*args],
                              capture_output=True,check=True,timeout=20).stdout
    names=raw("ls-files","-z").split(b"\0")
    tracked={name.decode("utf-8"):hashlib.sha256((root/name.decode("utf-8")).read_bytes()).hexdigest()
             for name in names if name}
    return digest({"head":git(root,"rev-parse","HEAD"),
                   "status":raw("status","--porcelain","--untracked-files=all").hex(),
                   "refs":raw("show-ref").hex(),
                   "config":hashlib.sha256((root/".git"/"config").read_bytes()).hexdigest(),
                   "tracked":tracked})


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--tested-sha",required=True)
    a=p.parse_args()
    check(os.name=="nt" and sys.version_info[:2]==(3,11),"Windows Python 3.11 required")
    root=a.candidate.resolve(strict=True)
    source=a.source.resolve(strict=True)
    check(root!=source and root not in source.parents and source not in root.parents,
          "source not separate")
    check(git(root,"rev-parse","HEAD")==a.tested_sha,"candidate pin mismatch")
    check(not git(root,"status","--porcelain","--untracked-files=all","--ignored"),"candidate not clean")
    check(git(source,"rev-parse","HEAD")==FINAL,"source pin mismatch")
    check(not git(source,"status","--porcelain","--untracked-files=all"),"source not clean")
    source_before=source_snapshot(source)
    emit("PREFLIGHT",candidate=a.tested_sha,source_pin=FINAL,source_digest=source_before,
         ordinary_cli=True,no_open=True,external_sources=0,voice=0)
    with tempfile.TemporaryDirectory(prefix="cc-report-read-01-") as work:
        home=Path(work).resolve()/"home"
        check(not home.exists(),"home not fresh")
        cmd=[sys.executable,"-E","-s","-B","-u",str(root/"operator_panel.py"),
             "--home",str(home),"--port","0","--closed-report-checkout",str(source),
             "--closed-report-pin",FINAL]
        proc=subprocess.Popen(cmd,cwd=root,stdin=subprocess.DEVNULL,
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
            imports=0
            first=lines.get(timeout=60)
            check(first=="PINNED_REPORT_IMPORTED "+FINAL,"missing successful import before readiness")
            imports+=1
            second=lines.get(timeout=20)
            match=re.search(r"PAUSED.*http://127\.0\.0\.1:(\d+)/",second or "")
            check(match is not None,"missing ordinary CLI readiness")
            port=int(match.group(1))
            check(0<port<65536 and port not in (8765,8876),"reserved/invalid port")
            owned=[(f"127.0.0.1:{port}",proc.pid)]
            check(proc.poll() is None and listeners(port)==owned,"listener ownership mismatch")
            lock=home/"operator.lock"
            db=home/"operator-queue.sqlite3"
            check(lock.is_file() and db.is_file() and not (home/"operator.json").exists(),
                  "unexpected own home")
            check(not lock_available(lock),"own lock not held")
            before=snapshot(db)
            check(before["settings"] and dict(before["settings"]).get("paused")=="1"
                  and all(not before[name] for name in ("agents","events","log","cc_turn_reservations",
                                                        "resource_locks","resource_requirements","notices")),
                  "unexpected initial Queue state")
            status,page=request(port,"GET")
            check(status==200 and "Globalnie: PAUSED" in page and "Runtime: MANUAL_ONLY" in page,
                  "not ready manual-only")
            check(page.count('id="closed-coop-report"')==1 and 'id="recipient-preview"' not in page,
                  "unexpected report sections")
            section=page.split('<section id="closed-coop-report">',1)[1].split("</section>",1)[0]
            for value in ("<strong>READY</strong>","<strong>ODEBRANE</strong>","<strong>GOTOWE</strong>",
                          "<strong>ready=false</strong>","CC-E1","COOP-E1-0312-P01",
                          "COOP-E1-0312-P01-T1",'href="'+RESULT+'"',"brak automatyzacji"):
                check(value in section,"missing safe projection field")
            check(all(x not in page for x in ("challenge_sha256","address_digest","binding-","chatgpt.com/c/"))
                  and "challenge" not in section,"unexpected private fields")
            check(re.findall(r'name="action" value="([^"]+)"',page)==["shutdown"],
                  "mutating forms visible")
            form=shutdown_form(page)
            emit("HTTP_PROJECTED",status=200,imports=imports,pin=FINAL,
                 statuses=["READY","ODEBRANE","GOTOWE"],ready=False,result_link=RESULT,
                 sections=1,private_fields=False,manual_only=True,paused=True,
                 actions=["shutdown"],own_listener=True,lock_held=True)
            # One authorized negative control with actual valid Host/Origin/CSRF.
            csrf=parse_qs(form)["csrf"][0]
            check(proc.poll() is None and listeners(port)==owned,"ownership lost before negative control")
            status,reply=request(port,"POST",urlencode({"csrf":csrf,"action":"source",
                "project":"fixture-probe","repo":"example/unused","branch":"main","directory":"events"}))
            check(status==403 and reply=="Pinned report is read-only.","mutation was not explicitly denied")
            after=snapshot(db)
            check(after==before and not (home/"operator.json").exists()
                  and not (home/"source-fixture-probe").exists(),"mutation effect")
            check(source_snapshot(source)==source_before,"source changed")
            emit("MUTATION_DENIED",status=status,action="source",queue_unchanged=True,
                 queue_before=digest(before),queue_after=digest(after),config_absent=True,
                 source_unchanged=True,source_digest=source_before)
            check(proc.poll() is None and listeners(port)==owned,"ownership lost before shutdown")
            status,reply=request(port,"POST",form)
            check(status==200 and "Zatrzymywanie panelu." in reply,"ordinary shutdown refused")
            code=proc.wait(timeout=20)
            check(code==0,"child exit not zero")
            thread.join(timeout=3)
            check(not thread.is_alive(),"child output still open")
            # No additional import marker or unanticipated output.
            rest=[]
            while not lines.empty():
                rest.append(lines.get_nowait())
            check(rest==[None],"unexpected extra child output")
            check(not listeners(port) and lock_available(lock),"listener/lock not released")
            final=snapshot(db)
            check(final==before and not (home/"operator.json").exists()
                  and source_snapshot(source)==source_before,"state changed after shutdown")
            emit("RELEASED",exit_code=code,listener_released=True,lock_reacquired=True,
                 queue_final=digest(final),source_final=source_before,config_absent=True,
                 imports=imports)
            success=True
        finally:
            if proc.poll() is None:
                emit("STOP",reason="own child cleanup only, no successful release")
                proc.terminate()
                proc.wait(timeout=10)
            proc.stdout.close()
        check(success,"cycle not completed")
    emit("PASS",verdict="PINNED_OPERATOR_START_WINDOWS_PASS_SCOPED",starts=1,
         imports=1,get=1,mutation_denied=1,shutdown=1,temp_cleaned=True)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        emit("FAIL",error_type=type(exc).__name__,reason=str(exc) if isinstance(exc,RuntimeError) else "scoped failure")
        sys.exit(1)
