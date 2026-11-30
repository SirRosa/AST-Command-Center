"""Installed extension integration: localhost fixture only, no ChatGPT requests."""
import json, tempfile, threading, time, subprocess, sys, http.server, urllib.request
from pathlib import Path
from command_center import Queue
from test_command_center import event, REPO
TOKEN="fixture-only-not-a-real-secret-20261130-test"
received=[]
PAGE=b"""<!doctype html><meta charset=utf-8><title>AST CC isolated receiver</title><h1>AST CC isolated receiver</h1><div id="prompt-textarea" contenteditable="true" style="border:1px solid;min-height:40px"></div><button data-testid="send-button" disabled>Send</button><p id="status">Waiting</p><script>
const f=document.querySelector('#prompt-textarea'),b=document.querySelector('button');
f.addEventListener('input',()=>{b.disabled=!f.textContent.trim()});
b.addEventListener('click',()=>{const text=f.textContent;f.textContent='';b.dataset.testid='stop-button';b.textContent='Stop';document.getElementById('status').textContent='Received while '+document.visibilityState;fetch('/receipt',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({hidden:document.hidden,match:text.includes('github.com/SirRosa/AST-Command-Center/blob/'),count:1})})});
</script>"""
class H(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  if self.path!="/fixture/w":self.send_error(404);return
  self.send_response(200);self.send_header("Content-Type","text/html");self.end_headers();self.wfile.write(PAGE)
 def do_POST(self):
  if self.path!="/receipt":self.send_error(404);return
  n=int(self.headers.get("Content-Length","0"))
  if not 0<n<1024:self.send_error(400);return
  received.append(json.loads(self.rfile.read(n)));self.send_response(204);self.end_headers()
 def log_message(self,*a):pass
def main():
 root=Path(__file__).parent
 with tempfile.TemporaryDirectory(prefix="ast-cc-installed-") as directory:
  home=Path(directory);(home/"config.json").write_text(json.dumps({"token":TOKEN,"sources":[]}),encoding="utf-8")
  server=http.server.ThreadingHTTPServer(("127.0.0.1",0),H);threading.Thread(target=server.serve_forever,daemon=True).start()
  u=f"http://127.0.0.1:{server.server_port}/fixture/"
  q=Queue(home/"queue.sqlite3");q.register("P","C",u+"c",True);q.register("P","W",u+"w",True);q.ingest(event(),REPO)
  proc=subprocess.Popen([sys.executable,"-B",str(root/"command_center.py"),"--home",str(home),"serve","--fixture"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  try:
   for _ in range(50):
    if proc.poll() is not None:raise RuntimeError("fixture port 8765 unavailable")
    try:
     with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8765/state",headers={"Authorization":"Bearer "+TOKEN}),timeout=1) as r:
      if json.load(r)["mode"]=="fixture":break
    except OSError:time.sleep(.1)
   else:raise RuntimeError("startup timeout")
   print("READY "+u+"w",flush=True)
   for _ in range(360):
    state=q.state()["events"][0]["state"]
    if state=="DELIVERED" and received:
     assert received==[{"hidden":True,"match":True,"count":1}],received
     print("PASS: installed Chrome extension, local HTTP + SQLite + actual hidden tab, one submission",flush=True)
     q.pause(True);return
    if state=="UNCERTAIN":raise RuntimeError("UNCERTAIN dispatch")
    time.sleep(.5)
   raise RuntimeError("fixture timeout")
  finally:
   proc.terminate();proc.wait(timeout=10);server.shutdown()
if __name__=="__main__":main()
