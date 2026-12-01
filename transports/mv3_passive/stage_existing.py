"""Stage the read-only preview into the existing, exactly pinned installation.

The operator reloads and grants normal Chrome optional site access. No browser
settings, broker, page interaction or actual sending. Private routes stay local.
"""
from pathlib import Path
import argparse,hashlib,json,os,re,shutil,tempfile

OLD={"manifest.json":"2bd9d0756305c0706b457da4eb80957752c4fc6f","worker.js":"3e611a313b964b7aca133f2020ee55ed376d6735"}
NEW={"manifest.json":"7358fc32daa5f2dc259bed525ac0c54a2e7e0e11","worker.js":"a8ddf5d9cf30dc611dc7631ef435b78c515b4cd8"}
ROUTE=re.compile(r"https://chatgpt\.com/c/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}")
def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def require(value,message):
    if not value:raise RuntimeError(message)
def atomic(path,data):
    fd,name=tempfile.mkstemp(prefix=".cc-passive013-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as file:file.write(data)
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)
def stage(source,local_routes,installation):
    root=installation.resolve(strict=True)
    ext=(root/"extension").resolve(strict=True)
    require(ext.parent==root,"UNEXPECTED_EXTENSION_DIRECTORY")
    require((ext/"routes.js").exists() is False,"EXISTING_ROUTES_FILE_NO_OVERWRITE")
    old={n:(ext/n).read_bytes() for n in OLD}
    new={n:(source/n).read_bytes() for n in NEW}
    require(all(blob(old[n])==h for n,h in OLD.items()),"OLD_VERSION_OR_LOCAL_DIFF_MISMATCH")
    require(all(blob(new[n])==h for n,h in NEW.items()),"CANDIDATE_PIN_MISMATCH")
    # Keep secrets/config unchanged and never emit their values or hashes.
    private={p:hashlib.sha256(p.read_bytes()).digest() for p in (root/"local.json",ext/"config.js")}
    routes=json.loads(local_routes.read_text(encoding="utf-8"))
    require(type(routes) is list and len(routes)==2 and all(type(x) is dict and set(x)=={"id","route"} and x["id"] in ("A","B") and isinstance(x["route"],str) and ROUTE.fullmatch(x["route"]) for x in routes),"INVALID_LOCAL_ROUTES")
    require({x["id"] for x in routes}=={"A","B"} and len({x["route"] for x in routes})==2,"DUPLICATE_LOCAL_ROUTES")
    route_bytes=("/* Private local A/B allowlist. Do not publish. */\nconst CC_PASSIVE_ROUTES = Object.freeze("+json.dumps(routes,ensure_ascii=True,separators=(",",":"))+");\n").encode()
    backup=root/"backup-v012-to-v013"
    backup.mkdir(exist_ok=False)
    for n,data in old.items():
        with (backup/n).open("xb") as file:file.write(data)
        require(blob((backup/n).read_bytes())==OLD[n],"BACKUP_MISMATCH")
    applied=[]
    try:
        with (ext/"routes.js").open("xb") as file:file.write(route_bytes)
        applied.append("routes.js")
        for n in ("worker.js","manifest.json"):
            atomic(ext/n,new[n]);applied.append(n)
        require(all(blob((ext/n).read_bytes())==h for n,h in NEW.items()),"POST_INSTALL_PIN_MISMATCH")
        require((ext/"routes.js").read_bytes()==route_bytes,"LOCAL_ROUTES_MISMATCH")
        require(all(hashlib.sha256(p.read_bytes()).digest()==h for p,h in private.items()),"PRIVATE_CONFIG_CHANGED")
    except BaseException:
        for n in reversed(applied):
            if n=="routes.js":
                if (ext/n).read_bytes()==route_bytes:(ext/n).unlink()
            else:
                if (ext/n).read_bytes()==new[n]:atomic(ext/n,old[n])
        raise
    print("V012_EXACT_BACKUP_PASS")
    print("V013_MANIFEST_WORKER_GIT_PINS_PASS")
    print("LOCAL_AB_EXACT_ALLOWLIST_2_OF_2_PASS_NO_URL_OUTPUT")
    print("PRIVATE_CONFIG_UNCHANGED")
    print("SAME_INSTALLATION_STAGED_BROWSER_RELOAD_NOT_PERFORMED")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("local_routes",type=Path)
    p.add_argument("installation",type=Path)
    args=p.parse_args()
    stage(Path(__file__).resolve().parent,args.local_routes,args.installation)
