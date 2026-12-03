"""DEC-008 first-readiness fixture, no production entry point or transport."""
from dataclasses import dataclass, asdict
import hashlib
import json
import secrets
from types import SimpleNamespace

from ready_fixture import Fixture, Clock, Recorder, DELAY_MS
from command_center import Queue, ID
from generation_ingress import managed
import turn_budget as budget


@dataclass(frozen=True)
class InitialReport:
    report_id: str
    project: str
    recipient: str
    route: str
    epoch: str
    ready: bool


class InitialFixture(Fixture):
    """Reuse the accepted fixture's owned Queue, clock and recorder only."""
    def __init__(self):
        super().__init__()
        with self.q.db() as c:
            c.execute("""CREATE TABLE fixture_initial_epochs(
                project TEXT NOT NULL, recipient TEXT NOT NULL, epoch TEXT NOT NULL,
                route TEXT NOT NULL, current INTEGER NOT NULL,
                t0 INTEGER, domain TEXT, state TEXT NOT NULL DEFAULT 'WAIT',
                next_event TEXT, reservation_id INTEGER,
                PRIMARY KEY(project,recipient,epoch))""")
            c.execute("""CREATE UNIQUE INDEX fixture_initial_current
                ON fixture_initial_epochs(project,recipient) WHERE current=1""")
            c.execute("""CREATE TABLE fixture_initial_reports(
                id TEXT PRIMARY KEY, digest TEXT NOT NULL,
                project TEXT NOT NULL, recipient TEXT NOT NULL, epoch TEXT NOT NULL)""")

    def _isolated(self):
        return (type(self.q) is Queue and self.q.path == self._path
                and self._path.is_file() and type(self.clock) is Clock
                and type(self.recorder) is Recorder)

    @staticmethod
    def _id(value):
        return isinstance(value,str) and ID.fullmatch(value) is not None

    @staticmethod
    def _synthetic(c):
        return all(budget.FIXTURE_ROUTE.fullmatch(row[0])
                   for row in c.execute("SELECT url FROM agents"))

    @staticmethod
    def _first(c, project, recipient, route):
        """Conservative first-ever assignment for registered fixture identity."""
        if managed(c,project) or not budget.cap(c):
            return False
        agent = c.execute("SELECT * FROM agents WHERE project=? AND id=?",
                          (project,recipient)).fetchone()
        return (agent is not None and agent["url"] == route
                and agent["state"] == "IDLE" and agent["correlation"] is None
                and budget.role_for(c,project,recipient) is not None
                and not c.execute("""SELECT 1 FROM cc_turn_reservations
                    WHERE project=? AND agent=?""",(project,recipient)).fetchone()
                and not c.execute("""SELECT 1 FROM events WHERE project=? AND recipient=?
                    AND (claim_seq IS NOT NULL OR state IN ('DELIVERED','DISPATCHING','UNCERTAIN'))""",
                                  (project,recipient)).fetchone()
                and not c.execute("""SELECT 1 FROM resource_locks WHERE project=? AND agent=?""",
                                  (project,recipient)).fetchone())

    def bind_initial(self,project,recipient,route,epoch):
        """Trusted test setup, separate from report input. No readiness inferred."""
        if (not self._isolated() or not all(self._id(v) for v in (project,recipient,epoch))
                or not isinstance(route,str) or not budget.FIXTURE_ROUTE.fullmatch(route)):
            return False
        with self.q.db() as c:
            if not self._synthetic(c) or not self._first(c,project,recipient,route):
                return False
            old = c.execute("""SELECT * FROM fixture_initial_epochs
                WHERE project=? AND recipient=? AND epoch=?""",
                            (project,recipient,epoch)).fetchone()
            if old is not None:
                return old["current"] == 1 and old["route"] == route
            # Epoch rotation is a trusted synthetic assignment change only.
            # Do not let a denied/consumed epoch be reset by a second ID.
            if c.execute("""SELECT 1 FROM fixture_initial_epochs WHERE project=? AND recipient=?
                            AND state IN ('DENIED','REFUSED','QUALIFIED','UNCERTAIN','CONFLICT')""",
                         (project,recipient)).fetchone():
                return False
            c.execute("""UPDATE fixture_initial_epochs SET current=0
                WHERE project=? AND recipient=? AND current=1""",(project,recipient))
            c.execute("""INSERT INTO fixture_initial_epochs(project,recipient,epoch,route,current)
                VALUES(?,?,?,?,1)""",(project,recipient,epoch,route))
            return True

    def tick_initial(self,report,*,allowed=True,available=True,max_deliveries=None):
        """Qualify one first task, never issue a real message."""
        if not self._isolated():
            return "ISOLATION"
        if type(report) is not InitialReport:
            return "INVALID"
        r=report
        valid=(all(self._id(v) for v in (r.report_id,r.project,r.recipient,r.epoch))
               and isinstance(r.route,str) and budget.FIXTURE_ROUTE.fullmatch(r.route)
               and r.ready is True)
        with self.q.db() as c:
            if not self._synthetic(c):
                return "ISOLATION"
            now=self._time(c)
            if now is None:
                return "CLOCK_UNKNOWN"
            existing=(c.execute("SELECT * FROM fixture_initial_reports WHERE id=?",
                                (r.report_id,)).fetchone() if self._id(r.report_id) else None)
            fingerprint=(hashlib.sha256(json.dumps(asdict(r),sort_keys=True,
                         separators=(",",":")).encode()).hexdigest() if valid else None)
            if existing is not None and existing["digest"] != fingerprint:
                c.execute("""UPDATE fixture_initial_epochs SET state='CONFLICT'
                    WHERE project=? AND recipient=? AND epoch=? AND state='WAIT'""",
                          (existing["project"],existing["recipient"],existing["epoch"]))
                return "CONFLICT"
            if not valid:
                return "INVALID"
            # Never reuse a previous-task report ID as a first declaration.
            if c.execute("SELECT 1 FROM fixture_ready_reports WHERE id=?",(r.report_id,)).fetchone():
                return "CONFLICT"
            ep=c.execute("""SELECT * FROM fixture_initial_epochs
                WHERE project=? AND recipient=? AND epoch=? AND current=1""",
                         (r.project,r.recipient,r.epoch)).fetchone()
            if ep is None or ep["route"] != r.route:
                return "INVALID"
            if ep["state"] != "WAIT":
                return "ALREADY_"+ep["state"]
            if not self._first(c,r.project,r.recipient,r.route):
                # If a normal assignment raced the pending declaration, do
                # not let it become first again even after reconciliation.
                c.execute("""UPDATE fixture_initial_epochs SET state='STALE'
                    WHERE project=? AND recipient=? AND epoch=?""",(r.project,r.recipient,r.epoch))
                return "INVALID"
            if existing is None:
                c.execute("INSERT INTO fixture_initial_reports VALUES(?,?,?,?,?)",
                          (r.report_id,fingerprint,r.project,r.recipient,r.epoch))
            key=(r.project,r.recipient,r.epoch)
            if ep["t0"] is None:
                c.execute("""UPDATE fixture_initial_epochs SET t0=?,domain=?
                    WHERE project=? AND recipient=? AND epoch=?""",(now,self.clock.domain,*key))
                return "WAIT"
            if ep["domain"] != self.clock.domain or now < ep["t0"]:
                return "CLOCK_UNKNOWN"
            if now-ep["t0"] < DELAY_MS:
                return "WAIT"
            if allowed is not True:
                c.execute("""UPDATE fixture_initial_epochs SET state='DENIED'
                    WHERE project=? AND recipient=? AND epoch=?""",key)
                return "DENIED"
            if available is not True:
                return "UNAVAILABLE"
            if max_deliveries is not None and (type(max_deliveries) is not int or max_deliveries <= 0):
                return "BLOCKED"
            # Actual existing Queue selection. Retry eligibility uses its
            # normal wall-clock predicate; the readiness delay is controlled.
            row=self.q._select_claim(c,fixture=True,available={r.route},
                                     max_deliveries=max_deliveries)
            if row is None:
                return "BLOCKED"
            if (row["project"] != r.project or row["recipient"] != r.recipient
                    or row["url"] != r.route or row["local_resume"] or row["lease"] is not None):
                return "BLOCKED"
            e=json.loads(row["body"])
            if e["schema_version"] != 2:
                return "BLOCKED"
            outcome=self.recorder.outcome
            if outcome not in ("QUALIFIED","REFUSED","UNCERTAIN"):
                return "UNAVAILABLE"
            lease=None
            reservation_id=None
            if outcome != "REFUSED":
                watermark=c.execute("SELECT COALESCE(MAX(seq),0) FROM events").fetchone()[0]
                lease=secrets.token_hex(24)
                # Same budget.reserve and write order as Queue.claim, using
                # the already-held transaction so epoch consumption is atomic.
                budget.reserve(c,row["project"],row["recipient"],e["correlation_id"],
                               e["task_id"],row["id"],watermark)
                c.execute("""UPDATE events SET state='DISPATCHING',lease=?,
                    claim_seq=?,detail=NULL WHERE id=?""",(lease,watermark,row["id"]))
                c.execute("""UPDATE agents SET state='DISPATCHING',correlation=?
                    WHERE project=? AND id=?""",(e["correlation_id"],r.project,r.recipient))
                c.execute("""INSERT INTO resource_locks SELECT resource,project,agent,?
                    FROM resource_requirements WHERE project=? AND agent=?""",
                          (e["correlation_id"],r.project,r.recipient))
                job={"event_id":row["id"],"lease":lease,"project":r.project,"url":r.route}
                target=SimpleNamespace(project=r.project,agent=r.recipient,url=r.route)
                if not budget.bind_fixture_claim(c,job,target,r.epoch):
                    raise RuntimeError("initial fixture binding invariant")
                reservation_id=budget.active(c,r.project,r.recipient)["id"]
                if not budget.consistent(c) or not budget.within(c):
                    raise RuntimeError("initial fixture budget invariant")
                c.execute("INSERT INTO log(event,action) VALUES(?,?)",
                          (row["id"],"fixture-initial-qualified"))
            c.execute("""UPDATE fixture_initial_epochs SET state=?,next_event=?,reservation_id=?
                WHERE project=? AND recipient=? AND epoch=?""",
                      (outcome,row["id"],reservation_id,*key))
            event_id=row["id"]
        # Commit before recorder, as in DEC-007: no replay after loss of append.
        self.recorder.record(r.report_id,event_id,outcome)
        if outcome == "UNCERTAIN":
            self.q.finish(event_id,lease,"UNCERTAIN")
        return outcome
