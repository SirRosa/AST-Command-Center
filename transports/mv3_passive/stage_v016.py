"""Pin-checked staging of 0.1.6 into the same local extension directory."""
from pathlib import Path
import argparse,hashlib,os,tempfile
OLD={"manifest.json":"a7454a02d7ed3a934f89f65cd7fda4e1835f607a","worker.js":"53724f698e465b40215c1843d79bb4a8a61268bc"}
NEW={"manifest.json":"95d95c6a7c0f75eff63d996fe0c3fa0167bda0e9","worker.js":"aa1e7f1094bd09b2465e36c7a340fb09bf435b0d","transport.js":"c865aa379f1daea8b04c1759b39508c2963cbbc5"}
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def atomic(path,b):
    fd,name=tempfile.mkstemp(prefix=".cc-v016-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b)
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)
def stage(source,installation):
    root=installation.resolve(strict=True);ext=(root/"extension").resolve(strict=True)
    require(ext.parent==root,"UNEXPECTED_EXTENSION_DIRECTORY")
    require(not (ext/"transport.js").exists(),"UNEXPECTED_EXISTING_TRANSPORT")
    old={n:(ext/n).read_bytes() for n in OLD}
    new={n:(source/n).read_bytes() for n in NEW}
    require(all(blob(old[n])==h for n,h in OLD.items()),"OLD_VERSION_OR_DIFF_MISMATCH")
    require(all(blob(new[n])==h for n,h in NEW.items()),"CANDIDATE_PIN_MISMATCH")
    protected={p:hashlib.sha256(p.read_bytes()).digest() for p in (ext/"routes.js",ext/"config.js",root/"local.json")}
    backup=root/"backup-v015-to-v016";backup.mkdir(exist_ok=False)
    for n,b in old.items():
        with (backup/n).open("xb") as f:f.write(b)
        require(blob((backup/n).read_bytes())==OLD[n],"BACKUP_MISMATCH")
    applied=[]
    try:
        for n in ("transport.js","worker.js","manifest.json"):
            if n=="transport.js":
                with (ext/n).open("xb") as f:f.write(new[n])
            else:atomic(ext/n,new[n])
            applied.append(n)
        require(all(blob((ext/n).read_bytes())==h for n,h in NEW.items()),"POST_STAGE_PIN_MISMATCH")
        require(all(hashlib.sha256(p.read_bytes()).digest()==h for p,h in protected.items()),"PRIVATE_CONFIG_CHANGED")
    except BaseException:
        for n in reversed(applied):
            if (ext/n).read_bytes()==new[n]:
                if n in old:atomic(ext/n,old[n])
                else:(ext/n).unlink()
        raise
    print("V015_EXACT_BACKUP_PASS")
    print("V016_EXACT_GIT_PINS_PASS")
    print("LOCAL_ROUTES_AND_PAIRING_UNCHANGED")
    print("SAME_INSTALLATION_STAGED_BROWSER_RELOAD_NOT_PERFORMED")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("installation",type=Path);a=p.parse_args()
    stage(Path(__file__).resolve().parent,a.installation)
