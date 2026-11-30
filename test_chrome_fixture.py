"""Launch a separate temporary Chrome profile in headless mode, never touching user tabs."""
import http.server,os,pathlib,subprocess,tempfile,threading,time
from pathlib import Path
PAGE=b"""<!doctype html><meta charset=utf-8><title>AST isolated fixture</title><div id="prompt-textarea" contenteditable="true" style="min-height:40px;border:1px solid"></div><button data-testid="send-button" disabled>Send</button><script>
window.sent=0;window.lastPrompt="";
const f=document.querySelector('#prompt-textarea'),b=document.querySelector('button');
f.addEventListener('input',()=>{b.disabled=!f.textContent.trim();});
b.addEventListener('click',()=>{window.sent++;window.lastPrompt=f.textContent;f.textContent='';b.dataset.testid='stop-button';b.textContent='Stop';});
window.resetFixture=()=>{b.dataset.testid='send-button';b.textContent='Send';b.disabled=true;f.textContent='';};
</script>"""
class H(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  if self.path not in ("/fixture/front","/fixture/back"):self.send_error(404);return
  self.send_response(200);self.send_header("Content-Type","text/html");self.end_headers();self.wfile.write(PAGE)
 def log_message(self,*a):pass
def main():
 chrome=Path(os.environ["ProgramFiles"])/"Google/Chrome/Application/chrome.exe"
 server=http.server.ThreadingHTTPServer(("127.0.0.1",0),H);threading.Thread(target=server.serve_forever,daemon=True).start()
 with tempfile.TemporaryDirectory(prefix="ast-cc-chrome-") as directory:
  proc=subprocess.Popen([str(chrome),"--headless=new","--no-first-run","--disable-default-apps","--disable-extensions","--remote-debugging-port=0","--user-data-dir="+directory,"about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  try:
   portfile=Path(directory)/"DevToolsActivePort"
   for _ in range(100):
    if portfile.exists():break
    time.sleep(.1)
   port,path=portfile.read_text().splitlines()[:2]
   subprocess.run(["node","test_chrome_fixture.cjs","ws://127.0.0.1:"+port+path,"http://127.0.0.1:"+str(server.server_port)],check=True,timeout=45)
  finally:
   try:proc.wait(timeout=5)
   except subprocess.TimeoutExpired:
    subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    proc.wait(timeout=10)
   server.shutdown()
   time.sleep(2)
if __name__=="__main__":main()
