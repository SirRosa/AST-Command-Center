"""DEC-006: scoped agent declarations and checkpoint reads.

Same operator SQLite transaction as the authenticated Queue. No generation
mapping, transport or telemetry schema provisioning by agents. The lifecycle
owner supplies a read-only resolver on the caller's existing connection.
"""
import contextlib
import hashlib
import re

from command_center import require
from cc_requests import route_digest
from context_telemetry import (Telemetry, REPORT_METRICS, METRICS, SOURCE_QUALITY,
                               COVERAGE, REASONS, ASSESSMENTS, ASSESSORS,
                               safe_id, number, canonical)

TELEMETRY_ACTIONS = {"telemetry-report", "telemetry-checkpoint",
                     "telemetry-status", "telemetry-history"}
READ_ACTIONS = {"telemetry-status", "telemetry-history"}
PAGE_LIMIT = 50
METRIC_ARG = re.compile(r"([a-z_]+)=(UNKNOWN|([0-9]{1,16}):(PARTIAL|FULL_GENERATION))")


def add_commands(subs):
    for action in ("telemetry-report", "telemetry-checkpoint"):
        p = subs.add_parser(action)
        p.add_argument("--sequence", required=True, type=int)
        p.add_argument("--metric", action="append", default=[],
                       help="name=UNKNOWN or name=integer:PARTIAL/FULL_GENERATION; repeat")
        if action == "telemetry-checkpoint":
            p.add_argument("--reason", choices=sorted(REASONS), required=True)
            p.add_argument("--assessment", choices=sorted(ASSESSMENTS), default="UNKNOWN")
    for action in ("telemetry-status", "telemetry-history"):
        p = subs.add_parser(action)
        p.add_argument("--agent", help="Same-project target, coordinator only (otherwise self)")
        if action == "telemetry-history":
            p.add_argument("--before", type=int)
            p.add_argument("--limit", type=int, default=20)


def declared_metrics(args):
    require(len(args) <= len(REPORT_METRICS), "too many metrics")
    out = {}
    for arg in args:
        match = METRIC_ARG.fullmatch(arg)
        require(match is not None, "invalid metric argument")
        metric, raw, count, coverage = match.groups()
        require(metric in REPORT_METRICS and metric not in out, "invalid metric name")
        if raw == "UNKNOWN":
            out[metric] = {"value": None, "coverage": "UNKNOWN"}
        else:
            out[metric] = {"value": number(int(count)), "coverage": coverage}
    # Each declaration is a complete *snapshot of what the agent knows*, not
    # a claim of full coverage. Omitted values are unknown, not inherited.
    return {m:out.get(m,{"value":None,"coverage":"UNKNOWN"})
            for m in sorted(REPORT_METRICS)}


def default_resolver():
    """Only the lifecycle-owned implementation may supply a default.
    Import failure or incompatible resolver must fail closed, never guess G1.
    """
    try:
        from chat_lifecycle import resolve_generation
    except ImportError as exc:
        raise ValueError("generation resolver unavailable") from exc
    require(callable(resolve_generation), "generation resolver unavailable")
    return resolve_generation


def binding(c, project, agent, resolver):
    """Resolver contract: (connection, project, agent, route_digest) -> str/None.
    It must read the one active binding on this very transaction, no separate
    database or connection, no writes, no UI. None or UNKNOWN denies access.
    """
    safe_id(project)
    safe_id(agent)
    row = c.execute("SELECT url FROM agents WHERE project=? AND id=?",
                    (project,agent)).fetchone()
    require(row is not None, "unknown registered agent")
    route = route_digest(row["url"])
    try:
        generation = resolver(c,project,agent,route)
    except Exception as exc:
        raise ValueError("generation resolution failed") from exc
    require(c.in_transaction, "resolver must preserve transaction")
    require(isinstance(generation,str) and generation != "UNKNOWN",
            "generation unknown")
    safe_id(generation)
    return (project,agent,generation), route


class TransactionTelemetry(Telemetry):
    """Reuse the accepted Telemetry operations on a single caller transaction.

    The trusted operator initializes Telemetry on the existing queue DB before
    enabling grants. Its normal constructor runs DDL/executescript; never call
    that constructor inside a Queue transaction (implicit commit risk).
    """
    def __init__(self, c):
        self.connection = c

    @contextlib.contextmanager
    def db(self):
        require(self.connection.in_transaction, "missing outer transaction")
        yield self.connection
        require(self.connection.in_transaction, "transaction lost")


def latest_sequence(c,k):
    row = c.execute("""SELECT MAX(seq) FROM ct_reports WHERE project=? AND agent=?
                       AND generation=? AND source='AGENT_REPORT'""",k).fetchone()
    return row[0]


def checkpoint_id(k,sequence):
    # No agent-supplied opaque text (could be a secret disguised as a code).
    return "ct-"+hashlib.sha256(canonical([*k,sequence]).encode("utf-8")).hexdigest()


def safe_code(value):
    if value is None:
        return None
    try:
        return safe_id(value)
    except (ValueError,TypeError):
        return None


def metric_view(raw):
    """Rebuild from allowlisted metric/source/coverage/value, not raw payloads."""
    result = {}
    for metric in METRICS:
        srcs = {}
        for source in SOURCE_QUALITY:
            v = raw.get(metric,{}).get(source)
            if not isinstance(v,dict):
                continue
            value, coverage = v.get("value"),v.get("coverage")
            if not isinstance(coverage,str) or coverage not in COVERAGE:
                continue
            if value is None:
                if coverage!="UNKNOWN":
                    continue
            else:
                if coverage=="UNKNOWN":
                    continue
                try:
                    number(value)
                except (ValueError,TypeError):
                    continue
            srcs[source] = dict(value=value,coverage=coverage,quality=SOURCE_QUALITY[source])
        result[metric] = dict(state="AVAILABLE" if any(v["value"] is not None for v in srcs.values())
                              else "UNKNOWN",sources=srcs)
    return result


def metadata(t,k):
    snap = t.snapshot(*k)
    g=snap["generation"]
    require((g["project"],g["agent"],g["generation"])==k,"generation metadata mismatch")
    return dict(project_id=k[0],agent_id=k[1],generation_id=k[2],
                role=g["role"] if g["role"] in ("worker","coordinator") else "UNKNOWN",
                model=safe_code(g["model"]),mode=safe_code(g["mode"]),
                work_kind=safe_code(g["work_kind"]))


def history_view(t,k,args):
    limit=args["limit"]
    require(type(limit) is int and 1<=limit<=PAGE_LIMIT,"invalid history limit")
    page=t.history(*k,before=args.get("before"),limit=limit)
    items=[]
    for row in page["items"]:
        # Only numeric/categorical telemetry. No raw snapshot, Git body, path,
        # private URL, lease, or arbitrary diagnostic/metadata fields.
        items.append(dict(sequence=number(row["seq"]),
                          checkpoint_id=safe_code(row["checkpoint"]),
                          reason=row["reason"] if row["reason"] in REASONS else "UNKNOWN",
                          assessment=row["assessment"] if row["assessment"] in ASSESSMENTS else "UNKNOWN",
                          assessor=row["assessor"] if row["assessor"] in ASSESSORS else "UNKNOWN",
                          metrics=metric_view(row["snapshot"])))
    return dict(items=items,next_before=page["next_before"])


def execute_telemetry(q, action, args, *, resolver=None):
    """Called only via authenticated agent_control. All writes are atomic
    with generation/route reads in the same SQLite database. The grant policy
    is an external file, rechecked immediately before commit, not atomically
    coupled to SQLite; its operator updates must be coordinated while paused.
    """
    require(action in TELEMETRY_ACTIONS and q.action==action
            and action in q.grant["actions"],"telemetry action denied")
    g=q.grant
    actor=g["agent"]
    target=args.get("agent") or actor
    require(target==actor or (action in READ_ACTIONS and g["role"]=="coordinator"),
            "telemetry target denied")
    if resolver is None:
        resolver=default_resolver()
    with q.db() as c:
        self_binding=binding(c,g["project"],actor,resolver)
        require(self_binding[1]==g["route_sha256"],"actor route changed")
        k,route=self_binding if target==actor else binding(c,g["project"],target,resolver)
        t=TransactionTelemetry(c)
        # Missing tables or missing generation => fail closed; an agent cannot
        # register generations or bootstrap the schema by submitting metrics.
        own=metadata(t,self_binding[0])
        require(own["role"]==g["role"],"actor role changed")
        info=own if target==actor else metadata(t,k)
        if action in READ_ACTIONS:
            if action=="telemetry-status":
                raw=t.snapshot(*k)["metrics"]
                result=dict(result="FOUND",**info,context_usage="UNKNOWN",
                            last_report_sequence=latest_sequence(c,k),
                            metrics=metric_view({m:v["sources"] for m,v in raw.items()}))
            else:
                result=dict(result="FOUND",**info,context_usage="UNKNOWN",
                            **history_view(t,k,args))
        else:
            seq=number(args["sequence"])
            metrics=declared_metrics(args["metric"])
            accepted=t.report(*k,source="AGENT_REPORT",sequence=seq,metrics=metrics)
            result=dict(result="ACCEPTED" if accepted else "DUPLICATE",
                        project_id=k[0],agent_id=k[1],generation_id=k[2],
                        source="AGENT_REPORT",quality="DECLARED",
                        report_sequence=seq,context_usage="UNKNOWN")
            if action=="telemetry-checkpoint":
                cp=checkpoint_id(k,seq)
                old=c.execute("SELECT 1 FROM ct_checkpoints WHERE project=? AND checkpoint=?",
                              (k[0],cp)).fetchone()
                # Exact retry is safe even after a later report, but a new
                # checkpoint cannot attach today's snapshot to an old report.
                require(old is not None or latest_sequence(c,k)==seq,"stale checkpoint report")
                created=t.checkpoint(*k,cp,reason=args["reason"],
                                     assessment=args["assessment"],assessor="AGENT")
                result.update(result="ACCEPTED" if accepted or created else "DUPLICATE",
                              checkpoint_id=cp)
        # Revalidate both sides of any coordinator read and the exact actor
        # grant before returning/committing; any failure rolls back the report
        # AND checkpoint, not just its acknowledgement.
        q.validate_scope(c)
        require(binding(c,g["project"],actor,resolver)==self_binding,"actor generation changed")
        if target!=actor:
            require(binding(c,g["project"],target,resolver)==(k,route),"target generation changed")
        q.validate_scope(c)
        return result
