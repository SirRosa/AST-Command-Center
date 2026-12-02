"""V017 payload update and rollback, derived from A3's V016 staging.

No browser reload, service contact, transport execution, pairing change or
authorization grant. Test only against disposable installation copies until
actual deployment is authorized; never use this to route around a denied
operation. The caller owns exclusive installation access.
"""
from pathlib import Path
import hashlib
import os

from transports.mv3_passive.build_v017_candidate import PAYLOAD, V016, git_blob
from transports.mv3_passive.stage_v016 import atomic

ORDER=("temporary_tabs.js","transport.js","worker.js","manifest.json")


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def regular(path):
    require(path.is_file() and not path.is_symlink() and path.resolve()==path,
            "UNEXPECTED_FILE_TYPE:"+path.name)
    return path


def layout(installation):
    root=Path(installation).resolve(strict=True)
    ext=root/"extension"
    require(ext.is_dir() and not ext.is_symlink() and ext.resolve()==ext,
            "UNEXPECTED_EXTENSION_DIRECTORY")
    protected=(regular(ext/"routes.js"),regular(ext/"config.js"),regular(root/"local.json"))
    return root,ext,protected


def digests(paths):
    return {p:hashlib.sha256(p.read_bytes()).digest() for p in paths}


def read_exact(directory,pins):
    data={n:regular(directory/n).read_bytes() for n in pins}
    require(all(git_blob(data[n])==h for n,h in pins.items()),"PAYLOAD_PIN_MISMATCH")
    return data


def write_exclusive(path,data):
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def stage(source,installation):
    """Update an exclusive installation copy; preserve the complete V016 backup."""
    root,ext,protected=layout(installation)
    source=Path(source).resolve(strict=True)
    require(source!=ext,"SOURCE_IS_INSTALLATION")
    added=ext/"temporary_tabs.js"
    require(not added.exists() and not added.is_symlink(),"TEMPORARY_PAYLOAD_ALREADY_PRESENT")
    before=read_exact(ext,V016)
    after=read_exact(source,PAYLOAD)
    guard=digests(protected)
    backup=root/"backup-v016-to-v017"
    backup.mkdir(exist_ok=False)
    for name,data in before.items():
        write_exclusive(backup/name,data)
    require(read_exact(backup,V016)==before,"BACKUP_MISMATCH")
    applied=[]
    try:
        for name in ORDER:
            if name in before:
                require(regular(ext/name).read_bytes()==before[name],"SOURCE_CHANGED")
                atomic(ext/name,after[name])
            else:
                write_exclusive(ext/name,after[name])
            applied.append(name)
        require(read_exact(ext,PAYLOAD)==after,"POST_STAGE_PIN_MISMATCH")
        require(digests(protected)==guard,"LOCAL_CONFIGURATION_CHANGED")
    except BaseException:
        for name in reversed(applied):
            path=ext/name
            # Never overwrite unrelated modifications or an unknown file.
            if regular(path).read_bytes()!=after[name]:
                raise RuntimeError("ROLLBACK_REQUIRES_REVIEW:"+name)
            if name in before:
                atomic(path,before[name])
            else:
                path.unlink()
        require(read_exact(ext,V016)==before and not added.exists(),"ROLLBACK_UNVERIFIED")
        raise
    return backup


def rollback(installation):
    """Restore only the exact known V017 payload to the retained V016 backup."""
    root,ext,protected=layout(installation)
    backup=root/"backup-v016-to-v017"
    require(backup.is_dir() and not backup.is_symlink() and backup.resolve()==backup,
            "BACKUP_UNAVAILABLE")
    before=read_exact(backup,V016)
    after=read_exact(ext,PAYLOAD)
    guard=digests(protected)
    # Caller must own the installation exclusively, with no pending lifecycle.
    # No automatic rollback after any actual or uncertain transport effect.
    restored=[]
    try:
        for name in ("transport.js","worker.js","manifest.json"):
            require(regular(ext/name).read_bytes()==after[name],"SOURCE_CHANGED")
            atomic(ext/name,before[name])
            restored.append(name)
        added=regular(ext/"temporary_tabs.js")
        require(added.read_bytes()==after["temporary_tabs.js"],"SOURCE_CHANGED")
        added.unlink()
        restored.append("temporary_tabs.js")
        require(read_exact(ext,V016)==before and not added.exists(),"ROLLBACK_UNVERIFIED")
        require(digests(protected)==guard,"LOCAL_CONFIGURATION_CHANGED")
    except BaseException:
        for name in reversed(restored):
            path=ext/name
            if name in before:
                require(regular(path).read_bytes()==before[name],"RESTORE_REQUIRES_REVIEW")
                atomic(path,after[name])
            else:
                write_exclusive(path,after[name])
        raise
    return backup
