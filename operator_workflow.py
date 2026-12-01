"""DEC-010: trusted operator session setup for the existing manual queue.

No transport, chat access, new queue, generation approval or agent renewal.
The existing agent-access.json remains the sole credential authority.
"""
import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3
import stat
import subprocess
import tempfile
import time

import agent_control as ac
import command_center as cc
from cc_requests import route_digest
from generation_ingress import deny_managed

MAX_MINUTES = 720
SESSION_ACTIONS = {"status", "send"}
PLAN_FIELDS = {"session", "ttl_minutes", "grants"}
ROLE_FIELDS = {"project", "agent", "role", "actions", "recipients", "event_types"}
ERROR = {"result": "REJECTED", "reason": "OPERATOR_WORKFLOW_VALIDATION_FAILED"}


def require(ok):
    cc.require(ok, "operator workflow validation failed")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def ident(value):
    require(isinstance(value, str) and cc.ID.fullmatch(value))
    return value


def regular(path, directory=False):
    st = path.lstat()
    require(not path.is_symlink() and not (getattr(st, "st_file_attributes", 0) & 0x400))
    require(stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode))
    return path


def session_dir(home, session):
    return home / ("agent-session-" + digest(ident(session)))


def credential_path(root, project, agent):
    return root / ("actor-" + digest([ident(project), ident(agent)]) + ".credential")


def current_windows_sid():
    import csv
    import re
    p = subprocess.run(["whoami.exe", "/user", "/fo", "csv", "/nh"],
                       capture_output=True, timeout=30)
    require(p.returncode == 0)
    rows = list(csv.reader(p.stdout.decode("utf-8", errors="replace").splitlines()))
    require(len(rows) == 1 and len(rows[0]) == 2)
    sid = rows[0][1].strip()
    require(re.fullmatch(r"S-1-\d+(?:-\d+)+", sid))
    return sid


def verify_dacl(path, allowed):
    """Read the actual Windows DACL, not icacls display text or inherited assumptions.

    Require a present DACL with only allow ACEs for the approved principals.
    Each must have full access; directory rules must propagate to children.
    Unknown ACE types and an unprotected session directory fail closed.
    """
    import ctypes as ct
    from ctypes import wintypes as wt

    ptr = ct.c_void_p
    ptr_out = ct.POINTER(ptr)
    adv = ct.WinDLL("advapi32", use_last_error=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    named = adv.GetNamedSecurityInfoW
    named.argtypes = [wt.LPWSTR, wt.DWORD, wt.DWORD, ptr_out, ptr_out,
                      ptr_out, ptr_out, ptr_out]
    named.restype = wt.DWORD
    control_fn = adv.GetSecurityDescriptorControl
    control_fn.argtypes = [ptr, ct.POINTER(wt.WORD), ct.POINTER(wt.DWORD)]
    control_fn.restype = wt.BOOL
    info_fn = adv.GetAclInformation
    info_fn.argtypes = [ptr, ptr, wt.DWORD, wt.DWORD]
    info_fn.restype = wt.BOOL
    ace_fn = adv.GetAce
    ace_fn.argtypes = [ptr, wt.DWORD, ptr_out]
    ace_fn.restype = wt.BOOL
    sid_fn = adv.ConvertSidToStringSidW
    sid_fn.argtypes = [ptr, ptr_out]
    sid_fn.restype = wt.BOOL
    free = kernel.LocalFree
    free.argtypes = [ptr]
    free.restype = ptr

    class ACLSize(ct.Structure):
        _fields_ = [("count", wt.DWORD), ("used", wt.DWORD), ("free", wt.DWORD)]

    class AceHeader(ct.Structure):
        _fields_ = [("kind", wt.BYTE), ("flags", wt.BYTE), ("size", wt.WORD)]

    directory = path.is_dir()
    dacl, descriptor = ptr(), ptr()
    try:
        # SE_FILE_OBJECT=1; DACL_SECURITY_INFORMATION=4.
        status = named(str(path.absolute()), 1, 4, None, None, ct.byref(dacl),
                       None, ct.byref(descriptor))
        if status != 0:
            raise ValueError("ACL read failed (Windows code %d)" % status)
        require(bool(dacl.value) and bool(descriptor.value))
        control, revision = wt.WORD(), wt.DWORD()
        require(bool(control_fn(descriptor, ct.byref(control), ct.byref(revision))))
        # SE_DACL_PRESENT and, for session directory, SE_DACL_PROTECTED.
        require(control.value & 0x0004 and (not directory or control.value & 0x1000))
        info = ACLSize()
        require(bool(info_fn(dacl, ct.byref(info), ct.sizeof(info), 2)))
        require(0 < info.count <= 64)
        seen = set()
        for i in range(info.count):
            ace = ptr()
            require(bool(ace_fn(dacl, i, ct.byref(ace))) and bool(ace.value))
            header = AceHeader.from_address(ace.value)
            # ACCESS_ALLOWED_ACE_TYPE; header + mask + minimum SID.
            require(header.kind == 0 and header.size >= 16)
            mask = wt.DWORD.from_address(ace.value + 4).value
            sid_text = ptr()
            try:
                require(bool(sid_fn(ptr(ace.value + 8), ct.byref(sid_text))) and bool(sid_text.value))
                sid = ct.wstring_at(sid_text.value)
            finally:
                if sid_text.value:
                    free(sid_text)
            require(sid in allowed)
            # FILE_ALL_ACCESS; no inherit-only or no-propagate entries.
            require(mask & 0x001F01FF == 0x001F01FF and not header.flags & 0x0C)
            if directory:
                require(header.flags & 0x03 == 0x03 and not header.flags & 0x10)
            seen.add(sid)
        require(seen == allowed)
    finally:
        if descriptor.value:
            free(descriptor)


def protect_new_directory(path, principals):
    """Replace the entire DACL of a newly created, empty directory.
    Removing inherited ACEs alone can leave unrelated explicit ACEs.
    Never use this on an existing operator or session directory.
    """
    import ctypes as ct
    from ctypes import wintypes as wt
    require(not any(path.iterdir()))
    ptr = ct.c_void_p
    ptr_out = ct.POINTER(ptr)
    adv = ct.WinDLL("advapi32", use_last_error=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    convert = adv.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = [wt.LPCWSTR, wt.DWORD, ptr_out, ct.POINTER(wt.DWORD)]
    convert.restype = wt.BOOL
    get_dacl = adv.GetSecurityDescriptorDacl
    get_dacl.argtypes = [ptr, ct.POINTER(wt.BOOL), ptr_out, ct.POINTER(wt.BOOL)]
    get_dacl.restype = wt.BOOL
    apply = adv.SetNamedSecurityInfoW
    apply.argtypes = [wt.LPWSTR, wt.DWORD, wt.DWORD, ptr, ptr, ptr, ptr]
    apply.restype = wt.DWORD
    free = kernel.LocalFree
    free.argtypes = [ptr]
    free.restype = ptr

    # Protected DACL with exact two inheritable full-access allow entries.
    # SID strings come only from the current Windows identity and SYSTEM.
    sddl = "D:P" + "".join("(A;OICI;FA;;;" + sid + ")" for sid in principals)
    descriptor, dacl = ptr(), ptr()
    size = wt.DWORD()
    present, defaulted = wt.BOOL(), wt.BOOL()
    try:
        require(bool(convert(sddl, 1, ct.byref(descriptor), ct.byref(size))))
        require(bool(get_dacl(descriptor, ct.byref(present), ct.byref(dacl), ct.byref(defaulted)))
                and present.value and dacl.value)
        # SE_FILE_OBJECT; DACL_SECURITY_INFORMATION | PROTECTED_DACL_SECURITY_INFORMATION.
        status = apply(str(path.absolute()), 1, 0x80000004, None, None, dacl, None)
        if status != 0:
            raise ValueError("ACL creation failed (Windows code %d)" % status)
    finally:
        if descriptor.value:
            free(descriptor)


def windows_acl(paths, *, create=False):
    """Protect one newly-created session directory; verify native DACLs.
    No token or route in a process argument or returned diagnostic.
    """
    require(os.name == "nt" and bool(paths))
    for path in paths:
        regular(path, directory=path.is_dir())
    sid = current_windows_sid()
    principals = list(dict.fromkeys([sid, "S-1-5-18"]))
    if create:
        require(len(paths) == 1 and paths[0].is_dir())
        protect_new_directory(paths[0], principals)
    for path in paths:
        verify_dacl(path, set(principals))


class AttachedQueue(cc.Queue):
    """Attach existing operator database, without schema initialization/recovery."""
    def __init__(self, home):
        regular(home, True)
        self.path = regular(home / ac.DB)
        regular(home / ac.CONFIG)


def policy(home):
    path = home / ac.POLICY
    if not path.exists():
        require(not path.is_symlink())
        return {"version": 1, "grants": []}
    data = ac.read_json(regular(path))
    require(isinstance(data, dict) and set(data) == {"version", "grants"}
            and type(data["version"]) is int and data["version"] == 1
            and isinstance(data["grants"], list) and len(data["grants"]) <= 256)
    seen = set()
    for g in data["grants"]:
        require(isinstance(g, dict) and set(g) == ac.GRANT_FIELDS)
        ident(g["project"]); ident(g["agent"])
        require(g["role"] in ("worker", "coordinator")
                and all(isinstance(g[k], str) and ac.DIGEST.fullmatch(g[k])
                        for k in ("token_sha256", "route_sha256"))
                and type(g["expires_at"]) is int and g["expires_at"] > 0)
        ac.checked_list(g["actions"], ac.ACTIONS)
        ac.checked_list(g["recipients"])
        ac.checked_list(g["event_types"], cc.TYPES if g["role"] == "coordinator" else ac.WORKER_TYPES)
        require(g["agent"] not in g["recipients"]
                and (g["role"] != "worker" or "pause-project" not in g["actions"])
                and g["token_sha256"] not in seen)
        seen.add(g["token_sha256"])
    return data


def write_json(path, value):
    """Same-directory atomic replacement. Policy holds digests, not tokens."""
    if path.exists() or path.is_symlink():
        regular(path)
    payload = json.dumps(value, sort_keys=True).encode("utf-8")
    require(len(payload) <= 262144)  # Existing scoped CLI bounded JSON reader.
    fd, name = tempfile.mkstemp(prefix=".cc-ow-", suffix=".tmp", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def replace_policy(home, old, new):
    # All helpers serialize via existing Queue.db (BEGIN IMMEDIATE).
    # Independent manual file editors are unsupported; detect stale snapshot.
    require(policy(home) == old and len(new["grants"]) <= 256)
    write_json(home / ac.POLICY, new)


def paused(c):
    row = c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()
    require(row is not None and row[0] == "1")


def role_spec(spec):
    require(isinstance(spec, dict) and set(spec) == ROLE_FIELDS)
    ident(spec["project"]); ident(spec["agent"])
    require(spec["role"] in ("coordinator", "worker"))
    ac.checked_list(spec["actions"], SESSION_ACTIONS)
    ac.checked_list(spec["recipients"])
    ac.checked_list(spec["event_types"], cc.TYPES if spec["role"] == "coordinator" else ac.WORKER_TYPES)
    require(bool(spec["actions"]) and spec["agent"] not in spec["recipients"])
    require(("send" in spec["actions"]) == bool(spec["recipients"])
            and ("send" in spec["actions"]) == bool(spec["event_types"]))
    return spec


def scope(c, home, spec):
    """Legacy only; fingerprint the already registered source and routes.
    The actual CLI still independently validates authentication and event pins.
    """
    project = spec["project"]
    deny_managed(c, project)
    source = ac.sources_for(home, project)[0]
    require(isinstance(source.get("repository"), str) and cc.REPO.fullmatch(source["repository"])
            and isinstance(source.get("branch", "main"), str) and cc.ID.fullmatch(source.get("branch", "main"))
            and isinstance(source.get("event_directory", "events"), str)
            and isinstance(source.get("checkout"), str))
    import re
    require(re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", source.get("event_directory", "events")))
    require(Path(source["checkout"]).is_dir())
    routes = {}
    for agent in [spec["agent"], *spec["recipients"]]:
        row = c.execute("SELECT url FROM agents WHERE project=? AND id=?", (project, agent)).fetchone()
        require(row is not None and isinstance(row[0], str) and cc.CHAT.fullmatch(row[0]))
        routes[agent] = route_digest(row[0])
    return source, routes


def validate_plan(plan):
    require(isinstance(plan, dict) and set(plan) == PLAN_FIELDS)
    ident(plan["session"])
    require(type(plan["ttl_minutes"]) is int and 1 <= plan["ttl_minutes"] <= MAX_MINUTES)
    require(isinstance(plan["grants"], list) and 1 <= len(plan["grants"]) <= 64)
    keys = set()
    for spec in plan["grants"]:
        role_spec(spec)
        key = (spec["project"], spec["agent"])
        require(key not in keys)
        keys.add(key)
    return plan


def manifest(home, session):
    root = regular(session_dir(home, session), True)
    path = regular(root / "session.json")
    windows_acl([root, path])
    data = ac.read_json(path)
    require(isinstance(data, dict) and set(data) == {"version", "session", "issued_at", "expires_at", "revoked_at", "actors"}
            and type(data["version"]) is int and data["version"] == 1 and data["session"] == session
            and type(data["issued_at"]) is int and type(data["expires_at"]) is int
            and 0 < data["expires_at"] - data["issued_at"] <= MAX_MINUTES*60
            and (data["revoked_at"] is None or type(data["revoked_at"]) is int)
            and isinstance(data["actors"], list) and 1 <= len(data["actors"]) <= 64)
    keys, digests = set(), set()
    for a in data["actors"]:
        require(isinstance(a, dict) and set(a) == {"spec", "token_sha256", "grant_digest", "scope_digest"})
        spec = role_spec(a["spec"])
        key = (spec["project"], spec["agent"])
        require(key not in keys and all(isinstance(a[k], str) and ac.DIGEST.fullmatch(a[k])
                for k in ("token_sha256", "grant_digest", "scope_digest"))
                and a["token_sha256"] not in digests)
        keys.add(key); digests.add(a["token_sha256"])
    return root, data


def provision(home, plan, *, approved=False):
    require(approved is True and os.name == "nt")
    plan = validate_plan(plan)
    root = session_dir(home, plan["session"])
    q = AttachedQueue(home)
    created = []
    published = False
    root_created = False
    try:
        with q.db() as c:
            paused(c)
            old = policy(home)
            require(not root.exists() and not root.is_symlink()
                    and len(old["grants"]) + len(plan["grants"]) <= 256)
            existing = {(g["project"], g["agent"]) for g in old["grants"]}
            require(not any((g["project"], g["agent"]) in existing for g in plan["grants"]))
            scopes = [scope(c, home, spec) for spec in plan["grants"]]
            now = int(time.time())
            expiry = now + 60 * plan["ttl_minutes"]
            root.mkdir()
            root_created = True
            windows_acl([root], create=True)
            actors, grants = [], []
            for spec, (source, routes) in zip(plan["grants"], scopes):
                token = secrets.token_urlsafe(32)
                token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
                require(not any(g["token_sha256"] == token_hash for g in old["grants"] + grants))
                grant = dict(spec, token_sha256=token_hash, route_sha256=routes[spec["agent"]],
                             expires_at=expiry)
                cred = credential_path(root, spec["project"], spec["agent"])
                with cred.open("x", encoding="ascii") as f:
                    created.append(cred)
                    f.write(token)
                del token
                grants.append(grant)
                actors.append(dict(spec=spec, token_sha256=token_hash, grant_digest=digest(grant),
                                   scope_digest=digest([source, routes])))
            path = root / "session.json"
            write_json(path, dict(version=1, session=plan["session"], issued_at=now,
                                  expires_at=expiry, revoked_at=None, actors=actors))
            created.append(path)
            windows_acl([root, *created])
            require(all(digest(list(scope(c, home, spec))) == actor["scope_digest"]
                        for spec, actor in zip(plan["grants"], actors)))
            replace_policy(home, old, {"version": 1, "grants": old["grants"] + grants})
            published = True
        return {"result": "PROVISIONED", "session": plan["session"], "expires_at": expiry,
                "actors": plan["grants"], "mode": "MANUAL_ONLY", "readiness": "UNKNOWN"}
    except Exception:
        # Never remove a pre-existing directory; after authority publication
        # retain exact manifest for explicit revoke/recovery.
        if root_created and not published:
            for path in reversed(created):
                path.unlink(missing_ok=True)
            root.rmdir()
        raise


def owned_grant(data, actor):
    matches = [g for g in data["grants"] if g["token_sha256"] == actor["token_sha256"]]
    require(len(matches) <= 1)
    if not matches:
        return None
    require(hmac.compare_digest(digest(matches[0]), actor["grant_digest"]))
    return matches[0]


def revoke(home, session, *, approved=False):
    require(approved is True and os.name == "nt")
    q = AttachedQueue(home)
    with q.db() as c:
        paused(c)
        root, data = manifest(home, session)
        old = policy(home)
        owned = {a["token_sha256"] for a in data["actors"] if owned_grant(old, a) is not None}
        paths = []
        for a in data["actors"]:
            spec = a["spec"]
            path = credential_path(root, spec["project"], spec["agent"])
            if path.exists() or path.is_symlink():
                paths.append(regular(path))
        replace_policy(home, old, {"version": 1,
                                  "grants": [g for g in old["grants"] if g["token_sha256"] not in owned]})
        for path in paths:
            path.unlink()
        data["revoked_at"] = data["revoked_at"] or int(time.time())
        write_json(root / "session.json", data)
    return {"result": "REVOKED", "session": session, "revoked_at": data["revoked_at"],
            "removed_grants": len(owned), "remaining_credentials": 0}


def audit(home, session):
    require(os.name == "nt")
    q = AttachedQueue(home)
    with q.db() as c:
        root, data = manifest(home, session)
        current = policy(home)
        rows = []
        for a in data["actors"]:
            spec = a["spec"]
            cred = credential_path(root, spec["project"], spec["agent"])
            try:
                g = owned_grant(current, a)
                if g is None:
                    state = "REVOKED" if data["revoked_at"] else "NO_AUTHORITY"
                elif data["revoked_at"]:
                    state = "CONFLICT"
                elif time.time() >= g["expires_at"]:
                    state = "EXPIRED"
                elif digest(list(scope(c, home, spec))) != a["scope_digest"]:
                    state = "SCOPE_CHANGED"
                elif not cred.is_file() or cred.is_symlink():
                    state = "CREDENTIAL_MISSING"
                else:
                    # Audit never opens credential content.
                    windows_acl([root, cred])
                    state = "ACTIVE_POLICY"
            except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, subprocess.SubprocessError):
                state = "CONFLICT_OR_SCOPE_UNAVAILABLE"
            rows.append(dict(spec, state=state, credential_present=cred.is_file()))
        return {"result": "FOUND", "session": session, "issued_at": data["issued_at"],
                "expires_at": data["expires_at"], "revoked_at": data["revoked_at"], "actors": rows,
                "mode": "MANUAL_ONLY", "readiness": "UNKNOWN"}


def main(argv=None):
    parser = ac.AgentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=ac.OPERATOR_HOME)
    subs = parser.add_subparsers(dest="action", required=True)
    p = subs.add_parser("provision")
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--approve", action="store_true")
    for action in ("audit", "revoke"):
        p = subs.add_parser(action)
        p.add_argument("--session", required=True)
        if action == "revoke":
            p.add_argument("--approve", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "provision":
            require(args.approve)
            result = provision(args.home, ac.read_json(regular(args.plan)), approved=True)
        elif args.action == "revoke":
            result = revoke(args.home, args.session, approved=args.approve)
        else:
            result = audit(args.home, args.session)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, sqlite3.Error,
            subprocess.SubprocessError, OverflowError):
        print(json.dumps(ERROR))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
