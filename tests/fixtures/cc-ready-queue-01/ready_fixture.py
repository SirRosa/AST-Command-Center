"""DEC-007 test-only contract. No production import, adapter or external IO.

Owns a fresh, disposable instance of the existing Queue. Only the exact
synthetic recorder and controlled clock exist here. This is qualification,
not receipt, platform readiness, or confirmed end of the preceding turn.
"""
from dataclasses import dataclass, asdict
import hashlib
import json
from pathlib import Path
import secrets
import tempfile
import threading

from command_center import Queue, ID
from generation_ingress import managed
import turn_budget as budget

DELAY_MS = 15_000


@dataclass(frozen=True)
class Report:
    report_id: str
    project: str
    recipient: str
    previous_event: str
    task: str
    correlation: str
    claim_seq: int
    generation: str
    route: str
    status: str
    ready: bool


class Clock:
    def __init__(self):
        self.domain = secrets.token_hex(16)
        self.ms = 0

    def advance(self, ms):
        if type(ms) is not int or ms < 0:
            raise ValueError("nonnegative controlled milliseconds required")
        self.ms += ms

    def wall(self):
        # Controlled wall time for the existing retry_after predicate.
        return 1_800_000_000 + self.ms / 1000


class Recorder:
    """Fixed synthetic outcome, in-memory only; no callable transport."""
    def __init__(self):
        self.outcome = "QUALIFIED"
        self.attempts = []
        self._lock = threading.Lock()

    def record(self, report_id, event_id, outcome):
        with self._lock:
            self.attempts.append((report_id, event_id, outcome))


class Fixture:
    """No supplied path, no production Queue constructor option."""
    def __init__(self):
        self._temp = tempfile.TemporaryDirectory(prefix="cc-ready-queue-01-")
        self._path = Path(self._temp.name) / "fixture.sqlite3"
        self.q = Queue(self._path)
        self.clock = Clock()
        self.recorder = Recorder()
        with self.q.db() as c:
            c.execute("""CREATE TABLE fixture_ready_reports(
                id TEXT PRIMARY KEY, digest TEXT NOT NULL, previous_event TEXT NOT NULL,
                t0 INTEGER NOT NULL, domain TEXT NOT NULL, state TEXT NOT NULL,
                next_event TEXT, reservation_id INTEGER)""")
            c.execute("""CREATE TABLE fixture_ready_clock(
                singleton INTEGER PRIMARY KEY CHECK(singleton=1), domain TEXT NOT NULL,
                last_ms INTEGER NOT NULL, invalid INTEGER NOT NULL DEFAULT 0)""")
            c.execute("INSERT INTO fixture_ready_clock VALUES(1,?,?,0)",
                      (self.clock.domain, self.clock.ms))

    def close(self):
        self._temp.cleanup()

    def reopen(self):
        # Only the owned path can be reopened; clock and recorder survive.
        self.q = Queue(self._path)
        return self

    def _time(self, c):
        row = c.execute("SELECT * FROM fixture_ready_clock WHERE singleton=1").fetchone()
        now = self.clock.ms
        if (row is None or row["invalid"] or type(now) is not int
                or self.clock.domain != row["domain"] or now < row["last_ms"]):
            if row is not None:
                c.execute("UPDATE fixture_ready_clock SET invalid=1 WHERE singleton=1")
            return None
        c.execute("UPDATE fixture_ready_clock SET last_ms=? WHERE singleton=1", (now,))
        return now

    @staticmethod
    def _format(r):
        return (type(r) is Report
                and all(isinstance(v, str) and ID.fullmatch(v) for v in
                        (r.report_id, r.project, r.recipient, r.previous_event,
                         r.task, r.correlation, r.generation))
                and type(r.claim_seq) is int and r.claim_seq > 0
                and isinstance(r.route, str) and budget.FIXTURE_ROUTE.fullmatch(r.route)
                and isinstance(r.status, str) and type(r.ready) is bool)

    def _prior(self, c, r):
        if r.status != "GOTOWE" or r.ready is not True:
            return None
        if managed(c,r.project) or not budget.cap(c):
            return None
        a = c.execute("SELECT * FROM agents WHERE project=? AND id=?",
                      (r.project,r.recipient)).fetchone()
        prev = c.execute("SELECT * FROM events WHERE id=?", (r.previous_event,)).fetchone()
        active = budget.active(c,r.project,r.recipient)
        if (a is None or prev is None or active is None
                or a["state"] != "WORKING" or a["correlation"] != r.correlation
                or a["url"] != r.route
                or prev["project"] != r.project or prev["recipient"] != r.recipient
                or prev["state"] != "DELIVERED" or prev["lease"] is not None
                or prev["local_resume"] or prev["claim_seq"] != r.claim_seq
                or active["event_id"] != r.previous_event
                or active["claim_seq"] != r.claim_seq
                or active["correlation"] != r.correlation or active["task"] != r.task
                or active["handoff_request"] is not None
                or active["fixture_generation"] != r.generation
                or active["fixture_route_digest"] != hashlib.sha256(r.route.encode()).hexdigest()):
            return None
        e = json.loads(prev["body"])
        if (e["schema_version"] != 2 or e["task_id"] != r.task
                or e["correlation_id"] != r.correlation):
            return None
        return active

    def _select(self,c,r,active):
        # Same Queue order/scope, retry/project/resource restrictions. The
        # ONLY difference is this exact WORKING owner's already occupied slot.
        # No new slot, no release/end-confirmed, no managed or resume route.
        if (budget.paused(c) or budget.has_uncertainty(c)
                or not budget.consistent(c) or not budget.within(c)
                or budget.role_for(c,r.project,r.recipient) != active["role"]
                or c.execute("SELECT 1 FROM events WHERE state='DISPATCHING'").fetchone()
                or c.execute("SELECT 1 FROM project_pauses WHERE project=?", (r.project,)).fetchone()):
            return None
        # Existing owned locks carry across; never touch another owner's lock.
        for lock in c.execute("""SELECT l.* FROM resource_requirements rr
            JOIN resource_locks l ON l.resource=rr.resource
            WHERE rr.project=? AND rr.agent=?""", (r.project,r.recipient)):
            if (lock["project"],lock["agent"],lock["correlation"]) != (
                    r.project,r.recipient,r.correlation):
                return None
        for row in c.execute("""SELECT * FROM events
            WHERE project=? AND recipient=? AND state='QUEUED' AND local_resume=0
            AND retry_after<=? ORDER BY local_resume,seq""",
                             (r.project,r.recipient,self.clock.wall())):
            e = json.loads(row["body"])
            if (e["schema_version"] == 2 and row["lease"] is None
                    and budget.fresh_correlation(c,r.project,r.recipient,
                                                 e["correlation_id"],row["id"])):
                return row
        return None

    def tick(self, report, *, allowed=True, available=True, max_deliveries=None):
        """One synthetic observation/qualification, never a dispatch loop.

        Report pins/time/consumption and qualifying lease are in the same DB
        transaction. The fixed recorder logs only after commit; a lost log
        cannot enable replay. An uncertain synthetic result uses Queue.finish.
        """
        if (type(self.q) is not Queue or self.q.path != self._path
                or not self._path.is_file()
                or type(self.clock) is not Clock or type(self.recorder) is not Recorder):
            return "ISOLATION"
        if not self._format(report):
            # A malformed reuse of an already observed immutable ID must
            # not leave the original pending declaration eligible.
            if type(report) is Report and isinstance(report.report_id,str) and ID.fullmatch(report.report_id):
                with self.q.db() as c:
                    c.execute("UPDATE fixture_ready_reports SET state='CONFLICT' WHERE id=? AND state='WAIT'",
                              (report.report_id,))
            return "INVALID"
        r = report
        fingerprint = hashlib.sha256(json.dumps(asdict(r),sort_keys=True,
                                                 separators=(",",":")).encode()).hexdigest()
        attempt = None
        with self.q.db() as c:
            now = self._time(c)
            if now is None:
                return "CLOCK_UNKNOWN"
            # Every route in this owned fixture must remain synthetic.
            if any(not budget.FIXTURE_ROUTE.fullmatch(a[0]) for a in c.execute("SELECT url FROM agents")):
                return "ISOLATION"
            existing = c.execute("SELECT * FROM fixture_ready_reports WHERE id=?",
                                 (r.report_id,)).fetchone()
            if existing is not None:
                if existing["digest"] != fingerprint:
                    if existing["state"] == "WAIT":
                        c.execute("UPDATE fixture_ready_reports SET state='CONFLICT' WHERE id=?",(r.report_id,))
                    return "CONFLICT"
                if existing["state"] != "WAIT":
                    return ("ALREADY_"+existing["state"] if existing["next_event"] is not None
                            or existing["state"]=="DENIED" else existing["state"])
                if existing["domain"] != self.clock.domain or now < existing["t0"]:
                    return "CLOCK_UNKNOWN"
            active = self._prior(c,r)
            if active is None:
                if existing is None:
                    c.execute("INSERT INTO fixture_ready_reports VALUES(?,?,?,?,?,'INVALID',NULL,NULL)",
                              (r.report_id,fingerprint,r.previous_event,now,self.clock.domain))
                else:
                    c.execute("UPDATE fixture_ready_reports SET state='INVALID' WHERE id=?",(r.report_id,))
                return "INVALID"
            other = c.execute("""SELECT id,state FROM fixture_ready_reports
                WHERE previous_event=? AND id!=? AND state!='INVALID'""",
                              (r.previous_event,r.report_id)).fetchall()
            if other:
                c.execute("""UPDATE fixture_ready_reports SET state='CONFLICT'
                    WHERE previous_event=? AND state='WAIT'""",(r.previous_event,))
                return "CONFLICT"
            if existing is None:
                c.execute("INSERT INTO fixture_ready_reports VALUES(?,?,?,?,?,'WAIT',NULL,NULL)",
                          (r.report_id,fingerprint,r.previous_event,now,self.clock.domain))
                return "WAIT"
            if now-existing["t0"] < DELAY_MS:
                return "WAIT"
            if allowed is not True:
                # Explicit denial is terminal for this declaration, even
                # though no fictitious operation was invoked.
                c.execute("UPDATE fixture_ready_reports SET state='DENIED' WHERE id=?",(r.report_id,))
                return "DENIED"
            if available is not True:
                return "UNAVAILABLE"
            if max_deliveries is not None:
                if (type(max_deliveries) is not int or max_deliveries <= 0
                        or c.execute("""SELECT COUNT(*) FROM events
                            WHERE state IN ('DELIVERED','DISPATCHING','UNCERTAIN')""").fetchone()[0] >= max_deliveries):
                    return "BLOCKED"
            row = self._select(c,r,active)
            if row is None:
                return "BLOCKED"
            outcome = self.recorder.outcome
            if outcome not in ("QUALIFIED","REFUSED","UNCERTAIN"):
                return "UNAVAILABLE"
            if outcome == "REFUSED":
                # Positive refusal before any effect: leave prior slot and
                # queued event unchanged, permanently consume this declaration.
                c.execute("""UPDATE fixture_ready_reports SET state='REFUSED',
                    next_event=?,reservation_id=? WHERE id=?""",
                          (row["id"],active["id"],r.report_id))
                attempt = (row["id"],outcome,None)
            else:
                e = json.loads(row["body"])
                watermark = c.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()[0]
                lease = secrets.token_hex(24)
                # Atomic transfer of the SAME active reservation. Prior
                # delivered event + report metadata retain the old binding.
                # No RELEASED phase or fabricated independent end confirmation.
                c.execute("""UPDATE cc_turn_reservations SET correlation=?,task=?,
                    event_id=?,claim_seq=? WHERE id=? AND phase='ACTIVE'""",
                          (e["correlation_id"],e["task_id"],row["id"],watermark,active["id"]))
                c.execute("""UPDATE events SET state='DISPATCHING',lease=?,
                    claim_seq=?,detail=NULL WHERE id=?""",(lease,watermark,row["id"]))
                c.execute("""UPDATE agents SET state='DISPATCHING',correlation=?
                    WHERE project=? AND id=?""",(e["correlation_id"],r.project,r.recipient))
                c.execute("""UPDATE resource_locks SET correlation=?
                    WHERE project=? AND agent=? AND correlation=?""",
                          (e["correlation_id"],r.project,r.recipient,r.correlation))
                c.execute("""INSERT INTO resource_locks
                    SELECT rr.resource,rr.project,rr.agent,? FROM resource_requirements rr
                    WHERE rr.project=? AND rr.agent=? AND NOT EXISTS
                    (SELECT 1 FROM resource_locks l WHERE l.resource=rr.resource)""",
                          (e["correlation_id"],r.project,r.recipient))
                c.execute("""UPDATE fixture_ready_reports SET state=?,next_event=?,
                    reservation_id=? WHERE id=?""",(outcome,row["id"],active["id"],r.report_id))
                c.execute("INSERT INTO log(event,action) VALUES(?,?)",
                          (row["id"],"fixture-ready-qualified"))
                if not budget.consistent(c) or not budget.within(c):
                    raise RuntimeError("fixture transfer invariant failed")
                attempt = (row["id"],outcome,lease)
        event_id,outcome,lease = attempt
        self.recorder.record(r.report_id,event_id,outcome)
        if outcome == "UNCERTAIN":
            # Use ordinary uncertainty settlement, which preserves the new
            # reservation and pauses. A crash before settlement leaves a
            # durable DISPATCHING lease and consumed report, never a retry.
            self.q.finish(event_id,lease,"UNCERTAIN")
        return outcome
