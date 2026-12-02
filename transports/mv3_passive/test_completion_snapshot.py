import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from transports.mv3_passive.completion_snapshot import read_completion_snapshot, PROJECT, REPO, PREFIX


def body(event_id, sender, recipient, kind, prior, doc):
    return dict(schema_version=2, project_id=PROJECT, task_id="AB", event_id=event_id,
                correlation_id=event_id + "-turn", sender=sender, recipient=recipient, type=kind,
                created_at="2026-12-01T18:00:00Z", document=dict(repository=REPO, commit="a" * 40, path=PREFIX + doc),
                release_turn=prior is not None, release_correlation_id=prior, requires_user=False)


def record(conn, e, state, seq, claim=None, lease=None):
    raw = json.dumps(e, sort_keys=True, separators=(",", ":"))
    conn.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)", (e["event_id"], e["project_id"], e["recipient"], raw,
                 hashlib.sha256(raw.encode()).hexdigest(), state, lease, seq, claim))


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "fixture.sqlite3"
        with sqlite3.connect(self.db) as c:
            c.executescript("""CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT);
              CREATE TABLE events(id TEXT PRIMARY KEY,project TEXT,recipient TEXT,body TEXT,digest TEXT,state TEXT,lease TEXT,seq INTEGER,claim_seq INTEGER);
              CREATE TABLE agents(project TEXT,id TEXT,url TEXT,state TEXT,correlation TEXT);
              CREATE TABLE resource_locks(resource TEXT,project TEXT,agent TEXT,correlation TEXT);
              INSERT INTO settings VALUES('paused','1');""")
            c.execute("INSERT INTO agents VALUES(?,?,?,?,?)", (PROJECT,"B","PRIVATE_ROUTE_FIXTURE","IDLE",None))
            record(c, body("v016-ab","A","B","TASK_ASSIGNED","v016-start-turn","task-b.md"),"DELIVERED",2,2)
            record(c, body("v016-ba","B","A","REPORT_READY","v016-ab-turn","reply-b.md"),"QUEUED",3)

    def tearDown(self):
        self.tmp.cleanup()

    def change(self, sql, args=()):
        with sqlite3.connect(self.db) as c:
            c.execute(sql,args)

    def read(self):
        return read_completion_snapshot(self.db,"v016-ab")

    def test_valid_read_only(self):
        before=self.db.read_bytes()
        result=self.read()
        self.assertEqual(result["status"],"SNAPSHOT_OBSERVED")
        self.assertEqual(self.db.read_bytes(),before)
        self.assertTrue(result["snapshot"]["paused"])
        self.assertEqual(result["snapshot"]["event"]["state"],"DELIVERED")
        self.assertNotIn("PRIVATE_ROUTE_FIXTURE",json.dumps(result))

    def test_lease_redacted(self):
        self.change("UPDATE events SET lease='SECRET_FIXTURE' WHERE id='v016-ab'")
        r=self.read()
        self.assertEqual(r["snapshot"]["event"]["lease"],"PRESENT")
        self.assertNotIn("SECRET_FIXTURE",json.dumps(r))

    def test_release_lease_blocks_snapshot(self):
        self.change("UPDATE events SET lease='SECRET_FIXTURE' WHERE id='v016-ba'")
        self.assertEqual(self.read()["reason"],"RELEASE_LEASE_PRESENT")

    def test_no_database_creation(self):
        absent=self.db.with_name("absent.sqlite3")
        self.assertEqual(read_completion_snapshot(absent,"v016-ab")["status"],"REVIEW_REQUIRED")
        self.assertFalse(absent.exists())

    def test_unknown_scope(self):
        self.assertEqual(read_completion_snapshot(self.db,"v999-start")["reason"],"EVENT_OUT_OF_SCOPE")

    def add_dynamic(self):
        project = "CC-DYNAMIC-AB-V017"
        with sqlite3.connect(self.db) as c:
            c.execute("INSERT INTO agents VALUES(?,?,?,?,?)", (project,"B","PRIVATE_DYNAMIC_ROUTE","IDLE",None))
            for eid, sender, recipient, kind, prior, doc, state, seq, claim in (
                ("v017-ab","A","B","TASK_ASSIGNED","v017-start-turn","task-b.md","DELIVERED",5,5),
                ("v017-ba","B","A","REPORT_READY","v017-ab-turn","reply-b.md","QUEUED",6,None),
            ):
                e=body(eid,sender,recipient,kind,prior,doc)
                e["project_id"]=project
                e["document"]["path"]="tests/cc-dynamic-ab-v017/"+doc
                record(c,e,state,seq,claim)

    def test_dynamic_scope_missing_is_not_legacy(self):
        self.assertEqual(read_completion_snapshot(self.db,"v017-ab")["reason"],"SNAPSHOT_INCOMPLETE")

    def test_dynamic_scope_isolated(self):
        self.add_dynamic()
        self.change("UPDATE events SET state='UNCERTAIN' WHERE id='v016-ab'")
        before=self.db.read_bytes()
        result=read_completion_snapshot(self.db,"v017-ab")
        self.assertEqual(result["status"],"SNAPSHOT_OBSERVED")
        self.assertEqual(result["snapshot"]["event"]["body"]["project_id"],"CC-DYNAMIC-AB-V017")
        self.assertEqual(result["snapshot"]["event"]["state"],"DELIVERED")
        self.assertNotIn("PRIVATE_DYNAMIC_ROUTE",json.dumps(result))
        self.assertEqual(self.db.read_bytes(),before)

    def test_dynamic_wrong_release_scope(self):
        self.add_dynamic()
        self.change("UPDATE events SET project=? WHERE id='v017-ba'",(PROJECT,))
        self.assertEqual(read_completion_snapshot(self.db,"v017-ab")["reason"],"SNAPSHOT_INCOMPLETE")

    def test_dynamic_final_is_not_transport(self):
        self.assertEqual(read_completion_snapshot(self.db,"v017-finish")["reason"],"EVENT_OUT_OF_SCOPE")

    def test_missing_release(self):
        self.change("DELETE FROM events WHERE id='v016-ba'")
        self.assertEqual(self.read()["reason"],"SNAPSHOT_INCOMPLETE")

    def test_invalid_digest(self):
        self.change("UPDATE events SET digest='bad' WHERE id='v016-ab'")
        self.assertEqual(self.read()["status"],"REVIEW_REQUIRED")

    def test_unpaused_observed(self):
        self.change("UPDATE settings SET value='0'")
        self.assertIs(self.read()["snapshot"]["paused"],False)

    def test_unknown_pause(self):
        self.change("UPDATE settings SET value='unknown'")
        self.assertEqual(self.read()["reason"],"PAUSE_UNKNOWN")

    def test_lock_preserved_and_redacted(self):
        self.change("INSERT INTO resource_locks VALUES(?,?,?,?)",("PRIVATE_RESOURCE",PROJECT,"B","v016-ab-turn"))
        r=self.read()
        self.assertEqual(r["snapshot"]["resourceLocks"],[dict(project=PROJECT,agent="B")])
        self.assertNotIn("PRIVATE_RESOURCE",json.dumps(r))

    def test_conflicting_event(self):
        self.change("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)",("other",PROJECT,"B","{}","bad","UNCERTAIN",None,4,4))
        self.assertEqual(self.read()["reason"],"CONFLICTING_IN_FLIGHT_EVENT")

    def test_wrong_recipient(self):
        self.change("UPDATE events SET recipient='A' WHERE id='v016-ab'")
        self.assertEqual(self.read()["status"],"REVIEW_REQUIRED")

    def test_wrong_scope_body_even_with_valid_digest(self):
        with sqlite3.connect(self.db) as c:
            c.execute("DELETE FROM events WHERE id='v016-ab'")
            e=body("v016-ab","A","B","TASK_ASSIGNED","v016-ab-turn","task-b.md")
            record(c,e,"DELIVERED",2,2)
        self.assertEqual(self.read()["status"],"REVIEW_REQUIRED")

    def test_invalid_sequence(self):
        self.change("UPDATE events SET claim_seq=1 WHERE id='v016-ab'")
        self.assertEqual(self.read()["status"],"REVIEW_REQUIRED")

    def test_invalid_schema(self):
        self.change("DROP TABLE resource_locks")
        self.assertEqual(self.read()["status"],"REVIEW_REQUIRED")


if __name__ == "__main__":
    unittest.main()
