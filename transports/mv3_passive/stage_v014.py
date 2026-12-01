"""Pin-checked staging of 0.1.4 into the same local extension directory."""
from pathlib import Path
import argparse,hashlib,os,tempfile
OLD={"manifest.json":"7358fc32daa5f2dc259bed525ac0c54a2e7e0e11","worker.js":"a8ddf5d9cf30dc611dc7631ef435b78c515b4cd8"}
NEW={"manifest.json":"e41bb6b0ea1aacf2c92fffdb7b1b1da995a50b09","worker.js":"6c526fab38feecf3e5a60db65e1fc838c62bc448"}
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def atomic(path,b):
    fd,name=tempfile.mkstemp(prefix=".cc-v014-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(b)
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)
def stage(source,installation):
    root=installation.resolve(strict=True);ext=(root/"extension").resolve(strict=True)
    require(ext.parent==root,"UNEXPECTED_EXTENSION_DIRECTORY")
    old={n:(ext/n).read_bytes() for n in OLD}
    new={n:(source/n).read_bytes() for n in NEW}
    require(all(blob(old[n])==h for n,h in OLD.items()),"OLD_VERSION_OR_DIFF_MISMATCH")
    require(all(blob(new[n])==h for n,h in NEW.items()),"CANDIDATE_PIN_MISMATCH")
    protected={p:hashlib.sha256(p.read_bytes()).digest() for p in (ext/"routes.js",ext/"config.js",root/"local.json")}
    backup=root/"backup-v013-to-v014";backup.mkdir(exist_ok=False)
    for n,b in old.items():
        with (backup/n).open("xb") as f:f.write(b)
        require(blob((backup/n).read_bytes())==OLD[n],"BACKUP_MISMATCH")
    applied=[]
    try:
        for n in ("worker.js","manifest.json"):
            atomic(ext/n,new[n]);applied.append(n)
        require(all(blob((ext/n).read_bytes())==h for n,h in NEW.items()),"POST_STAGE_PIN_MISMATCH")
        require(all(hashlib.sha256(p.read_bytes()).digest()==h for p,h in protected.items()),"PRIVATE_CONFIG_CHANGED")
    except BaseException:
        for n in reversed(applied):
            if (ext/n).read_bytes()==new[n]:atomic(ext/n,old[n])
        raise
    print("V013_EXACT_BACKUP_PASS")
    print("V014_EXACT_GIT_PINS_PASS")
    print("LOCAL_ROUTES_AND_PAIRING_UNCHANGED")
    print("SAME_INSTALLATION_STAGED_BROWSER_RELOAD_NOT_PERFORMED")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("installation",type=Path);a=p.parse_args()
    stage(Path(__file__).resolve().parent,a.installation)
