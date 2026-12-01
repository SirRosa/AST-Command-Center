"""P05 reverse exact registered readiness probe: no command, Queue writes or send."""
import hashlib,json,os,sys
from pathlib import Path
here=Path(__file__).resolve().parent
root=here if (here/"command_center.py").is_file() else here.parents[1]
sys.path.insert(0,str(root))
from transports.mv3_registered.bridge import RegisteredSession,resolve_registered_route
def blob(p):
    data=p.read_bytes()
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def main():
    stable=Path(os.environ["LOCALAPPDATA"])/"AST-Command-Center"/"MV3-Registered-Preview"
    for p,h in ((root/"transports/mv3_registered/bridge.py","ee4accba760da9755662108760e8e792145b86dc"),(stable/"extension/worker.js","3e611a313b964b7aca133f2020ee55ed376d6735"),(stable/"extension/manifest.json","2bd9d0756305c0706b457da4eb80957752c4fc6f"),(root/"transports/mv3_registered/run_plain_p05.py","25b1356cc3fa23779ebd7be71a56321d283bee6f"),(root/"p05-reply-event.json","8163370e0ed07b4114531e3ae9c2ce6701e7519d")):
        if blob(p)!=h:raise SystemExit("PIN_MISMATCH")
    if (root/"p05-live-state"/"rs").exists():raise SystemExit("P05_RS_ATTEMPT_EXISTS_NO_RETRY")
    registry=Path(os.environ["TEMP"])/"cc-dec012-report-queue-ibhwbc04"/"queue.sqlite3"
    assert resolve_registered_route(registry,"CC-DEC012-REPORT-01","S")!=resolve_registered_route(registry,"CC-DEC012-REPORT-01","R")
    with RegisteredSession(stable,registry,"CC-DEC012-REPORT-01","S",timeout=65) as session:
        print("P05_RS_READ_ONLY_EXACT_TARGET_PREFLIGHT",flush=True)
        binding=session.wait_for_binding(65)
        assert session.command is None and not session.taken and not session.authorize_called
        print(json.dumps(session.diagnostics()),flush=True)
    if binding is None:raise SystemExit("P05_RS_BINDING_NOT_OBSERVED_NO_ATTEMPT")
    print("P05_RS_EXACT_BACKGROUND_BINDING_PASS",flush=True)
if __name__=="__main__":main()
