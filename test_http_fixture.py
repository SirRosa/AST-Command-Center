"""Verify the actual local HTTP server; never connects to ChatGPT."""
import json, socket, subprocess, sys, tempfile, time, urllib.request, urllib.error
from pathlib import Path
from command_center import Queue
from test_command_center import event, REPO

def main():
    with tempfile.TemporaryDirectory(prefix="ast-cc-http-") as directory:
        home=Path(directory);token="fixture-token-"+"x"*32
        (home/"config.json").write_text(json.dumps({"token":token,"sources":[]}),encoding="utf-8")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        q=Queue(home/"queue.sqlite3")
        u=f"http://127.0.0.1:{port}/fixture/"
        q.register("P","C",u+"c",True);q.register("P","W",u+"w",True)
        q.ingest(event(),REPO)
        proc=subprocess.Popen([sys.executable,"-B",str(Path(__file__).with_name("command_center.py")),"--home",str(home),"serve","--fixture","--port",str(port)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        def request(path,body=None,auth=True,host=None):
            h={"Content-Type":"application/json"}
            if auth:h["Authorization"]="Bearer "+token
            if host:h["Host"]=host
            req=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=None if body is None else json.dumps(body).encode(),headers=h)
            try:
                with urllib.request.urlopen(req,timeout=2) as res:return res.status,json.load(res)
            except urllib.error.HTTPError as ex:return ex.code,json.load(ex)
        try:
            for _ in range(50):
                if proc.poll() is not None:raise RuntimeError("local server exited")
                try:
                    code,state=request("/state")
                    if code==200:break
                except OSError:time.sleep(.1)
            else:raise RuntimeError("local server startup timeout")
            assert state["paused"] and state["mode"]=="fixture"
            assert request("/state",auth=False)[0]==403
            assert request("/state",host="untrusted.invalid")[0]==403
            assert request("/claim",{"available":[u+"w"]})[1]["job"] is None
            assert request("/pause",{"paused":False})[0]==200
            assert request("/claim",{"available":[u+"c"]})[1]["job"] is None
            status,reply=request("/claim",{"available":[u+"w"]})
            job=reply["job"];assert status==200 and job["event_id"]=="e1"
            assert request("/claim",{"available":[u+"w"]})[1]["job"] is None
            assert request("/finish",{"event_id":"e1","lease":"wrong","outcome":"SENT"})[0]==400
            assert request("/finish",{"event_id":"e1","lease":job["lease"],"outcome":"SENT"})[0]==200
            assert request("/finish",{"event_id":"e1","lease":job["lease"],"outcome":"SENT"})[0]==400
            assert request("/state")[1]["events"][0]["state"]=="DELIVERED"
            q.ingest(event("e2","W","C"),REPO)
            ack=request("/claim",{"available":[u+"c"]})[1]["job"]
            assert ack["event_id"]=="e2"
            assert request("/finish",{"event_id":"e2","lease":ack["lease"],"outcome":"SENT"})[0]==200
            print("PASS: real loopback HTTP, token/host guard, pause, dispatch lease, duplicate ack, round trip.")
        finally:
            proc.terminate();proc.communicate(timeout=10)
if __name__=="__main__":main()
