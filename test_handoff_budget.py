"""Global budget at the existing fixture-only lifecycle boundary."""
import unittest
from command_center import Queue
from chat_lifecycle import ChatLifecycle
import test_chat_lifecycle as fixture
from test_chat_lifecycle import P, W, OLD, NEW, C


class HandoffBudgetTests(unittest.TestCase):
    setUp=fixture.LifecycleTests.setUp
    git=fixture.LifecycleTests.git
    publish_file=fixture.LifecycleTests.publish_file
    event=fixture.LifecycleTests.event
    manifest=fixture.LifecycleTests.manifest
    start_turn=fixture.LifecycleTests.start_turn
    checkpoint=fixture.LifecycleTests.checkpoint
    approval=fixture.LifecycleTests.approval
    route=fixture.LifecycleTests.route
    activate=fixture.LifecycleTests.activate
    setup_handoff=fixture.LifecycleTests.setup_handoff

    def prepare_args(self):
        self.q.set_turn_role(P,W,"executor")
        self.q.set_turn_role(P,"C","conductor")
        self.q.enable_turn_budget(1)
        self.start_turn()
        self.cp,self.cp_ref,self.cp_args=self.checkpoint()
        self.q.confirm_turn_end(P,W,"turn1",operator_confirmed_inactive=True)
        self.q.pause(True)
        self.boot=self.manifest("r2","g2","g1",self.cp_ref,label="W generation 2")
        self.args=dict(project=P,agent=W,request_id="r2",generation="g2",predecessor="g1",
                       role="worker",label="W generation 2",bootstrap=self.boot,checkpoint=self.cp_ref)

    def test_handoff_reserves_global_slot_before_stage_and_releases_at_cutover(self):
        self.prepare_args()
        self.assertEqual(self.l.prepare(self.sources,**self.args)["state"],"PREPARED")
        guard=self.q.turn_budget_status()
        self.assertEqual(guard["active"],1)
        self.assertTrue(guard["consistent"])
        r=guard["reservations"][0]
        self.assertEqual(r["handoff_request"],"r2")
        self.assertEqual(self.l.prepare(self.sources,**self.args)["state"],"PREPARED")
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        self.q.pause(False)
        self.assertIsNone(self.q.claim(True,available={C}))
        self.q.pause(True)
        with self.assertRaises(ValueError):
            self.q.confirm_turn_end(P,W,r["correlation"],operator_confirmed_inactive=True)
        with self.assertRaises(ValueError):
            self.q.cancel_manual_turn(P,W,r["correlation"],operator_confirmed_no_effect=True)
        self.l.stage("r2",NEW,operator_confirmed=True)
        self.assertEqual(self.activate()["state"],"ACTIVE")
        self.assertEqual(self.route(),NEW)
        self.assertEqual(self.q.turn_budget_status()["active"],0)
        self.assertTrue(self.q.turn_budget_status()["consistent"])
        self.assertEqual(self.activate()["state"],"ACTIVE")

    def test_capacity_denial_rolls_back_prepared_intent(self):
        self.prepare_args()
        self.q.pause(False)
        self.q.reserve_manual_turn(P,"C","other","manual-c",operator_confirmed=True)
        self.q.pause(True)
        with self.assertRaisesRegex(ValueError,"turn budget full"):
            self.l.prepare(self.sources,**self.args)
        with self.q.db() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM cl_generations WHERE request_id='r2'").fetchone())
        self.q.cancel_manual_turn(P,"C","manual-c",operator_confirmed_no_effect=True)
        self.assertEqual(self.l.prepare(self.sources,**self.args)["state"],"PREPARED")

    def test_uncertain_handoff_survives_restart_and_service_pause(self):
        self.prepare_args()
        self.l.prepare(self.sources,**self.args)
        self.q.record_service_limit()
        with self.assertRaisesRegex(ValueError,"service limit"):
            self.l.stage("r2",NEW,operator_confirmed=True)
        self.l.mark_uncertain("r2")
        self.q=Queue(self.q.path)
        self.q.recover()
        self.l=ChatLifecycle(self.q,fixture=True)
        self.assertEqual(self.q.turn_budget_status()["active"],1)
        self.assertTrue(self.q.turn_budget_status()["consistent"])
        with self.assertRaises(ValueError):
            self.l.cancel("r2")
        self.l.cancel("r2",operator_confirmed_no_external_effect=True)
        self.assertEqual(self.q.turn_budget_status()["active"],0)
        self.assertTrue(self.q.turn_budget_status()["service_limit_latched"])
        self.assertTrue(self.q.turn_budget_status()["consistent"])

    def test_existing_unbudgeted_pending_handoff_blocks_activation_of_guard(self):
        self.setup_handoff()
        with self.assertRaisesRegex(ValueError,"pending handoffs"):
            self.q.enable_turn_budget(6)
        self.assertFalse(self.q.turn_budget_status()["enabled"])
