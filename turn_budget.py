"""Global turn budget on the existing Queue SQLite transaction.
No transport or scheduler. Git release alone cannot free capacity; an
independent operator confirmation of inactivity is required. Legacy
manual-only databases remain unchanged until explicitly enabled.
"""
import hashlib
import json
import math
import re
import time

LIMITS = {"conductor": 1, "executor": 4, "tester": 1}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def setting(c, key):
    row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else None


def init(c):
    c.execute("INSERT OR IGNORE INTO settings VALUES('turn_budget_cap','0')")
    c.execute("INSERT OR IGNORE INTO settings VALUES('service_limit_latched','0')")
    c.execute("""CREATE TABLE IF NOT EXISTS cc_turn_roles(
        project TEXT NOT NULL, agent TEXT NOT NULL, role TEXT NOT NULL
        CHECK(role IN ('conductor','executor','tester')), PRIMARY KEY(project,agent))""")
    c.execute("""CREATE TABLE IF NOT EXISTS cc_turn_reservations(
        id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL, agent TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('conductor','executor','tester')),
        correlation TEXT NOT NULL, task TEXT NOT NULL, event_id TEXT,
        claim_seq INTEGER NOT NULL, phase TEXT NOT NULL
        CHECK(phase IN ('ACTIVE','RELEASED','NOT_SENT')), handoff_request TEXT)""")
    if "handoff_request" not in {row[1] for row in c.execute("PRAGMA table_info(cc_turn_reservations)")}:
        c.execute("ALTER TABLE cc_turn_reservations ADD COLUMN handoff_request TEXT")
    columns={row[1] for row in c.execute("PRAGMA table_info(cc_turn_reservations)")}
    for name in ("fixture_generation","fixture_route_digest"):
        if name not in columns:
            c.execute("ALTER TABLE cc_turn_reservations ADD COLUMN "+name+" TEXT")
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS cc_turn_handoff_request
        ON cc_turn_reservations(handoff_request) WHERE handoff_request IS NOT NULL""")
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS cc_turn_one_active
        ON cc_turn_reservations(project,agent) WHERE phase='ACTIVE'""")
    c.execute("""CREATE INDEX IF NOT EXISTS cc_turn_history
        ON cc_turn_reservations(project,agent,correlation)""")
    # Compatibility fences, not a security boundary against the OS owner.
    # Older ordinary Queue writers do not know about reservations/latches.
    # Reject their unbudgeted claim before commit, not only on the next read.
    enabled="COALESCE((SELECT CAST(value AS INTEGER) FROM settings WHERE key='turn_budget_cap'),0)>0"
    for operation in ("INSERT","UPDATE OF state,lease,claim_seq"):
        suffix="insert" if operation=="INSERT" else "update"
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS cc_budget_event_{suffix}
            BEFORE {operation} ON events WHEN {enabled}
            AND NEW.state IN ('DISPATCHING','UNCERTAIN')
            AND NOT EXISTS (SELECT 1 FROM cc_turn_reservations r
              WHERE r.phase='ACTIVE' AND r.project=NEW.project AND r.agent=NEW.recipient
              AND r.event_id=NEW.id AND r.claim_seq=NEW.claim_seq AND r.handoff_request IS NULL)
            BEGIN SELECT RAISE(ABORT,'active event requires turn reservation'); END""")
    # Every transition into uncertainty, including conflicting NOT_SENT,
    # pauses in the same SQLite transaction. Existing manual/legacy mode
    # (cap=0) and finite pilot remain unchanged.
    for operation in ("INSERT","UPDATE OF state"):
        suffix="insert" if operation=="INSERT" else "update"
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS cc_budget_uncertain_{suffix}
            AFTER {operation} ON events WHEN {enabled} AND NEW.state='UNCERTAIN'
            BEGIN UPDATE settings SET value='1' WHERE key='paused'; END""")
    for operation in ("INSERT","UPDATE OF state,correlation"):
        suffix="insert" if operation=="INSERT" else "update"
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS cc_budget_agent_{suffix}
            BEFORE {operation} ON agents WHEN {enabled}
            AND (NEW.state!='IDLE' OR NEW.correlation IS NOT NULL)
            AND NOT EXISTS (SELECT 1 FROM cc_turn_reservations r
              WHERE r.phase='ACTIVE' AND r.project=NEW.project AND r.agent=NEW.id
              AND r.correlation=NEW.correlation AND r.handoff_request IS NULL)
            BEGIN SELECT RAISE(ABORT,'active agent requires turn reservation'); END""")
    c.execute(f"""CREATE TRIGGER IF NOT EXISTS cc_budget_resource_delete
        BEFORE DELETE ON resource_locks WHEN {enabled}
        AND EXISTS (SELECT 1 FROM cc_turn_reservations r
          WHERE r.phase='ACTIVE' AND r.project=OLD.project AND r.agent=OLD.agent
          AND r.correlation=OLD.correlation)
        BEGIN SELECT RAISE(ABORT,'resource still reserved'); END""")
    for operation in ("INSERT","UPDATE OF value"):
        suffix="insert" if operation=="INSERT" else "update"
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS cc_budget_service_{suffix}
            BEFORE {operation} ON settings
            WHEN NEW.key='paused' AND NEW.value='0'
            AND (SELECT value FROM settings WHERE key='service_limit_latched')='1'
            BEGIN SELECT RAISE(ABORT,'service limit latched'); END""")


def cap(c):
    return int(setting(c,"turn_budget_cap") or 0)


def latched(c):
    return setting(c,"service_limit_latched") == "1"


def paused(c):
    return setting(c,"paused") != "0" or latched(c)


def active(c, project, agent):
    return c.execute("""SELECT * FROM cc_turn_reservations
        WHERE project=? AND agent=? AND phase='ACTIVE'""", (project,agent)).fetchone()


def counts(c):
    n = dict.fromkeys(LIMITS, 0)
    for row in c.execute("SELECT role,COUNT(*) AS n FROM cc_turn_reservations WHERE phase='ACTIVE' GROUP BY role"):
        n[row["role"]] = row["n"]
    return n


def consistent(c):
    # Unknown unbudgeted activity fences new claims. IDLE is not sufficient
    # to clear an existing reservation.
    if c.execute("""SELECT 1 FROM agents a LEFT JOIN cc_turn_reservations r
        ON r.project=a.project AND r.agent=a.id AND r.phase='ACTIVE'
        WHERE (a.state!='IDLE' OR a.correlation IS NOT NULL)
          AND (r.id IS NULL OR a.correlation IS NULL OR a.correlation!=r.correlation)
        LIMIT 1""").fetchone():
        return False
    for r in c.execute("""SELECT r.*,a.id AS known_agent,t.role AS known_role FROM cc_turn_reservations r
        LEFT JOIN agents a ON a.project=r.project AND a.id=r.agent
        LEFT JOIN cc_turn_roles t ON t.project=r.project AND t.agent=r.agent
        WHERE r.phase='ACTIVE' AND (a.id IS NULL OR t.role IS NULL OR t.role!=r.role)"""):
        # The sole exception to an already registered agent is a metadata-
        # only initial lifecycle request, atomically reserved before a
        # fixture bootstrap. No fake agent/URL/IDLE or separate registry.
        if (r["known_agent"] is not None or r["known_role"] is not None
                or r["event_id"] is not None or r["handoff_request"] is None
                or r["task"]!="initial-bootstrap"
                or r["correlation"]!=initial_correlation(r["handoff_request"])
                or not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cl_generations'").fetchone()):
            return False
        initial=c.execute("""SELECT role FROM cl_generations
            WHERE project=? AND agent=? AND request_id=? AND predecessor IS NULL
              AND route_digest IS NULL AND state IN ('PREPARED','UNCERTAIN')""",
            (r["project"],r["agent"],r["handoff_request"])).fetchone()
        if (initial is None or initial["role"] not in ("coordinator","worker")
                or r["role"] not in (("conductor",) if initial["role"]=="coordinator" else ("executor","tester"))):
            return False
    if c.execute("""SELECT 1 FROM events e LEFT JOIN cc_turn_reservations r
        ON r.event_id=e.id AND r.project=e.project AND r.agent=e.recipient AND r.phase='ACTIVE'
        WHERE e.state IN ('DISPATCHING','UNCERTAIN') AND r.id IS NULL LIMIT 1""").fetchone():
        return False
    if c.execute("""SELECT 1 FROM resource_locks l LEFT JOIN cc_turn_reservations r
        ON r.project=l.project AND r.agent=l.agent AND r.correlation=l.correlation AND r.phase='ACTIVE'
        WHERE r.id IS NULL LIMIT 1""").fetchone():
        return False
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cl_generations'").fetchone():
        if c.execute("""SELECT 1 FROM cl_generations g LEFT JOIN cc_turn_reservations r
            ON r.handoff_request=g.request_id AND r.project=g.project AND r.agent=g.agent AND r.phase='ACTIVE'
            WHERE g.state IN ('PREPARED','STAGED','UNCERTAIN') AND r.id IS NULL LIMIT 1""").fetchone():
            return False
        if c.execute("""SELECT 1 FROM cc_turn_reservations r LEFT JOIN cl_generations g
            ON r.handoff_request=g.request_id AND r.project=g.project AND r.agent=g.agent
            WHERE r.phase='ACTIVE' AND r.handoff_request IS NOT NULL
            AND (g.request_id IS NULL OR g.state NOT IN ('PREPARED','STAGED','UNCERTAIN')) LIMIT 1""").fetchone():
            return False
    elif c.execute("SELECT 1 FROM cc_turn_reservations WHERE phase='ACTIVE' AND handoff_request IS NOT NULL").fetchone():
        return False
    return True


def within(c):
    n = counts(c)
    return sum(n.values()) <= cap(c) and all(n[k] <= LIMITS[k] for k in LIMITS)


def enable(c, maximum):
    require(type(maximum) is int and 1 <= maximum <= 6, "budget must be 1..6")
    require(setting(c,"paused") == "1", "pause before budget configuration")
    require(not c.execute("SELECT 1 FROM agents WHERE state!='IDLE' OR correlation IS NOT NULL").fetchone()
            and not c.execute("SELECT 1 FROM events WHERE state IN ('DISPATCHING','UNCERTAIN')").fetchone()
            and not c.execute("SELECT 1 FROM cc_turn_reservations WHERE phase='ACTIVE'").fetchone()
            and not c.execute("SELECT 1 FROM resource_locks").fetchone(),
            "settle all active turns before budget configuration")
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cl_generations'").fetchone():
        require(not c.execute("SELECT 1 FROM cl_generations WHERE state IN ('PREPARED','STAGED','UNCERTAIN')").fetchone(),
                "settle pending handoffs before enabling budget")
    c.execute("UPDATE settings SET value=? WHERE key='turn_budget_cap'",(str(maximum),))


def set_role(c, project, agent, role):
    require(role in LIMITS, "invalid budget role")
    require(setting(c,"paused") == "1", "pause before role configuration")
    a = c.execute("SELECT state,correlation FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
    require(a is not None and a["state"]=="IDLE" and a["correlation"] is None
            and active(c,project,agent) is None, "registered unreserved idle agent required")
    c.execute("""INSERT INTO cc_turn_roles(project,agent,role) VALUES(?,?,?)
        ON CONFLICT(project,agent) DO UPDATE SET role=excluded.role""",(project,agent,role))


def role_for(c, project, agent):
    row=c.execute("SELECT role FROM cc_turn_roles WHERE project=? AND agent=?",(project,agent)).fetchone()
    return row[0] if row else None


def fresh_correlation(c, project, agent, correlation, event_id):
    # Retry only the same event after positively settled NOT_SENT.
    for row in c.execute("""SELECT phase,event_id FROM cc_turn_reservations
        WHERE project=? AND agent=? AND correlation=?""",(project,agent,correlation)):
        if event_id is None or row["event_id"] != event_id or row["phase"] != "NOT_SENT":
            return False
    for row in c.execute("""SELECT id,body FROM events WHERE project=? AND recipient=?
        AND claim_seq IS NOT NULL""",(project,agent)):
        if row["id"] != event_id and json.loads(row["body"])["correlation_id"] == correlation:
            return False
    return True


def has_uncertainty(c):
    if c.execute("SELECT 1 FROM events WHERE state='UNCERTAIN' LIMIT 1").fetchone():
        return True
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cl_generations'").fetchone()
                and c.execute("SELECT 1 FROM cl_generations WHERE state='UNCERTAIN' LIMIT 1").fetchone())


def can_reserve(c, project, agent, correlation, event_id):
    if not cap(c):
        return True
    if paused(c) or has_uncertainty(c) or not consistent(c) or not within(c) or active(c,project,agent):
        return False
    role=role_for(c,project,agent)
    if role is None:
        return False
    n=counts(c)
    return sum(n.values()) < cap(c) and n[role] < LIMITS[role] and fresh_correlation(
        c,project,agent,correlation,event_id)


def reserve(c, project, agent, correlation, task, event_id, watermark):
    if not cap(c):
        return
    require(can_reserve(c,project,agent,correlation,event_id), "turn budget unavailable")
    c.execute("""INSERT INTO cc_turn_reservations(project,agent,role,correlation,task,event_id,claim_seq,phase)
        VALUES(?,?,?,?,?,?,?,'ACTIVE')""",(project,agent,role_for(c,project,agent),correlation,task,event_id,watermark))


def matches(r, e):
    return (r["handoff_request"] is None and e.get("schema_version")==2 and e.get("release_turn") is True
            and e.get("project_id")==r["project"] and e.get("sender")==r["agent"]
            and e.get("release_correlation_id")==r["correlation"] and e.get("task_id")==r["task"])


def has_release(c, r):
    return any(matches(r,json.loads(row["body"])) for row in c.execute(
        "SELECT body FROM events WHERE project=? AND seq>?",(r["project"],r["claim_seq"])))


def allow_legacy_release(c, e):
    if not cap(c):
        return True
    r=active(c,e["project_id"],e["sender"])
    return r is not None and matches(r,e)


def release_after_claim(c, row):
    if not cap(c):
        return None
    r=active(c,row["project"],row["recipient"])
    return bool(r is not None and r["event_id"]==row["id"] and has_release(c,r))


def valid_claim(c, project, agent, event_id):
    if not cap(c):
        return True
    r=active(c,project,agent)
    return bool(not paused(c) and not has_uncertainty(c) and consistent(c) and within(c)
                and r is not None and r["event_id"]==event_id)


FIXTURE_ROUTE=re.compile(r"http://127\.0\.0\.1:[0-9]+/fixture/[a-z0-9-]+")


def bind_fixture_claim(c, job, target, generation):
    """Bind the existing durable reservation to the exact observed fixture
    generation before any effect. No live route or unguarded claim accepted.
    """
    from generation_ingress import managed
    if (not cap(c) or managed(c,target.project) or not FIXTURE_ROUTE.fullmatch(target.url)
            or not isinstance(generation,str) or not 0<len(generation)<=512
            or not valid_claim(c,target.project,target.agent,job["event_id"])):
        return False
    r=active(c,target.project,target.agent)
    row=c.execute("SELECT * FROM events WHERE id=?",(job["event_id"],)).fetchone()
    a=c.execute("SELECT * FROM agents WHERE project=? AND id=?",(target.project,target.agent)).fetchone()
    if (r is None or r["handoff_request"] is not None or row is None or a is None
            or row["state"]!="DISPATCHING" or row["lease"]!=job.get("lease")
            or row["project"]!=target.project or row["recipient"]!=target.agent
            or row["claim_seq"]!=r["claim_seq"] or a["state"]!="DISPATCHING"
            or a["correlation"]!=r["correlation"] or a["url"]!=target.url
            or job.get("url")!=target.url or job.get("project")!=target.project):
        return False
    digest=hashlib.sha256(target.url.encode("utf-8")).hexdigest()
    if r["fixture_generation"] is not None or r["fixture_route_digest"] is not None:
        return r["fixture_generation"]==generation and r["fixture_route_digest"]==digest
    c.execute("""UPDATE cc_turn_reservations SET fixture_generation=?,fixture_route_digest=?
                 WHERE id=?""",(generation,digest,r["id"]))
    return True


def fixture_completed(c):
    """Return exact settled, releasing fixture reservations eligible for an
    independent end-of-turn check. Logical IDLE is only a precondition.
    """
    from generation_ingress import managed
    if not cap(c) or paused(c) or not consistent(c) or not within(c):
        return []
    found=[]
    for r in c.execute("""SELECT r.*,a.url FROM cc_turn_reservations r
        JOIN agents a ON a.project=r.project AND a.id=r.agent
        JOIN events e ON e.id=r.event_id AND e.project=r.project AND e.recipient=r.agent
        WHERE r.phase='ACTIVE' AND r.handoff_request IS NULL
          AND r.fixture_generation IS NOT NULL AND r.fixture_route_digest IS NOT NULL
          AND a.state='IDLE' AND a.correlation IS NULL
          AND e.state='DELIVERED' AND e.lease IS NULL AND e.claim_seq=r.claim_seq
          AND NOT EXISTS (SELECT 1 FROM project_pauses p WHERE p.project=r.project)"""):
        if (managed(c,r["project"]) or not FIXTURE_ROUTE.fullmatch(r["url"])
                or hashlib.sha256(r["url"].encode("utf-8")).hexdigest()!=r["fixture_route_digest"]
                or not has_release(c,r)):
            continue
        found.append(dict(project=r["project"],agent=r["agent"],url=r["url"],event_id=r["event_id"],
                          correlation=r["correlation"],generation=r["fixture_generation"]))
    return found


def confirm_fixture_end(c, expected, evidence, *, max_age=5.0):
    """Internal trusted fixture seam only. Exact generation, receipt, release,
    route and fresh independently observed inactive turn must all agree.
    No CLI or browser endpoint accepts these attestations.
    """
    if (expected not in fixture_completed(c) or evidence.target.project!=expected["project"]
            or evidence.target.agent!=expected["agent"] or evidence.target.url!=expected["url"]
            or evidence.event_id!=expected["event_id"] or evidence.correlation!=expected["correlation"]
            or evidence.generation!=expected["generation"]
            or type(evidence.observed_at) not in (int,float) or not math.isfinite(evidence.observed_at)
            or not 0<=time.monotonic()-evidence.observed_at<=max_age
            or not all(v is True for v in (evidence.identity_verified,evidence.turn_inactive,
                                           evidence.service_unrestricted))):
        return False
    confirm_end(c,expected["project"],expected["agent"],expected["correlation"],
                operator_confirmed_inactive=True)
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(expected["event_id"],"fixture-turn-end-observed"))
    return True


def awaiting_fixture_receipt(c, prior, body):
    """Allow retention of a verified checkpoint ONLY for an exact in-flight
    reservation already bound by the guarded fixture monitor. No receipt is
    inferred, no capacity freed, and no new live route admitted.
    """
    if not cap(c) or prior["state"] not in ("DISPATCHING","UNCERTAIN"):
        return False
    r=active(c,prior["project"],prior["recipient"])
    a=c.execute("SELECT * FROM agents WHERE project=? AND id=?",
                (prior["project"],prior["recipient"])).fetchone()
    return bool(r is not None and a is not None and r["handoff_request"] is None
        and r["event_id"]==prior["id"] and r["claim_seq"]==prior["claim_seq"]
        and r["correlation"]==body["correlation_id"] and r["task"]==body["task_id"]
        and a["state"]==prior["state"] and a["correlation"]==r["correlation"]
        and r["fixture_generation"] is not None and FIXTURE_ROUTE.fullmatch(a["url"])
        and r["fixture_route_digest"]==hashlib.sha256(a["url"].encode("utf-8")).hexdigest())


def resume_generation_matches(c, intent, observation):
    """Do not promote a checkpoint from an observed old generation to a
    replacement document. Legacy/manual reservations have no fixture binding
    and retain their existing explicit lifecycle approval requirements.
    """
    if not cap(c):
        return True
    rows=c.execute("""SELECT fixture_generation,fixture_route_digest FROM cc_turn_reservations
        WHERE project=? AND agent=? AND correlation=? AND phase IN ('ACTIVE','RELEASED')
          AND handoff_request IS NULL AND fixture_generation IS NOT NULL""",
        (intent["project"],intent["agent"],intent["release_id"])).fetchall()
    if not rows:
        return True
    return (len(rows)==1 and rows[0]["fixture_generation"]==observation.generation
            and rows[0]["fixture_route_digest"]==hashlib.sha256(observation.target.url.encode("utf-8")).hexdigest())


def after_not_sent(c, row):
    if not cap(c):
        return
    r=active(c,row["project"],row["recipient"])
    require(r is not None and r["event_id"]==row["id"], "budget settlement mismatch")
    state=c.execute("SELECT state FROM events WHERE id=?",(row["id"],)).fetchone()[0]
    a=c.execute("SELECT state,correlation FROM agents WHERE project=? AND id=?",(r["project"],r["agent"])).fetchone()
    if state in ("QUEUED","CANCELLED") and a["state"]=="IDLE" and a["correlation"] is None and not has_release(c,r):
        c.execute("UPDATE cc_turn_reservations SET phase='NOT_SENT' WHERE id=?",(r["id"],))
        release_resources(c,r)


def release_resources(c,r):
    c.execute("DELETE FROM resource_locks WHERE project=? AND agent=? AND correlation=?",
              (r["project"],r["agent"],r["correlation"]))


def confirm_end(c, project, agent, correlation, *, operator_confirmed_inactive=False):
    require(operator_confirmed_inactive is True,"independent inactive-turn confirmation required")
    r=active(c,project,agent)
    require(cap(c) and r is not None and r["handoff_request"] is None and r["correlation"]==correlation,"reservation mismatch")
    a=c.execute("SELECT state,correlation FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
    require(a is not None and a["state"]=="IDLE" and a["correlation"] is None and has_release(c,r),
            "exact release and settled inactive agent required")
    if r["event_id"] is not None:
        row=c.execute("SELECT state FROM events WHERE id=?",(r["event_id"],)).fetchone()
        require(row is not None and row["state"]=="DELIVERED","delivery not settled")
    c.execute("UPDATE cc_turn_reservations SET phase='RELEASED' WHERE id=?",(r["id"],))
    release_resources(c,r)
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(r["event_id"] or correlation,"budget-end-confirmed"))


def reserve_manual(q,c,project,agent,task,correlation,*,operator_confirmed=False):
    from generation_ingress import managed
    require(operator_confirmed is True and cap(c) and not paused(c),"explicit pre-start reservation required")
    require(not managed(c,project),"managed fixture turn must use existing claim")
    require(not c.execute("SELECT 1 FROM project_pauses WHERE project=?",(project,)).fetchone(),"project paused")
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cl_generations'").fetchone():
        require(not c.execute("""SELECT 1 FROM cl_generations WHERE project=? AND agent=?
            AND state IN ('PREPARED','STAGED','UNCERTAIN')""",(project,agent)).fetchone(),"handoff unresolved")
    a=c.execute("SELECT state,correlation FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
    require(a is not None and a["state"]=="IDLE" and a["correlation"] is None,"registered idle agent required")
    require(not c.execute("""SELECT 1 FROM resource_requirements r JOIN resource_locks l
        ON r.resource=l.resource WHERE r.project=? AND r.agent=?""",(project,agent)).fetchone(),"resource busy")
    watermark=c.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()[0]
    reserve(c,project,agent,correlation,task,None,watermark)
    # A possible manually started turn, not observed READY. Survives restart.
    c.execute("UPDATE agents SET state='WORKING',correlation=? WHERE project=? AND id=?",(correlation,project,agent))
    c.execute("""INSERT INTO resource_locks SELECT resource,project,agent,?
        FROM resource_requirements WHERE project=? AND agent=?""",(correlation,project,agent))
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(correlation,"budget-manual-reserved"))


def cancel_manual(q,c,project,agent,correlation,*,operator_confirmed_no_effect=False):
    require(operator_confirmed_no_effect is True and setting(c,"paused")=="1","paused no-effect reconciliation required")
    r=active(c,project,agent)
    require(r is not None and r["event_id"] is None and r["handoff_request"] is None
            and r["correlation"]==correlation and not has_release(c,r),"manual reservation mismatch")
    changed=c.execute("""UPDATE agents SET state='IDLE',correlation=NULL WHERE project=? AND id=?
        AND state='WORKING' AND correlation=?""",(project,agent,correlation))
    require(changed.rowcount==1,"manual agent state changed")
    c.execute("UPDATE cc_turn_reservations SET phase='NOT_SENT' WHERE id=?",(r["id"],))
    release_resources(c,r)
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(correlation,"budget-manual-not-sent"))


def initial_correlation(request_id):
    return "cc-initial-"+hashlib.sha256(request_id.encode("utf-8")).hexdigest()


def recover_initial(c):
    """Exclusive restart loses the in-memory initial owner/ticket.
    Keep the already counted capacity; mark the exact pending metadata
    uncertain rather than reissuing a bootstrap. No new external action.
    """
    if not cap(c) or not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cl_generations'").fetchone():
        return
    rows=c.execute("""SELECT g.request_id,g.project,g.agent FROM cl_generations g
        JOIN cc_turn_reservations r ON r.handoff_request=g.request_id
          AND r.project=g.project AND r.agent=g.agent AND r.phase='ACTIVE'
        WHERE g.predecessor IS NULL AND g.route_digest IS NULL AND g.state='PREPARED'
          AND r.task='initial-bootstrap'""").fetchall()
    for row in rows:
        c.execute("UPDATE cl_generations SET state='UNCERTAIN',changed=? WHERE request_id=? AND state='PREPARED'",
                  (time.time(),row["request_id"]))
        c.execute("INSERT INTO log(event,action) VALUES(?,?)",(row["request_id"],"initial-bootstrap-owner-lost"))
    if rows:
        c.execute("UPDATE settings SET value='1' WHERE key='paused'")


def reserve_initial(c, project, agent, request_id, lifecycle_role, budget_role, watermark):
    """Existing capacity ledger, initial fixture intent only.
    Caller inserts matching PREPARED lifecycle row in the same transaction.
    This does NOT authorize creation or any external action.
    """
    require(cap(c) and setting(c,"paused")=="1" and not latched(c)
            and not has_uncertainty(c) and consistent(c) and within(c),
            "initial bootstrap budget unavailable")
    require(budget_role in (("conductor",) if lifecycle_role=="coordinator" else ("executor","tester")),
            "initial bootstrap role mismatch")
    require(not c.execute("SELECT 1 FROM project_pauses WHERE project=?",(project,)).fetchone(),"project paused")
    require(not c.execute("SELECT 1 FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
            and role_for(c,project,agent) is None and active(c,project,agent) is None,
            "initial bootstrap identity already reserved")
    n=counts(c)
    require(sum(n.values())<cap(c) and n[budget_role]<LIMITS[budget_role],"turn budget full")
    correlation=initial_correlation(request_id)
    require(fresh_correlation(c,project,agent,correlation,None),"initial bootstrap already reserved")
    c.execute("""INSERT INTO cc_turn_reservations(project,agent,role,correlation,task,event_id,claim_seq,phase,handoff_request)
        VALUES(?,?,?,?,?,NULL,?,'ACTIVE',?)""",(project,agent,budget_role,correlation,"initial-bootstrap",watermark,request_id))
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(request_id,"budget-initial-reserved"))


def reserve_handoff(c, project, agent, request_id, lifecycle_role, task, watermark):
    """Fixture metadata reservation BEFORE any external successor preparation.
    PAUSED is mandatory for lifecycle preparation, not permission to send.
    No extra queue, no actual chat creation/transport.
    """
    if not cap(c):
        return
    require(setting(c,"paused")=="1" and not latched(c),"paused, service-clear handoff required")
    require(not has_uncertainty(c) and consistent(c) and within(c) and active(c,project,agent) is None,"turn budget unavailable")
    require(not c.execute("SELECT 1 FROM project_pauses WHERE project=?",(project,)).fetchone(),"project paused")
    role=role_for(c,project,agent)
    require(role in (("conductor",) if lifecycle_role=="coordinator" else ("executor","tester")),
            "handoff role not budgeted")
    n=counts(c)
    require(sum(n.values())<cap(c) and n[role]<LIMITS[role],"turn budget full")
    correlation="cc-handoff-"+hashlib.sha256(request_id.encode("utf-8")).hexdigest()
    require(fresh_correlation(c,project,agent,correlation,None),"handoff already reserved")
    c.execute("""INSERT INTO cc_turn_reservations(project,agent,role,correlation,task,event_id,claim_seq,phase,handoff_request)
        VALUES(?,?,?,?,?,NULL,?,'ACTIVE',?)""",(project,agent,role,correlation,task,watermark,request_id))
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(request_id,"budget-handoff-reserved"))


def require_handoff(c, project, agent, request_id):
    if not cap(c):
        return None
    r=active(c,project,agent)
    require(r is not None and r["handoff_request"]==request_id,"handoff reservation missing")
    return r


def settle_handoff(c, project, agent, request_id, *, no_effect=False):
    """Only existing fixture lifecycle calls after exact atomic cutover or
    explicit no-effect cancellation. Generic release/manual cancellation
    cannot clear a successor reservation.
    """
    r=require_handoff(c,project,agent,request_id)
    if r is None:
        return
    expected="CANCELLED" if no_effect else "ACTIVE"
    g=c.execute("SELECT state FROM cl_generations WHERE request_id=? AND project=? AND agent=?",
                (request_id,project,agent)).fetchone()
    require(g is not None and g["state"]==expected,"handoff settlement not committed")
    phase="NOT_SENT" if no_effect else "RELEASED"
    c.execute("UPDATE cc_turn_reservations SET phase=? WHERE id=?",(phase,r["id"]))
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(request_id,"budget-handoff-"+phase.lower()))


def status(c):
    n=counts(c)
    return {"enabled":bool(cap(c)),"cap":cap(c),"active":sum(n.values()),"roles":n,
            "consistent":not cap(c) or consistent(c),"service_limit_latched":latched(c),
            "reservations":[dict(row) for row in c.execute("""SELECT project,agent,role,correlation,task,event_id,handoff_request
                FROM cc_turn_reservations WHERE phase='ACTIVE' ORDER BY id""")]}
