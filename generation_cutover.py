"""DEC-010: managed fixture lifecycle cutover, no live route or resume.

Trusted internal helpers called inside ChatLifecycle's existing transaction.
Queue.agents remains the sole active routing authority.
"""
import json
from pathlib import Path
import command_center as cc
import generation_ingress as gi
import generation_turns as gt


def boundary(c,project,request_id=None):
    cc.require(gt.enabled(c,project),"managed turn mode required")
    p=gi.project_row(c,project)
    cc.require(p["gate"]==0,"close ingress before handoff")
    gi.fixture_boundary(c,project,allowed_handoff=request_id)
    cc.require(not c.execute("""SELECT 1 FROM gt_attempts WHERE project=?
        AND phase NOT IN ('RELEASED','CANCELLED')""",(project,)).fetchone(),
        "unsettled managed attempt")
    return p


def check_source(c,project,sources):
    p=gi.project_row(c,project)
    cc.require(len(sources)==1 and sources[0].get("project")==project
               and gi.source_digest(sources[0])==p["source_digest"],
               "cutover source not approved")
    return p


def exact_checkpoint(c,previous,event,checkpoint):
    """The actual admitted release must have closed the exact one-shot turn.
    A historical epoch is valid evidence, not a current grant.
    """
    project,agent=previous["project"],previous["agent"]
    p=gi.project_row(c,project)
    rec=c.execute("SELECT * FROM gi_receipts WHERE event_id=?",(event["event_id"],)).fetchone()
    t=c.execute("SELECT * FROM gt_attempts WHERE release_id=?",(event["event_id"],)).fetchone()
    cc.require(rec is not None and t is not None,"checkpoint has no admitted attempt")
    cc.require(rec["project"]==project and rec["sender"]==agent
               and rec["generation"]==previous["generation"]
               and rec["route_digest"]==previous["route_digest"]
               and rec["source_digest"]==p["source_digest"]
               and rec["repository"]==checkpoint["repository"]
               and rec["commit_sha"]==checkpoint["commit"]
               and rec["event_path"]==checkpoint["path"]
               and rec["body_digest"]==gi.digest(event)
               and rec["epoch"]==t["epoch"]<p["epoch"],
               "checkpoint receipt binding mismatch")
    cc.require(t["project"]==project and t["agent"]==agent
               and t["generation"]==previous["generation"]
               and t["route_digest"]==previous["route_digest"]
               and t["phase"]=="RELEASED"
               and t["correlation"]==event["release_correlation_id"]
               and t["task"]==event["task_id"]
               and gt.exact_release(c,t),"checkpoint attempt not settled")
    inbound=c.execute("SELECT * FROM events WHERE id=?",(t["event_id"],)).fetchone()
    cc.require(inbound is not None and inbound["state"]=="DELIVERED"
               and inbound["lease"] is None and not inbound["local_resume"]
               and inbound["project"]==project and inbound["recipient"]==agent
               and inbound["digest"]==t["event_digest"]
               and inbound["seq"]==t["event_seq"] and inbound["claim_seq"]==t["claim_seq"],
               "settled inbound identity mismatch")
    body=json.loads(inbound["body"])
    cc.require(gi.digest(body)==t["event_digest"] and body["correlation_id"]==t["correlation"]
               and body["task_id"]==t["task"],"settled inbound content mismatch")
    cc.require(not c.execute("""SELECT 1 FROM gt_attempts WHERE project=? AND agent=?
        AND generation=? AND attempt!=? AND claim_seq>=?""",
        (project,agent,previous["generation"],t["attempt"],t["claim_seq"])).fetchone(),
        "checkpoint not latest attempt")
    return t["attempt"]


def schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS gc_handoffs(
        request_id TEXT PRIMARY KEY,project TEXT NOT NULL,predecessor TEXT NOT NULL,
        successor TEXT NOT NULL,attempt TEXT NOT NULL,checkpoint_id TEXT NOT NULL,
        source_digest TEXT NOT NULL,prepared_epoch INTEGER NOT NULL,
        completed_epoch INTEGER)""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS gc_no_delete BEFORE DELETE ON gc_handoffs
        BEGIN SELECT RAISE(ABORT,'immutable handoff history'); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS gc_identity BEFORE UPDATE ON gc_handoffs
        WHEN NEW.request_id!=OLD.request_id OR NEW.project!=OLD.project
        OR NEW.predecessor!=OLD.predecessor OR NEW.successor!=OLD.successor
        OR NEW.attempt!=OLD.attempt OR NEW.checkpoint_id!=OLD.checkpoint_id
        OR NEW.source_digest!=OLD.source_digest OR NEW.prepared_epoch!=OLD.prepared_epoch
        OR (OLD.completed_epoch IS NOT NULL AND NEW.completed_epoch IS NOT OLD.completed_epoch)
        BEGIN SELECT RAISE(ABORT,'immutable handoff identity'); END""")


def record(c,row,attempt):
    p=gi.project_row(c,row["project"])
    schema(c)
    c.execute("INSERT INTO gc_handoffs VALUES(?,?,?,?,?,?,?,?,NULL)",
        (row["request_id"],row["project"],row["predecessor"],row["generation"],
         attempt,row["checkpoint_id"],p["source_digest"],p["epoch"]))


def bound(c,row,*,completed=False,allow_stale=False):
    p=gi.project_row(c,row["project"])
    h=c.execute("SELECT * FROM gc_handoffs WHERE request_id=?",(row["request_id"],)).fetchone()
    cc.require(h is not None and h["project"]==row["project"]
               and h["predecessor"]==row["predecessor"] and h["successor"]==row["generation"]
               and h["checkpoint_id"]==row["checkpoint_id"]
               and h["source_digest"]==p["source_digest"],"handoff binding missing")
    if completed:
        cc.require(h["completed_epoch"] is not None and h["completed_epoch"]<=p["epoch"],
                   "handoff commit not verified")
    else:
        cc.require(h["completed_epoch"] is None
                   and (allow_stale or h["prepared_epoch"]==p["epoch"]),
                   "handoff epoch changed")
    return h


def commit_fence(c,row,attempt):
    """Same transaction as retirement, route CAS and successor activation.
    No reopening, no policy-file write, no new grant creation."""
    h=bound(c,row)
    cc.require(h["attempt"]==attempt,"handoff attempt changed")
    project=row["project"]
    p=gi.project_row(c,project)
    cc.require(p["gate"]==0,"handoff gate opened")
    c.execute("""UPDATE gi_grants SET revoked=1 WHERE project=? AND agent=?
              AND generation=?""",(project,row["agent"],row["predecessor"]))
    # Epoch is project-wide. All previously approved grants become stale.
    c.execute("UPDATE gi_projects SET epoch=epoch+1,gate=0 WHERE project=?",(project,))
    c.execute("UPDATE gc_handoffs SET completed_epoch=? WHERE request_id=?",
              (p["epoch"]+1,row["request_id"]))
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(row["request_id"],"managed-cutover-fence"))


def require_fresh_grants(q,c,project):
    """Reopening turn mode needs a current approved send grant for EVERY
    registered active fixture generation, including the successor.
    Called only after tentative gate=1; failure rolls back the open.
    Policy remains a trusted external file, revalidated at scoped admission.
    """
    import agent_control as ac
    home=Path(q.path).parent
    p=gi.project_row(c,project)
    sources=ac.sources_for(home,project)
    check_source(c,project,sources)
    policy=ac.read_json(home/ac.POLICY)
    cc.require(isinstance(policy,dict) and isinstance(policy.get("grants"),list),
               "invalid fixture access policy")
    for a in c.execute("SELECT id FROM agents WHERE project=?",(project,)):
        ok=False
        for g in policy["grants"]:
            if not isinstance(g,dict) or g.get("project")!=project or g.get("agent")!=a["id"]:
                continue
            try:
                current=ac.authenticate(home,g["token_sha256"],"send")
                if current!=g:
                    continue
                binding=gi.scoped_binding(c,current,"send")
                if binding is not None and binding[3]==p["epoch"]:
                    ok=True
                    break
            except (ValueError,KeyError,TypeError):
                continue
        cc.require(ok,"fresh approved fixture grant required for every agent")
