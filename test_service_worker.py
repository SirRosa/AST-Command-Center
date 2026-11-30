"""Start isolated fixture server, test exact JS service-worker logic with simulated Chrome APIs."""
import json,socket,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from command_center import Queue
from test_command_center import event,REPO
def main():
    root=Path(__file__).parent.resolve()
    with tempfile.TemporaryDirectory(prefix="ast-cc-worker-") as directory:
        home=Path(directory);token="fixture-token-"+"x"*32
        (home/"config.json").write_text(json.dumps({"token":token,"sources":[]}),encoding="utf-8")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        base=f"http://127.0.0.1:{port}";target=base+"/fixture/w"
        q=Queue(home/"queue.sqlite3");q.register("P","C",base+"/fixture/c",True);q.register("P","W",target,True);q.ingest(event(),REPO)
        proc=subprocess.Popen([sys.executable,"-B",str(root/"command_center.py"),"--home",str(home),"serve","--fixture","--port",str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(50):
                if proc.poll() is not None:raise RuntimeError("local server exited")
                try:
                    with urllib.request.urlopen(urllib.request.Request(base+"/state",headers={"Authorization":"Bearer "+token}),timeout=2) as res:
                        if res.status==200:break
                except OSError:time.sleep(.1)
            else:raise RuntimeError("startup timeout")
            subprocess.run(["node","test_service_worker.cjs",base,token,target],cwd=root,check=True,timeout=30)
        finally:
            proc.terminate();proc.wait(timeout=10)
if __name__=="__main__":main()
