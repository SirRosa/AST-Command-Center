"""DEC-003 one-shot operator-only panel. Run next to pinned baseline
command_center.py and operator_panel.py in a new disposable Windows directory.
Uses their actual Queue and manual HTTP panel. No browser inspection or sending.
"""
import hashlib
import json
import os
from pathlib import Path
import time

ROOT=Path(__file__).resolve().parent
PROJECT="CC-A2-REF03"
EVENT="cc-a2-ref03-task1"
ACK="cc-a2-ref03-ack1"
SOURCE="cc-a2-readiness-reference"
PIN="a877dac4675e7370ab24662cc1744dd5eb3fa772"
REPOSITORY="SirRosa/AST-Command-Center"
EVENT_DIR="tests/cc-a2/ref03/events"
def blob(p):
    data=p.read_bytes()
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()
assert os.name=="nt","Windows only"
for file,expected in {
    "command_center.py":"74e26a39cef0a6fc3e4eb69af0c87c034c659501",
    "operator_panel.py":"aac12488de59a59171b140e6bcba831e3534932b"
}.items():
    assert blob(ROOT/file)==expected,"pinned source mismatch"
from command_center import git, require
from operator_panel import Operator, exclusive_home, make_server

class ReferenceOperator(Operator):
    def action(self,f):
        with self.lock:
            a=f.get("action")
            require(a in {"register","pause","poll","claim","finish","reconcile"},
                    "REF03: operacja poza zakresem jednego testu")
            if a=="register":
                require(f.get("project")==PROJECT and f.get("agent") in {"C","W"},
                        "REF03: wyłącznie agent C lub W")
            if a in {"claim","finish","reconcile"}:
                require(f.get("event")==EVENT,"REF03: tylko jeden event")
            if a=="claim":
                with self.q.db() as c:
                    row=c.execute("SELECT claim_seq FROM events WHERE id=?",(EVENT,)).fetchone()
                    require(row is not None and row["claim_seq"] is None,
                            "REF03: rezerwacja jednorazowa; nie ponawiaj")
            if a=="pause" and f.get("value")=="0":
                with self.q.db() as c:
                    row=c.execute("SELECT claim_seq FROM events WHERE id=?",(EVENT,)).fetchone()
                    require(row is not None and row["claim_seq"] is None,
                            "REF03: brak oczekującego pierwszego zdarzenia")
            super().action(f)
            if a in {"finish","reconcile"}:
                self.q.pause(True)

def reference_server(operator, port=0):
    """Keep local form Origin intact; cross-origin links still send no referrer.
    Strict Host, Origin and CSRF validation remains in the pinned panel handler.
    """
    server = make_server(operator, port)
    base = server.RequestHandlerClass
    class Handler(base):
        def send_header(self, key, value):
            if key.lower() == "referrer-policy" and value == "no-referrer":
                value = "same-origin"
            return super().send_header(key, value)
    server.RequestHandlerClass = Handler
    return server

def main():
    home=ROOT/"ref03-data"
    # Never restart an existing run. Preserve its evidence, including uncertainty.
    require(not home.exists(),"REF03 data already exists; no second run")
    with exclusive_home(home):
        op=ReferenceOperator(home)
        op.source(PROJECT,REPOSITORY,SOURCE,EVENT_DIR)
        src=op.config["sources"][0]
        src["allowed_event_ids"]=[EVENT,ACK]
        op.config["max_deliveries"]=1
        op.save()
        # Verify the trusted source without printing URLs or any credentials.
        checkout=Path(src["checkout"])
        git(checkout,"fetch","--no-tags","origin",SOURCE)
        head=git(checkout,"rev-parse","FETCH_HEAD")
        require(head==PIN,"REF03 source not at initial pinned event")
        op.q.recover()
        # Loopback only; select a free ephemeral port, no collision with normal panel.
        # No background polling; operator explicitly invokes existing Poll button.
        with reference_server(op,0) as server:
            server.timeout=1
            print(f"REF03 PAUSED MANUAL_ONLY cap=1 http://127.0.0.1:{server.server_port}/",flush=True)
            deadline=time.monotonic()+900
            try:
                while time.monotonic()<deadline:
                    server.handle_request()
                    state=op.q.state()
                    states={x["id"]:x["state"] for x in state["events"]}
                    agents={x["id"]:x["state"] for x in state["agents"]}
                    if states.get(EVENT)=="DELIVERED" and states.get(ACK)=="RECORDED" and agents.get("W")=="IDLE":
                        print("REF03 QUEUE CYCLE DELIVERED / RECORDED / W IDLE",flush=True)
                        break
            finally:
                # Any interrupted reservation becomes UNCERTAIN; no retry.
                op.q.recover()
                op.stop.set()
                print("REF03 STOPPED PAUSED; local evidence preserved",flush=True)
if __name__=="__main__":
    main()
