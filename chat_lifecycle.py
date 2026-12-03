"""DEC-006: fixture-only generation registry over the existing Queue SQLite DB.

Trusted operator/library surface, not an agent API or a security boundary
against the OS account. No browser, network service, dispatcher or real send.
The agents table remains the only source of active routing.
"""
import hashlib
import hmac
import json
import re
import sqlite3
import subprocess
import time
from dataclasses import dataclass

import command_center as cc
import turn_budget as budget
from cc_requests import route_digest, init_resume_metadata, invalidate

UNKNOWN = None
DIGEST = re.compile(r"[0-9a-f]{64}")
FIXTURE = re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/fixture/[a-z0-9-]+")
PATH = re.compile(r"[A-Za-z0-9_./& -]{1,240}")
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,95}")
ROLES = {"worker", "coordinator"}
PENDING = ("PREPARED", "STAGED", "UNCERTAIN")
REF_FIELDS = {"repository","commit","path"}
MANIFEST_FIELDS = {"schema_version","project","agent","request_id","generation",
                   "predecessor","role","label","checkpoint","instruction"}
MAX_MANIFEST = 16384


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest_json(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def ident(s):
    cc.require(isinstance(s,str) and cc.ID.fullmatch(s), "invalid lifecycle identifier")
    return s


def fixture_url(url):
    m = FIXTURE.fullmatch(url) if isinstance(url,str) else None
    cc.require(m is not None and int(m[1]) <= 65535, "fixture route required")
    return url


def validate_ref(ref):
    cc.require(isinstance(ref,dict) and set(ref)==REF_FIELDS, "invalid document reference")
    repo,commit,path = (ref[k] for k in ("repository","commit","path"))
    cc.require(isinstance(repo,str) and cc.REPO.fullmatch(repo)
               and isinstance(commit,str) and cc.SHA.fullmatch(commit)
               and isinstance(path,str) and PATH.fullmatch(path)
               and all(x not in ("",".","..") for x in path.split("/")), "invalid document reference")
    return dict(ref)


def unique_pairs(items):
    result={}
    for k,v in items:
        cc.require(k not in result, "duplicate manifest field")
        result[k]=v
    return result


def blob(context, ref, *, upper=None, read=False):
    """Pinned regular Git blob reachable from the selected trusted branch."""
    ref=validate_ref(ref)
    checkout,repo,project,prefix,allowed,head=context
    cc.require(ref["repository"]==repo,"repository mismatch")
    commit,path=ref["commit"],ref["path"]
    cc.require(cc.git(checkout,"cat-file","-t",commit)=="commit","not a commit")
    cc.git(checkout,"merge-base","--is-ancestor",commit,upper or head)
    obj=commit+":"+path
    cc.require(cc.git(checkout,"cat-file","-t",obj)=="blob","not a file")
    listing=cc.git(checkout,"ls-tree",commit,"--",path)
    cc.require(len(listing.splitlines())==1 and listing.split()[0] in ("100644","100755"),
               "not a regular file")
    if read:
        cc.require(0<int(cc.git(checkout,"cat-file","-s",obj))<=MAX_MANIFEST,
                   "manifest too large or empty")
        return json.loads(cc.git(checkout,"show",obj),object_pairs_hook=unique_pairs)


def verify(sources, *, project, agent, request_id, generation, predecessor, role,
           label, bootstrap, checkpoint):
    """No mutable branch URL or caller-supplied verified boolean accepted.
    Called only by the trusted fixture operator using configured Git sources.
    The manifest binds an exact checkpoint event and an immutable instruction.
    """
    for x in (project,agent,request_id,generation):
        ident(x)
    if predecessor is not None:
        ident(predecessor)
        cc.require(predecessor!=generation,"same generation")
    cc.require(role in ROLES and isinstance(label,str) and LABEL.fullmatch(label),"invalid role or label")
    bootstrap=validate_ref(bootstrap)
    checkpoint=validate_ref(checkpoint) if checkpoint is not None else None
    cc.require((predecessor is None)==(checkpoint is None),"checkpoint required for successor")
    matches=[s for s in sources if s.get("project")==project and s.get("repository")==bootstrap["repository"]]
    cc.require(len(matches)==1,"trusted source missing or ambiguous")
    try:
        context=cc.fetch_source(matches[0])
        manifest=blob(context,bootstrap,read=True)
        expected=dict(schema_version=1,project=project,agent=agent,request_id=request_id,
                      generation=generation,predecessor=predecessor,role=role,label=label,
                      checkpoint=checkpoint)
        cc.require(isinstance(manifest,dict) and set(manifest)==MANIFEST_FIELDS
                   and type(manifest["schema_version"]) is int
                   and all(manifest[k]==v for k,v in expected.items()),"bootstrap binding mismatch")
        blob(context,manifest["instruction"],upper=bootstrap["commit"])
        event=None
        if checkpoint is not None:
            cc.require(checkpoint["repository"]==bootstrap["repository"],"checkpoint source mismatch")
            cc.git(context[0],"merge-base","--is-ancestor",checkpoint["commit"],bootstrap["commit"])
            event=cc.read_source_event(context,checkpoint["path"],checkpoint["commit"])
            cc.require(event["schema_version"]==2 and event["project_id"]==project
                       and event["sender"]==agent and event["type"]=="CHECKPOINT_READY"
                       and event["release_turn"] is True and event["requires_user"] is False,
                       "not a releasing checkpoint")
            blob(context,event["document"],upper=checkpoint["commit"])
        return digest_json(manifest),event
    except (subprocess.SubprocessError,OSError,KeyError,TypeError,IndexError,ValueError):
        raise ValueError("pinned bootstrap/checkpoint verification failed") from None


def init(c):
    # No executescript: it can implicitly commit the caller's transaction.
    c.execute("""CREATE TABLE IF NOT EXISTS cl_generations(
        generation TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
        project TEXT NOT NULL, agent TEXT NOT NULL, predecessor TEXT,
        role TEXT NOT NULL, label TEXT NOT NULL,
        bootstrap TEXT NOT NULL, checkpoint TEXT, manifest_digest TEXT NOT NULL,
        checkpoint_id TEXT, checkpoint_seq INTEGER,
        route_digest TEXT UNIQUE, state TEXT NOT NULL CHECK(state IN
        ('PREPARED','STAGED','ACTIVE','RETIRED','UNCERTAIN','CANCELLED')),
        activated_seq INTEGER, created REAL NOT NULL, changed REAL NOT NULL)""")
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS cl_one_active
        ON cl_generations(project,agent) WHERE state='ACTIVE'""")
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS cl_one_pending
        ON cl_generations(project,agent) WHERE state IN ('PREPARED','STAGED','UNCERTAIN')""")


def resolve_generation(c, project, agent, current_route_digest):
    """Read-only trusted resolver: same Queue transaction as caller's ACL check.

    Returns logical generation string or None (UNKNOWN). No URL/digest returned,
    no writes or migration; never infer a generation from the logical agent ID.
    Pending successor does not own the active route. Uncertain handoff returns
    UNKNOWN. Does NOT establish readiness or grant any permission.
    """
    if not (isinstance(project,str) and cc.ID.fullmatch(project)
            and isinstance(agent,str) and cc.ID.fullmatch(agent)
            and isinstance(current_route_digest,str) and DIGEST.fullmatch(current_route_digest)):
        return UNKNOWN
    try:
        rows=c.execute("""SELECT g.generation,g.route_digest,a.url
            FROM cl_generations g JOIN agents a ON a.project=g.project AND a.id=g.agent
            WHERE g.project=? AND g.agent=? AND g.state='ACTIVE'
              AND NOT EXISTS(SELECT 1 FROM cl_generations p WHERE p.project=g.project
                             AND p.agent=g.agent AND p.state='UNCERTAIN')""",(project,agent)).fetchall()
        if len(rows)!=1:
            return UNKNOWN
        row=rows[0]
        if (not isinstance(row["url"],str) or not isinstance(row["route_digest"],str)
            or not hmac.compare_digest(route_digest(row["url"]),current_route_digest)
            or not hmac.compare_digest(row["route_digest"],current_route_digest)
            or not isinstance(row["generation"],str) or not cc.ID.fullmatch(row["generation"])):
            return UNKNOWN
        return row["generation"]
    except (sqlite3.Error,TypeError,KeyError,IndexError,ValueError):
        return UNKNOWN


def active(c,project,agent):
    rows=c.execute("SELECT * FROM cl_generations WHERE project=? AND agent=? AND state='ACTIVE'",
                   (project,agent)).fetchall()
    cc.require(len(rows)==1,"active generation unknown")
    a=c.execute("SELECT url FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
    cc.require(a is not None and resolve_generation(c,project,agent,route_digest(a["url"]))==rows[0]["generation"],
               "active route mismatch or handoff uncertain")
    return rows[0],a["url"]


def related(c,project,agent):
    for row in c.execute("SELECT * FROM events WHERE project=? ORDER BY seq",(project,)):
        event=json.loads(row["body"])
        if agent in (event["sender"],event["recipient"]):
            yield row,event


def safe_boundary(c,project,agent,*,handoff_request=None):
    from generation_ingress import deny_managed
    deny_managed(c,project)
    cc.require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1",
               "global pause required")
    a=c.execute("SELECT * FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
    cc.require(a is not None and a["state"]=="IDLE" and a["correlation"] is None,
               "agent not idle")
    reservation=budget.active(c,project,agent)
    cc.require(reservation is None or (handoff_request is not None
               and reservation["handoff_request"]==handoff_request),"turn reservation still active")
    fixture_url(a["url"])
    cc.require(not c.execute("SELECT 1 FROM events WHERE state='DISPATCHING' OR lease IS NOT NULL").fetchone(),
               "unsettled lease")
    cc.require(not c.execute("SELECT 1 FROM resource_locks WHERE project=? AND agent=?",(project,agent)).fetchone(),
               "active resource ownership")
    for row,event in related(c,project,agent):
        cc.require(row["state"] not in ("UNCERTAIN","BLOCKED"),"unsettled related event")
    return a


def watermark(c):
    return c.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()[0]


def check_checkpoint(c, previous, event):
    """The actual admitted checkpoint releases the most recent settled turn of
    this generation. An old generation's checkpoint cannot authorize a new one.
    Ordinary queued inbound work is retained; new outgoing/claimed work vetoes.
    """
    project,agent=previous["project"],previous["agent"]
    cp=c.execute("SELECT * FROM events WHERE id=?",(event["event_id"],)).fetchone()
    cc.require(cp is not None and cp["body"]==canonical(event)
               and cp["digest"]==digest_json(event) and cp["state"] in ("QUEUED","DELIVERED")
               and cp["seq"]>previous["activated_seq"],"checkpoint not admitted in this generation")
    release=event["release_correlation_id"]
    rows=list(related(c,project,agent))
    matching=[(r,e) for r,e in rows if e["recipient"]==agent and e["correlation_id"]==release]
    cc.require(len(matching)==1,"ambiguous or missing previous turn")
    prior,e=matching[0]
    cc.require(prior["state"]=="DELIVERED" and prior["claim_seq"] is not None
               and previous["activated_seq"]<=prior["claim_seq"]<cp["seq"]
               and e["task_id"]==event["task_id"],"previous turn not confirmed for generation")
    for r,e in rows:
        # A purely queued local resume has not started an additional turn.
        # It is cancelled atomically by invalidate_resumes during cutover.
        if r["local_resume"] and r["state"]=="QUEUED" and r["claim_seq"] is None and r["lease"] is None:
            continue
        if e["recipient"]==agent and r["id"]!=prior["id"] and r["claim_seq"] is not None:
            cc.require(r["claim_seq"]<=prior["claim_seq"],"newer inbound attempt")
        if e["sender"]==agent and r["id"]!=cp["id"]:
            cc.require(r["seq"]<cp["seq"],"newer outgoing activity")
            if r["seq"]>prior["claim_seq"]:
                cc.require(not e.get("release_turn") and e["type"]!="BLOCKED" and not e["requires_user"],
                           "competing release or block")
    return cp["seq"]


def row_by_request(c,request_id):
    ident(request_id)
    row=c.execute("SELECT * FROM cl_generations WHERE request_id=?",(request_id,)).fetchone()
    cc.require(row is not None,"unknown lifecycle request")
    return row


def public(row):
    # No URL, route digest, private config, credential, lease or body in output.
    return {k:row[k] for k in ("request_id","project","agent","generation","predecessor",
                               "role","label","state","checkpoint_id","activated_seq")}


def free_route(c,url):
    value=route_digest(fixture_url(url))
    cc.require(c.execute("SELECT 1 FROM agents WHERE url=?",(url,)).fetchone() is None,
               "route already registered")
    cc.require(c.execute("SELECT 1 FROM cl_generations WHERE route_digest=?",(value,)).fetchone() is None,
               "route already used or reserved")
    return value


def invalidate_resumes(c,project,agent):
    """Cancel live old intents and tombstone *all admitted* historical releasing
    checkpoints, including those never registered as resume requests.
    Keep terminal delivery history. Never cancel an unresolved lease/effect.
    """
    init_resume_metadata(c)
    for intent in c.execute("SELECT * FROM cc_resume_intents WHERE project=? AND agent=?",(project,agent)).fetchall():
        if intent["state"] in ("AWAITING_RECEIPT","PENDING_APPROVAL","PROMOTED"):
            if intent["promoted_event"] is not None:
                ev=c.execute("SELECT * FROM events WHERE id=? AND local_resume=1",(intent["promoted_event"],)).fetchone()
                cc.require(ev is not None and ev["project"]==project and ev["recipient"]==agent
                           and ev["state"]=="QUEUED" and ev["lease"] is None
                           and not intent["authorized"],"unsettled old resume")
            invalidate(c,intent,"HANDOFF")
        elif intent["state"]=="UNCERTAIN":
            raise ValueError("unsettled old resume")
    now=time.time()
    for row,event in related(c,project,agent):
        if (event["sender"]==agent and event["type"]=="CHECKPOINT_READY"
            and event["schema_version"]==2 and event["release_turn"] and not event["requires_user"]):
            release=event["release_correlation_id"]
            c.execute("""INSERT OR IGNORE INTO cc_resume_intents(project,agent,release_id,checkpoint,
                checkpoint_seq,route_digest,created,expires,state,reason)
                VALUES(?,?,?,NULL,NULL,NULL,?,?,'INVALIDATED','HANDOFF')""",
                (project,agent,release,now,now))
    # No orphan queued resume may survive the generation switch.
    cc.require(not c.execute("""SELECT 1 FROM events WHERE project=? AND recipient=?
        AND local_resume=1 AND state='QUEUED'""",(project,agent)).fetchone(),"orphan queued resume")


def insert_generation(c,*,project,agent,request_id,generation,predecessor,role,label,bootstrap,
            checkpoint,manifest_digest,checkpoint_id,checkpoint_seq,route,state,activated_seq):
    now=time.time()
    c.execute("""INSERT INTO cl_generations(generation,request_id,project,agent,predecessor,
         role,label,bootstrap,checkpoint,manifest_digest,checkpoint_id,checkpoint_seq,
         route_digest,state,activated_seq,created,changed)
         VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
         (generation,request_id,project,agent,predecessor,role,label,canonical(bootstrap),
          canonical(checkpoint) if checkpoint is not None else None,manifest_digest,
          checkpoint_id,checkpoint_seq,route,state,activated_seq,now,now))
    return public(row_by_request(c,request_id))



@dataclass(frozen=True)
class FixtureApproval:
    """Trusted explicit operator attestation in a controlled fixture only.
    Not evidence that an actual ChatGPT conversation is READY.
    """
    request_id: str
    predecessor: str
    old_route_digest: str
    successor_route_digest: str
    bootstrap_digest: str
    checkpoint_id: str
    old_inactive: bool=False
    old_retired: bool=False
    source_drained: bool=False
    no_conflict: bool=False
    successor_registered: bool=False
    bootstrap_completed: bool=False
    successor_inactive: bool=False
    no_draft: bool=False
    service_clear: bool=False


class ChatLifecycle:
    def __init__(self,queue,*,fixture=False):
        cc.require(fixture is True,"lifecycle mutation is fixture-only")
        self.q=queue
        with self.q.db() as c:
            init(c)

    def _insert(self,c,**kwargs):
        return insert_generation(c,**kwargs)

    def adopt(self,sources,*,project,agent,request_id,generation,role,label,bootstrap,
              expected_route_digest,operator_confirmed=False):
        """Enroll already registered initial fixture route; no route change.
        Call before the first managed turn. Existing unmapped route is UNKNOWN.
        """
        cc.require(operator_confirmed is True,"explicit operator authorization required")
        d,_=verify(sources,project=project,agent=agent,request_id=request_id,generation=generation,
                   predecessor=None,role=role,label=label,bootstrap=bootstrap,checkpoint=None)
        with self.q.db() as c:
            a=safe_boundary(c,project,agent)
            route=route_digest(a["url"])
            cc.require(isinstance(expected_route_digest,str) and hmac.compare_digest(route,expected_route_digest),
                       "operator route binding changed")
            old=c.execute("SELECT * FROM cl_generations WHERE request_id=?",(request_id,)).fetchone()
            if old is not None:
                cc.require(old["state"]=="ACTIVE" and old["project"]==project and old["agent"]==agent
                           and old["generation"]==generation and old["manifest_digest"]==d
                           and old["bootstrap"]==canonical(bootstrap) and old["route_digest"]==route
                           and resolve_generation(c,project,agent,route)==generation,"request collision")
                return public(old)
            cc.require(not c.execute("SELECT 1 FROM cl_generations WHERE project=? AND agent=?",(project,agent)).fetchone(),
                       "generation history already exists")
            cc.require(not c.execute("SELECT 1 FROM cl_generations WHERE generation=? OR route_digest=?",(generation,route)).fetchone(),
                       "generation or route collision")
            return self._insert(c,project=project,agent=agent,request_id=request_id,generation=generation,
                predecessor=None,role=role,label=label,bootstrap=bootstrap,checkpoint=None,
                manifest_digest=d,checkpoint_id=None,checkpoint_seq=None,route=route,state="ACTIVE",
                activated_seq=watermark(c))

    def prepare(self,sources,*,project,agent,request_id,generation,predecessor,role,label,
                bootstrap,checkpoint):
        """Verify and record immutable intent. Does not create or route a chat."""
        d,event=verify(sources,project=project,agent=agent,request_id=request_id,generation=generation,
                       predecessor=predecessor,role=role,label=label,bootstrap=bootstrap,checkpoint=checkpoint)
        cc.require(event is not None,"successor checkpoint required")
        with self.q.db() as c:
            safe_boundary(c,project,agent,handoff_request=request_id)
            cc.require(not budget.latched(c),"service limit latched")
            old=c.execute("SELECT * FROM cl_generations WHERE request_id=?",(request_id,)).fetchone()
            if old is not None:
                cc.require(old["project"]==project and old["agent"]==agent and old["generation"]==generation
                           and old["predecessor"]==predecessor and old["manifest_digest"]==d
                           and old["bootstrap"]==canonical(bootstrap) and old["checkpoint"]==canonical(checkpoint),
                           "request collision")
                if old["state"] in PENDING:
                    budget.require_handoff(c,project,agent,request_id)
                return public(old)
            previous,_=active(c,project,agent)
            cc.require(previous["generation"]==predecessor and previous["role"]==role,
                       "predecessor or role mismatch")
            seq=check_checkpoint(c,previous,event)
            cc.require(not c.execute("SELECT 1 FROM cl_generations WHERE generation=?",(generation,)).fetchone(),
                       "generation collision")
            cc.require(not c.execute("SELECT 1 FROM cl_generations WHERE project=? AND agent=? AND state IN ('PREPARED','STAGED','UNCERTAIN')",
                                     (project,agent)).fetchone(),"handoff already pending")
            budget.reserve_handoff(c,project,agent,request_id,role,event["task_id"],watermark(c))
            return self._insert(c,project=project,agent=agent,request_id=request_id,generation=generation,
                predecessor=predecessor,role=role,label=label,bootstrap=bootstrap,checkpoint=checkpoint,
                manifest_digest=d,checkpoint_id=event["event_id"],checkpoint_seq=seq,route=None,
                state="PREPARED",activated_seq=None)

    def stage(self,request_id,successor_url,*,operator_confirmed=False):
        """Bind candidate digest only. Queue still routes to predecessor."""
        cc.require(operator_confirmed is True,"explicit operator authorization required")
        new=route_digest(fixture_url(successor_url))
        with self.q.db() as c:
            row=row_by_request(c,request_id)
            safe_boundary(c,row["project"],row["agent"],handoff_request=request_id)
            cc.require(not budget.latched(c),"service limit latched")
            budget.require_handoff(c,row["project"],row["agent"],request_id)
            previous,_=active(c,row["project"],row["agent"])
            cc.require(previous["generation"]==row["predecessor"],"predecessor changed")
            if row["state"]=="STAGED":
                cc.require(row["route_digest"]==new,"candidate changed")
                return public(row)
            cc.require(row["state"]=="PREPARED","request not preparable")
            cc.require(free_route(c,successor_url)==new,"route conflict")
            c.execute("UPDATE cl_generations SET state='STAGED',route_digest=?,changed=? WHERE request_id=?",
                      (new,time.time(),request_id))
            return public(row_by_request(c,request_id))

    def activate(self,sources,request_id,successor_url,approval):
        """Fixture cutover: all writes commit or rollback in one Queue.db().
        Never automatically unpause; never create a new logical agent row.
        """
        new=route_digest(fixture_url(successor_url))
        cc.require(type(approval) is FixtureApproval and approval.request_id==request_id
                   and all(getattr(approval,k) is True for k in
                           ("old_inactive","old_retired","source_drained","no_conflict",
                            "successor_registered","bootstrap_completed","successor_inactive",
                            "no_draft","service_clear")),"incomplete fixture operator approval")
        with self.q.db() as c:
            row=dict(row_by_request(c,request_id))
        # Verify current trusted source before transaction; revalidate exact stored
        # binding and all mutable local state under the write lock below.
        d,event=verify(sources,project=row["project"],agent=row["agent"],request_id=request_id,
                       generation=row["generation"],predecessor=row["predecessor"],role=row["role"],
                       label=row["label"],bootstrap=json.loads(row["bootstrap"]),
                       checkpoint=json.loads(row["checkpoint"]) if row["checkpoint"] else None)
        with self.q.db() as c:
            current=row_by_request(c,request_id)
            cc.require(dict(current)==row,"request changed during verification")
            a=safe_boundary(c,row["project"],row["agent"],handoff_request=request_id)
            cc.require(event is not None and row["manifest_digest"]==d
                       and approval.bootstrap_digest==d and approval.checkpoint_id==event["event_id"]
                       and approval.predecessor==row["predecessor"]
                       and approval.successor_route_digest==new==row["route_digest"],"approval binding mismatch")
            if row["state"]=="ACTIVE":
                cc.require(a["url"]==successor_url and resolve_generation(c,row["project"],row["agent"],new)==row["generation"],
                           "activation already superseded")
                previous=c.execute("SELECT route_digest,state FROM cl_generations WHERE generation=?",(row["predecessor"],)).fetchone()
                cc.require(previous is not None and previous["state"]=="RETIRED"
                           and approval.old_route_digest==previous["route_digest"],"previous approval mismatch")
                return public(current)
            cc.require(row["state"]=="STAGED","request not staged")
            cc.require(not budget.latched(c),"service limit latched")
            budget.require_handoff(c,row["project"],row["agent"],request_id)
            previous,old_url=active(c,row["project"],row["agent"])
            cc.require(previous["generation"]==row["predecessor"] and approval.old_route_digest==route_digest(old_url),
                       "predecessor binding changed")
            cc.require(check_checkpoint(c,previous,event)==row["checkpoint_seq"],"checkpoint changed")
            cc.require(not c.execute("SELECT 1 FROM agents WHERE url=?",(successor_url,)).fetchone(),"candidate route registered elsewhere")
            invalidate_resumes(c,row["project"],row["agent"])
            c.execute("UPDATE cl_generations SET state='RETIRED',changed=? WHERE generation=?",
                      (time.time(),previous["generation"]))
            changed=c.execute("""UPDATE agents SET url=? WHERE project=? AND id=? AND url=?
                 AND state='IDLE' AND correlation IS NULL""",
                 (successor_url,row["project"],row["agent"],old_url))
            cc.require(changed.rowcount==1,"routing compare-and-swap failed")
            c.execute("UPDATE cl_generations SET state='ACTIVE',activated_seq=?,changed=? WHERE request_id=?",
                      (watermark(c),time.time(),request_id))
            c.execute("INSERT INTO log(event,action) VALUES(?,?)",(request_id,"lifecycle-handoff"))
            cc.require(resolve_generation(c,row["project"],row["agent"],new)==row["generation"],
                       "generation invariant")
            budget.settle_handoff(c,row["project"],row["agent"],request_id)
            return public(row_by_request(c,request_id))

    def mark_uncertain(self,request_id):
        """Trusted operator marks uncertain external fixture preparation.
        No routing mutation; resolver fails closed while pending UNCERTAIN.
        """
        with self.q.db() as c:
            row=row_by_request(c,request_id)
            from generation_ingress import deny_managed
            deny_managed(c,row["project"])
            cc.require(row["state"] in PENDING,"request already settled")
            budget.require_handoff(c,row["project"],row["agent"],request_id)
            c.execute("UPDATE settings SET value='1' WHERE key='paused'")
            c.execute("UPDATE cl_generations SET state='UNCERTAIN',changed=? WHERE request_id=?",
                      (time.time(),request_id))
            return public(row_by_request(c,request_id))

    def cancel(self,request_id,*,operator_confirmed_no_external_effect=False):
        """Only cancel an unactivated request after operator reconciliation.
        Staged route digest and generation/request tombstones never recycled.
        An ACTIVE route cannot be rolled back to its retired predecessor.
        """
        cc.require(operator_confirmed_no_external_effect is True,"explicit reconciliation required")
        with self.q.db() as c:
            row=row_by_request(c,request_id)
            if row["predecessor"] is None and row["state"] in (*PENDING,"CANCELLED"):
                # Initial fixture reservation has no registered agent yet.
                # Preserve the immutable cancelled request/generation; no
                # automatic replay or pretending a new route was installed.
                from generation_ingress import deny_managed
                deny_managed(c,row["project"])
                cc.require(budget.setting(c,"paused")=="1" and row["route_digest"] is None
                           and not c.execute("SELECT 1 FROM agents WHERE project=? AND id=?",(row["project"],row["agent"])).fetchone()
                           and budget.role_for(c,row["project"],row["agent"]) is None
                           and not any(related(c,row["project"],row["agent"])),"initial reservation not safely cancellable")
                if row["state"]!="CANCELLED":
                    r=budget.require_handoff(c,row["project"],row["agent"],request_id)
                    cc.require(r is not None and r["task"]=="initial-bootstrap"
                               and r["correlation"]==budget.initial_correlation(request_id),"initial reservation mismatch")
                    c.execute("UPDATE cl_generations SET state='CANCELLED',changed=? WHERE request_id=?",(time.time(),request_id))
                    budget.settle_handoff(c,row["project"],row["agent"],request_id,no_effect=True)
                return public(row_by_request(c,request_id))
            safe_boundary(c,row["project"],row["agent"],handoff_request=request_id)
            cc.require(row["state"] in (*PENDING,"CANCELLED"),"cannot cancel committed handoff")
            previous=c.execute("SELECT * FROM cl_generations WHERE generation=? AND project=? AND agent=? AND state='ACTIVE'",
                               (row["predecessor"],row["project"],row["agent"])).fetchone()
            a=c.execute("SELECT url FROM agents WHERE project=? AND id=?",(row["project"],row["agent"])).fetchone()
            cc.require(previous is not None and a is not None
                       and previous["route_digest"]==route_digest(a["url"]),"predecessor route changed")
            if row["state"]!="CANCELLED":
                budget.require_handoff(c,row["project"],row["agent"],request_id)
                c.execute("UPDATE cl_generations SET state='CANCELLED',changed=? WHERE request_id=?",
                          (time.time(),request_id))
                budget.settle_handoff(c,row["project"],row["agent"],request_id,no_effect=True)
            return public(row_by_request(c,request_id))

    def status(self,request_id):
        with self.q.db() as c:
            return public(row_by_request(c,request_id))

    def current_generation(self,project,agent,current_route_digest):
        with self.q.db() as c:
            return resolve_generation(c,project,agent,current_route_digest)
