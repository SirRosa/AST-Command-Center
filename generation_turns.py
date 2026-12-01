"""DEC-009 controlled fixture turns, one attempt per event/correlation.

No public CLI, HTTP or monitor dispatch entry. No retry, real route, resume,
cutover or external effect. Operator attestations are fixture-only.
"""
import hashlib
import json
import secrets
import command_center as cc
import generation_ingress as gi

MODE="FIXTURE_TURN_BINDING"


def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS gt_attempts(
        attempt TEXT PRIMARY KEY, event_id TEXT NOT NULL UNIQUE,
        project TEXT NOT NULL, agent TEXT NOT NULL, generation TEXT NOT NULL,
        route_digest TEXT NOT NULL, epoch INTEGER NOT NULL,
        correlation TEXT NOT NULL, task TEXT NOT NULL,
        event_digest TEXT NOT NULL, event_seq INTEGER NOT NULL,
        claim_seq INTEGER NOT NULL, lease_digest TEXT NOT NULL,
        phase TEXT NOT NULL CHECK(phase IN ('DISPATCHING','WORKING','UNCERTAIN','RELEASED','CANCELLED')),
        release_id TEXT UNIQUE, UNIQUE(project,correlation))""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS gt_attempt_identity BEFORE UPDATE ON gt_attempts
        WHEN NEW.attempt!=OLD.attempt OR NEW.event_id!=OLD.event_id OR NEW.project!=OLD.project
        OR NEW.agent!=OLD.agent OR NEW.generation!=OLD.generation OR NEW.route_digest!=OLD.route_digest
        OR NEW.epoch!=OLD.epoch OR NEW.correlation!=OLD.correlation OR NEW.task!=OLD.task
        OR NEW.event_digest!=OLD.event_digest OR NEW.event_seq!=OLD.event_seq
        OR NEW.claim_seq!=OLD.claim_seq OR NEW.lease_digest!=OLD.lease_digest
        OR (OLD.release_id IS NOT NULL AND NEW.release_id IS NOT OLD.release_id)
        BEGIN SELECT RAISE(ABORT,'immutable turn identity'); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS gt_attempt_no_delete BEFORE DELETE ON gt_attempts
        BEGIN SELECT RAISE(ABORT,'immutable turn history'); END""")


def enabled(c,project):
    return gi.managed(c,project) and gi.project_row(c,project)["mode"]==MODE


def enable_fixture(q,project,*,operator_confirmed=False):
    """Separate one-way opt-in while closed and quiescent.
    Existing admission receipts/history are preserved; legacy rows cannot claim.
    """
    cc.require(operator_confirmed is True,"explicit fixture authorization required")
    with q.db() as c:
        gi.fixture_boundary(c,project)
        p=gi.project_row(c,project)
        cc.require(gi.managed(c,project) and p["mode"]==gi.MODE and p["gate"]==0,
                   "close admission gate before turn opt-in")
        from chat_lifecycle import resolve_generation
        from cc_requests import route_digest
        for a in c.execute("SELECT id,url FROM agents WHERE project=?",(project,)):
            cc.require(resolve_generation(c,project,a["id"],route_digest(a["url"])) is not None,
                       "all fixture routes require active generation")
        schema(c)
        c.execute("UPDATE gi_projects SET mode=? WHERE project=?",(MODE,project))
        c.execute("UPDATE settings SET value=? WHERE key=?",(MODE,gi.PREFIX+project))
        return {"mode":MODE,"gate":"CLOSED"}


def route_binding(c,project,agent):
    from chat_lifecycle import fixture_url,resolve_generation
    from cc_requests import route_digest
    a=c.execute("SELECT * FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
    cc.require(a is not None,"unknown turn target")
    fixture_url(a["url"])
    route=route_digest(a["url"])
    generation=resolve_generation(c,project,agent,route)
    cc.require(generation is not None,"unknown turn generation")
    return a,generation,route


def unique_correlation(c,event):
    """v2 has no attempt ID: never permit a second claim or reused correlation.
    Legacy history and local resume records count too.
    """
    for row in c.execute("SELECT id,body FROM events WHERE project=?",(event["project_id"],)):
        if row["id"]!=event["event_id"]:
            cc.require(json.loads(row["body"])["correlation_id"]!=event["correlation_id"],
                       "correlation already used")


def eligible(c,row):
    if not enabled(c,row["project"]):
        return False
    p=gi.project_row(c,row["project"])
    if p["gate"]!=1 or row["local_resume"] or row["claim_seq"] is not None or row["lease"] is not None:
        return False
    if c.execute("SELECT 1 FROM gt_attempts WHERE project=? AND phase='UNCERTAIN'",(row["project"],)).fetchone():
        return False
    receipt=c.execute("SELECT * FROM gi_receipts WHERE event_id=?",(row["id"],)).fetchone()
    if (receipt is None or receipt["project"]!=row["project"]
        or receipt["body_digest"]!=row["digest"] or receipt["admission_seq"]!=row["seq"]):
        return False
    if c.execute("SELECT 1 FROM gt_attempts WHERE event_id=?",(row["id"],)).fetchone():
        return False
    try:
        a,generation,route=route_binding(c,row["project"],row["recipient"])
        if a["state"]!="IDLE" or a["correlation"] is not None or a["url"]!=row["url"]:
            return False
        if not c.execute("""SELECT 1 FROM gi_grants WHERE project=? AND agent=? AND generation=?
            AND route_digest=? AND epoch=? AND revoked=0""",
            (row["project"],row["recipient"],generation,route,p["epoch"])).fetchone():
            return False
        event=json.loads(row["body"])
        unique_correlation(c,event)
        if c.execute("SELECT 1 FROM gt_attempts WHERE project=? AND correlation=?",
                     (row["project"],event["correlation_id"])).fetchone():
            return False
    except ValueError:
        return False
    return True


def hash_lease(lease):
    return hashlib.sha256(lease.encode("ascii")).hexdigest()


def record_claim(c,row,event,lease,watermark):
    cc.require(eligible(c,row),"fixture turn not eligible")
    a,generation,route=route_binding(c,row["project"],row["recipient"])
    p=gi.project_row(c,row["project"])
    attempt=secrets.token_hex(24)
    c.execute("""INSERT INTO gt_attempts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'DISPATCHING',NULL)""",
              (attempt,row["id"],row["project"],row["recipient"],generation,route,p["epoch"],
               event["correlation_id"],event["task_id"],row["digest"],row["seq"],watermark,
               hash_lease(lease)))
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(row["id"],"fixture-turn-claimed"))
    return attempt


def attempt_for(c,row,attempt=None):
    cc.require(enabled(c,row["project"]),"managed turn mode unavailable")
    t=c.execute("SELECT * FROM gt_attempts WHERE event_id=?",(row["id"],)).fetchone()
    cc.require(t is not None and (attempt is None or t["attempt"]==attempt),"turn attempt mismatch")
    event=json.loads(row["body"])
    cc.require(t["project"]==row["project"] and t["agent"]==row["recipient"]
               and t["event_digest"]==row["digest"]==gi.digest(event)
               and t["event_seq"]==row["seq"] and t["claim_seq"]==row["claim_seq"]
               and t["correlation"]==event["correlation_id"] and t["task"]==event["task_id"],
               "turn identity changed")
    a,generation,route=route_binding(c,t["project"],t["agent"])
    cc.require(generation==t["generation"] and route==t["route_digest"]
               and a["correlation"]==t["correlation"],"turn generation/route changed")
    expected={"DISPATCHING":("DISPATCHING","DISPATCHING"),
              "WORKING":("DELIVERED","WORKING"),
              "UNCERTAIN":("UNCERTAIN","UNCERTAIN")}.get(t["phase"])
    cc.require(expected==(row["state"],a["state"]),"turn state mismatch")
    if t["phase"]=="DISPATCHING":
        cc.require(isinstance(row["lease"],str) and hash_lease(row["lease"])==t["lease_digest"],
                   "turn lease mismatch")
    else:
        cc.require(row["lease"] is None,"settled lease expected")
    cc.require(not c.execute("""SELECT 1 FROM resource_locks WHERE project=? AND agent=?
        AND correlation!=?""",(t["project"],t["agent"],t["correlation"])).fetchone(),
               "resource ownership mismatch")
    cc.require(not c.execute("""SELECT 1 FROM resource_requirements r WHERE r.project=? AND r.agent=?
        AND NOT EXISTS (SELECT 1 FROM resource_locks l WHERE l.resource=r.resource AND
        l.project=r.project AND l.agent=r.agent AND l.correlation=?)""",
        (t["project"],t["agent"],t["correlation"])).fetchone(),"missing turn resource")
    return t


def release_target(c,event,receipt,attempt):
    """Require explicit local fixture attempt AND unique one-shot correlation.
    No inference from current sender, time, or a later Git poll. The v2 body
    is unchanged; the scoped admission explicitly binds the local attempt.
    """
    if not event["release_turn"]:
        return None
    cc.require(receipt is not None and enabled(c,event["project_id"]),"managed release unavailable")
    t=c.execute("SELECT * FROM gt_attempts WHERE project=? AND correlation=?",
                (event["project_id"],event["release_correlation_id"])).fetchone()
    cc.require(t is not None and t["attempt"]==attempt
               and t["agent"]==event["sender"] and t["generation"]==receipt[3]
               and t["route_digest"]==receipt[6] and t["epoch"]==receipt[5]
               and t["task"]==event["task_id"] and t["release_id"] is None,
               "release binding mismatch")
    row=c.execute("SELECT * FROM events WHERE id=?",(t["event_id"],)).fetchone()
    cc.require(row is not None,"turn event missing")
    exact=attempt_for(c,row,t["attempt"])
    cc.require(exact["phase"] in ("DISPATCHING","WORKING","UNCERTAIN"),"turn already settled")
    return exact


def check_release_replay(c,event,attempt):
    if event["release_turn"]:
        t=c.execute("SELECT attempt FROM gt_attempts WHERE release_id=?",(event["event_id"],)).fetchone()
        cc.require(t is not None and t["attempt"]==attempt,"release attempt replay mismatch")


def apply_release(q,c,t,event_id):
    """After receipt/event insert, still in same transaction."""
    c.execute("UPDATE gt_attempts SET release_id=? WHERE attempt=?",(event_id,t["attempt"]))
    if t["phase"]=="WORKING":
        c.execute("UPDATE gt_attempts SET phase='RELEASED' WHERE attempt=?",(t["attempt"],))
        c.execute("UPDATE agents SET state='IDLE',correlation=NULL WHERE project=? AND id=?",
                  (t["project"],t["agent"]))
        q.release_resources(c,t["project"],t["agent"],t["correlation"])
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(event_id,"fixture-turn-release"))


def exact_release(c,t):
    if t["release_id"] is None:
        return False
    r=c.execute("""SELECT e.body,e.digest,e.seq,g.* FROM events e JOIN gi_receipts g
                    ON g.event_id=e.id WHERE e.id=?""",(t["release_id"],)).fetchone()
    cc.require(r is not None,"release receipt missing")
    e=json.loads(r["body"])
    cc.require(r["project"]==t["project"] and r["sender"]==t["agent"]
               and r["generation"]==t["generation"] and r["route_digest"]==t["route_digest"]
               and r["epoch"]==t["epoch"] and r["body_digest"]==r["digest"]==gi.digest(e)
               and r["admission_seq"]==r["seq"] and r["seq"]>t["claim_seq"]
               and e["release_turn"] and e["release_correlation_id"]==t["correlation"]
               and e["task_id"]==t["task"],"release receipt mismatch")
    return True


def settle(q,c,row,attempt,outcome,*,reconciled=False):
    t=attempt_for(c,row,attempt)
    cc.require(t["phase"]==("UNCERTAIN" if reconciled else "DISPATCHING"),"invalid turn phase")
    released=exact_release(c,t)
    if outcome=="NOT_SENT" and released:
        cc.require(not reconciled,"release conflicts with NOT_SENT reconciliation")
        outcome="UNCERTAIN"
    if outcome=="SENT":
        state,phase,astate="DELIVERED",("RELEASED" if released else "WORKING"),("IDLE" if released else "WORKING")
    elif outcome=="NOT_SENT":
        state,phase,astate="CANCELLED","CANCELLED","IDLE"
    else:
        state,phase,astate="UNCERTAIN","UNCERTAIN","UNCERTAIN"
        c.execute("UPDATE settings SET value='1' WHERE key='paused'")
    c.execute("UPDATE events SET state=?,lease=NULL,detail=NULL,retry_after=0 WHERE id=?",(state,row["id"]))
    c.execute("UPDATE gt_attempts SET phase=? WHERE attempt=?",(phase,t["attempt"]))
    c.execute("""UPDATE agents SET state=?,correlation=CASE WHEN ?='IDLE' THEN NULL ELSE correlation END
                 WHERE project=? AND id=?""",(astate,astate,t["project"],t["agent"]))
    if astate=="IDLE":
        q.release_resources(c,t["project"],t["agent"],t["correlation"])
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",
              (row["id"],("fixture-turn-reconcile:" if reconciled else "fixture-turn-finish:")+outcome))


def recover(q,c):
    """Called under Queue recovery transaction; never requeue an interrupted attempt."""
    rows=c.execute("SELECT * FROM events WHERE state='DISPATCHING'").fetchall()
    for row in rows:
        if gi.managed(c,row["project"]):
            t=attempt_for(c,row)
            settle(q,c,row,t["attempt"],"UNCERTAIN")
    for a in c.execute("SELECT project FROM agents WHERE state='DISPATCHING'"):
        cc.require(not gi.managed(c,a["project"]),"inconsistent managed in-flight state")


def claim_fixture(q,event_id,url,*,operator_confirmed=False):
    from chat_lifecycle import fixture_url
    cc.require(operator_confirmed is True,"fixture authorization required")
    fixture_url(url)
    return q.claim(True,available={url},event_id=event_id,_fixture_turn=True)


def finish_fixture(q,event_id,lease,attempt,outcome,*,operator_confirmed=False):
    cc.require(operator_confirmed is True and isinstance(attempt,str),"fixture authorization required")
    return q.finish(event_id,lease,outcome,_fixture_attempt=attempt)


def reconcile_fixture(q,event_id,attempt,outcome,*,operator_confirmed=False):
    cc.require(operator_confirmed is True and isinstance(attempt,str),"fixture reconciliation required")
    return q.reconcile(event_id,outcome,_fixture_attempt=attempt)
