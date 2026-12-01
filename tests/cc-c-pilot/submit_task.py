"""DEC-009 P01 coordinator's bounded task admission through the existing CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

BASE="95027a87411987c09004650536a99d02297dc97c"
PIN="dfddbcf3d0b5219bc009e81c56a0a05e3d7b8a9b"
MARKER="CC-C-DEC009-P01:"+BASE

def require(ok):
    if not ok: raise ValueError("pilot invariant failed")

def main():
    try:
        require(os.name=="nt" and sys.version_info[:2]==(3,11))
        stage=Path(__file__).resolve().parent
        require(stage.name=="cc-dec009-p01" and
                (stage/"cc-dec009.marker").read_text(encoding="ascii")==MARKER)
        state=json.loads((stage/"pilot-state.json").read_text(encoding="utf-8"))
        require(state["phase"]=="WAIT_C_ADMISSION" and state["code"]==BASE
                and state["source_pin"]==PIN and time.time()<state["c_expires_at"])
        code=stage/"checkout"
        env={k:v for k,v in os.environ.items()
             if not k.upper().startswith(("GIT_", "GH_", "GITHUB_", "PYTHON"))}
        env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_TERMINAL_PROMPT="0",GCM_INTERACTIVE="Never",
                   GIT_ALLOW_PROTOCOL="https",PYTHONDONTWRITEBYTECODE="1",
                   LOCALAPPDATA=str(stage/"localappdata"))
        def git(*args):
            return subprocess.run(["git","-C",str(code),*args],env=env,
                       capture_output=True,check=True,timeout=30).stdout.decode("utf-8").strip()
        require(git("rev-parse","HEAD")==BASE and
                not git("status","--porcelain","--untracked-files=all"))
        args=["send","--recipient","W","--event-id","p01-task",
              "--correlation-id","p01-turn1","--repository","SirRosa/AST-Command-Center",
              "--commit",PIN,"--path","tests/cc-c-pilot/p01/events/p01-task.json"]
        with (stage/"C.credential").open("rb") as secret:
            p=subprocess.run([sys.executable,"-I","-B",str(code/"agent_control.py"),
                    "--home",str(stage/"operator"),*args],stdin=secret,env=env,
                    capture_output=True,timeout=90)
        result=json.loads(p.stdout.decode("utf-8"))
        require(p.returncode==0 and not p.stderr.strip()
                and result.get("result") in ("ACCEPTED","DUPLICATE")
                and result.get("event_id")=="p01-task" and result.get("queue_state")=="QUEUED")
        # Save only allowlisted nonsecret facts from the actual CLI result.
        # Existing receipt is immutable; an exact later duplicate does not replace it.
        output={"result":result["result"],"event_id":"p01-task","queue_state":"QUEUED",
                "cli_exit":p.returncode,"source_pin":PIN,"pid":os.getpid()}
        path=stage/"C-admission.json"
        if not path.exists():
            with path.open("x",encoding="utf-8") as f: json.dump(output,f,sort_keys=True)
        print(json.dumps(output,sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps({"result":"FAIL_OR_BLOCKED","error_class":type(exc).__name__}))
        return 2

if __name__=="__main__":
    raise SystemExit(main())
