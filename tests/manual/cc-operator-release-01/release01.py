"""One real ordinary Windows operator_panel.py start/controlled release.

Not VIS-01: no fixture Operator, mocks, replacement handler, or UI.
Only the child created by this command, a new TemporaryDirectory and
its own loopback listener may be accessed. No old installation.
"""
import argparse
from contextlib import closing
import http.client
import json
import msvcrt
import os
from pathlib import Path
import queue
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlencode

PIN = "fafc1390f594c2b446018a691f4a1de9372da1f1"
PANEL_BLOB = "7673fa55865b25b8cde253e94414ab77af6a0551"


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def evidence(event, **fields):
    print(json.dumps({"release01":event,**fields},sort_keys=True),flush=True)


def git(root,*args):
    return subprocess.run(["git","--no-optional-locks","-C",str(root),*args],
                          check=True,capture_output=True,text=True,timeout=15).stdout.strip()


def listeners(port):
    """Actual Windows TCP listener owner, only report our assigned port."""
    result=subprocess.run(["netstat","-ano","-p","tcp"],check=True,
                          capture_output=True,text=True,timeout=15)
    rows=[]
    for line in result.stdout.splitlines():
        p=line.split()
        if len(p)==5 and p[0]=="TCP" and p[3].upper()=="LISTENING" and p[1].rsplit(":",1)[-1]==str(port):
            rows.append((p[1],int(p[4])))
    return sorted(rows)


def lock_available(path):
    # Same OS byte-range lock as exclusive_home, no truncation/write/delete.
    with path.open("r+b") as f:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as exc:
            if exc.errno not in (13,36):
                raise
            return False
        msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        return True


def request(port,method,body=None):
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=8)
    try:
        headers={}
        if method=="POST":
            headers={"Origin":f"http://127.0.0.1:{port}",
                     "Content-Type":"application/x-www-form-urlencoded"}
        conn.request(method,"/",body=body,headers=headers)
        response=conn.getresponse()
        return response.status,response.read().decode("utf-8")
    finally:
        conn.close()


def shutdown_form(page):
    # Standard existing same-origin form, not a bypass or private API.
    forms=[f for f in re.findall(r'<form method="post" action="/">.*?</form>',page,re.S)
           if 'name="action" value="shutdown"' in f]
    check(len(forms)==1,"one ordinary shutdown form not available")
    form=forms[0]
    csrf=re.findall(r'name="csrf" value="([A-Za-z0-9_-]+)"',form)
    check(len(csrf)==1 and 'name="checked" value="yes" required' in form
          and "Zatrzymaj panel" in form and "disabled" not in form,
          "ordinary shutdown form unavailable")
    return urlencode({"csrf":csrf[0],"action":"shutdown","checked":"yes"})


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--checkout",type=Path,required=True)
    args=parser.parse_args()
    check(os.name=="nt" and sys.version_info[:2]==(3,11),"Windows Python 3.11 required")
    root=args.checkout.resolve(strict=True)
    panel=root/"operator_panel.py"
    check(Path(git(root,"rev-parse","--show-toplevel")).resolve()==root,"checkout root mismatch")
    check(git(root,"rev-parse","HEAD")==PIN,"candidate mismatch")
    check(not git(root,"status","--porcelain","--untracked-files=all","--ignored"),"checkout not pristine")
    check(git(root,"hash-object","--no-filters",str(panel))==PANEL_BLOB,"panel bytes mismatch")
    # Preflight the documented release path and absence of external config;
    # normal main catches KeyboardInterrupt but the actual selected path is
    # one ordinary confirmed shutdown POST on the newly owned instance.
    code=panel.read_text(encoding="utf-8")
    check('if f.get("action") == "shutdown":' in code and
          "operator.prepare_shutdown" in code and "self.server.shutdown()" in code and
          'else {"sources": [], "voice_files": {}}' in code,
          "ordinary shutdown/default config path not established")
    evidence("PREFLIGHT",candidate=PIN,panel_blob=PANEL_BLOB,checkout_clean=True,
             ordinary_entrypoint=True,shutdown="documented same-origin confirmed form",
             ownership="direct child Popen handle; Windows listener PID checked before HTTP",
             no_open=True,external_sources=0,voice=0)
    with tempfile.TemporaryDirectory(prefix="cc-operator-release-01-") as work:
        home=Path(work)/"home"
        check(not home.exists(),"home not fresh")
        # No shell wrapper, no --open, no default home, no fixture injection.
        command=[sys.executable,"-E","-s","-B","-u",str(panel),
                 "--home",str(home),"--port","0"]
        proc=subprocess.Popen(command,cwd=root,stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        evidence("START",pid=proc.pid,home_fresh=True,port_argument=0,
                 explicit_home=True,open_flag=False)
        lines=queue.Queue()

        def drain():
            for line in proc.stdout:
                lines.put(line.decode("utf-8",errors="replace").strip())
            lines.put(None)

        thread=threading.Thread(target=drain,daemon=True)
        thread.start()
        success=False
        try:
            line=lines.get(timeout=20)
            check(line is not None,"child exited before startup line")
            match=re.search(r"PAUSED.*http://127\.0\.0\.1:(\d+)/",line)
            check(match is not None,"unexpected startup line")
            port=int(match.group(1))
            check(0<port<65536 and port not in (8765,8876),"reserved/invalid port")
            check(proc.poll() is None,"child exited after startup")
            owned=[(f"127.0.0.1:{port}",proc.pid)]
            check(listeners(port)==owned,"listener is not exact owned loopback process")
            lock=home/"operator.lock"
            db=home/"operator-queue.sqlite3"
            check(lock.is_file() and db.is_file() and not (home/"operator.json").exists(),
                  "fresh default home not established")
            check(not lock_available(lock),"expected exclusive lock not held")
            evidence("OWNED",pid=proc.pid,port=port,bind="127.0.0.1",
                     lock_held=True,config_absent=True,own_db=True)
            status,page=request(port,"GET")
            check(status==200 and "Globalnie: PAUSED" in page and
                  "Runtime: MANUAL_ONLY" in page and "Brak zdarzeń." in page and
                  "Aktywna rezerwacja:" not in page and 'id="recipient-preview"' not in page,
                  "ordinary empty paused manual panel not ready")
            form=shutdown_form(page)
            evidence("HTTP_READY",status=status,paused=True,manual_only=True,
                     events_empty=True,active_reservation=False,shutdown_form=True,
                     fixture_preview=False)
            check(proc.poll() is None and listeners(port)==owned,
                  "ownership lost before shutdown")
            # Exactly one normal confirmed shutdown request to our own child.
            status,reply=request(port,"POST",form)
            check(status==200 and "Zatrzymywanie panelu." in reply,"shutdown not accepted")
            evidence("SHUTDOWN_ACCEPTED",status=status,method="ordinary confirmed form")
            exit_code=proc.wait(timeout=20)
            check(exit_code==0,"child did not exit cleanly")
            thread.join(timeout=3)
            check(not thread.is_alive(),"child output still open")
            check(not listeners(port),"own listener not released")
            check(lock_available(lock),"own home lock not released")
            check(not (home/"operator.json").exists(),"unexpected config created")
            # Read ONLY the owned new DB after closure, no production path.
            # sqlite3.Connection.__exit__ commits/rolls back but does not
            # close its file handle. Close before Windows temp cleanup.
            with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)) as conn:
                tables=("agents","events","resource_locks","cc_turn_reservations","notices")
                counts={name:conn.execute("SELECT COUNT(*) FROM "+name).fetchone()[0] for name in tables}
                paused=conn.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]
            check(all(n==0 for n in counts.values()) and paused=="1","unexpected queue state")
            evidence("RELEASED",pid=proc.pid,exit_code=exit_code,
                     listener_released=True,lock_reacquired=True,paused=True,
                     own_db_counts=counts,config_absent=True)
            success=True
        finally:
            # No retry or success from a forced exit. In a failed trial only
            # this directly owned child is cleaned up, never another process.
            if proc.poll() is None:
                evidence("STOP",reason="own child did not close normally; cleanup only")
                proc.terminate()
                proc.wait(timeout=10)
            proc.stdout.close()
        check(success,"cycle not completed")
    evidence("PASS",verdict="NORMAL_OPERATOR_START_RELEASE_PASS_SCOPED",
             environment="disposable Windows runner",starts=1,get=1,post=1,
             own_temp_cleaned=True)
    return 0


if __name__=="__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        # Never log HTML/form token or private local paths.
        evidence("FAIL",error_type=type(exc).__name__,reason=str(exc) if isinstance(exc,RuntimeError) else "see scoped failure")
        sys.exit(1)
