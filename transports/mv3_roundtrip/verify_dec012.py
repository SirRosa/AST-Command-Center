from pathlib import Path
from contextlib import closing
import ast,hashlib,json,subprocess,sys,sqlite3,tempfile,shutil,urllib.request,urllib.error,time
p=Path(__file__).parent
expected={"manifest.json":"7f1013a68dbcd94c145ce4ac0453e2bfb2a1d640","worker.js":"68356aa65f4a3e40309846782c1600d5ac8c2b28","bridge.py":"52054ec6dab06d4bf948789f8bb1be237812d4b2","register_test.py":"659ca512b9609e2a41f06244285f47f6f1ac5782","test_binding.py":"ac738c9b059e13cc4e8e84ee601a7e27fe82cc90","test_worker_binding.cjs":"17ec241d8cf2dcf717fe7b85e6948d952e92c7c5","queue_source/command_center.py":"b50e2ed3b9063308465111b3616e80fbf74558be","queue_source/generation_ingress.py":"1afddb9327ece68cafc85a2d3a18942197472536"}
for name,h in expected.items():
    b=(p/name).read_bytes()
    assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==h,name
    if name.endswith(".py"):ast.parse(b.decode("utf-8"))
print("8/8_PINNED_GIT_BLOBS_MATCH",flush=True)
m=json.loads((p/"manifest.json").read_text())
assert m["host_permissions"]==["http://127.0.0.1/*"] and set(m["permissions"])=={"activeTab","scripting","storage","alarms"}
subprocess.run(["node","--check",str(p/"worker.js")],check=True)
subprocess.run(["node",str(p/"test_worker_binding.cjs")],check=True)
subprocess.run([sys.executable,"-I","-B",str(p/"test_binding.py")],check=True)
print("MANIFEST_AND_WORKER_AND_REGISTRY_TESTS_PASS",flush=True)
def cmd(script,*args):return [sys.executable,"-I","-B",str(p/script),*map(str,args)]
s="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
r="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002"
project="CC-DEC011-T03"
q=Path(subprocess.check_output(cmd("register_test.py",p/"queue_source",s,r),text=True).strip())
assert q.is_file()
roots=[]
proc=None
try:
    with closing(sqlite3.connect(q)) as c, c:
        assert c.execute("SELECT id,url FROM agents WHERE project=? ORDER BY id",(project,)).fetchall()==[("R",r),("S",s)]
        assert c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1"
    print("ACTUAL_QUEUE_API_ISOLATED_REGISTER_PASS",flush=True)
    for direction,target in (("sr","R"),("rs","S")):
        prep=json.loads(subprocess.check_output(cmd("bridge.py","prepare",p,q,direction),text=True))
        root=Path(prep["directory"]); roots.append(root)
        cfg=json.loads((root/"local.json").read_text())
        assert cfg["recipient"]==target and cfg["url"]==(s if target=="S" else r)
        browser_cfg=json.loads((root/"extension"/"config.js").read_text().removeprefix("const CFG=").strip().removesuffix(";"))
        assert "registry" not in browser_cfg and browser_cfg["recipient"]==target
    root=roots[-1]
    def invoke(root,mutate=False):
        global proc
        cfg=json.loads((root/"local.json").read_text())
        nonce=json.loads(subprocess.check_output(cmd("bridge.py","nonce",root),text=True))
        proc=subprocess.Popen(cmd("bridge.py","serve",root,"1"*40,nonce["nonce_sha256"]),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        assert proc.stdout.readline().strip()=="T03_ONE_SHOT_LISTENING"
        def post(path,body,token=None):
            req=urllib.request.Request(cfg["endpoint"]+path,data=json.dumps(body).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+(cfg["token"] if token is None else token)},method="POST")
            try:
                with urllib.request.urlopen(req,timeout=4) as resp:return resp.status,json.load(resp)
            except urllib.error.HTTPError as e:return e.code,None
        take={k:cfg[k] for k in ("project","recipient","direction")}
        assert post("/take",take,"wrong")[0]==403
        assert post("/take",{**take,"recipient":"R"})[0]==400
        if mutate:
            with closing(sqlite3.connect(q)) as c, c:c.execute("UPDATE agents SET url=? WHERE project=? AND id=?",("https://chatgpt.com/c/00000000-0000-0000-0000-000000000003",project,"S"))
            assert post("/take",take)==(200,{"request":None})
        else:
            status,reply=post("/take",take)
            assert status==200 and reply["request"]["recipient"]=="S" and reply["request"]["direction"]=="rs"
            assert hashlib.sha256(reply["request"]["nonce"].encode()).hexdigest()==nonce["nonce_sha256"]
            assert post("/take",take)==(200,{"request":None})
            bad={"status":"INPUT_ACTION_CONFIRMED","reason":"TEST","compositionAttempted":False,"sendInvoked":False,"background":True}
            assert post("/result",{"result":bad})[0]==400
            good={"status":"NOT_SENT","reason":"TEST_FIXTURE","compositionAttempted":False,"sendInvoked":False,"background":True}
            assert post("/result",{"result":good})==(200,{"accepted":True})
        rest=proc.communicate(timeout=6)[0]
        assert proc.returncode==0 and "NONCE_FILE_ABSENT=True" in rest and not (root/"nonce.json").exists()
        result=json.loads(next(l for l in rest.splitlines() if l.startswith("{")))
        assert result["taken"] is (not mutate)
        assert result["status"]=="NOT_SENT"
        if mutate:assert result["result"]["reason"]=="REGISTERED_ROUTE_CHANGED_OR_UNAVAILABLE"
        print("ROUTE_CHANGED_BEFORE_TAKE_REJECTED_PASS" if mutate else "REVERSE_RPC_AUTH_TARGET_SINGLE_TAKE_RESULT_CLEANUP_PASS",flush=True)
        proc=None
    invoke(root)
    prep=json.loads(subprocess.check_output(cmd("bridge.py","prepare",p,q,"rs"),text=True));root=Path(prep["directory"]);roots.append(root)
    invoke(root,True)
    print("ISOLATED_QUEUE_FIXTURES_COMPLETE",flush=True)
finally:
    if proc is not None and proc.poll() is None:proc.kill();proc.wait()
    for root in roots:shutil.rmtree(root)
    shutil.rmtree(q.parent)