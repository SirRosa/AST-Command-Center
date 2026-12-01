"""DEC-007 cross-component verification on one actual fixture Queue.
The real lifecycle resolver is loaded by the real scoped telemetry CLI.
Disposable local Git/SQLite fixtures; no browser, real chat or host access.
"""
import contextlib
import hashlib
import io
import json
import time
import unittest
from unittest.mock import patch

import agent_control as ac
import chat_lifecycle as cl
import cc_requests as cr
import telemetry_reporting as tr
from context_telemetry import Telemetry
import test_chat_lifecycle as fixture


OLD_TOKEN = "A"*43
NEW_TOKEN = "B"*43
UNKNOWN_TOKEN = "U"*43


class CombinedLifecycleTelemetryTests(unittest.TestCase):
    def setUp(self):
        # Reuse the accepted real Git + Queue + lifecycle fixture, without
        # inheriting or rediscovering its 21 standalone tests.
        f = self.f = fixture.LifecycleTests("test_generation_resolver_readonly_and_mismatch")
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.q = f.q
        self.t = Telemetry(f.home/ac.DB)
        for g in ("g1","g2"):
            self.t.register_generation(fixture.P,fixture.W,g,role="worker")
        (f.home/ac.CONFIG).write_text(json.dumps({"sources":f.sources}),encoding="utf-8")
        self.grants = [self.grant(fixture.W,fixture.OLD,OLD_TOKEN),
                       self.grant(fixture.W,fixture.NEW,NEW_TOKEN),
                       self.grant("Other",fixture.OTHER,UNKNOWN_TOKEN)]
        self.write_policy()

    def grant(self,agent,url,token):
        return dict(project=fixture.P,agent=agent,role="worker",
                    token_sha256=hashlib.sha256(token.encode()).hexdigest(),
                    route_sha256=cr.route_digest(url),expires_at=int(time.time())+600,
                    actions=["status","resume-status",*sorted(tr.TELEMETRY_ACTIONS)],
                    recipients=[],event_types=[])

    def write_policy(self):
        (self.f.home/ac.POLICY).write_text(
            json.dumps({"version":1,"grants":self.grants}),encoding="utf-8")

    def cli(self,*args,token=OLD_TOKEN):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            # No injected substitute resolver: exercise default import.
            code=ac.main(["--home",str(self.f.home),*args],stdin=io.StringIO(token+"\n"))
        raw=out.getvalue()
        for value in (fixture.OLD,fixture.NEW,fixture.OTHER,OLD_TOKEN,NEW_TOKEN,UNKNOWN_TOKEN):
            self.assertNotIn(value,raw)
        return code,json.loads(raw)

    def denied(self,*args,token=OLD_TOKEN):
        self.assertEqual(self.cli(*args,token=token),
                         (2,{"result":"REJECTED","reason":"AUTHORIZATION_OR_VALIDATION_FAILED"}))

    def cp(self,seq,value,token=OLD_TOKEN):
        return self.cli("telemetry-checkpoint","--sequence",str(seq),
                        "--reason","TIME_CHECKPOINT","--metric",f"input_chars={value}:PARTIAL",
                        token=token)

    def snapshot(self,g):
        return self.t.snapshot(fixture.P,fixture.W,g)

    def history(self,g):
        return self.t.history(fixture.P,fixture.W,g)

    def test_default_resolver_atomic_cutover_and_generation_history(self):
        # Real resolver, real CLI, real Queue. Observe the actual resolver
        # connection without replacing any generation decision.
        connections=[]
        actual=cl.resolve_generation
        original=tr.TransactionTelemetry.__init__
        def observe(c,p,a,d):
            self.assertTrue(c.in_transaction)
            connections.append(c)
            return actual(c,p,a,d)
        def verify_connection(t,c):
            self.assertTrue(c.in_transaction)
            self.assertIs(c,connections[-1])
            original(t,c)
        with patch.object(cl,"resolve_generation",side_effect=observe), \
             patch.object(tr.TransactionTelemetry,"__init__",verify_connection):
            code,old=self.cp(1,111)
            self.assertEqual((code,old["result"],old["generation_id"]),(0,"ACCEPTED","g1"))
            self.assertGreaterEqual(len(connections),2)
            self.assertTrue(all(c is connections[0] for c in connections))
        old_snapshot=self.snapshot("g1")
        old_history=self.history("g1")
        self.denied("telemetry-status",token=NEW_TOKEN)
        self.denied("telemetry-status",token=UNKNOWN_TOKEN)
        self.f.setup_handoff(resume=True)
        _,_,args=self.f.event("next",corr="turn2")
        cr.send(self.q,self.f.sources,**args)
        before=self.f.rows()
        self.assertEqual(self.cli("telemetry-status")[1]["generation_id"],"g1")
        self.assertEqual(self.f.activate()["state"],"ACTIVE")
        self.assertEqual(self.f.rows(),before)
        self.assertTrue(self.q.state()["paused"])
        self.assertEqual(cr.inspect_resume(self.q,fixture.P,fixture.W,"turn1")["resume_state"],
                         "INVALIDATED")
        self.assertEqual(cr.reserve_resume(self.q,self.f.sources,**self.f.cp_args)["resume_state"],
                         "INVALIDATED")
        self.denied("telemetry-status")
        self.denied("telemetry-report","--sequence","2","--metric","input_chars=999:PARTIAL")
        self.assertEqual(self.snapshot("g1"),old_snapshot)
        self.assertEqual(self.history("g1"),old_history)
        code,new=self.cli("telemetry-status",token=NEW_TOKEN)
        self.assertEqual((code,new["generation_id"],new["context_usage"],
                          new["last_report_sequence"]),(0,"g2","UNKNOWN",None))
        self.assertEqual(self.cli("telemetry-history",token=NEW_TOKEN)[1]["items"],[])
        code,new=self.cp(1,222,NEW_TOKEN)
        self.assertEqual((code,new["generation_id"],new["result"]),(0,"g2","ACCEPTED"))
        self.assertNotEqual(new["checkpoint_id"],old["checkpoint_id"])
        self.assertEqual(self.cp(1,222,NEW_TOKEN)[1]["result"],"DUPLICATE")
        self.assertEqual(self.snapshot("g1"),old_snapshot)
        self.assertEqual(self.history("g1"),old_history)
        self.assertEqual(len(self.history("g2")["items"]),1)
        self.assertEqual(self.snapshot("g2")["metrics"]["input_chars"]["sources"]["AGENT_REPORT"]["value"],222)
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM agents WHERE project=? AND id=?",
                                       (fixture.P,fixture.W)).fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM cl_generations WHERE project=? AND agent=? AND state='ACTIVE'",
                                       (fixture.P,fixture.W)).fetchone()[0],1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM log WHERE action='lifecycle-handoff'").fetchone()[0],1)
        self.assertEqual(self.cli("status",token=NEW_TOKEN)[1]["mode"],"MANUAL_ONLY")
        self.assertFalse((self.f.home/"queue.sqlite3").exists())
        self.q.pause(False)
        self.assertIsNone(self.q.claim(True,available={fixture.OLD}))
        job=self.q.claim(True,available={fixture.NEW})
        self.assertEqual((job["event_id"],job["url"]),("next",fixture.NEW))
        self.q.finish("next",job["lease"],"SENT")

    def test_unknown_uncertain_and_revoked_fail_closed(self):
        self.assertEqual(self.cp(1,10)[0],0)
        self.f.setup_handoff()
        self.f.l.mark_uncertain("r2")
        baseline=self.snapshot("g1")
        history=self.history("g1")
        queue=self.q.state()
        for action in ("telemetry-status","telemetry-history"):
            self.denied(action)
            self.denied(action,token=NEW_TOKEN)
        self.denied("telemetry-checkpoint","--sequence","2","--reason","TIME_CHECKPOINT",
                    "--metric","input_chars=20:PARTIAL")
        self.assertEqual(self.snapshot("g1"),baseline)
        self.assertEqual(self.history("g1"),history)
        self.assertEqual(self.q.state(),queue)
        self.assertTrue(queue["paused"])
        with self.assertRaises(ValueError):
            self.f.activate()
        self.f.l.cancel("r2",operator_confirmed_no_external_effect=True)
        self.assertEqual(self.cli("telemetry-status")[1]["generation_id"],"g1")
        self.grants=self.grants[1:]
        self.write_policy()
        self.denied("telemetry-status")
        self.assertEqual(self.snapshot("g1"),baseline)

    def test_actual_resolver_and_checkpoint_failure_rollback_same_db(self):
        # The real resolver reads the same transaction. Inject an SQLite
        # constraint failure after report insertion, not a fake resolver.
        before=self.q.state()
        with self.q.db() as c:
            c.execute("""CREATE TRIGGER fixture_abort_telemetry BEFORE INSERT ON ct_checkpoints
                         BEGIN SELECT RAISE(ABORT,'fixture atomicity'); END""")
        self.denied("telemetry-checkpoint","--sequence","1","--reason","TIME_CHECKPOINT",
                    "--metric","input_chars=123:PARTIAL")
        self.assertEqual(self.snapshot("g1")["metrics"]["input_chars"]["state"],"UNKNOWN")
        self.assertEqual(self.history("g1")["items"],[])
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM ct_reports").fetchone()[0],0)
            c.execute("DROP TRIGGER fixture_abort_telemetry")
        self.assertEqual(self.q.state(),before)
        self.assertEqual(self.cp(1,123)[0],0)
        self.assertEqual(self.q.state(),before)


if __name__=="__main__":
    unittest.main(verbosity=2)
