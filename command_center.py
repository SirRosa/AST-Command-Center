"""AST Command Center: local, fail-closed dispatch queue (stdlib only)."""
import argparse, contextlib, hashlib, json, os, re, secrets, sqlite3, subprocess, threading, time
from pathlib import Path, PurePosixPath
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import turn_budget as budget

HOME = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "AST-Command-Center"
ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SHA = re.compile(r"^[a-f0-9]{40}$")
CHAT = re.compile(r"^https://chatgpt\.com/c/[a-f0-9-]{36}$")
LOCAL_RESUME_PREFIX = "cc-resume-"
TYPES = {"TASK_ASSIGNED", "REPORT_READY", "CHECKPOINT_READY", "TURN_RELEASED", "BLOCKED"}
FIELDS = {"schema_version","event_id","project_id","sender","recipient","type","task_id","correlation_id","created_at","document","release_turn","requires_user"}

def require(ok, msg):
    if not ok: raise ValueError(msg)

def validate(e, repo):
    require(isinstance(e,dict) and type(e.get("schema_version")) is int and e["schema_version"] in (1,2), "schema version")
    require(set(e)==(FIELDS if e["schema_version"]==1 else FIELDS|{"release_correlation_id"}), "invalid event fields")
    for k in ("event_id","project_id","sender","recipient","task_id","correlation_id"):
        require(isinstance(e[k],str) and ID.fullmatch(e[k]), "invalid "+k)
    require(not e["event_id"].startswith(LOCAL_RESUME_PREFIX) and not e["correlation_id"].startswith(LOCAL_RESUME_PREFIX), "reserved local namespace")
    require(e["sender"]!=e["recipient"] and e["type"] in TYPES, "invalid routing/type")
    require(type(e["release_turn"]) is bool and type(e["requires_user"]) is bool, "invalid flags")
    if e["schema_version"]==2:
        rc=e["release_correlation_id"]
        require((e["release_turn"] and isinstance(rc,str) and ID.fullmatch(rc)) or (not e["release_turn"] and rc is None),"invalid release correlation")
        if e["type"]=="TURN_RELEASED":
            require(e["release_turn"] and not e["requires_user"],"invalid standalone release")
    require(isinstance(e["created_at"],str) and len(e["created_at"])<=40, "invalid timestamp")
    d=e["document"]
    require(isinstance(d,dict) and set(d)=={"repository","commit","path"}, "invalid document")
    require(d["repository"]==repo and REPO.fullmatch(repo), "repository mismatch")
    require(isinstance(d["commit"],str) and SHA.fullmatch(d["commit"]), "invalid commit")
    p=d["path"]
    require(isinstance(p,str) and 0<len(p)<=240 and re.fullmatch(r"[A-Za-z0-9_./& -]+",p) and not p.startswith("/") and not any(x in (".","..","") for x in p.split("/")), "unsafe path")
    return e

def release_correlation(e):
    if not e["release_turn"]:return None
    return e["correlation_id"] if e["schema_version"]==1 else e["release_correlation_id"]

class Queue:
    def __init__(self,path,*,reference_format="url"):
        require(reference_format in ("url","plain"),"invalid reference format")
        self.path=path
        self.coop_session=secrets.token_hex(16)
        self._reference_format=reference_format
        with self.db() as c:
            # executescript would implicitly commit BEGIN IMMEDIATE before
            # schema migrations. Keep initialization and ALTERs serialized.
            schema="""
            CREATE TABLE IF NOT EXISTS agents(project TEXT,id TEXT,url TEXT UNIQUE, state TEXT NOT NULL, correlation TEXT, PRIMARY KEY(project,id));
            CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,project TEXT,recipient TEXT,body TEXT NOT NULL,digest TEXT NOT NULL,state TEXT NOT NULL,lease TEXT,detail TEXT,seq INTEGER);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS project_pauses(project TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS resource_requirements(project TEXT,agent TEXT,resource TEXT,PRIMARY KEY(project,agent,resource));
            CREATE TABLE IF NOT EXISTS resource_locks(resource TEXT PRIMARY KEY,project TEXT,agent TEXT,correlation TEXT);
            INSERT OR IGNORE INTO settings VALUES('paused','1');
            CREATE TABLE IF NOT EXISTS log(seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT DEFAULT CURRENT_TIMESTAMP, event TEXT, action TEXT);
            """
            for statement in schema.split(";"):
                if statement.strip():c.execute(statement)
            columns={x[1] for x in c.execute("PRAGMA table_info(events)")}
            if "retry_after" not in columns:
                c.execute("ALTER TABLE events ADD COLUMN retry_after REAL NOT NULL DEFAULT 0")
            if "claim_seq" not in columns:
                c.execute("ALTER TABLE events ADD COLUMN claim_seq INTEGER")
                c.execute("UPDATE events SET claim_seq=CAST(detail AS INTEGER) WHERE state='DISPATCHING' AND detail GLOB '[0-9]*'")
            if "local_resume" not in columns:
                c.execute("ALTER TABLE events ADD COLUMN local_resume INTEGER NOT NULL DEFAULT 0")
            c.execute("CREATE TABLE IF NOT EXISTS notices(event TEXT,kind TEXT,PRIMARY KEY(event,kind))")
            budget.init(c)
            from cooperative import init
            init(c)
    def render_prompt(self,e):
        """One canonical renderer for claim and exact authorization readback."""
        return prompt(e,reference_format=self._reference_format)
    @contextlib.contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=10)
        c.row_factory=sqlite3.Row
        try:
            c.execute("PRAGMA busy_timeout=10000")
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback(); raise
        finally: c.close()
    def recover(self):
        from generation_turns import recover
        with self.db() as c:
            if budget.cap(c) and not budget.consistent(c):
                # Unknown legacy/external state must be reconciled, not
                # rewritten to a misleading IDLE or new deliverable event.
                c.execute("UPDATE settings SET value='1' WHERE key='paused'")
                c.execute("INSERT INTO log(event,action) VALUES(NULL,'budget-recovery-inconsistent')")
                return
            budget.recover_initial(c)
            recover(self,c)
            c.execute("UPDATE agents SET state='UNCERTAIN' WHERE state='DISPATCHING'")
            c.execute("UPDATE events SET state='UNCERTAIN',detail='dispatcher restarted during delivery' WHERE state='DISPATCHING'")
            c.execute("UPDATE settings SET value='1' WHERE key='paused'")
    def register(self,project,agent,url,fixture=False):
        require(ID.fullmatch(project) and ID.fullmatch(agent), "invalid agent")
        require(CHAT.fullmatch(url) or (fixture and re.fullmatch(r"http://127\.0\.0\.1:\d+/fixture/[a-z0-9-]+",url)), "invalid URL")
        with self.db() as c:
            from generation_ingress import deny_managed
            deny_managed(c,project)
            old=c.execute("SELECT url,state FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
            if old:
                require(old["url"]==url,"agent already registered with different URL")
                return
            require(budget.active(c,project,agent) is None,"initial lifecycle reservation still active")
            c.execute("INSERT INTO agents VALUES(?,?,?,'IDLE',NULL)",(project,agent,url))
    def pause(self,paused):
        with self.db() as c:
            require(paused or not budget.latched(c),"service limit latched; explicit clear required")
            c.execute("UPDATE settings SET value=? WHERE key='paused'",("1" if paused else "0",))
    def record_service_limit(self):
        with self.db() as c:
            c.execute("UPDATE settings SET value='1' WHERE key IN ('paused','service_limit_latched')")
            c.execute("INSERT INTO log(event,action) VALUES(NULL,'service-limit-latched')")
    def clear_service_limit(self,*,operator_confirmed=False):
        require(operator_confirmed is True,"operator must independently confirm service restriction ended")
        with self.db() as c:
            require(budget.latched(c),"service limit is not latched")
            c.execute("UPDATE settings SET value='0' WHERE key='service_limit_latched'")
            c.execute("UPDATE settings SET value='1' WHERE key='paused'")
            # Remain paused: clearing is not permission to send.
    def enable_turn_budget(self,maximum=6):
        with self.db() as c: budget.enable(c,maximum)
    def set_turn_role(self,project,agent,role):
        with self.db() as c: budget.set_role(c,project,agent,role)
    def turn_budget_status(self):
        with self.db() as c: return budget.status(c)
    def confirm_turn_end(self,project,agent,correlation,*,operator_confirmed_inactive=False):
        with self.db() as c:
            budget.confirm_end(c,project,agent,correlation,operator_confirmed_inactive=operator_confirmed_inactive)
    def reserve_manual_turn(self,project,agent,task,correlation,*,operator_confirmed=False):
        require(all(isinstance(x,str) and ID.fullmatch(x) for x in (project,agent,task,correlation)),"invalid manual turn identity")
        with self.db() as c:
            budget.reserve_manual(self,c,project,agent,task,correlation,operator_confirmed=operator_confirmed)
    def cancel_manual_turn(self,project,agent,correlation,*,operator_confirmed_no_effect=False):
        with self.db() as c:
            budget.cancel_manual(self,c,project,agent,correlation,operator_confirmed_no_effect=operator_confirmed_no_effect)
    def pause_project(self,project,paused):
        require(isinstance(project,str) and ID.fullmatch(project),"invalid project")
        with self.db() as c:
            if paused:c.execute("INSERT OR IGNORE INTO project_pauses VALUES(?)",(project,))
            else:c.execute("DELETE FROM project_pauses WHERE project=?",(project,))
    def require_resource(self,project,agent,resource):
        require(all(isinstance(x,str) and ID.fullmatch(x) for x in (project,agent,resource)),"invalid resource assignment")
        with self.db() as c:
            require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1","pause before resource configuration")
            a=c.execute("SELECT state FROM agents WHERE project=? AND id=?",(project,agent)).fetchone()
            require(a is not None and a["state"]=="IDLE" and budget.active(c,project,agent) is None,
                    "agent must be idle and unreserved")
            c.execute("INSERT OR IGNORE INTO resource_requirements VALUES(?,?,?)",(project,agent,resource))
    def release_resources(self,c,project,agent,correlation):
        # A logical release is not proof the actual turn stopped. Keep its
        # resource ownership with the budget until independent confirmation
        # or a positively reconciled no-effect result.
        if budget.cap(c) and budget.active(c,project,agent) is not None:return
        c.execute("DELETE FROM resource_locks WHERE project=? AND agent=? AND correlation=?",(project,agent,correlation))
    def ingest(self,e,repo):
        with self.db() as c:
            return self._ingest_transaction(c,e,repo)
    def _ingest_transaction(self,c,e,repo,*,proof=None):
        # Trusted internal method: only ScopedQueue may supply pinned proof.
        from generation_ingress import guard,check_duplicate,write_receipt
        validate(e,repo); body=json.dumps(e,sort_keys=True,separators=(",",":")); digest=hashlib.sha256(body.encode()).hexdigest()
        receipt=guard(c,e,repo,digest,proof)
        prev=c.execute("SELECT digest,seq FROM events WHERE id=?",(e["event_id"],)).fetchone()
        if prev:
            require(prev["digest"]==digest,"event ID collision")
            check_duplicate(c,e,receipt,prev)
            if receipt is not None:
                from generation_turns import check_release_replay
                check_release_replay(c,e,proof[1].attempt)
            return False
        sender=c.execute("SELECT * FROM agents WHERE project=? AND id=?",(e["project_id"],e["sender"])).fetchone()
        target=c.execute("SELECT * FROM agents WHERE project=? AND id=?",(e["project_id"],e["recipient"])).fetchone()
        require(sender is not None and target is not None,"unregistered agent")
        released=release_correlation(e)
        turn=None
        if receipt is not None:
            from generation_turns import enabled,release_target,unique_correlation
            if enabled(c,e["project_id"]):
                unique_correlation(c,e)
                turn=release_target(c,e,receipt,proof[1].attempt)
        if (receipt is None and released is not None and sender["state"]=="WORKING"
                and sender["correlation"]==released and budget.allow_legacy_release(c,e)):
            c.execute("UPDATE agents SET state='IDLE',correlation=NULL WHERE project=? AND id=?",(e["project_id"],e["sender"]))
            self.release_resources(c,e["project_id"],e["sender"],released)
        state="BLOCKED" if e["requires_user"] or e["type"]=="BLOCKED" else "RECORDED" if e["schema_version"]==2 and e["type"]=="TURN_RELEASED" else "QUEUED"
        seq=c.execute("SELECT COALESCE(MAX(seq),0)+1 FROM events").fetchone()[0]
        c.execute("INSERT INTO events(id,project,recipient,body,digest,state,lease,detail,seq) VALUES(?,?,?,?,?,?,NULL,NULL,?)",(e["event_id"],e["project_id"],e["recipient"],body,digest,state,seq))
        write_receipt(c,receipt,seq)
        if turn is not None:
            from generation_turns import apply_release
            apply_release(self,c,turn,e["event_id"])
        c.execute("INSERT INTO log(event,action) VALUES(?,?)",(e["event_id"],"ingest:"+state)); return True
    def resume_targets(self):
        from cc_requests import resume_targets
        return resume_targets(self)
    def promote_resume(self, observation, *, lifecycle_clear=False, max_age=5.0):
        from cc_requests import promote_resume
        return promote_resume(self, observation, lifecycle_clear=lifecycle_clear, max_age=max_age)
    def authorize_resume(self, claim, observation, *, lifecycle_clear=False, max_age=5.0):
        from cc_requests import authorize_resume
        return authorize_resume(self, claim, observation, lifecycle_clear=lifecycle_clear, max_age=max_age)
    def _select_claim(self,c,fixture=False,available=None,max_deliveries=None, *,
                      resume_observation=None,resume_lifecycle_clear=False,resume_max_age=5.0,_fixture_turn=False):
        """Select in Queue order, with no reservation, lease or write."""
        if budget.paused(c): return None
        if max_deliveries is not None:
            require(type(max_deliveries) is int and max_deliveries>0,"invalid delivery cap")
            if c.execute("SELECT COUNT(*) FROM events WHERE state IN ('DELIVERED','DISPATCHING','UNCERTAIN')").fetchone()[0]>=max_deliveries:return None
        # Single in-flight transport; one active turn per agent.
        if c.execute("SELECT 1 FROM events WHERE state='DISPATCHING'").fetchone(): return None
        rows=c.execute("""SELECT e.*,a.url FROM events e JOIN agents a ON e.project=a.project AND e.recipient=a.id
            WHERE e.state='QUEUED' AND a.state='IDLE' AND (a.url LIKE 'http://127.0.0.1:%')=? AND e.retry_after<=?
            AND NOT EXISTS (SELECT 1 FROM project_pauses p WHERE p.project=e.project)
            AND NOT EXISTS (SELECT 1 FROM resource_requirements r JOIN resource_locks l ON l.resource=r.resource WHERE r.project=e.project AND r.agent=e.recipient)
            ORDER BY e.local_resume,e.seq""",(int(fixture),time.time())).fetchall()
        row=None
        from generation_ingress import managed
        for candidate in rows:
            if managed(c,candidate["project"]):
                if not _fixture_turn:continue
                from generation_turns import eligible
                if not eligible(c,candidate):continue
            elif _fixture_turn:continue
            if available is not None and candidate["url"] not in available:continue
            from cooperative import eligible
            if not eligible(c,self,candidate):continue
            if candidate["local_resume"]:
                from cc_requests import resume_claim_allowed
                if not resume_claim_allowed(c,candidate,fixture,resume_observation,resume_lifecycle_clear,resume_max_age):continue
            body=json.loads(candidate["body"])
            if budget.cap(c) and (body.get("schema_version")!=2 or not budget.can_reserve(
                    c,candidate["project"],candidate["recipient"],body["correlation_id"],candidate["id"])):
                continue
            row=candidate;break
        return row

    def claim(self,fixture=False,available=None,max_deliveries=None,event_id=None, *,
              resume_observation=None,resume_lifecycle_clear=False,resume_max_age=5.0,_fixture_turn=False):
        require(not _fixture_turn or (fixture is True and event_id is not None and available is not None and len(available)==1),"explicit targeted fixture turn required")
        with self.db() as c:
            row=self._select_claim(c,fixture,available,max_deliveries,
                resume_observation=resume_observation,resume_lifecycle_clear=resume_lifecycle_clear,
                resume_max_age=resume_max_age,_fixture_turn=_fixture_turn)
            # Targeted manual claim must not silently reserve a different event or skip an earlier eligible event for this agent.
            if row is None or (event_id is not None and row["id"]!=event_id):return None
            e=json.loads(row["body"]); lease=secrets.token_hex(24)
            watermark=c.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()[0]
            budget.reserve(c,row["project"],row["recipient"],e["correlation_id"],e["task_id"],row["id"],watermark)
            from cooperative import consume
            consume(c,row)
            attempt=None
            if _fixture_turn:
                from generation_turns import record_claim
                attempt=record_claim(c,row,e,lease,watermark)
            c.execute("UPDATE events SET state='DISPATCHING',lease=?,claim_seq=?,detail=NULL WHERE id=?",(lease,watermark,row["id"]))
            c.execute("UPDATE agents SET state='DISPATCHING',correlation=? WHERE project=? AND id=?",(e["correlation_id"],row["project"],row["recipient"]))
            c.execute("INSERT INTO resource_locks SELECT resource,project,agent,? FROM resource_requirements WHERE project=? AND agent=?",(e["correlation_id"],row["project"],row["recipient"]))
            job={"event_id":row["id"],"project":row["project"],"lease":lease,"url":row["url"],"prompt":self.render_prompt(e)}
            if attempt is not None:job["fixture_attempt"]=attempt
            if row["local_resume"]:
                from cc_requests import record_resume_claim
                record_resume_claim(c,row["id"])
                job["local_resume"]=True
            return job
    def released_after_claim(self,c,row):
        if row["claim_seq"] is None:return False
        guarded=budget.release_after_claim(c,row)
        if guarded is not None:return guarded
        sent=json.loads(row["body"])
        for later in c.execute("SELECT body FROM events WHERE project=? AND seq>?",(row["project"],row["claim_seq"])):
            release=json.loads(later["body"])
            if release["sender"]==row["recipient"] and release_correlation(release)==sent["correlation_id"]:
                return True
        return False
    def finish(self,event,lease,outcome,reason=None,*,_fixture_attempt=None):
        require(outcome in {"SENT","NOT_SENT","UNCERTAIN"},"invalid outcome")
        require(reason is None or reason in {"URL_MISMATCH","BUSY","EDITOR_NOT_UNIQUE_OR_VISIBLE","EDITOR_NOT_EDITABLE","DRAFT_PRESENT","INSERT_UNAVAILABLE","INSERT_FAILED","STATE_CHANGED","DRAFT_MISMATCH","SEND_NOT_READY","BUSY_TRANSITION","BUSY_TRANSITION_MISSING","TRANSPORT_ERROR","TRANSPORT_RESULT","TAB_NOT_READY","PRE_INJECTION_ERROR","POST_INJECTION_ERROR","INPUT_ACTION_CONFIRMED"},"invalid diagnostic reason")
        require(reason!="INPUT_ACTION_CONFIRMED" or outcome=="UNCERTAIN","input action is not delivery receipt")
        with self.db() as c:
            row=c.execute("SELECT * FROM events WHERE id=?",(event,)).fetchone()
            require(row is not None and row["state"]=="DISPATCHING" and secrets.compare_digest(row["lease"],lease),"invalid lease")
            if reason=="INPUT_ACTION_CONFIRMED":
                # Atomic with the uncertain outcome; there is no interval
                # where a confirmed input action is treated as delivery.
                c.execute("UPDATE settings SET value='1' WHERE key='paused'")
            from generation_ingress import managed
            if managed(c,row["project"]):
                require(_fixture_attempt is not None,"managed finish requires explicit fixture attempt")
                from generation_turns import settle
                result=settle(self,c,row,_fixture_attempt,outcome)
                if outcome=="NOT_SENT":budget.after_not_sent(c,row)
                return result
            require(_fixture_attempt is None,"fixture attempt cannot settle legacy event")
            if row["local_resume"]:
                from cc_requests import finish_resume
                result=finish_resume(self,c,row,outcome,reason)
                if outcome=="NOT_SENT":budget.after_not_sent(c,row)
                return result
            state={"SENT":"DELIVERED","NOT_SENT":"QUEUED","UNCERTAIN":"UNCERTAIN"}[outcome]
            astate={"SENT":"WORKING","NOT_SENT":"IDLE","UNCERTAIN":"UNCERTAIN"}[outcome]
            released=self.released_after_claim(c,row)
            if outcome=="SENT" and released:astate="IDLE"
            if outcome=="NOT_SENT" and released:state=astate="UNCERTAIN"
            c.execute("UPDATE events SET state=?,lease=NULL,detail=?,retry_after=? WHERE id=?",(state,"conflicting release" if outcome=="NOT_SENT" and released else reason,time.time()+30 if outcome=="NOT_SENT" and not released else 0,event))
            c.execute("UPDATE agents SET state=?,correlation=CASE WHEN ?='IDLE' THEN NULL ELSE correlation END WHERE project=? AND id=?",(astate,astate,row["project"],row["recipient"]))
            if astate=="IDLE":
                self.release_resources(c,row["project"],row["recipient"],json.loads(row["body"])["correlation_id"])
            c.execute("INSERT INTO log(event,action) VALUES(?,?)",(event,outcome+(":"+reason if reason else "")))
            if outcome=="NOT_SENT":budget.after_not_sent(c,row)
    def reconcile(self,event,outcome,*,_fixture_attempt=None):
        require(outcome in {"SENT","NOT_SENT"},"invalid reconciliation")
        with self.db() as c:
            require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1","pause before reconciliation")
            r=c.execute("SELECT * FROM events WHERE id=?",(event,)).fetchone()
            require(r is not None and r["state"]=="UNCERTAIN","event is not uncertain")
            a=c.execute("SELECT * FROM agents WHERE project=? AND id=?",(r["project"],r["recipient"])).fetchone()
            require(a is not None and a["state"]=="UNCERTAIN","agent is not uncertain")
            from generation_ingress import managed
            if managed(c,r["project"]):
                require(_fixture_attempt is not None,"managed reconcile requires explicit fixture attempt")
                from generation_turns import settle
                result=settle(self,c,r,_fixture_attempt,outcome,reconciled=True)
                if outcome=="NOT_SENT":budget.after_not_sent(c,r)
                return result
            require(_fixture_attempt is None,"fixture attempt cannot settle legacy event")
            if r["local_resume"]:
                from cc_requests import reconcile_resume
                result=reconcile_resume(self,c,r,outcome)
                if outcome=="NOT_SENT":budget.after_not_sent(c,r)
                return result
            released=self.released_after_claim(c,r)
            require(not (outcome=="NOT_SENT" and released),"matching release already received; resolve as SENT after verification")
            state,astate=("DELIVERED","IDLE" if released else "WORKING") if outcome=="SENT" else ("QUEUED","IDLE")
            c.execute("UPDATE events SET state=?,lease=NULL,detail=NULL,retry_after=0 WHERE id=?",(state,event))
            c.execute("UPDATE agents SET state=?,correlation=CASE WHEN ?='IDLE' THEN NULL ELSE correlation END WHERE project=? AND id=?",(astate,astate,r["project"],r["recipient"]))
            if astate=="IDLE":
                self.release_resources(c,r["project"],r["recipient"],json.loads(r["body"])["correlation_id"])
            c.execute("INSERT INTO log(event,action) VALUES(?,?)",(event,"manual-reconcile:"+outcome))
            if outcome=="NOT_SENT":budget.after_not_sent(c,r)
    def pending_notices(self,include_reports=False):
        with self.db() as c:
            result=[]
            for row in c.execute("SELECT id,state,body FROM events WHERE state IN ('BLOCKED','UNCERTAIN','QUEUED') ORDER BY seq"):
                body=json.loads(row["body"])
                from generation_ingress import managed
                if managed(c,body["project_id"]):continue
                kind=row["state"] if row["state"]!="QUEUED" else "REPORT_READY" if include_reports and body["type"]=="REPORT_READY" else None
                if kind and not c.execute("SELECT 1 FROM notices WHERE event=? AND kind=?",(row["id"],kind)).fetchone():
                    result.append((row["id"],kind))
            return result
    def acknowledge_notice(self,event,kind):
        with self.db() as c:c.execute("INSERT OR IGNORE INTO notices VALUES(?,?)",(event,kind))
    def state(self):
        from generation_ingress import managed
        with self.db() as c:
            result={"paused":budget.paused(c),
              "agents":[dict(x) for x in c.execute("SELECT project,id,state,correlation FROM agents ORDER BY project,id")],
              "targets":[x["url"] for x in c.execute("SELECT project,id,url FROM agents WHERE state='IDLE'")
                         if not managed(c,x["project"]) and (not budget.cap(c) or (
                             budget.role_for(c,x["project"],x["id"]) is not None
                             and budget.active(c,x["project"],x["id"]) is None))],
              "paused_projects":[x[0] for x in c.execute("SELECT project FROM project_pauses ORDER BY project")],
              "resource_locks":[dict(x) for x in c.execute("SELECT * FROM resource_locks ORDER BY resource")],
              "events":[dict(x) for x in c.execute("SELECT id,project,recipient,state,detail FROM events ORDER BY seq DESC LIMIT 100")]}
            if budget.cap(c) or budget.latched(c):result["turn_budget"]=budget.status(c)
            return result

def prompt(e,*,reference_format="url"):
    from urllib.parse import quote
    require(reference_format in ("url","plain"),"invalid reference format")
    d=e["document"]
    if reference_format=="url":
        reference="https://github.com/"+d["repository"]+"/blob/"+d["commit"]+"/"+quote(d["path"],safe="/")
    else:
        # Validated event fields retain the same exact immutable document.
        # Avoid automatic rich-link widgets in the browser composer.
        reference=f"repozytorium: {d['repository']}; commit: {d['commit']}; ścieżka: {d['path']}"
    footer="\nOBOWIĄZEK CC: przed pracą zapisz ODEBRANE na GitHubie; po pracy wynik, GOTOWE i jawne READY=true/false; zgłaszaj BLOKER. Osobne niezmienne pliki status/<agent>/<task>/<unikalne-ID>.json, z project, agent, task_id, correlation, status, READY. GOTOWE: result_commit, result_path; BLOKER: reason. Po READY: 15 s, najwyżej jedno zadanie. Dołącz tę zasadę do każdej wiadomości."
    if e["type"]=="RESUME_LOCAL":
        return f"AST Command Center | RESUME | {e['event_id']}\nProjekt: {e['project_id']}; agent: {e['recipient']}; zadanie: {e['task_id']}; correlation_id: {e['correlation_id']}.\nKontynuuj wyłącznie niedokończone autoryzowane zadanie według checkpointu: {reference}\nPrzestrzegaj bieżących decyzji i ograniczeń usługi. Zapisz kolejny checkpoint lub raport i zakończ turę."+footer
    return f"AST Command Center | {e['type']} | {e['event_id']}\nProjekt: {e['project_id']}; nadawca: {e['sender']}; adresat: {e['recipient']}; zadanie: {e['task_id']}; correlation_id: {e['correlation_id']}.\nOdczytaj wskazany dokument przez GitHub: {reference}\nWykonaj tylko autoryzowany zakres. Zapisz raport i zdarzenie zgodnie z kontraktem projektu (release_correlation_id = identyfikator kończonej tury, nie kolejnego zadania), a następnie zakończ turę. Nie nasłuchuj."+footer

def git(path,*args):
    env=dict(os.environ,GIT_TERMINAL_PROMPT="0",GCM_INTERACTIVE="Never")
    return subprocess.check_output(["git","-C",str(path),*args],stderr=subprocess.DEVNULL,timeout=30,env=env).decode("utf-8").strip()

def valid_branch(branch):
    return (isinstance(branch,str) and len(branch)<=160 and all(ID.fullmatch(p) and not p.endswith((".lock",".")) and ".." not in p for p in branch.split("/")))

def fetch_source(source):
    path=Path(source["checkout"]); repo=source["repository"]; branch=source.get("branch","main")
    project=source["project"]; prefix=source.get("event_directory","events")
    require(REPO.fullmatch(repo) and valid_branch(branch) and ID.fullmatch(project),"invalid source")
    require(re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*",prefix),"invalid event directory")
    allowed=source.get("allowed_event_ids")
    require(allowed is None or (isinstance(allowed,list) and all(isinstance(x,str) and ID.fullmatch(x) for x in allowed)),"invalid event allowlist")
    remote=git(path,"remote","get-url","origin").rstrip("/")
    require(remote in ("https://github.com/"+repo,"https://github.com/"+repo+".git"),"unexpected origin")
    # Do not use shared FETCH_HEAD: polling and an explicit submission may fetch concurrently.
    tracking="refs/remotes/origin/"+branch
    git(path,"fetch","--no-tags","--no-write-fetch-head","origin","refs/heads/"+branch+":"+tracking)
    head=git(path,"rev-parse",tracking+"^{commit}")
    require(SHA.fullmatch(head),"invalid source head")
    return path,repo,project,prefix,allowed,head

def read_source_event(context, f, commit=None):
    path,repo,project,prefix,allowed,head=context
    require(isinstance(f,str) and re.fullmatch(re.escape(prefix)+r"/[A-Za-z0-9._-]+\.json",f),"invalid event path")
    revision=head if commit is None else commit
    require(isinstance(revision,str) and SHA.fullmatch(revision),"invalid event commit")
    require(git(path,"cat-file","-t",revision)=="commit","event reference is not a commit")
    if revision!=head:
        git(path,"merge-base","--is-ancestor",revision,head)
        require(git(path,"rev-parse",revision+":"+f)==git(path,"rev-parse",head+":"+f),"event changed or removed")
    require(git(path,"cat-file","-t",revision+":"+f)=="blob","event is not a file")
    require(int(git(path,"cat-file","-s",revision+":"+f))<=16384,"event too large")
    e=validate(json.loads(git(path,"show",revision+":"+f)),repo)
    require(f==prefix+"/"+e["event_id"]+".json","event filename mismatch")
    require(e["project_id"]==project,"project mismatch")
    require(allowed is None or e["event_id"] in allowed,"event not allowlisted")
    d=e["document"]
    require(git(path,"cat-file","-t",d["commit"])=="commit","document reference is not a commit")
    git(path,"merge-base","--is-ancestor",d["commit"],revision)
    require(git(path,"cat-file","-t",d["commit"]+":"+d["path"])=="blob","document is not a file")
    return e

def poll(q,source):
    try:
        context=fetch_source(source)
    except (ValueError,subprocess.SubprocessError,OSError,KeyError,TypeError):
        from cooperative import invalidate
        invalidate(q,source["project"])
        raise
    path,repo,project,prefix,allowed,head=context
    files=git(path,"ls-tree","-r","--name-only",head,prefix+"/").splitlines()
    events=[]; rejected=0; accepted=0; duplicate=0; admission_required=0
    from generation_ingress import poll_observation
    for f in files:
        if not re.fullmatch(re.escape(prefix)+r"/[A-Za-z0-9._-]+\.json",f):continue
        try:
            e=read_source_event(context,f)
            events.append((e,f))
        except (ValueError,subprocess.SubprocessError,KeyError,TypeError):
            rejected+=1
    for e,f in sorted(events,key=lambda item:(item[0]["created_at"],item[0]["event_id"])):
        try:
            # Read-only discovery for managed projects. Legacy ingest still
            # uses the central gate, even if opt-in races with this check.
            with q.db() as c:
                from generation_ingress import managed
                if managed(c,project):
                    # Only the already fetched immutable blob; no network here.
                    observed=poll_observation(c,source,e,git(path,"rev-parse",head+":"+f))
                else:observed=None
            if observed=="admission_required":admission_required+=1
            elif observed=="duplicates":duplicate+=1
            elif q.ingest(e,repo):accepted+=1
            else:duplicate+=1
        except (ValueError,subprocess.SubprocessError,KeyError,TypeError):rejected+=1
    result={"head":head,"accepted":accepted,"duplicates":duplicate,"rejected":rejected}
    from cooperative import poll as poll_cooperative
    reports=poll_cooperative(q,source,context)
    if reports is not None:result["cooperative"]=reports
    with q.db() as c:
        from generation_ingress import managed
        if managed(c,project):result["admission_required"]=admission_required
    return result

def play_notices(q,voice_files,include_reports=False,player=None):
    if not voice_files:return
    if player is None:
        import winsound
        player=lambda path:winsound.PlaySound(str(path),winsound.SND_FILENAME|winsound.SND_NODEFAULT)
    import wave
    for event,kind in q.pending_notices(include_reports):
        raw=voice_files.get(kind)
        if not isinstance(raw,str) or not re.fullmatch(r"[A-Za-z]:[\\/].+\.wav",raw,re.I):continue
        path=Path(raw)
        try:
            require(path.is_file() and path.stat().st_size<=4*1024*1024,"invalid voice file")
            with wave.open(str(path),"rb") as wav:
                require(wav.getframerate()>0 and wav.getnframes()/wav.getframerate()<=20,"voice file too long")
            player(path)
            q.acknowledge_notice(event,kind)
        except (OSError,ValueError,RuntimeError,wave.Error,EOFError):
            continue

def main():
    p=argparse.ArgumentParser();p.add_argument("--home",type=Path,default=HOME)
    p.add_argument("--queue-db",type=Path,help="Existing exact Queue database; required for budget/service commands")
    s=p.add_subparsers(dest="cmd",required=True)
    s.add_parser("init");s.add_parser("status");s.add_parser("pause");s.add_parser("resume")
    s.add_parser("manual-next")
    s.add_parser("budget-status")
    pp=s.add_parser("budget-enable");pp.add_argument("--max-active",type=int,default=6);pp.add_argument("--confirmed",action="store_true")
    pp=s.add_parser("budget-role");pp.add_argument("project");pp.add_argument("agent");pp.add_argument("role",choices=list(budget.LIMITS))
    s.add_parser("service-limit")
    pp=s.add_parser("service-clear");pp.add_argument("--confirmed",action="store_true")
    for cmd in ("budget-confirm-end","budget-manual-cancel","budget-manual-start"):
        pp=s.add_parser(cmd);pp.add_argument("project");pp.add_argument("agent");pp.add_argument("correlation")
        if cmd=="budget-manual-start":pp.add_argument("task")
        pp.add_argument("--confirmed",action="store_true")
    s.add_parser("poll-once")
    for cmd in ("pause-project","resume-project"):
        pp=s.add_parser(cmd);pp.add_argument("project")
    pp=s.add_parser("require-resource");pp.add_argument("project");pp.add_argument("agent");pp.add_argument("resource")
    f=s.add_parser("manual-finish");f.add_argument("event");f.add_argument("lease");f.add_argument("outcome",choices=["SENT","NOT_SENT","UNCERTAIN"])
    f=s.add_parser("reconcile");f.add_argument("event");f.add_argument("outcome",choices=["SENT","NOT_SENT"])
    r=s.add_parser("register");r.add_argument("project");r.add_argument("agent");r.add_argument("url")
    a=s.add_parser("serve");a.add_argument("--port",type=int,default=8765);a.add_argument("--fixture",action="store_true");a.add_argument("--live",action="store_true")
    args=p.parse_args(); home=args.home
    budget_command=args.cmd.startswith("budget-") or args.cmd in ("service-limit","service-clear")
    if budget_command:
        # Never silently create/configure a different queue. An operator must
        # choose the existing DB explicitly; the panel uses operator-queue.sqlite3.
        if args.queue_db is None or not args.queue_db.is_file():
            p.error("budget/service commands require --queue-db pointing to an existing Queue")
        db=args.queue_db.resolve(strict=True)
        try:
            with contextlib.closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as c:
                names={row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                require({"agents","events","settings","log"}.issubset(names),"not a Queue database")
                require(c.execute("SELECT value FROM settings WHERE key='paused'").fetchone() is not None,"not an initialized Queue")
        except (sqlite3.Error,ValueError) as exc:
            p.error(str(exc))
        q=Queue(db)
    else:
        if args.queue_db is not None:
            p.error("--queue-db is only for budget/service commands")
        home.mkdir(parents=True,exist_ok=True)
        q=Queue(home/"queue.sqlite3")
    cfg=home/"config.json"
    if args.cmd=="init":
        if not cfg.exists():cfg.write_text(json.dumps({"token":secrets.token_urlsafe(32),"sources":[]},indent=2),encoding="utf-8")
        print("Initialized:",home);return
    if args.cmd=="register":q.register(args.project,args.agent,args.url);return
    if args.cmd=="status":print(json.dumps(q.state(),indent=2));return
    if args.cmd in ("pause","resume"):q.pause(args.cmd=="pause");return
    if args.cmd in ("pause-project","resume-project"):q.pause_project(args.project,args.cmd=="pause-project");return
    if args.cmd=="require-resource":q.require_resource(args.project,args.agent,args.resource);return
    if args.cmd=="budget-status":print(json.dumps(q.turn_budget_status(),indent=2));return
    if args.cmd=="budget-enable":
        require(args.confirmed,"operator must independently confirm all team turns settled")
        q.enable_turn_budget(args.max_active);return
    if args.cmd=="budget-role":q.set_turn_role(args.project,args.agent,args.role);return
    if args.cmd=="service-limit":q.record_service_limit();return
    if args.cmd=="service-clear":q.clear_service_limit(operator_confirmed=args.confirmed);return
    if args.cmd=="budget-confirm-end":q.confirm_turn_end(args.project,args.agent,args.correlation,operator_confirmed_inactive=args.confirmed);return
    if args.cmd=="budget-manual-start":q.reserve_manual_turn(args.project,args.agent,args.task,args.correlation,operator_confirmed=args.confirmed);return
    if args.cmd=="budget-manual-cancel":q.cancel_manual_turn(args.project,args.agent,args.correlation,operator_confirmed_no_effect=args.confirmed);return
    if args.cmd=="manual-next":print(json.dumps(q.claim(False),ensure_ascii=True,indent=2));return
    if args.cmd=="manual-finish":q.finish(args.event,args.lease,args.outcome);return
    if args.cmd=="reconcile":q.reconcile(args.event,args.outcome);return
    config=json.loads(cfg.read_text(encoding="utf-8"));token=config["token"];require(len(token)>=32,"invalid pairing token")
    if args.cmd=="poll-once":
        for src in config.get("sources",[]):print(json.dumps(poll(q,src)))
        return
    require(not args.live,"Legacy live transport disabled; use the manual operator panel.")
    cap=config.get("max_deliveries")
    require(cap is None or (type(cap) is int and 0<cap<=1000),"invalid delivery cap")
    q.recover()
    def monitor():
        while True:
            for src in config.get("sources",[]):
                try:poll(q,src)
                except (ValueError,subprocess.SubprocessError,OSError,KeyError,TypeError) as exc:
                    print("Git source unavailable: "+type(exc).__name__,flush=True)
            if not args.fixture:
                play_notices(q,config.get("voice_files",{}),include_reports=not args.live)
            time.sleep(30)
    threading.Thread(target=monitor,daemon=True).start()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def respond(self,status,payload):
            b=json.dumps(payload).encode();self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
        def auth(self):
            return self.headers.get("Host")==f"127.0.0.1:{args.port}" and secrets.compare_digest(self.headers.get("Authorization",""),"Bearer "+token)
        def do_GET(self):
            if not self.auth():return self.respond(403,{"error":"forbidden"})
            if self.path=="/state":return self.respond(200,{**q.state(),"mode":"fixture" if args.fixture else "live" if args.live else "manual"})
            return self.respond(404,{"error":"not found"})
        def do_POST(self):
            if not self.auth():return self.respond(403,{"error":"forbidden"})
            try:
                n=int(self.headers.get("Content-Length","0"));require(0<=n<=16384,"invalid length");body=json.loads(self.rfile.read(n) or b"{}")
                if self.path=="/claim":
                    available=body.get("available",[])
                    require(isinstance(available,list) and len(available)<=500 and all(isinstance(x,str) and len(x)<=300 for x in available),"invalid available tabs")
                    return self.respond(200,{"job":q.claim(args.fixture,set(available),cap) if args.fixture or args.live else None})
                if self.path=="/finish":q.finish(body["event_id"],body["lease"],body["outcome"],body.get("reason"));return self.respond(200,{"ok":True})
                if self.path=="/pause":require(type(body["paused"]) is bool,"invalid flag");q.pause(body["paused"]);return self.respond(200,{"ok":True})
                return self.respond(404,{"error":"not found"})
            except (ValueError,KeyError,TypeError):return self.respond(400,{"error":"invalid request"})
    server=ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    print(f"AST Command Center on 127.0.0.1:{args.port}; starts PAUSED",flush=True);server.serve_forever()

if __name__=="__main__":main()
