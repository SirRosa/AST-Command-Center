"""DEC-008: opt-in admission-only fixture fence over the existing Queue.
Trusted operator/library surface. No new CLI, dispatcher, real routes or delivery.
No isolation from the trusted OS account or direct database/code modification.
"""
import hashlib
import hmac
import json
import re
import time
from dataclasses import dataclass

import command_center as cc

PREFIX="ingress-managed:"
MODE="FIXTURE_ADMISSION_ONLY"
DIGEST=re.compile(r"[a-f0-9]{64}")


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def managed(c,project):
    # Persistent settings marker: missing companion tables/row is an error,
    # never an automatic downgrade to legacy.
    return c.execute("SELECT 1 FROM settings WHERE key=?",(PREFIX+project,)).fetchone() is not None


def deny_managed(c,project):
    cc.require(not managed(c,project),"managed project is admission-only")


def project_row(c,project):
    row=c.execute("SELECT * FROM gi_projects WHERE project=?",(project,)).fetchone()
    marker=c.execute("SELECT value FROM settings WHERE key=?",(PREFIX+project,)).fetchone()
    cc.require(row is not None and row["mode"] in (MODE,"FIXTURE_TURN_BINDING")
               and marker is not None and marker[0]==row["mode"],"managed ingress configuration unavailable")
    return row


def schema(c):
    # Do NOT use executescript inside Queue.db (implicit commit).
    c.execute("""CREATE TABLE IF NOT EXISTS gi_projects(
        project TEXT PRIMARY KEY,mode TEXT NOT NULL,epoch INTEGER NOT NULL,
        gate INTEGER NOT NULL CHECK(gate IN (0,1)),source_digest TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS gi_grants(
        credential_id TEXT PRIMARY KEY,project TEXT NOT NULL,agent TEXT NOT NULL,
        generation TEXT NOT NULL,route_digest TEXT NOT NULL,grant_digest TEXT NOT NULL,
        epoch INTEGER NOT NULL,revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN (0,1)))""")
    c.execute("""CREATE TABLE IF NOT EXISTS gi_receipts(
        event_id TEXT PRIMARY KEY,project TEXT NOT NULL,sender TEXT NOT NULL,
        generation TEXT NOT NULL,credential_id TEXT NOT NULL,epoch INTEGER NOT NULL,
        route_digest TEXT NOT NULL,source_digest TEXT NOT NULL,repository TEXT NOT NULL,
        commit_sha TEXT NOT NULL,event_path TEXT NOT NULL,blob_sha TEXT NOT NULL,
        body_digest TEXT NOT NULL,admission_seq INTEGER NOT NULL)""")
    # Receipts are append-only under updated application code, including
    # accidental direct UPDATE/DELETE. Not a defense against DB-owner writes.
    c.execute("""CREATE TRIGGER IF NOT EXISTS gi_receipt_no_update BEFORE UPDATE ON gi_receipts
        BEGIN SELECT RAISE(ABORT,'immutable admission receipt'); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS gi_receipt_no_delete BEFORE DELETE ON gi_receipts
        BEGIN SELECT RAISE(ABORT,'immutable admission receipt'); END""")


def paused(c):
    cc.require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1",
               "operator must pause first")


def source_digest(source):
    cc.require(isinstance(source,dict),"invalid trusted source")
    return digest(source)


def fixture_boundary(c,project,*,allowed_handoff=None):
    from chat_lifecycle import fixture_url
    paused(c)
    agents=c.execute("SELECT * FROM agents WHERE project=?",(project,)).fetchall()
    cc.require(bool(agents),"project has no registered agents")
    for a in agents:
        fixture_url(a["url"])
        cc.require(a["state"]=="IDLE" and a["correlation"] is None,"unsettled agent")
    cc.require(not c.execute("""SELECT 1 FROM events WHERE project=? AND
        (lease IS NOT NULL OR state IN ('DISPATCHING','UNCERTAIN') OR
        (local_resume=1 AND state='QUEUED'))""",(project,)).fetchone(),"unsettled event")
    cc.require(not c.execute("SELECT 1 FROM resource_locks WHERE project=?",(project,)).fetchone(),
               "unsettled resource")
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cl_generations'").fetchone():
        cc.require(not c.execute("""SELECT 1 FROM cl_generations WHERE project=?
            AND state IN ('PREPARED','STAGED','UNCERTAIN')
            AND (? IS NULL OR request_id!=?)""",(project,allowed_handoff,allowed_handoff)).fetchone(),"unsettled handoff")
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cc_resume_intents'").fetchone():
        cc.require(not c.execute("""SELECT 1 FROM cc_resume_intents WHERE project=?
            AND state IN ('PENDING_APPROVAL','PROMOTED','UNCERTAIN')""",(project,)).fetchone(),"unsettled resume")


def enable_fixture(q,source,*,operator_confirmed=False):
    """One-way opt-in; admission closed initially; no production migration.
    Source must be the operator's exact trusted configuration, not agent input.
    """
    cc.require(operator_confirmed is True,"explicit operator authorization required")
    project=source["project"]
    cc.require(isinstance(project,str) and cc.ID.fullmatch(project),"invalid project")
    with q.db() as c:
        fixture_boundary(c,project)
        cc.require(not managed(c,project),"managed project already enabled")
        schema(c)
        c.execute("INSERT INTO gi_projects VALUES(?,?,1,0,?)",(project,MODE,source_digest(source)))
        c.execute("INSERT INTO settings VALUES(?,?)",(PREFIX+project,MODE))
        return {"mode":MODE,"epoch":1,"gate":"CLOSED"}


def credential_id(grant):
    value=grant.get("token_sha256")
    cc.require(isinstance(value,str) and DIGEST.fullmatch(value),"invalid credential")
    return hashlib.sha256(("gi-credential:"+value).encode()).hexdigest()


def active_binding(c,grant):
    from chat_lifecycle import fixture_url,resolve_generation
    from cc_requests import route_digest
    a=c.execute("SELECT url FROM agents WHERE project=? AND id=?",
                (grant["project"],grant["agent"])).fetchone()
    cc.require(a is not None,"actor not registered")
    fixture_url(a["url"])
    route=route_digest(a["url"])
    cc.require(route==grant["route_sha256"],"actor route changed")
    generation=resolve_generation(c,grant["project"],grant["agent"],route)
    cc.require(generation is not None,"unknown active generation")
    meta=c.execute("SELECT role FROM cl_generations WHERE generation=?",(generation,)).fetchone()
    cc.require(meta is not None and meta["role"]==grant["role"],"actor role changed")
    return generation,route


def approve_grant(q,grant,*,operator_confirmed=False):
    """Local operator approves exact existing application grant, never a secret
    or caller-supplied generation. No reusing credential across epochs.
    Actual admission independently authenticates the current policy file.
    """
    cc.require(operator_confirmed is True,"explicit operator authorization required")
    with q.db() as c:
        project=grant["project"]
        cc.require(managed(c,project),"project not managed")
        fixture_boundary(c,project)
        p=project_row(c,project)
        cc.require(p["gate"]==0 and "send" in grant["actions"]
                   and time.time()<grant["expires_at"],"grant not eligible for approval")
        generation,route=active_binding(c,grant)
        cid=credential_id(grant)
        cc.require(not c.execute("SELECT 1 FROM gi_grants WHERE credential_id=?",(cid,)).fetchone(),
                   "credential already used")
        c.execute("INSERT INTO gi_grants VALUES(?,?,?,?,?,?,?,0)",
                  (cid,project,grant["agent"],generation,route,digest(grant),p["epoch"]))
        return {"generation":generation,"epoch":p["epoch"],"status":"APPROVED"}


def open_fixture(q,project,*,operator_confirmed=False):
    cc.require(operator_confirmed is True,"explicit operator authorization required")
    with q.db() as c:
        cc.require(managed(c,project),"project not managed")
        fixture_boundary(c,project)
        p=project_row(c,project)
        cc.require(p["gate"]==0 and c.execute("""SELECT 1 FROM gi_grants
            WHERE project=? AND epoch=? AND revoked=0""",(project,p["epoch"])).fetchone(),
            "no approved current grant")
        c.execute("UPDATE gi_projects SET gate=1 WHERE project=?",(project,))
        if p["mode"]=="FIXTURE_TURN_BINDING":
            from generation_cutover import require_fresh_grants
            require_fresh_grants(q,c,project)
        return {"mode":p["mode"],"epoch":p["epoch"],"gate":"OPEN_ADMISSION_ONLY" if p["mode"]==MODE else "OPEN_FIXTURE_TURNS"}


def close_fixture(q,project,*,operator_confirmed=False):
    """Close + advance epoch atomically. All older approvals are stale;
    reopen requires new credentials. No downgrade or epoch reuse.
    """
    cc.require(operator_confirmed is True,"explicit operator authorization required")
    with q.db() as c:
        cc.require(managed(c,project),"project not managed")
        p=project_row(c,project)
        c.execute("UPDATE settings SET value='1' WHERE key='paused'")
        c.execute("UPDATE gi_projects SET gate=0,epoch=epoch+1 WHERE project=?",(project,))
        return {"mode":p["mode"],"epoch":p["epoch"]+1,"gate":"CLOSED"}


def revoke_grant(q,grant,*,operator_confirmed=False):
    """Revocation is a SQLite fence, not merely editing the policy file."""
    cc.require(operator_confirmed is True,"explicit operator authorization required")
    with q.db() as c:
        project=grant["project"]
        cc.require(managed(c,project),"project not managed")
        p=project_row(c,project)
        row=c.execute("SELECT project FROM gi_grants WHERE credential_id=?",(credential_id(grant),)).fetchone()
        cc.require(row is not None and row["project"]==project,"grant unknown")
        c.execute("UPDATE gi_grants SET revoked=1 WHERE credential_id=?",(credential_id(grant),))
        c.execute("UPDATE settings SET value='1' WHERE key='paused'")
        c.execute("UPDATE gi_projects SET gate=0,epoch=epoch+1 WHERE project=?",(project,))
        return {"mode":p["mode"],"epoch":p["epoch"]+1,"gate":"CLOSED"}


def scoped_binding(c,grant,action):
    """Called after existing ScopedQueue authentication. All managed actions
    besides send/status are denied in this deliberately incomplete slice.
    """
    project=grant["project"]
    if not managed(c,project):
        return None
    cc.require(action in ("send","status"),"managed action unavailable")
    p=project_row(c,project)
    cc.require(p["gate"]==1,"ingress gate closed")
    generation,route=active_binding(c,grant)
    cid=credential_id(grant)
    row=c.execute("SELECT * FROM gi_grants WHERE credential_id=?",(cid,)).fetchone()
    cc.require(row is not None and not row["revoked"] and row["project"]==project
               and row["agent"]==grant["agent"] and row["generation"]==generation
               and row["route_digest"]==route and row["epoch"]==p["epoch"]
               and hmac.compare_digest(row["grant_digest"],digest(grant))
               and time.time()<grant["expires_at"],"grant not approved for current generation/epoch")
    return (generation,route,cid,p["epoch"],p["source_digest"])


@dataclass(frozen=True)
class Pin:
    source_digest: str
    repository: str
    commit: str
    path: str
    blob: str
    body_digest: str
    binding: tuple
    attempt: str | None = None


def unique_pairs(items):
    result={}
    for k,v in items:
        cc.require(k not in result,"duplicate event key")
        result[k]=v
    return result


def regular_blob(checkout,commit,path):
    listing=cc.git(checkout,"ls-tree",commit,"--",path)
    cc.require(len(listing.splitlines())==1 and listing.split()[0] in ("100644","100755"),
               "not a regular Git file")
    obj=cc.git(checkout,"rev-parse",commit+":"+path)
    cc.require(cc.SHA.fullmatch(obj),"invalid blob pin")
    return obj


def verify_pin(sources,binding,reference):
    """Trusted verifier for scoped ingress. Fetch/pin before DB write lock;
    epoch, policy, source and generation revalidated during admission.
    """
    cc.require(len(sources)==1,"source missing or ambiguous")
    source=sources[0]
    sd=source_digest(source)
    cc.require(sd==binding[4],"source not approved")
    expected={k:reference[k] for k in ("project","sender","recipient","event_id",
                                      "correlation_id","release_correlation_id")}
    cc.require(source["project"]==expected["project"] and source["repository"]==reference["repository"],
               "source mismatch")
    commit,path=reference["commit"],reference["path"]
    context=cc.fetch_source(source)
    event=cc.read_source_event(context,path,commit)
    cc.require(event["schema_version"]==2,"managed ingress requires v2")
    cc.require(all(event["project_id" if k=="project" else k]==v for k,v in expected.items()),
               "event identity mismatch")
    checkout=context[0]
    obj=regular_blob(checkout,commit,path)
    strict=cc.validate(json.loads(cc.git(checkout,"show",commit+":"+path),object_pairs_hook=unique_pairs),
                       reference["repository"])
    cc.require(strict==event,"event content mismatch")
    doc=event["document"]
    regular_blob(checkout,doc["commit"],doc["path"])
    attempt=reference.get("fixture_attempt")
    cc.require((event["release_turn"] and isinstance(attempt,str)
                and re.fullmatch(r"[a-f0-9]{48}",attempt))
               or (not event["release_turn"] and attempt is None),
               "explicit fixture release attempt required")
    return event,Pin(sd,reference["repository"],commit,path,obj,digest(event),binding,attempt)


def guard(c,event,repo,body_digest,proof):
    """Central transactional gate. Raw/legacy ingress passes proof=None.
    Proof is internal trusted scoped code, not exposed to an agent endpoint.
    Return receipt inputs only for current authorized, verified pinned v2.
    """
    project=event["project_id"]
    if not managed(c,project):
        cc.require(proof is None,"ingress mode changed")
        return None
    cc.require(proof is not None,"managed event requires scoped admission")
    grant,pin,sources=proof
    cc.require(type(pin) is Pin and len(sources)==1,"verified pin required")
    binding=scoped_binding(c,grant,"send")
    cc.require(binding==pin.binding and source_digest(sources[0])==pin.source_digest==binding[4],
               "admission binding changed")
    generation,route,cid,epoch,sd=binding
    from generation_turns import enabled
    turn_mode=enabled(c,project)
    allowed=("TASK_ASSIGNED","REPORT_READY") if not event["release_turn"] else (
        ("REPORT_READY","CHECKPOINT_READY","TURN_RELEASED") if turn_mode else ())
    cc.require(event["schema_version"]==2 and event["type"] in allowed
               and not event["requires_user"],"unsupported managed event")
    cc.require((event["release_turn"] and isinstance(pin.attempt,str)
                and re.fullmatch(r"[a-f0-9]{48}",pin.attempt))
               or (not event["release_turn"] and pin.attempt is None),"attempt binding required")
    cc.require(grant["project"]==project and grant["agent"]==event["sender"]
               and "send" in grant["actions"] and event["recipient"] in grant["recipients"]
               and event["type"] in grant["event_types"],"event outside grant")
    cc.require(pin.repository==repo==sources[0]["repository"] and pin.body_digest==body_digest
               and cc.SHA.fullmatch(pin.commit) and cc.SHA.fullmatch(pin.blob)
               and pin.path==sources[0].get("event_directory","events")+"/"+event["event_id"]+".json",
               "pin mismatch")
    from chat_lifecycle import fixture_url
    target=c.execute("SELECT url FROM agents WHERE project=? AND id=?",(project,event["recipient"])).fetchone()
    cc.require(target is not None,"target not registered")
    fixture_url(target["url"])
    return (event["event_id"],project,event["sender"],generation,cid,epoch,route,sd,repo,
            pin.commit,pin.path,pin.blob,body_digest)


def check_duplicate(c,event,receipt,previous):
    if receipt is None:
        return
    row=c.execute("SELECT * FROM gi_receipts WHERE event_id=?",(event["event_id"],)).fetchone()
    # Exact same originally accepted pin, identity and scope only. A newer
    # commit containing same file is fine for poll discovery, not a new receipt.
    cc.require(row is not None and tuple(row)[:-1]==receipt
               and row["admission_seq"]==previous["seq"],"admission receipt conflict")


def write_receipt(c,receipt,seq):
    if receipt is not None:
        c.execute("INSERT INTO gi_receipts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(*receipt,seq))


def poll_observation(c,source,event,blob_sha):
    """Return None for legacy (normal ingest); managed poll is read-only.
    No pending queue, no release, no notice; counts only.
    """
    project=event["project_id"]
    if not managed(c,project):
        return None
    p=project_row(c,project)
    cc.require(source_digest(source)==p["source_digest"],"source not approved")
    prev=c.execute("SELECT * FROM events WHERE id=?",(event["event_id"],)).fetchone()
    if prev is None:
        return "admission_required"
    cc.require(prev["project"]==project and prev["digest"]==digest(event)
               and prev["body"]==canonical(event),"event ID collision")
    receipt=c.execute("SELECT * FROM gi_receipts WHERE event_id=?",(event["event_id"],)).fetchone()
    if receipt is not None:
        cc.require(receipt["project"]==project and receipt["source_digest"]==p["source_digest"]
                   and receipt["repository"]==source["repository"] and receipt["blob_sha"]==blob_sha
                   and receipt["body_digest"]==prev["digest"] and receipt["admission_seq"]==prev["seq"],
                   "admitted source changed")
    # Existing pre-fence legacy rows are historical, never re-attributed.
    return "duplicates"
