"""CC-E focused offline tests: real Queue/SQLite/Git, synthetic browser evidence.
No actual ChatGPT addresses, API calls, live bootstrap, or delivery."""
import contextlib
import hashlib
import io
import json
import time
import unittest
from unittest.mock import Mock, patch

import agent_control as ac
import chat_lifecycle as cl
import command_center as cc
import self_address as sa
import test_chat_lifecycle as fixture
import turn_budget as budget
from cc_requests import route_digest

# Synthetic canonical URL: never opened by these tests.
ROUTE = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000101"
DOC = "00000000-0000-0000-0000-000000000102"
TOKEN = "S"*43


class InitialTests(unittest.TestCase):
    def setUp(self):
        self.h = fixture.LifecycleTests("runTest")
        self.addCleanup(self.h.doCleanups)
        self.h.setUp()
        self.q = self.h.q
        self.q.enable_turn_budget(6)
        self.ref = self.h.manifest("initial-new", "gen-new", None, None,
                                   agent="New", label="New worker")
        self.authorize = Mock(return_value=True)
        self.confirm = Mock(return_value=True)

    def raw(self, ticket, **changes):
        return dict(ticket.browser_binding(), status="CANDIDATE",
                    tab_id=17, window_id=2, document_id=DOC, route=ROUTE,
                    observed_at_ms=int(time.time()*1000), **changes) if not changes else {
                    **self.raw(ticket), **changes}

    def make(self, **kw):
        args = dict(project=fixture.P, agent="New", generation="gen-new",
                    request_id="initial-new", role="worker", budget_role="executor",
                    label="New worker", bootstrap=self.ref,
                    authorize_bootstrap=self.authorize, read_capture=self.raw,
                    confirm_completed=self.confirm)
        return sa.InitialAddress(self.q, self.h.sources, **{**args, **kw})

    def grant(self, route=ROUTE, **kw):
        return dict(token_sha256=hashlib.sha256(TOKEN.encode()).hexdigest(),
                    project=fixture.P, agent="New", role="worker",
                    route_sha256=route_digest(route), expires_at=int(time.time())+600,
                    actions=["status"], recipients=["C"], event_types=["REPORT_READY"],
                    **kw) if not kw else {**self.grant(route), **kw}

    def own(self, grant=None):
        with self.q.db() as c:
            return sa.own_route(c, grant or self.grant())

    def missing(self):
        with self.q.db() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM agents WHERE project=? AND id='New'",
                                        (fixture.P,)).fetchone())
            self.assertIsNone(c.execute("SELECT 1 FROM cl_generations WHERE generation='gen-new'").fetchone())
            self.assertIsNone(budget.role_for(c, fixture.P, "New"))

    def test_initial_atomic_registration_and_authenticated_status(self):
        self.assertEqual(self.own(), sa.UNKNOWN)
        instance = self.make()
        self.missing()
        result = instance.register()
        self.assertEqual(result["status"], "BOUND")
        self.assertEqual(result["generation"], "gen-new")
        self.assertEqual(result, self.own())
        self.authorize.assert_called_once()
        self.confirm.assert_called_once()
        self.assertNotIn(ROUTE, json.dumps(result))
        self.assertNotIn(route_digest(ROUTE), json.dumps(result))
        self.assertNotIn(instance.ticket.challenge, json.dumps(result))
        with self.q.db() as c:
            self.assertEqual(cl.resolve_generation(c,fixture.P,"New",route_digest(ROUTE)), "gen-new")
            self.assertEqual(budget.role_for(c,fixture.P,"New"),"executor")
            self.assertTrue(budget.consistent(c))
            self.assertEqual(budget.setting(c,"paused"),"1")
            self.assertEqual(c.execute("SELECT state FROM agents WHERE id='New'").fetchone()[0],"IDLE")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM log WHERE action='self-address-initial-registration'").fetchone()[0],1)
        # Exact existing status CLI + credential scope, no new agent endpoint.
        (self.h.home/ac.CONFIG).write_text(json.dumps({"sources":self.h.sources}),encoding="utf-8")
        (self.h.home/ac.POLICY).write_text(json.dumps({"version":1,"grants":[self.grant()]}),encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = ac.main(["--home",str(self.h.home),"status"],stdin=io.StringIO(TOKEN+"\n"))
        self.assertEqual(code,0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["self_address"],result)
        self.assertEqual(data["readiness"],"UNKNOWN")
        self.assertNotIn(ROUTE,out.getvalue())
        self.assertNotIn(TOKEN,out.getvalue())
        self.q = cc.Queue(self.q.path)
        self.assertEqual(self.own(),result)
        with self.assertRaises(ValueError):
            instance.register()
        with self.assertRaises(ValueError):
            self.make()

    def test_missing_authority_and_wrong_role(self):
        for kw in ({"authorize_bootstrap":None}, {"read_capture":None},
                   {"confirm_completed":None}, {"budget_role":"conductor"},
                   {"authorize_bootstrap":lambda _:False}):
            with self.subTest(kw=list(kw)), self.assertRaises(ValueError):
                self.make(**kw)
        self.missing()

    def test_bad_capture_is_consumed(self):
        for changes in ({"generation":"old"}, {"request_id":"other"},
                        {"challenge":"a"*32}, {"route":"https://example.invalid/"},
                        {"document_id":"bad"}, {"tab_id":True},
                        {"observed_at_ms":0}, {"observed_at_ms":int(time.time()*1000)+60000}):
            with self.subTest(fields=list(changes)):
                instance=self.make(read_capture=lambda t:self.raw(t,**changes))
                with self.assertRaises(ValueError):
                    instance.register()
                with self.assertRaisesRegex(ValueError,"ATTEMPT_CONSUMED"):
                    instance.register()
                self.missing()
        self.confirm.assert_not_called()

    def test_no_completion_no_registration(self):
        self.confirm.return_value=False
        instance=self.make()
        with self.assertRaisesRegex(ValueError,"COMPLETION_UNVERIFIED"):
            instance.register()
        self.missing()

    def test_mutating_verifier_rolls_back(self):
        def mutate(c,t,capture):
            c.execute("INSERT INTO log(event,action) VALUES(NULL,'must-rollback')")
            return True
        instance=self.make(confirm_completed=mutate)
        with self.assertRaisesRegex(ValueError,"VERIFIER_MUTATED"):
            instance.register()
        self.missing()
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM log WHERE action='must-rollback'").fetchone()[0],0)

    def test_duplicate_route_never_overwrites(self):
        instance=self.make()
        self.q.register(fixture.P,"Conflict",ROUTE)
        with self.assertRaisesRegex(ValueError,"ROUTE_COLLISION"):
            instance.register()
        self.missing()
        with self.q.db() as c:
            self.assertEqual(c.execute("SELECT id FROM agents WHERE url=?",(ROUTE,)).fetchone()[0],"Conflict")

    def test_pause_or_service_limit_after_capture_vetoes(self):
        instance=self.make()
        self.q.record_service_limit()
        with self.assertRaisesRegex(ValueError,"PAUSE_REQUIRED"):
            instance.register()
        self.missing()

    def test_pinned_bootstrap_reverified(self):
        instance=self.make()
        with patch.object(cl,"verify",return_value=("b"*64,None)):
            with self.assertRaisesRegex(ValueError,"BOOTSTRAP_CHANGED"):
                instance.register()
        self.missing()

    def test_wrong_grant_and_route_drift_unknown(self):
        instance=self.make()
        instance.register()
        for grant in (self.grant(role="coordinator"), self.grant(fixture.OLD),
                      self.grant(actions=["send"]), self.grant(expires_at=0),
                      self.grant(agent="Other")):
            self.assertEqual(self.own(grant),sa.UNKNOWN)
        with self.q.db() as c:
            c.execute("UPDATE cl_generations SET state='RETIRED' WHERE generation='gen-new'")
        self.assertEqual(self.own(),sa.UNKNOWN)


class HandoffIdentityTests(unittest.TestCase):
    def test_existing_lifecycle_only_one_active_handle(self):
        h=fixture.LifecycleTests("runTest")
        self.addCleanup(h.doCleanups)
        h.setUp()
        def own(url):
            grant=dict(project=fixture.P,agent=fixture.W,role="worker",
                       actions=["status"],expires_at=int(time.time())+600,
                       route_sha256=route_digest(url))
            with h.q.db() as c:
                return sa.own_route(c,grant)
        first=own(fixture.OLD)
        self.assertEqual(first["generation"],"g1")
        h.setup_handoff()
        self.assertEqual(own(fixture.OLD),sa.UNKNOWN)
        self.assertEqual(own(fixture.NEW),sa.UNKNOWN)
        h.activate()
        self.assertEqual(own(fixture.OLD),sa.UNKNOWN)
        second=own(fixture.NEW)
        self.assertEqual(second["generation"],"g2")
        self.assertNotEqual(first["route_id"],second["route_id"])


if __name__=="__main__":
    unittest.main()
