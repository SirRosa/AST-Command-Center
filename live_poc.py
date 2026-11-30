"""Prepare an isolated, bounded POC with two already registered test conversations."""
import argparse,json,secrets,sys,subprocess,time,socket
from pathlib import Path
from command_center import HOME,Queue,poll,require,CHAT
PROJECT="POC-LIVE-02"
IDS=["cc-poc2-task1","cc-poc2-report1","cc-poc2-task2","cc-poc2-report2","cc-poc2-final"]
ROOT=Path(__file__).parent.resolve()
TARGET=HOME/"live-poc-02"
SOURCE={"checkout":str(ROOT),"repository":"SirRosa/AST-Command-Center","branch":"main","project":PROJECT,"event_directory":"tests/poc-live-02/events","allowed_event_ids":IDS}
def prepare(home=TARGET,mapping=HOME/"poc-20261130-01-agents.json"):
    data=json.loads(mapping.read_text(encoding="utf-8"))
    require(data.get("run_id")=="POC-20261130-01","incorrect test mapping")
    agents={}
    for role,expected,id in (("conductor","AST-TEST-Dyrygent","C"),("worker","AST-TEST-Wykonawca","W")):
        a=[x for x in data["agents"] if x.get("id")==expected and x.get("role")==role]
        require(len(a)==1 and isinstance(a[0].get("url"),str) and CHAT.fullmatch(a[0]["url"]),"missing registered test conversation")
        agents[id]=a[0]["url"]
    require(len(set(agents.values()))==2,"conversation identities must differ")
    home.mkdir(parents=True,exist_ok=True)
    cfg=home/"config.json"
    if not cfg.exists():
        with cfg.open("x",encoding="utf-8") as f:
            json.dump({"token":secrets.token_urlsafe(32),"sources":[SOURCE],"max_deliveries":4},f,indent=2)
    config=json.loads(cfg.read_text(encoding="utf-8"))
    require(config.get("sources")==[SOURCE] and config.get("max_deliveries")==4,"unexpected live-test config; do not overwrite")
    require(isinstance(config.get("token"),str) and len(config["token"])>=40,"invalid pairing key")
    q=Queue(home/"queue.sqlite3");q.pause(True)
    for id,url in agents.items():q.register(PROJECT,id,url)
    state=q.state()
    require(len(state["agents"])==2 and all(a["project"]==PROJECT for a in state["agents"]),"unexpected agents")
    result=poll(q,SOURCE)
    state=q.state()
    require(all(e["id"] in IDS for e in state["events"]),"unexpected event")
    print(json.dumps({"project":PROJECT,"agents":len(state["agents"]),"paused":state["paused"],"events":[{"id":e["id"],"state":e["state"]} for e in state["events"]],"poll":result,"max_deliveries":4},ensure_ascii=True))
    return q
def run():
    q=prepare()
    # Do not silently replace another application or service on this port.
    with socket.socket() as sock:
        require(sock.connect_ex(("127.0.0.1",8765))!=0,"port 8765 occupied")
    proc=subprocess.Popen([sys.executable,"-B",str(ROOT/"command_center.py"),"--home",str(TARGET),"serve","--live"],cwd=ROOT)
    try:
        # Starts PAUSED. Owner pairs and explicitly resumes via installed extension.
        for _ in range(600):
            if proc.poll() is not None:raise RuntimeError("local server exited")
            state=q.state()
            events={e["id"]:e["state"] for e in state["events"]}
            if events.get(IDS[-1])=="RECORDED" and all(events.get(id)=="DELIVERED" for id in IDS[:-1]) and all(a["state"]=="IDLE" for a in state["agents"]):
                print("POC LIVE TRANSPORT PASS: four deliveries and explicit final release",flush=True);return
            if any(s in ("UNCERTAIN","BLOCKED") for s in events.values()):
                print("POC LIVE STOP: uncertain or blocked delivery; operator reconciliation required",flush=True);raise SystemExit(2)
            time.sleep(2)
        print("POC LIVE STOP: bounded test timed out",flush=True);raise SystemExit(2)
    finally:
        q.pause(True)
        if proc.poll() is None:proc.terminate()
        proc.wait(timeout=10)
        print("POC server stopped; queue paused",flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("command",choices=["prepare","run"])
    args=p.parse_args()
    if args.command=="prepare":prepare()
    else:run()
