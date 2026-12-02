"""Trusted script ingress and local-only resume promotion (DEC-002).
No transport; only Queue owns claim, finish and recovery.
"""
import argparse
import hashlib
import json
import math
import re
import sqlite3
import subprocess
import time
from pathlib import Path

from command_center import HOME, ID, REPO, SHA, LOCAL_RESUME_PREFIX, Queue, fetch_source, read_source_event, require, prompt

TTL_SECONDS = 900
CANCEL_REASONS = ("MANUAL_RESUME", "HANDOFF", "SERVICE_LIMIT", "CANCELLED",
                  "COMPLETED", "WAITING_DECISION", "BLOCKED")


def identifier(value):
    require(isinstance(value, str) and ID.fullmatch(value), "invalid identifier")
    return value


def load(home):
    home = Path(home)
    require((home / "queue.sqlite3").is_file(), "queue not initialized")
    config = json.loads((home / "config.json").read_text(encoding="utf-8"))
    require(isinstance(config, dict) and isinstance(config.get("sources"), list), "invalid configuration")
    return Queue(home / "queue.sqlite3"), config["sources"]


def verified_event(sources, *, project, sender, recipient, event_id,
                   correlation_id, release_correlation_id, repository, commit, path):
    for value in (project, sender, recipient, event_id, correlation_id):
        identifier(value)
    if release_correlation_id is not None:
        identifier(release_correlation_id)
    require(isinstance(repository, str) and REPO.fullmatch(repository), "invalid repository")
    require(isinstance(commit, str) and SHA.fullmatch(commit), "invalid commit")
    require(isinstance(path, str), "invalid path")
    matches = [
        s for s in sources if s.get("project") == project and s.get("repository") == repository
        and path == s.get("event_directory", "events") + "/" + event_id + ".json"
    ]
    require(len(matches) == 1, "source missing or ambiguous")
    e = read_source_event(fetch_source(matches[0]), path, commit)
    require(e["schema_version"] == 2, "explicit submission requires v2")
    expected = dict(project_id=project, sender=sender, recipient=recipient, event_id=event_id,
                    correlation_id=correlation_id, release_correlation_id=release_correlation_id)
    require(all(e[k] == v for k, v in expected.items()), "event identity mismatch")
    return e


def send(q, sources, **reference):
    if hasattr(q,"submit_pinned"):
        return q.submit_pinned(sources,**reference)
    e = verified_event(sources, **reference)
    accepted = q.ingest(e, reference["repository"])
    with q.db() as c:
        row = c.execute("SELECT state FROM events WHERE id=?", (e["event_id"],)).fetchone()
        # Admission status is distinct from queue/delivery state.
        state = row["state"]
    return dict(result="ACCEPTED" if accepted else "DUPLICATE",
                event_id=e["event_id"], queue_state=state)


def route_digest(url):
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def init_resume_metadata(c):
    # No payload, independent dispatcher or second delivery queue.
    c.execute("""CREATE TABLE IF NOT EXISTS cc_resume_intents (
        project TEXT NOT NULL, agent TEXT NOT NULL, release_id TEXT NOT NULL,
        checkpoint TEXT, checkpoint_seq INTEGER, route_digest TEXT,
        created REAL NOT NULL, expires REAL NOT NULL, state TEXT NOT NULL,
        reason TEXT, PRIMARY KEY(project,agent,release_id),
        UNIQUE(checkpoint))""")
    columns = {r[1] for r in c.execute("PRAGMA table_info(cc_resume_intents)")}
    for name, kind in (("promoted_event", "TEXT"), ("generation", "TEXT"), ("authorized", "INTEGER NOT NULL DEFAULT 0"), ("claim_at", "REAL")):
        if name not in columns:
            c.execute("ALTER TABLE cc_resume_intents ADD COLUMN "+name+" "+kind)
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS cc_resume_promoted_event ON cc_resume_intents(promoted_event)")


def resume_row(c, project, agent, release_id):
    return c.execute("SELECT * FROM cc_resume_intents WHERE project=? AND agent=? AND release_id=?",
                     (project, agent, release_id)).fetchone()


def conflict(c, project, agent, checkpoint, checkpoint_seq, route, now, expires, *, own_event=None, dispatch_corr=None, awaiting_corr=None):
    if now >= expires:
        return "EXPIRED"
    a = c.execute("SELECT state,url,correlation FROM agents WHERE project=? AND id=?", (project, agent)).fetchone()
    if a is None or route_digest(a["url"]) != route:
        return "ROUTING_CHANGED"
    # Release is not evidence of UI readiness. IDLE is only a necessary condition.
    if awaiting_corr is not None:
        if a["state"] not in ("DISPATCHING","UNCERTAIN") or a["correlation"]!=awaiting_corr:
            return "TURN_NOT_CONFIRMED"
    elif dispatch_corr is None:
        if a["state"] != "IDLE" or a["correlation"] is not None:
            return "AGENT_NOT_IDLE"
    elif a["state"] != "DISPATCHING" or a["correlation"] != dispatch_corr:
        return "AGENT_NOT_DISPATCHING"
    for row in c.execute("SELECT id,seq,body,state FROM events WHERE project=? ORDER BY seq", (project,)):
        if row["id"] in (checkpoint, own_event):
            continue
        e = json.loads(row["body"])
        inbound = e["recipient"] == agent
        outgoing = e["sender"] == agent
        if inbound and row["state"] in ("QUEUED", "DISPATCHING", "UNCERTAIN", "BLOCKED"):
            return "PENDING_INBOUND"
        # Conservatively invalidate on newer activity; it may be a task, decision,
        # handoff, completion, block, manual action recorded in GitHub, or a new turn.
        if row["seq"] > checkpoint_seq and (inbound or outgoing):
            return "NEWER_ACTIVITY"
    return None


def refresh(c, row, now):
    if row["state"]=="AWAITING_RECEIPT":
        from turn_budget import awaiting_fixture_receipt
        details=checkpoint_turn(c,row)
        if details is None:
            invalidate(c,row,"CHECKPOINT_UNVERIFIED")
        else:
            e,prior,body=details
            waiting=awaiting_fixture_receipt(c,prior,body)
            if prior["state"]=="DELIVERED":
                # Normal promotion still requires independent inactivity,
                # generation, current route and every existing guard.
                reason=conflict(c,row["project"],row["agent"],row["checkpoint"],
                                row["checkpoint_seq"],row["route_digest"],now,row["expires"])
                if reason:
                    invalidate(c,row,reason)
                else:
                    c.execute("UPDATE cc_resume_intents SET state='PENDING_APPROVAL' WHERE project=? AND agent=? AND release_id=?",
                              (row["project"],row["agent"],row["release_id"]))
            elif waiting:
                reason=conflict(c,row["project"],row["agent"],row["checkpoint"],
                                row["checkpoint_seq"],row["route_digest"],now,row["expires"],
                                own_event=prior["id"],awaiting_corr=row["release_id"])
                if reason:invalidate(c,row,reason)
            else:
                invalidate(c,row,"TURN_NOT_CONFIRMED")
        row=resume_row(c,row["project"],row["agent"],row["release_id"])
    if row["state"] in ("PENDING_APPROVAL", "PROMOTED", "INVALIDATED"):
        event = local_event(c,row["promoted_event"])
        if event is not None and event["state"] in ("DELIVERED","UNCERTAIN","CANCELLED"):
            c.execute("UPDATE cc_resume_intents SET state=?,reason=COALESCE(reason,?) WHERE project=? AND agent=? AND release_id=?",
                      (event["state"],event["detail"],row["project"],row["agent"],row["release_id"]))
        elif row["state"]!="INVALIDATED":
            corr = json.loads(event["body"])["correlation_id"] if event is not None and event["state"]=="DISPATCHING" else None
            reason = conflict(c, row["project"], row["agent"], row["checkpoint"],
                              row["checkpoint_seq"], row["route_digest"], now, row["expires"],
                              own_event=row["promoted_event"], dispatch_corr=corr)
            if reason: invalidate(c,row,reason)
        row = resume_row(c,row["project"],row["agent"],row["release_id"])
    return row


def resume_result(row, result):
    return dict(result=result, checkpoint_event_id=row["checkpoint"],
                resume_state=row["state"], reason=row["reason"])


def reserve_resume(q, sources, *, now=None, **reference):
    e = verified_event(sources, **reference)
    require(e["type"] == "CHECKPOINT_READY" and e["release_turn"] and not e["requires_user"],
            "resume requires a releasing checkpoint without user intervention")
    release = e["release_correlation_id"]
    project, agent = e["project_id"], e["sender"]
    now = time.time() if now is None else now
    # The exact verified checkpoint and its one-shot intent share the existing
    # Queue transaction. ScopedQueue enforces its grant on this ingress seam.
    with q.db() as c:
        from generation_ingress import deny_managed
        from turn_budget import awaiting_fixture_receipt
        deny_managed(c,project)
        init_resume_metadata(c)
        candidates=[]
        for row in c.execute("SELECT * FROM events WHERE project=? AND recipient=?",(project,agent)):
            body=json.loads(row["body"])
            if body["correlation_id"]==release:
                candidates.append((row,body))
        if len(candidates)!=1:
            return dict(result="REJECTED",checkpoint_event_id=e["event_id"],
                        resume_state="NOT_REGISTERED",reason="TURN_NOT_CONFIRMED")
        prior,body=candidates[0]
        waiting=awaiting_fixture_receipt(c,prior,body)
        if prior["state"]!="DELIVERED" and not waiting:
            return dict(result="REJECTED",checkpoint_event_id=e["event_id"],
                        resume_state="NOT_REGISTERED",reason="TURN_NOT_CONFIRMED")
        if body["task_id"]!=e["task_id"]:
            return dict(result="REJECTED",checkpoint_event_id=e["event_id"],
                        resume_state="NOT_REGISTERED",reason="TASK_MISMATCH")
        q._ingest_transaction(c,e,reference["repository"])
        previous=resume_row(c,project,agent,release)
        if previous:
            previous=refresh(c,previous,now)
            if previous["checkpoint"]==e["event_id"]:
                return resume_result(previous,"DUPLICATE")
            return resume_result(previous,"REJECTED")
        checkpoint=c.execute("SELECT seq FROM events WHERE id=?",(e["event_id"],)).fetchone()
        a=c.execute("SELECT state,url FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
        reason=None
        watermark=prior["claim_seq"]
        if watermark is None or watermark>=checkpoint["seq"]:
            reason="TURN_ORDER_UNKNOWN"
        if reason is None:
            for row in c.execute("SELECT id,body,state,seq FROM events WHERE project=? AND seq>? AND seq<?",
                                 (project,watermark,checkpoint["seq"])):
                other=json.loads(row["body"])
                if other["sender"]==agent and (other.get("release_turn") or other["type"]=="BLOCKED" or other["requires_user"]):
                    reason="COMPETING_RELEASE"
                    break
                if other["recipient"]==agent:
                    reason="NEWER_ACTIVITY"
                    break
        route=route_digest(a["url"]) if a else ""
        if reason is None:
            reason=conflict(c,project,agent,e["event_id"],checkpoint["seq"],route,now,now+TTL_SECONDS,
                            own_event=prior["id"] if waiting else None,awaiting_corr=release if waiting else None)
        state="INVALIDATED" if reason else "AWAITING_RECEIPT" if waiting else "PENDING_APPROVAL"
        c.execute("INSERT INTO cc_resume_intents(project,agent,release_id,checkpoint,checkpoint_seq,route_digest,created,expires,state,reason) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (project,agent,release,e["event_id"],checkpoint["seq"],route,now,now+TTL_SECONDS,state,reason))
        return resume_result(resume_row(c,project,agent,release),"REJECTED" if reason else "ACCEPTED")

def inspect_resume(q, project, agent, release, *, cancel=None, now=None):
    for value in (project, agent, release):
        identifier(value)
    require(cancel is None or cancel in CANCEL_REASONS, "invalid cancellation")
    now = time.time() if now is None else now
    with q.db() as c:
        from generation_ingress import deny_managed
        deny_managed(c,project)
        init_resume_metadata(c)
        row = resume_row(c, project, agent, release)
        if cancel is not None:
            require(c.execute("SELECT 1 FROM agents WHERE project=? AND id=?",
                              (project, agent)).fetchone() is not None, "unregistered agent")
            if row is None:
                # A manual action before registration must also prevent late re-registration.
                c.execute("INSERT INTO cc_resume_intents(project,agent,release_id,checkpoint,checkpoint_seq,route_digest,created,expires,state,reason) VALUES(?,?,?,NULL,NULL,NULL,?,?,?,?)",
                          (project, agent, release, now, now, "INVALIDATED", cancel))
            else:
                row=refresh(c,row,now)
                if row["state"] in ("AWAITING_RECEIPT","PENDING_APPROVAL","PROMOTED"):
                    invalidate(c,row,cancel)
            return resume_result(resume_row(c, project, agent, release), "ACCEPTED")
        require(row is not None, "unknown resume")
        return resume_result(refresh(c, row, now), "FOUND")


def local_event(c, event_id):
    if event_id is None:
        return None
    return c.execute("SELECT * FROM events WHERE id=? AND local_resume=1",(event_id,)).fetchone()


def intent_for(c, event_id):
    init_resume_metadata(c)
    return c.execute("SELECT * FROM cc_resume_intents WHERE promoted_event=?",(event_id,)).fetchone()


def invalidate(c, intent, reason):
    # A reserved lease is retained until positive no-effect evidence or reconciliation.
    # Never rewrite an uncertain or already delivered queue row.
    c.execute("UPDATE cc_resume_intents SET state='INVALIDATED',reason=? WHERE project=? AND agent=? AND release_id=?",
              (reason,intent["project"],intent["agent"],intent["release_id"]))
    event=local_event(c,intent["promoted_event"])
    if event is not None and event["state"]=="QUEUED":
        c.execute("UPDATE events SET state='CANCELLED',detail=?,lease=NULL,retry_after=0 WHERE id=?",(reason,event["id"]))
        c.execute("INSERT INTO log(event,action) VALUES(?,?)",(event["id"],"resume-cancel:"+reason))


def paused(c, project):
    return (c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]!="0"
            or c.execute("SELECT 1 FROM project_pauses WHERE project=?",(project,)).fetchone() is not None)


def ready(observation, project, agent, url, lifecycle_clear, max_age, generation=None):
    """Duck-typed CC-D Observation, validated in SQLite transaction.
    lifecycle_clear must come from trusted independent lifecycle evidence,
    not merely a visible composer, release event or a caller CLI argument.
    Fixture-only until separate live approval.
    """
    try:
        now=time.monotonic()
        target=observation.target
        observed=observation.observed_at
        g=observation.generation
        return (lifecycle_clear is True and re.fullmatch(r"http://127\.0\.0\.1:\d+/fixture/[a-z0-9-]+",url) is not None
                and target.project==project and target.agent==agent and target.url==url
                and observation.state=="READY" and isinstance(g,str) and 0<len(g)<=512
                and (generation is None or g==generation)
                and type(observed) in (int,float) and math.isfinite(observed)
                and type(max_age) in (int,float) and math.isfinite(max_age) and 0<max_age<=5
                and 0<=now-observed<=max_age
                and all(flag is True for flag in (observation.identity_verified,observation.turn_inactive,
                       observation.send_enabled,observation.service_unrestricted)))
    except (AttributeError,TypeError,ValueError,OverflowError):
        return False


def checkpoint_turn(c, intent):
    row=c.execute("SELECT * FROM events WHERE id=? AND local_resume=0",(intent["checkpoint"],)).fetchone()
    if row is None or row["seq"]!=intent["checkpoint_seq"] or row["state"] in ("BLOCKED","UNCERTAIN","CANCELLED"):
        return None
    e=json.loads(row["body"])
    if (e["schema_version"]!=2 or e["type"]!="CHECKPOINT_READY" or not e["release_turn"] or e["requires_user"]
            or e["sender"]!=intent["agent"] or e["project_id"]!=intent["project"]
            or e["release_correlation_id"]!=intent["release_id"]):
        return None
    prior=[]
    for p in c.execute("SELECT * FROM events WHERE project=? AND recipient=? AND seq<?",
                       (intent["project"],intent["agent"],row["seq"])):
        b=json.loads(p["body"])
        if b["correlation_id"]==intent["release_id"]:
            prior.append((p,b))
    if (len(prior)!=1 or prior[0][1]["task_id"]!=e["task_id"]
            or prior[0][0]["claim_seq"] is None or prior[0][0]["claim_seq"]>=row["seq"]):
        return None
    return e,prior[0][0],prior[0][1]


def checkpoint_body(c, intent):
    details=checkpoint_turn(c,intent)
    return details[0] if details is not None and details[1]["state"]=="DELIVERED" else None


def resume_targets(q):
    """Internal monitor discovery only. No READY assertion and no dispatch."""
    from generation_ingress import managed
    with q.db() as c:
        if c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]!="0":
            return []
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cc_resume_intents'").fetchone():
            return []
        return [dict(row) for row in c.execute("""SELECT DISTINCT a.project,a.id AS agent,a.url
                    FROM agents a JOIN cc_resume_intents i ON a.project=i.project AND a.id=i.agent
                    WHERE i.state IN ('AWAITING_RECEIPT','PENDING_APPROVAL','PROMOTED') AND i.expires>?
                    AND a.state='IDLE' AND a.correlation IS NULL
                    AND a.url LIKE 'http://127.0.0.1:%/fixture/%'
                    AND NOT EXISTS (SELECT 1 FROM project_pauses p WHERE p.project=a.project)
                    ORDER BY a.project,a.id""",(time.time(),)) if not managed(c,row["project"])]


def promote_resume(q, observation, *, lifecycle_clear=False, max_age=5.0):
    """Return one deterministic local event ID, or None. Idempotent under races.
    No CLI route to this hook. The trusted monitor must freshly observe the
    target and positively clear terminal/manual/service-limit conditions.
    """
    try:
        target=observation.target
        project,agent,url=target.project,target.agent,target.url
    except AttributeError:
        return None
    if not ready(observation,project,agent,url,lifecycle_clear,max_age):
        return None
    with q.db() as c:
        from generation_ingress import managed
        if managed(c,project):return None
        init_resume_metadata(c)
        if paused(c,project) or not ready(observation,project,agent,url,lifecycle_clear,max_age):
            return None
        a=c.execute("SELECT * FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
        if a is None or a["url"]!=url or a["state"]!="IDLE":
            return None
        # A second pending intent for one agent is an ambiguity, never two jobs.
        rows=c.execute("SELECT * FROM cc_resume_intents WHERE project=? AND agent=? AND state IN ('AWAITING_RECEIPT','PENDING_APPROVAL','PROMOTED')",
                       (project,agent)).fetchall()
        live=[r for r in (refresh(c,r,time.time()) for r in rows) if r["state"] in ("PENDING_APPROVAL","PROMOTED")]
        if len(live)!=1:
            return None
        intent=live[0]
        from turn_budget import resume_generation_matches
        if not resume_generation_matches(c,intent,observation):
            invalidate(c,intent,"GENERATION_CHANGED")
            return None
        if intent["state"]=="PROMOTED":
            event=local_event(c,intent["promoted_event"])
            if event is None or event["state"]!="QUEUED":
                return None
            if intent["generation"]!=observation.generation:
                invalidate(c,intent,"GENERATION_CHANGED")
                return None
            return event["id"]
        e=checkpoint_body(c,intent)
        if e is None:
            invalidate(c,intent,"CHECKPOINT_UNVERIFIED")
            return None
        key=json.dumps([project,agent,intent["release_id"],intent["checkpoint"]],separators=(",",":"))
        event_id=LOCAL_RESUME_PREFIX+hashlib.sha256(("event:"+key).encode()).hexdigest()
        correlation=LOCAL_RESUME_PREFIX+hashlib.sha256(("turn:"+key).encode()).hexdigest()
        # A local record is never accepted by public validate()/poll().
        body=dict(e,type="RESUME_LOCAL",event_id=event_id,sender=agent,recipient=agent,
                  correlation_id=correlation,release_turn=False,release_correlation_id=None,requires_user=False)
        canonical=json.dumps(body,sort_keys=True,separators=(",",":"))
        if c.execute("SELECT 1 FROM events WHERE id=?",(event_id,)).fetchone():
            invalidate(c,intent,"LOCAL_ID_COLLISION")
            return None
        seq=c.execute("SELECT COALESCE(MAX(seq),0)+1 FROM events").fetchone()[0]
        c.execute("""INSERT INTO events(id,project,recipient,body,digest,state,lease,detail,seq,local_resume)
                     VALUES(?,?,?,?,?,'QUEUED',NULL,NULL,?,1)""",
                  (event_id,project,agent,canonical,hashlib.sha256(canonical.encode()).hexdigest(),seq))
        c.execute("UPDATE cc_resume_intents SET state='PROMOTED',promoted_event=?,generation=? WHERE project=? AND agent=? AND release_id=?",
                  (event_id,observation.generation,project,agent,intent["release_id"]))
        c.execute("INSERT INTO log(event,action) VALUES(?,?)",(event_id,"resume-promoted"))
        return event_id


def check_resume(c, event, intent, observation, lifecycle_clear, max_age, *, claimed=False):
    from generation_ingress import managed
    if managed(c,event["project"]):return False
    if intent is None or intent["state"]!="PROMOTED" or intent["authorized"]:
        return False
    if checkpoint_body(c,intent) is None:
        invalidate(c,intent,"CHECKPOINT_UNVERIFIED")
        return False
    corr=json.loads(event["body"])["correlation_id"]
    reason=conflict(c,intent["project"],intent["agent"],intent["checkpoint"],intent["checkpoint_seq"],
                    intent["route_digest"],time.time(),intent["expires"],
                    own_event=event["id"],dispatch_corr=corr if claimed else None)
    if reason:
        invalidate(c,intent,reason)
        return False
    if paused(c,intent["project"]):
        return False
    a=c.execute("SELECT url FROM agents WHERE project=? AND id=?",(intent["project"],intent["agent"])).fetchone()
    if not ready(observation,intent["project"],intent["agent"],a["url"],lifecycle_clear,max_age):
        return False
    from turn_budget import resume_generation_matches
    if observation.generation!=intent["generation"] or not resume_generation_matches(c,intent,observation):
        invalidate(c,intent,"GENERATION_CHANGED")
        return False
    return True


def resume_claim_allowed(c,event,fixture,observation,lifecycle_clear,max_age):
    # Ordinary manual claim and the legacy HTTP interface cannot reserve resume.
    if not fixture or observation is None or lifecycle_clear is not True:
        return False
    return check_resume(c,event,intent_for(c,event["id"]),observation,lifecycle_clear,max_age)


def record_resume_claim(c,event_id):
    # Called only by Queue.claim once the actual reservation exists, in the
    # same transaction. An observation captured before claim cannot authorize.
    updated=c.execute("UPDATE cc_resume_intents SET claim_at=? WHERE promoted_event=? AND state='PROMOTED' AND authorized=0",
                      (time.monotonic(),event_id))
    require(updated.rowcount==1,"missing resume intent")


def authorize_resume(q,claim,observation,*,lifecycle_clear=False,max_age=5.0):
    """One-use pre-effect guard. False means no send. Persist authorization
    before returning True; crash after authorization remains UNCERTAIN.
    """
    with q.db() as c:
        event=local_event(c,claim.get("event_id"))
        if (event is None or event["state"]!="DISPATCHING" or event["lease"]!=claim.get("lease")
                or event["project"]!=claim.get("project") or claim.get("local_resume") is not True):
            return False
        from generation_ingress import managed
        if managed(c,event["project"]):return False
        from turn_budget import valid_claim
        if not valid_claim(c,event["project"],event["recipient"],event["id"]):return False
        intent=intent_for(c,event["id"])
        if intent is None:
            return False
        a=c.execute("SELECT url FROM agents WHERE project=? AND id=?",(event["project"],event["recipient"])).fetchone()
        if a is None or claim.get("url")!=a["url"] or claim.get("prompt")!=q.render_prompt(json.loads(event["body"])):
            return False
        if not check_resume(c,event,intent,observation,lifecycle_clear,max_age,claimed=True):
            return False
        if intent["claim_at"] is None or observation.observed_at<=intent["claim_at"]:
            return False
        if q.released_after_claim(c,event):
            invalidate(c,intent,"COMPETING_RELEASE")
            return False
        corr=json.loads(event["body"])["correlation_id"]
        if c.execute("""SELECT 1 FROM resource_requirements r WHERE r.project=? AND r.agent=? AND NOT EXISTS
                       (SELECT 1 FROM resource_locks l WHERE l.resource=r.resource AND l.project=r.project
                        AND l.agent=r.agent AND l.correlation=?)""",(event["project"],event["recipient"],corr)).fetchone():
            return False
        c.execute("UPDATE cc_resume_intents SET authorized=1 WHERE promoted_event=?",(event["id"],))
        c.execute("INSERT INTO log(event,action) VALUES(?,?)",(event["id"],"resume-authorized"))
        return True


def settle_resume(q,c,row,outcome,reason=None,*,reconciled=False):
    intent=intent_for(c,row["id"])
    released=q.released_after_claim(c,row)
    if outcome=="SENT" and not reconciled and (intent is None or not intent["authorized"]):
        outcome="UNCERTAIN"
        reason="UNAUTHORIZED_RESULT"
    if outcome=="NOT_SENT" and released:
        if reconciled:
            raise ValueError("matching release already received; resolve as SENT after verification")
        outcome="UNCERTAIN"
        reason="conflicting release"
    # Resume is deliberately one-shot even on positive NOT_SENT. Ordinary
    # tasks retain their retry behavior; an operator may resume manually.
    state={"SENT":"DELIVERED","NOT_SENT":"CANCELLED","UNCERTAIN":"UNCERTAIN"}[outcome]
    astate={"SENT":"IDLE" if released else "WORKING","NOT_SENT":"IDLE","UNCERTAIN":"UNCERTAIN"}[outcome]
    c.execute("UPDATE events SET state=?,lease=NULL,detail=?,retry_after=0 WHERE id=?",(state,reason,row["id"]))
    c.execute("UPDATE agents SET state=?,correlation=CASE WHEN ?='IDLE' THEN NULL ELSE correlation END WHERE project=? AND id=?",
              (astate,astate,row["project"],row["recipient"]))
    if astate=="IDLE":
        q.release_resources(c,row["project"],row["recipient"],json.loads(row["body"])["correlation_id"])
    if intent is not None:
        c.execute("UPDATE cc_resume_intents SET state=?,reason=COALESCE(reason,?) WHERE promoted_event=?",(state,reason,row["id"]))
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(row["id"],("manual-reconcile:" if reconciled else "resume-finish:")+outcome))


def finish_resume(q,c,row,outcome,reason):
    settle_resume(q,c,row,outcome,reason)


def reconcile_resume(q,c,row,outcome):
    settle_resume(q,c,row,outcome,reconciled=True)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo arbitrary argv, Git credentials, paths, or exception text.
        print(json.dumps({"result": "REJECTED", "reason": "INVALID_ARGUMENTS"}))
        raise SystemExit(2)


def add_reference(parser):
    for key in ("project", "sender", "recipient", "event-id", "correlation-id",
                "repository", "commit", "path"):
        parser.add_argument("--"+key, required=True)
    parser.add_argument("--release-correlation-id")


def execute(action, args):
    try:
        values = vars(args).copy()
        home = values.pop("home")
        values.pop("command", None)
        q, sources = load(home)
        if action == "send":
            result = send(q, sources, **values)
        elif action == "reserve":
            result = reserve_resume(q, sources, **values)
        else:
            result = inspect_resume(q, values["project"], values["agent"], values["release_correlation_id"],
                                    cancel=values.get("reason") if action == "cancel" else None)
    except (ValueError, KeyError, TypeError, AttributeError, OSError, sqlite3.Error,
            subprocess.SubprocessError):
        result = dict(result="REJECTED", reason="VALIDATION_OR_SOURCE_UNAVAILABLE")
    print(json.dumps(result, sort_keys=True))
    return 2 if result["result"] == "REJECTED" else 0
