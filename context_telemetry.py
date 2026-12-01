"""DEC-005: local numeric telemetry, independent of routing and transport.

Trusted local library, not an agent-authentication surface. No chat API, free
text, chat URL, payload, credential, scheduler, or automatic handoff.
"""
import contextlib
import hashlib
import json
import sqlite3
from pathlib import Path

from command_center import ID, require
from cc_requests import verified_event

# Counts are cumulative from the start of the named logical generation.
METRICS = (
    "user_messages", "dispatcher_messages", "assistant_messages",
    "input_chars", "output_chars", "turns", "checkpoints",
    "tool_calls", "tool_ms", "repo_reads", "repo_writes", "commits",
    "ci_runs", "tool_input_bytes", "tool_result_bytes",
    "dispatcher_chars", "github_checkpoint_events", "github_events",
)
REPORT_METRICS = set(METRICS) - {"github_checkpoint_events", "github_events"}
SOURCE_QUALITY = {
    "CC_DISPATCHER": "MEASURED_SCOPED",
    "LOCAL_INSTRUMENTATION": "MEASURED_SCOPED",
    "GITHUB_VERIFIED": "VERIFIED_PROTOCOL_ARTIFACT",
    "AGENT_REPORT": "DECLARED",
    "OPERATOR_REPORT": "OPERATOR_SUPPLIED",
    "USER_EXPORT_AGGREGATE": "USER_SUPPLIED_AGGREGATE",
}
REPORT_SOURCES = {"AGENT_REPORT", "OPERATOR_REPORT", "USER_EXPORT_AGGREGATE"}
COVERAGE = {"FULL_GENERATION", "PARTIAL", "UNKNOWN"}
REASONS = {"IN_PROGRESS", "TASK_COMPLETE", "TIME_CHECKPOINT", "CONTEXT_RISK",
           "LOST_CONTEXT", "SERVICE_LIMIT", "OTHER"}
ASSESSORS = {"AGENT", "CONDUCTOR", "OPERATOR"}
ASSESSMENTS = {"UNKNOWN", "NORMAL_OBSERVED", "CONTEXT_RISK_CONFIRMED"}
RISK_REASONS = {"CONTEXT_RISK", "LOST_CONTEXT"}
CAL_METRICS = ("input_chars", "output_chars", "tool_calls", "tool_result_bytes")
# Evidence sufficiency, not a context limit: independent labelled generations.
MIN_PER_CLASS = 3
MAX_COUNT = 2**53 - 1
PAGE_LIMIT = 100


def safe_id(value):
    require(isinstance(value, str) and ID.fullmatch(value), "invalid logical identifier")
    return value


def key(project, agent, generation):
    return tuple(safe_id(x) for x in (project, agent, generation))


def number(value):
    require(type(value) is int and 0 <= value <= MAX_COUNT, "invalid count")
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


class Telemetry:
    """Local SQLite telemetry tables; can share the operator DB or use a local
    telemetry-only DB. No dependency on queue state or availability.
    Callers must be trusted, scope-authorized, and bind actual generation IDs.
    """
    def __init__(self, path):
        self.path = Path(path)
        with self.db() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS ct_generations(
                project TEXT NOT NULL, agent TEXT NOT NULL, generation TEXT NOT NULL,
                role TEXT NOT NULL, model TEXT, mode TEXT, work_kind TEXT,
                PRIMARY KEY(project,agent,generation));
            CREATE TABLE IF NOT EXISTS ct_counts(
                project TEXT NOT NULL, agent TEXT NOT NULL, generation TEXT NOT NULL,
                source TEXT NOT NULL, metric TEXT NOT NULL, value INTEGER, coverage TEXT NOT NULL,
                PRIMARY KEY(project,agent,generation,source,metric));
            CREATE TABLE IF NOT EXISTS ct_receipts(
                project TEXT NOT NULL, source TEXT NOT NULL, receipt TEXT NOT NULL,
                agent TEXT NOT NULL, generation TEXT NOT NULL, digest TEXT NOT NULL,
                PRIMARY KEY(project,source,receipt));
            CREATE TABLE IF NOT EXISTS ct_reports(
                project TEXT NOT NULL, agent TEXT NOT NULL, generation TEXT NOT NULL,
                source TEXT NOT NULL, seq INTEGER NOT NULL, digest TEXT NOT NULL,
                PRIMARY KEY(project,agent,generation,source,seq));
            CREATE TABLE IF NOT EXISTS ct_checkpoints(
                seq INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL,
                agent TEXT NOT NULL, generation TEXT NOT NULL, checkpoint TEXT NOT NULL,
                reason TEXT NOT NULL, assessment TEXT NOT NULL, assessor TEXT NOT NULL,
                snapshot TEXT NOT NULL, github_repo TEXT, github_commit TEXT, github_event TEXT,
                digest TEXT NOT NULL, UNIQUE(project,checkpoint));
            CREATE INDEX IF NOT EXISTS ct_checkpoint_scope
                ON ct_checkpoints(project,agent,generation,seq);
            CREATE UNIQUE INDEX IF NOT EXISTS ct_checkpoint_git_event
                ON ct_checkpoints(project,github_event) WHERE github_event IS NOT NULL;
            CREATE TABLE IF NOT EXISTS ct_git_refs(
                project TEXT NOT NULL, event TEXT NOT NULL, agent TEXT NOT NULL,
                generation TEXT NOT NULL, repository TEXT NOT NULL, commit_sha TEXT NOT NULL,
                kind TEXT NOT NULL, PRIMARY KEY(project,event));
            """)

    @contextlib.contextmanager
    def db(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        try:
            c.execute("PRAGMA busy_timeout=10000")
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def register_generation(self, project, agent, generation, *, role,
                            model=None, mode=None, work_kind=None):
        k = key(project, agent, generation)
        require(role in ("worker", "coordinator"), "invalid role")
        # Codes only, not title, URL, free-form descriptions, or secret values.
        fields = tuple(safe_id(v) if v is not None else None
                       for v in (model, mode, work_kind))
        with self.db() as c:
            row = c.execute("SELECT role,model,mode,work_kind FROM ct_generations WHERE project=? AND agent=? AND generation=?", k).fetchone()
            expected = (role, *fields)
            if row:
                require(tuple(row) == expected, "generation metadata collision")
                return False
            c.execute("INSERT INTO ct_generations VALUES(?,?,?,?,?,?,?)", (*k, *expected))
            return True

    def _generation(self, c, k):
        row = c.execute("SELECT * FROM ct_generations WHERE project=? AND agent=? AND generation=?", k).fetchone()
        require(row is not None, "unknown generation")
        return row

    def _receipt(self, c, k, source, receipt, data):
        safe_id(receipt)
        # One logical receipt cannot be silently reattributed to another
        # agent/generation or changed on retry (even after restart).
        d = digest([*k, source, data])
        row = c.execute("SELECT digest FROM ct_receipts WHERE project=? AND source=? AND receipt=?",
                        (k[0],source,receipt)).fetchone()
        if row:
            require(row["digest"] == d, "receipt collision")
            return False
        c.execute("INSERT INTO ct_receipts VALUES(?,?,?,?,?,?)",
                  (k[0],source,receipt,k[1],k[2],d))
        return True

    def _add(self, c, k, source, metric, delta):
        row = c.execute("""SELECT value FROM ct_counts WHERE project=? AND agent=? AND generation=?
                           AND source=? AND metric=?""", (*k,source,metric)).fetchone()
        total = number((row["value"] if row else 0) + number(delta))
        c.execute("""INSERT INTO ct_counts VALUES(?,?,?,?,?,?,?)
                     ON CONFLICT(project,agent,generation,source,metric)
                     DO UPDATE SET value=excluded.value,coverage=excluded.coverage""",
                  (*k,source,metric,total,"PARTIAL"))

    def record_delivery(self, project, agent, generation, event_id, *,
                        outcome, verified, char_count=None):
        """Trusted dispatcher receipt hook; only positively confirmed delivery.
        Counts dispatcher input, never assistant responses, manual user turns,
        or queued/uncertain attempts. char_count is the actual delivered length
        supplied by the dispatcher, never inferred from queued prompt text.
        """
        k = key(project,agent,generation)
        safe_id(event_id)
        require(outcome in ("SENT","NOT_SENT","UNCERTAIN") and type(verified) is bool,
                "invalid delivery observation")
        require(char_count is None or outcome=="SENT", "non-delivery length")
        if char_count is not None:
            number(char_count)
        with self.db() as c:
            self._generation(c,k)
            if outcome!="SENT" or verified is not True:
                return False
            if not self._receipt(c,k,"CC_DISPATCHER",event_id,{"chars":char_count}):
                return False
            self._add(c,k,"CC_DISPATCHER","dispatcher_messages",1)
            if char_count is not None:
                self._add(c,k,"CC_DISPATCHER","dispatcher_chars",char_count)
            return True

    def record_turn(self, project, agent, generation, correlation_id, *, verified):
        """One confirmed completed dispatcher-managed turn; not an inference
        from time, ACK, queued message or an arbitrary GitHub release flag.
        The trusted lifecycle caller owns verification and generation binding.
        """
        k=key(project,agent,generation)
        safe_id(correlation_id)
        require(type(verified) is bool,"invalid turn observation")
        with self.db() as c:
            self._generation(c,k)
            if not verified:
                return False
            # Different receipt namespaces for delivered events and completed
            # turns, while preventing cross-generation reattribution.
            receipt=hashlib.sha256(("turn:"+correlation_id).encode("utf-8")).hexdigest()
            if not self._receipt(c,k,"CC_TURN_RECEIPT",receipt,{"correlation":correlation_id}):
                return False
            self._add(c,k,"CC_DISPATCHER","turns",1)
            return True

    def record_operation(self, project, agent, generation, receipt_id, *,
                         kind, elapsed_ms=None, input_bytes=None, result_bytes=None):
        """Only explicit locally instrumented operations for this generation.
        A GitHub read/write/commit/CI operation is also one observed tool call;
        never infer all operations from commit count or account author.
        """
        k = key(project,agent,generation)
        kinds = {"TOOL": None, "REPO_READ":"repo_reads", "REPO_WRITE":"repo_writes",
                 "COMMIT":"commits", "CI_RUN":"ci_runs"}
        require(kind in kinds,"invalid operation kind")
        for value in (elapsed_ms,input_bytes,result_bytes):
            if value is not None: number(value)
        data = dict(kind=kind,elapsed_ms=elapsed_ms,input_bytes=input_bytes,result_bytes=result_bytes)
        with self.db() as c:
            self._generation(c,k)
            if not self._receipt(c,k,"LOCAL_INSTRUMENTATION",receipt_id,data):
                return False
            self._add(c,k,"LOCAL_INSTRUMENTATION","tool_calls",1)
            if kinds[kind]: self._add(c,k,"LOCAL_INSTRUMENTATION",kinds[kind],1)
            for metric,value in (("tool_ms",elapsed_ms),("tool_input_bytes",input_bytes),
                                 ("tool_result_bytes",result_bytes)):
                if value is not None: self._add(c,k,"LOCAL_INSTRUMENTATION",metric,value)
            return True

    def record_github_event(self, project, agent, generation, *, sources, reference):
        """Only trusted source config and verified immutable v2 protocol event.
        The caller explicitly authorizes binding of the logical sender to this
        generation. This does not authenticate the human/GitHub account author
        or prove who performed a commit, tool call, CI run or repository read.
        """
        k = key(project,agent,generation)
        require(isinstance(reference,dict) and set(reference)=={
            "project","sender","recipient","event_id","correlation_id","release_correlation_id",
            "repository","commit","path"}, "invalid reference")
        require(reference["project"]==project and reference["sender"]==agent,
                "event outside generation binding")
        with self.db() as c:
            self._generation(c,k)
        event = verified_event(sources,**reference)
        require(event["project_id"]==project and event["sender"]==agent
                and event["event_id"]==reference["event_id"],"verified identity mismatch")
        with self.db() as c:
            self._generation(c,k)
            # Deduplicate the event, not the commit containing it: later
            # immutable references to the same event are not new activity.
            if not self._receipt(c,k,"GITHUB_VERIFIED",event["event_id"],event):
                return False
            c.execute("INSERT INTO ct_git_refs VALUES(?,?,?,?,?,?,?)",
                      (project,event["event_id"],agent,generation,reference["repository"],
                       reference["commit"],event["type"]))
            self._add(c,k,"GITHUB_VERIFIED","github_events",1)
            if event["type"]=="CHECKPOINT_READY":
                self._add(c,k,"GITHUB_VERIFIED","github_checkpoint_events",1)
            return True

    def report(self, project, agent, generation, *, source, sequence, metrics):
        """One cumulative snapshot per reporting source, not a delta.
        A metric omitted from the latest snapshot becomes UNKNOWN rather than
        retaining a stale number. Explicit zero is distinct from missing.
        Different sources overlap and are NEVER summed or silently preferred.
        """
        k = key(project,agent,generation)
        require(source in REPORT_SOURCES,"invalid report source")
        number(sequence)
        require(isinstance(metrics,dict) and 0<len(metrics)<=len(REPORT_METRICS),"invalid metrics")
        clean = {}
        for metric, item in metrics.items():
            require(metric in REPORT_METRICS and isinstance(item,dict)
                    and set(item)=={"value","coverage"}, "invalid metric")
            v, cov = item["value"], item["coverage"]
            require(cov in COVERAGE and ((v is None)==(cov=="UNKNOWN")), "invalid coverage")
            if v is not None: number(v)
            clean[metric] = (v,cov)
        d = digest(clean)
        with self.db() as c:
            self._generation(c,k)
            old = c.execute("SELECT digest FROM ct_reports WHERE project=? AND agent=? AND generation=? AND source=? AND seq=?",
                            (*k,source,sequence)).fetchone()
            if old:
                require(old["digest"]==d,"report collision")
                return False
            last = c.execute("SELECT MAX(seq) FROM ct_reports WHERE project=? AND agent=? AND generation=? AND source=?",
                             (*k,source)).fetchone()[0]
            require(last is None or sequence>last,"out-of-order report")
            # No declining cumulative counts under the same coverage. Unknown
            # or changed coverage is allowed, but old observations aren't merged.
            for metric,(value,cov) in clean.items():
                prev = c.execute("SELECT value,coverage FROM ct_counts WHERE project=? AND agent=? AND generation=? AND source=? AND metric=?",
                                 (*k,source,metric)).fetchone()
                if prev and prev["value"] is not None and value is not None and cov==prev["coverage"]:
                    require(value>=prev["value"],"cumulative report decreased")
            c.execute("DELETE FROM ct_counts WHERE project=? AND agent=? AND generation=? AND source=?",(*k,source))
            for metric,(value,cov) in clean.items():
                c.execute("INSERT INTO ct_counts VALUES(?,?,?,?,?,?,?)",(*k,source,metric,value,cov))
            c.execute("INSERT INTO ct_reports VALUES(?,?,?,?,?,?)",(*k,source,sequence,d))
            return True

    def _snapshot(self,c,k):
        result = {m:{} for m in METRICS}
        for row in c.execute("SELECT source,metric,value,coverage FROM ct_counts WHERE project=? AND agent=? AND generation=?",k):
            result[row["metric"]][row["source"]] = dict(value=row["value"],
                coverage=row["coverage"],quality=SOURCE_QUALITY[row["source"]])
        return result

    def generations(self,project,agent,*,after=None,limit=PAGE_LIMIT):
        """Paged logical generation metadata for the future panel.
        No routing, private chat identifiers or other agents' data.
        Order is lexical ID, not inferred chronology.
        """
        safe_id(project);safe_id(agent)
        require(type(limit) is int and 1<=limit<=PAGE_LIMIT,"invalid limit")
        if after is not None: safe_id(after)
        with self.db() as c:
            sql="SELECT * FROM ct_generations WHERE project=? AND agent=?"
            args=(project,agent)
            if after is not None:
                sql+=" AND generation>?";args+=(after,)
            rows=c.execute(sql+" ORDER BY generation LIMIT ?",args+(limit+1,)).fetchall()
            items=[dict(row) for row in rows[:limit]]
            return {"items":items,"next_after":items[-1]["generation"] if len(rows)>limit else None}

    def snapshot(self,project,agent,generation):
        k=key(project,agent,generation)
        with self.db() as c:
            g=dict(self._generation(c,k))
            raw=self._snapshot(c,k)
            metrics={m:{"state":"AVAILABLE" if any(v["value"] is not None for v in s.values()) else "UNKNOWN",
                        "sources":s} for m,s in raw.items()}
            return {"generation":g,"metrics":metrics,"context_usage":"UNKNOWN"}

    def checkpoint(self,project,agent,generation,checkpoint_id,*,reason,assessment="UNKNOWN",
                   assessor=None,github_event=None):
        """Immutable numeric checkpoint snapshot, optional verified Git pointer.
        Labels must come from authorized agent/conductor/operator observation.
        TIME_CHECKPOINT and SERVICE_LIMIT are not context-risk labels.
        """
        k=key(project,agent,generation);safe_id(checkpoint_id)
        require(reason in REASONS and assessment in ASSESSMENTS,"invalid label")
        require(assessor is None or assessor in ASSESSORS,"invalid assessor")
        require(assessment=="UNKNOWN" or assessor is not None,"missing assessor")
        require((assessment!="CONTEXT_RISK_CONFIRMED" or reason in RISK_REASONS)
                and (reason not in RISK_REASONS or assessment!="NORMAL_OBSERVED"),"inconsistent label")
        if github_event is not None: safe_id(github_event)
        d=digest([*k,reason,assessment,assessor,github_event])
        with self.db() as c:
            self._generation(c,k)
            old=c.execute("SELECT digest FROM ct_checkpoints WHERE project=? AND checkpoint=?",(project,checkpoint_id)).fetchone()
            if old:
                require(old["digest"]==d,"checkpoint collision")
                return False
            ref=None
            if github_event is not None:
                ref=c.execute("SELECT * FROM ct_git_refs WHERE project=? AND event=? AND agent=? AND generation=?",
                              (project,github_event,agent,generation)).fetchone()
                require(ref is not None and ref["kind"]=="CHECKPOINT_READY","unverified checkpoint reference")
                require(c.execute("SELECT 1 FROM ct_checkpoints WHERE project=? AND github_event=?",
                                  (project,github_event)).fetchone() is None,"checkpoint event already recorded")
            # Checkpoint count is a count of local records, not all actual turns.
            self._add(c,k,"LOCAL_INSTRUMENTATION","checkpoints",1)
            snapshot=canonical(self._snapshot(c,k))
            c.execute("""INSERT INTO ct_checkpoints(project,agent,generation,checkpoint,reason,assessment,assessor,
                         snapshot,github_repo,github_commit,github_event,digest) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                      (*k,checkpoint_id,reason,assessment,assessor or "UNKNOWN",snapshot,
                       ref["repository"] if ref else None,ref["commit_sha"] if ref else None,github_event,d))
            return True

    def history(self,project,agent,generation,*,before=None,limit=PAGE_LIMIT):
        k=key(project,agent,generation)
        require(type(limit) is int and 1<=limit<=PAGE_LIMIT,"invalid limit")
        if before is not None: number(before)
        with self.db() as c:
            self._generation(c,k)
            sql="""SELECT seq,checkpoint,reason,assessment,assessor,snapshot,github_repo,github_commit,github_event
                   FROM ct_checkpoints WHERE project=? AND agent=? AND generation=?"""
            args=k
            if before is not None:
                sql+=" AND seq<?";args+= (before,)
            rows=c.execute(sql+" ORDER BY seq DESC LIMIT ?",args+(limit+1,)).fetchall()
            items=[]
            for row in rows[:limit]:
                item=dict(row);item["snapshot"]=json.loads(item["snapshot"]);items.append(item)
            return {"items":items,"next_before":items[-1]["seq"] if len(rows)>limit else None}

    def calibrate(self,project,agent,generation,*,source):
        """Empirical, project-local comparison; no model context percentage.
        Require same known role/model/mode/work and same reporting source,
        all calibration metrics full-generation, and separate labelled cohorts.
        Advisory only. No queue or lifecycle mutation.
        """
        k=key(project,agent,generation)
        require(source in REPORT_SOURCES,"invalid calibration source")
        with self.db() as c:
            g=self._generation(c,k)
            current=vector(self._snapshot(c,k),source)
            result={"state":"UNKNOWN","source":source,"quality":SOURCE_QUALITY[source],
                    "metrics":list(CAL_METRICS),"risk_generations":0,"normal_generations":0,
                    "context_usage":"UNKNOWN","current":current,"reason":"INSUFFICIENT_CURRENT_METADATA"}
            if current is None or any(g[x] is None for x in ("model","mode","work_kind")):
                return result
            # A generation with observed context loss cannot double as the
            # normal cohort. Unconfirmed context-risk labels are excluded.
            rows=c.execute("""SELECT c.*,g.role,g.model,g.mode,g.work_kind
                FROM ct_checkpoints c JOIN ct_generations g USING(project,agent,generation)
                WHERE c.project=? AND g.role=? AND g.model=? AND g.mode=? AND g.work_kind=?
                AND NOT (c.agent=? AND c.generation=?) ORDER BY c.seq DESC""",
                (project,g["role"],g["model"],g["mode"],g["work_kind"],agent,generation)).fetchall()
            risk,normal={},{}
            excluded=set()
            for row in rows:
                gid=(row["agent"],row["generation"])
                if row["reason"] in RISK_REASONS:
                    excluded.add(gid)
                v=vector(json.loads(row["snapshot"]),source)
                if v is None: continue
                evidence={"agent":row["agent"],"generation":row["generation"],
                          "checkpoint":row["checkpoint"],"assessor":row["assessor"],"values":v}
                if row["assessment"]=="CONTEXT_RISK_CONFIRMED" and row["reason"] in RISK_REASONS:
                    risk.setdefault(gid,evidence)
                elif row["assessment"]=="NORMAL_OBSERVED" and row["reason"] in ("IN_PROGRESS","TASK_COMPLETE"):
                    normal.setdefault(gid,evidence)
            normal={gid:v for gid,v in normal.items() if gid not in excluded}
            result.update(state="CALIBRATING",reason="INSUFFICIENT_LABELLED_GENERATIONS",
                          risk_generations=len(risk),normal_generations=len(normal))
            if min(len(risk),len(normal))<MIN_PER_CLASS:
                return result
            # Empirical extrema, no artificial token/char threshold or extrapolation.
            bands=empirical_bands(list(normal.values()),list(risk.values()))
            result["bands"]=bands
            result["evidence"]={"risk":list(risk.values())[:PAGE_LIMIT],
                                "normal":list(normal.values())[:PAGE_LIMIT],
                                "truncated":max(len(risk),len(normal))>PAGE_LIMIT}
            result["backtest"]=backtest(list(normal.values()),list(risk.values()))
            # Require separation across all comparable metrics; otherwise we
            # have conflicting evidence, not a defensible universal threshold.
            state=classify(current,bands)
            if state=="CALIBRATING":
                result["reason"]="OVERLAPPING_EMPIRICAL_BANDS"
                return result
            result.update(state=state,reason="EMPIRICAL_COMPARISON_ONLY",
                          uncertainty="SMALL_OBSERVATIONAL_SAMPLE_NOT_CONTEXT_MEASUREMENT")
            return result


def vector(snapshot,source):
    out={}
    for metric in CAL_METRICS:
        entry=snapshot.get(metric,{}).get(source)
        if not entry or entry["coverage"]!="FULL_GENERATION" or entry["value"] is None:
            return None
        out[metric]=entry["value"]
    return out


def empirical_bands(normal,risk):
    return {m:{"normal_max":max(x["values"][m] for x in normal),
               "risk_min":min(x["values"][m] for x in risk),
               "risk_max":max(x["values"][m] for x in risk)} for m in CAL_METRICS}


def classify(current,bands):
    if any(b["normal_max"]>=b["risk_min"] for b in bands.values()):
        return "CALIBRATING"
    if all(current[m]>=bands[m]["risk_min"] for m in CAL_METRICS):
        return "HANDOFF_RECOMMENDED"
    if any(current[m]>bands[m]["normal_max"] for m in CAL_METRICS):
        return "WATCH"
    return "NORMAL"


def backtest(normal,risk):
    """Leave-one-generation-out descriptive error counts, not predictive
    accuracy on real chats. Count missed risks, false alerts and abstentions
    separately. Need minimum independent training cohorts in each fold.
    """
    result={"method":"LEAVE_ONE_GENERATION_OUT",
            "risk_cases":0,"normal_cases":0,"missed_risk":0,
            "risk_watch_only":0,"false_alert":0,"abstained":0}
    if min(len(normal),len(risk))<=MIN_PER_CLASS:
        result["state"]="INSUFFICIENT_HOLDOUT_GENERATIONS"
        return result
    # Compute extrema once with first/second endpoints; removal of one
    # sample changes only a unique extreme. Linear folds after sorting.
    def endpoints(items,metric,reverse):
        ordered=sorted(((x["values"][metric],i) for i,x in enumerate(items)),reverse=reverse)
        return ordered[:2]
    n={m:endpoints(normal,m,True) for m in CAL_METRICS}
    rl={m:endpoints(risk,m,False) for m in CAL_METRICS}
    rh={m:endpoints(risk,m,True) for m in CAL_METRICS}
    def value(pairs,held):
        return pairs[1][0] if pairs[0][1]==held else pairs[0][0]
    for label,items in (("normal",normal),("risk",risk)):
        for i,item in enumerate(items):
            ni=i if label=="normal" else None
            ri=i if label=="risk" else None
            bands={m:{"normal_max":value(n[m],ni),"risk_min":value(rl[m],ri),
                      "risk_max":value(rh[m],ri)} for m in CAL_METRICS}
            state=classify(item["values"],bands)
            result[label+"_cases"]+=1
            if state=="CALIBRATING":
                result["abstained"]+=1
            elif label=="risk":
                if state=="NORMAL": result["missed_risk"]+=1
                elif state=="WATCH": result["risk_watch_only"]+=1
            elif state in ("WATCH","HANDOFF_RECOMMENDED"):
                result["false_alert"]+=1
    result["state"]="DESCRIPTIVE_ONLY"
    return result
