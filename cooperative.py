"""Opt-in cooperative GitHub reports on the existing Queue, no transport.

A configured repository is a cooperative source, not a platform observation.
Only fresh append-only records from the configured branch are eligible.
"""
import json
import re
import time
import subprocess
import command_center as cc
import turn_budget as budget
from generation_ingress import managed, unique_pairs

DELAY = 15
FRESH = 45
REPORT = re.compile(r"status/([A-Za-z0-9][A-Za-z0-9._-]{0,95})/([A-Za-z0-9][A-Za-z0-9._-]{0,95})/([A-Za-z0-9][A-Za-z0-9._-]{0,95})\.json")
BASE = {"agent", "project", "task_id", "correlation", "status", "READY"}
RESULT = {"result_commit", "result_path"}

def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS cc_coop_sources(
        project TEXT PRIMARY KEY, repository TEXT NOT NULL, branch TEXT NOT NULL,
        head TEXT NOT NULL, session TEXT, fresh REAL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS cc_coop_agents(
        project TEXT NOT NULL, agent TEXT NOT NULL, state TEXT NOT NULL,
        report TEXT NOT NULL, task TEXT, correlation TEXT, ready INTEGER NOT NULL,
        session TEXT, since REAL, PRIMARY KEY(project,agent))""")
    c.execute("""CREATE TABLE IF NOT EXISTS cc_coop_reports(
        project TEXT NOT NULL, path TEXT NOT NULL, commit_sha TEXT NOT NULL,
        status TEXT NOT NULL, agent TEXT, task TEXT, correlation TEXT,
        result_commit TEXT, result_path TEXT, PRIMARY KEY(project,path))""")

def configured(c, project):
    return c.execute("SELECT * FROM cc_coop_sources WHERE project=?", (project,)).fetchone()

def enable(q, source):
    context = cc.fetch_source(source)
    _, repo, project, _, _, head = context
    with q.db() as c:
        cc.require(budget.paused(c) and budget.cap(c) and not managed(c,project),
                   "cooperative source requires paused budgeted ordinary project")
        cc.require(not configured(c,project), "cooperative source already enabled")
        cc.require(not c.execute("SELECT 1 FROM cc_turn_reservations WHERE project=? AND phase='ACTIVE'", (project,)).fetchone(),
                   "settle project reservations before enabling")
        cc.require(not c.execute("SELECT 1 FROM agents WHERE project=? AND (state!='IDLE' OR correlation IS NOT NULL)", (project,)).fetchone(),
                   "settle project agents before enabling")
        c.execute("INSERT INTO cc_coop_sources(project,repository,branch,head) VALUES(?,?,?,?)",
                  (project,repo,source.get("branch","main"),head))
    return head

def invalidate(q, project):
    with q.db() as c:
        c.execute("UPDATE cc_coop_sources SET fresh=NULL WHERE project=?", (project,))

def _read(context, commit, path):
    root, _, project, _, _, _ = context
    match = REPORT.fullmatch(path)
    cc.require(match is not None, "invalid report path")
    tree = cc.git(root,"ls-tree",commit,"--",path)
    cc.require(tree.startswith("100644 blob ") or tree.startswith("100755 blob "), "report not regular file")
    cc.require(0 < int(cc.git(root,"cat-file","-s",commit+":"+path)) <= 16384, "report size")
    record = json.loads(cc.git(root,"show",commit+":"+path),object_pairs_hook=unique_pairs)
    cc.require(type(record) is dict and BASE <= set(record), "report fields")
    status = record["status"]
    cc.require(status in {"READY","ODEBRANE","GOTOWE","BLOKER"} and
               type(record["READY"]) is bool and record["project"]==project and
               record["agent"]==match[1], "report identity")
    required=BASE|RESULT if status=="GOTOWE" else BASE|{"reason"} if status=="BLOKER" else BASE
    cc.require(set(record)==required, "unexpected report fields")
    if status=="BLOKER":
        cc.require(isinstance(record["reason"],str) and 0<len(record["reason"].strip())<=2000,"blocker reason missing")
    if status=="READY":
        cc.require(record["task_id"] is None and
                   record["correlation"] is None and match[2]=="initial", "initial readiness")
    else:
        cc.require(all(isinstance(record[k],str) and cc.ID.fullmatch(record[k])
                       for k in ("task_id","correlation")) and record["task_id"]==match[2],
                   "task identity")
        cc.require(status=="GOTOWE" or record["READY"] is False, "nonterminal readiness")
    if status=="GOTOWE":
        ref, result = record["result_commit"], record["result_path"]
        cc.require(isinstance(ref,str) and cc.SHA.fullmatch(ref) and isinstance(result,str)
                   and re.fullmatch(r"[A-Za-z0-9_./& -]{1,240}",result)
                   and not any(x in (".","..","") for x in result.split("/")), "result identity")
        cc.git(root,"merge-base","--is-ancestor",ref,commit)
        tree=cc.git(root,"ls-tree",ref,"--",result)
        cc.require(tree.startswith("100644 blob ") or tree.startswith("100755 blob "), "result missing")
        cc.require(result in cc.git(root,"diff-tree","--root","--no-commit-id","--name-only","-r",ref,"--",result).splitlines(),"result must change in pinned commit")
    return record

def _set(c,q,project,agent,path,state,task,correlation,ready,now):
    c.execute("""INSERT INTO cc_coop_agents VALUES(?,?,?,?,?,?,?,?,?)
        ON CONFLICT(project,agent) DO UPDATE SET state=excluded.state,report=excluded.report,
        task=excluded.task,correlation=excluded.correlation,ready=excluded.ready,
        session=excluded.session,since=excluded.since""",
        (project,agent,state,path,task,correlation,int(ready),q.coop_session,now))

def _apply(c,q,record,path,now,root,commit):
    project, agent = record["project"],record["agent"]
    a=c.execute("SELECT * FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
    if a is None or not cc.CHAT.fullmatch(a["url"]) or managed(c,project):
        return "UNREGISTERED"
    prior=c.execute("SELECT * FROM cc_coop_agents WHERE project=? AND agent=?",(project,agent)).fetchone()
    r=budget.active(c,project,agent)
    status,task,corr=record["status"],record["task_id"],record["correlation"]
    if status=="READY":
        if a["state"]!="IDLE" or a["correlation"] is not None or r is not None:
            return "MISMATCH"
        state="READY" if record["READY"] else "NOT_READY"
        _set(c,q,project,agent,path,state,None,None,record["READY"],now)
        return state
    if (r is None or r["handoff_request"] is not None or r["task"]!=task or r["correlation"]!=corr
        or (a["state"]!="IDLE" and a["correlation"]!=corr)
        or r["event_id"] is None or r["fixture_generation"] is not None):
        return "MISMATCH"
    event=c.execute("SELECT * FROM events WHERE id=?",(r["event_id"],)).fetchone()
    if event is None or event["project"]!=project or event["recipient"]!=agent or event["local_resume"]:
        return "MISMATCH"
    body=json.loads(event["body"])
    if body["task_id"]!=task or body["correlation_id"]!=corr or event["claim_seq"]!=r["claim_seq"]:
        return "MISMATCH"
    if status=="ODEBRANE":
        if (event["state"] not in ("DISPATCHING","DELIVERED") or a["state"] not in ("DISPATCHING","WORKING")
            or (prior is not None and prior["state"] in ("DONE_WAIT","BLOKER_RECEIVED"))):
            return "MISMATCH"
        # Cooperative acknowledgement, not evidence of platform input. Never
        # auto-reconcile UNCERTAIN, clear service latch or retry a send.
        if event["state"]=="DISPATCHING":
            c.execute("UPDATE events SET state='DELIVERED',lease=NULL,detail='COOPERATIVE_RECEIPT' WHERE id=?",(event["id"],))
            c.execute("UPDATE agents SET state='WORKING' WHERE project=? AND id=?",(project,agent))
        _set(c,q,project,agent,path,"ODEBRANE",task,corr,False,now)
    elif status=="GOTOWE":
        if (event["state"]!="DELIVERED" or a["state"] not in ("WORKING","IDLE") or prior is None
            or prior["state"] not in ("ODEBRANE","BLOKER_RECEIVED") or prior["task"]!=task or prior["correlation"]!=corr):
            return "MISMATCH"
        receipt=c.execute("SELECT commit_sha FROM cc_coop_reports WHERE project=? AND agent=? AND task=? AND correlation=? AND status='ODEBRANE' ORDER BY rowid DESC LIMIT 1",(project,agent,task,corr)).fetchone()
        if receipt is None or record["result_commit"]==receipt[0] or record["result_commit"]==commit:
            return "MISMATCH"
        try:
            cc.git(root,"merge-base","--is-ancestor",receipt[0],record["result_commit"])
        except subprocess.SubprocessError:
            return "MISMATCH"
        _set(c,q,project,agent,path,"DONE_WAIT",task,corr,record["READY"],now)
    else:
        acknowledged=prior is not None and prior["state"] in ("ODEBRANE","BLOKER_RECEIVED") and prior["task"]==task and prior["correlation"]==corr
        _set(c,q,project,agent,path,"BLOKER_RECEIVED" if acknowledged else "BLOKER",task,corr,False,now)
    c.execute("INSERT INTO log(event,action) VALUES(?,?)",(event["id"],"coop:"+status))
    return status

def _mature(c,q,project,now):
    if not budget.cap(c) or not budget.consistent(c) or budget.has_uncertainty(c):
        return
    for row in c.execute("SELECT * FROM cc_coop_agents WHERE project=? AND state='DONE_WAIT'",(project,)).fetchall():
        if row["session"]!=q.coop_session or now-row["since"]<DELAY:
            continue
        r=budget.active(c,project,row["agent"])
        a=c.execute("SELECT * FROM agents WHERE project=? AND id=?",(project,row["agent"])).fetchone()
        if (r is None or a is None or r["task"]!=row["task"] or r["correlation"]!=row["correlation"]
            or r["handoff_request"] is not None or a["state"] not in ("WORKING","IDLE")):
            continue
        event=c.execute("SELECT * FROM events WHERE id=?",(r["event_id"],)).fetchone()
        if event is None or event["state"]!="DELIVERED" or event["claim_seq"]!=r["claim_seq"]:
            continue
        # Explicit project cooperative release; not an independent end-of-turn
        # witness. Preserve normal resource and capacity ledger invariants.
        c.execute("UPDATE agents SET state='IDLE',correlation=NULL WHERE project=? AND id=?",(project,row["agent"]))
        c.execute("UPDATE cc_turn_reservations SET phase='RELEASED' WHERE id=?",(r["id"],))
        budget.release_resources(c,r)
        c.execute("UPDATE cc_coop_agents SET state=? WHERE project=? AND agent=?",
                  ("READY" if row["ready"] else "DONE",project,row["agent"]))
        c.execute("INSERT INTO log(event,action) VALUES(?,?)",(event["id"],"coop:terminal-delay-elapsed"))

def poll(q,source,context=None):
    project=source["project"]
    with q.db() as c:
        old=configured(c,project)
        if old is None:
            return None
        prior=dict(old)
    try:
        context=context or cc.fetch_source(source)
        root,repo,project,_,_,head=context
        cc.require(repo==prior["repository"] and source.get("branch","main")==prior["branch"],"cooperative source changed")
        cc.require(not cc.git(root,"replace","-l"),"replacement objects not supported")
        cc.git(root,"merge-base","--is-ancestor",prior["head"],head)
        commits=cc.git(root,"rev-list","--reverse","--first-parent",prior["head"]+".."+head).splitlines()
        records=[]
        previous=prior["head"]
        for commit in commits:
            parents=cc.git(root,"rev-list","--parents","-n","1",commit).split()
            cc.require(len(parents)>=2 and parents[1]==previous,"cooperative first-parent history changed")
            # A merge may contain reports without an unambiguous single
            # append commit. Stop only if the status tree changed.
            delta=cc.git(root,"diff","--name-status","--no-renames",previous,commit).splitlines()
            relevant=[line for line in delta if "\t" in line and REPORT.fullmatch(line.split("\t",1)[1])]
            if relevant:
                cc.require(len(parents)==2 and parents[1]==previous and len(delta)==1 and relevant[0].startswith("A\t"),"cooperative history is not append-only")
            previous=commit
            if not relevant:
                continue
            path=relevant[0][2:]
            try:
                record=_read(context,commit,path)
            except (ValueError,TypeError,KeyError,subprocess.SubprocessError):
                record=None
            records.append((commit,path,record))
        now=time.monotonic()
        counts={}
        with q.db() as c:
            current=configured(c,project)
            cc.require(current is not None and current["head"]==prior["head"],"concurrent cooperative poll")
            cc.require(budget.cap(c) and not managed(c,project) and budget.consistent(c) and budget.within(c),"cooperative ledger inconsistent")
            if current["session"]!=q.coop_session:
                c.execute("UPDATE cc_coop_agents SET session=?,since=? WHERE project=? AND state IN ('READY','DONE_WAIT')",
                          (q.coop_session,now,project))
            for commit,path,record in records:
                if record is None:
                    # Do not keep a pending READY after malformed activity
                    # from the same registered agent.
                    agent=REPORT.fullmatch(path)[1]
                    c.execute("UPDATE cc_coop_agents SET ready=0,state='INVALID' WHERE project=? AND agent=? AND state IN ('READY','DONE_WAIT')",(project,agent))
                    state="REJECTED"
                else:
                    state=_apply(c,q,record,path,now,root,commit)
                    if state=="MISMATCH":
                        c.execute("UPDATE cc_coop_agents SET ready=0,state='INVALID' WHERE project=? AND agent=? AND state IN ('READY','DONE_WAIT')",(project,record["agent"]))
                fields=record or {}
                c.execute("INSERT INTO cc_coop_reports VALUES(?,?,?,?,?,?,?,?,?)",(project,path,commit,state,fields.get("agent"),fields.get("task_id"),fields.get("correlation"),fields.get("result_commit"),fields.get("result_path")))
                counts[state]=counts.get(state,0)+1
            c.execute("UPDATE cc_coop_sources SET head=?,session=?,fresh=? WHERE project=?",(head,q.coop_session,now,project))
            _mature(c,q,project,now)
        return counts
    except Exception:
        invalidate(q,project)
        raise

def eligible(c,q,row):
    source=configured(c,row["project"])
    if source is None:
        return True
    if not budget.cap(c) or not cc.CHAT.fullmatch(row["url"]) or row["local_resume"]:
        return False
    now=time.monotonic()
    if source["session"]!=q.coop_session or source["fresh"] is None or not 0<=now-source["fresh"]<=FRESH:
        return False
    ready=c.execute("SELECT * FROM cc_coop_agents WHERE project=? AND agent=?",
                    (row["project"],row["recipient"])).fetchone()
    return bool(ready is not None and ready["state"]=="READY" and ready["ready"]==1
                and ready["session"]==q.coop_session and now-ready["since"]>=DELAY)

def consume(c,row):
    if configured(c,row["project"]) is not None:
        changed=c.execute("UPDATE cc_coop_agents SET state='CLAIMED',ready=0 WHERE project=? AND agent=? AND state='READY'",
                          (row["project"],row["recipient"]))
        cc.require(changed.rowcount==1,"cooperative READY already consumed")
