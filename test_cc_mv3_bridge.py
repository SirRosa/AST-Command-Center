"""DEC-012 isolated SQLite + fake MV3 command; never contacts any browser."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from agent_monitor import Monitor, Target
from command_center import Queue, prompt
from cc_mv3_bridge import Arm, MV3CCBridge

REPO = "SirRosa/AST-Command-Center"
PROJECT = "CC-DEC012-FIXTURE"
S = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
R = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000002"


def event(id="task1", correlation="turn1"):
    return dict(schema_version=2, event_id=id, project_id=PROJECT, sender="S",
                recipient="R", type="TASK_ASSIGNED", task_id="T", correlation_id=correlation,
                created_at="2026-12-01T00:00:00Z", document=dict(repository=REPO,
                    commit="a"*40, path="tests/example.md"), release_turn=False,
                release_correlation_id=None, requires_user=False)


def response(status="INPUT_ACTION_CONFIRMED", composition=True, sent=True, background=True):
    return dict(taken=True, status=status, result=dict(status=status,
                reason="SEND_CLICK_RETURNED" if sent else "PRECHECK_FAILED",
                compositionAttempted=composition, sendInvoked=sent, background=background))


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.q = Queue(Path(self.tmp.name)/"queue.sqlite")
        self.q.register(PROJECT, "S", S)
        self.q.register(PROJECT, "R", R)
        self.q.ingest(event(), REPO)
        self.arm = Arm(Target(PROJECT, "R", R), "task1", "turn1",
                       "opaque-fixture-binding", 110.0, True)
        self.calls = []
        self.now = 100.0

    def invoke(self, cmd, authorize):
        self.calls.append(cmd)
        self.assertTrue(authorize())
        return response()

    def bridge(self, invoke=None):
        return MV3CCBridge(self.q, invoke or self.invoke, fixture_only=True,
                           clock=lambda: self.now)

    def run_armed(self, invoke=None, arm=None):
        self.q.pause(False)
        return self.bridge(invoke).dispatch_once(arm or self.arm)

    def state(self):
        return next(x["state"] for x in self.q.state()["events"] if x["id"] == "task1")

    def test_plain_reference_claim_and_final_authorization(self):
        self.q=Queue(self.q.path,reference_format="plain")
        out=self.run_armed()
        self.assertEqual((out.queue_state,out.input_status),("UNCERTAIN","INPUT_ACTION_CONFIRMED"))
        self.assertEqual(self.calls[0].prompt,prompt(event(),reference_format="plain"))
        self.assertNotIn("https://",self.calls[0].prompt)
        self.assertTrue(self.q.state()["paused"])
    def test_plain_reference_change_after_claim_denied(self):
        self.q=Queue(self.q.path,reference_format="plain")
        def changed(cmd,authorize):
            self.assertNotIn("https://",cmd.prompt)
            self.q._reference_format="url"
            self.assertFalse(authorize())
            return response("NOT_SENT",False,False)
        self.assertEqual(self.run_armed(changed).input_status,"NOT_SENT")
    def test_default_and_unknown_observation(self):
        b = MV3CCBridge(self.q, self.invoke)
        self.assertEqual(b.dispatch_once(self.arm).queue_state, "MANUAL_ONLY")
        self.assertEqual(b.observe(self.arm.target).state, "UNKNOWN")
        self.assertEqual(Monitor(self.q, b).tick().status, "MANUAL_ONLY")
        self.assertEqual(self.bridge().dispatch_once(self.arm).queue_state, "NOT_ELIGIBLE")
        self.assertEqual(self.calls, [])
        self.assertTrue(self.q.state()["paused"])

    def test_action_is_uncertain_until_independent_reconcile(self):
        b = self.bridge()
        self.q.pause(False)
        out = b.dispatch_once(self.arm)
        self.assertEqual((out.queue_state, out.input_status), ("UNCERTAIN", "INPUT_ACTION_CONFIRMED"))
        self.assertEqual(self.calls[0].prompt, prompt(event()))
        self.assertEqual(self.calls[0].target, self.arm.target)
        self.assertTrue(self.q.state()["paused"])
        self.assertEqual(b.dispatch_once(self.arm).queue_state, "ARM_CONSUMED")
        self.assertEqual(self.state(), "UNCERTAIN")
        # Simulated independently verified operator reconciliation, not live receipt.
        self.q.reconcile("task1", "SENT")
        self.assertEqual(self.state(), "DELIVERED")
        self.assertEqual(len(self.calls), 1)

    def test_mismatch_and_stale_arm(self):
        self.q.pause(False)
        for arm in (replace(self.arm, target=Target(PROJECT,"R",S)),
                    replace(self.arm, correlation_id="wrong"),
                    replace(self.arm, event_id="absent"),
                    replace(self.arm, expires_at=100),
                    replace(self.arm, operator_confirmed=False)):
            self.assertEqual(self.bridge().dispatch_once(arm).queue_state, "NOT_ELIGIBLE")
        self.assertEqual(self.calls, [])
        self.assertEqual(self.state(), "QUEUED")

    def test_mixed_project_database_rejected(self):
        self.q.register("OTHER", "X", "https://chatgpt.com/c/00000000-0000-0000-0000-000000000003")
        self.assertEqual(self.run_armed().queue_state, "NOT_ELIGIBLE")
        self.assertEqual(self.calls, [])

    def test_earlier_event_not_skipped(self):
        self.q.ingest(event("task2","turn2"), REPO)
        arm = replace(self.arm, event_id="task2", correlation_id="turn2")
        self.assertEqual(self.run_armed(arm=arm).queue_state, "WAITING")
        self.assertEqual(self.calls, [])
        self.assertEqual(self.state(), "QUEUED")

    def test_project_pause_blocks_claim(self):
        self.q.pause_project(PROJECT, True)
        self.assertEqual(self.run_armed().queue_state, "WAITING")
        self.assertEqual(self.calls, [])

    def test_pause_between_claim_and_effect(self):
        def blocked(cmd, authorize):
            self.q.pause(True)
            self.assertFalse(authorize())
            return response("NOT_SENT", False, False)
        out = self.run_armed(blocked)
        self.assertEqual((out.queue_state,out.input_status),("QUEUED","NOT_SENT"))
        self.assertTrue(self.q.state()["paused"])

    def test_no_effect_requeues_but_arm_cannot_be_reused(self):
        def blocked(cmd, authorize):
            self.assertTrue(authorize())
            return dict(taken=False,result=None,status="NOT_SENT")
        out = self.run_armed(blocked)
        self.assertEqual((out.queue_state,out.input_status),("QUEUED","NOT_SENT"))
        self.q.pause(False)
        self.assertEqual(self.bridge().dispatch_once(self.arm).queue_state,"NOT_ELIGIBLE")
        self.assertEqual(self.calls, [])

    def test_ambiguous_effect_locked_across_recovery(self):
        def broken(cmd, authorize):
            self.assertTrue(authorize())
            raise TimeoutError()
        self.assertEqual(self.run_armed(broken).queue_state, "UNCERTAIN")
        q = Queue(self.q.path)
        q.recover()
        q.pause(False)
        self.assertEqual(MV3CCBridge(q,self.invoke,fixture_only=True,
                         clock=lambda:self.now).dispatch_once(self.arm).queue_state,"NOT_ELIGIBLE")
        self.assertEqual(self.calls, [])
        self.assertEqual(self.state(), "UNCERTAIN")

    def test_result_without_guard_is_not_trusted(self):
        out = self.run_armed(lambda cmd, authorize: response())
        self.assertEqual((out.queue_state,out.input_status),("UNCERTAIN","UNCERTAIN"))

    def test_duplicate_guard_is_not_trusted(self):
        def duplicate(cmd, authorize):
            self.assertTrue(authorize())
            self.assertFalse(authorize())
            return response()
        out = self.run_armed(duplicate)
        self.assertEqual((out.queue_state,out.input_status),("UNCERTAIN","UNCERTAIN"))

    def test_contradictory_no_send_is_uncertain(self):
        def bad(cmd, authorize):
            self.assertTrue(authorize())
            return response("NOT_SENT",True,False)
        out = self.run_armed(bad)
        self.assertEqual((out.queue_state,out.input_status),("UNCERTAIN","UNCERTAIN"))

    def test_claimed_input_requires_background_and_click_evidence(self):
        def bad(cmd, authorize):
            self.assertTrue(authorize())
            return response(background=False)
        out = self.run_armed(bad)
        self.assertEqual((out.queue_state,out.input_status),("UNCERTAIN","UNCERTAIN"))

    def test_a3_sampled_foreground_result_supported(self):
        def sampled(cmd, authorize):
            self.assertTrue(authorize())
            return dict(response(), os_foreground_sample=dict(samples=100,changes=0,available=True))
        out = self.run_armed(sampled)
        self.assertEqual((out.queue_state,out.input_status),("UNCERTAIN","INPUT_ACTION_CONFIRMED"))

    def test_a3_route_rejected_before_take(self):
        def rejected(cmd, authorize):
            self.assertTrue(authorize())
            return dict(taken=False,status="NOT_SENT",result=dict(status="NOT_SENT",
                reason="REGISTERED_ROUTE_CHANGED_OR_UNAVAILABLE",compositionAttempted=False,
                sendInvoked=False,background=None),
                os_foreground_sample=dict(samples=0,changes=0,available=False))
        out = self.run_armed(rejected)
        self.assertEqual((out.queue_state,out.input_status),("QUEUED","NOT_SENT"))

    def test_malformed_sample_cannot_confirm_action(self):
        def malformed(cmd, authorize):
            self.assertTrue(authorize())
            return dict(response(), os_foreground_sample=dict(samples=1,changes=2,available=True))
        out = self.run_armed(malformed)
        self.assertEqual((out.queue_state,out.input_status),("UNCERTAIN","UNCERTAIN"))

    def test_restart_after_claim_uses_existing_recovery(self):
        self.q.pause(False)
        claim = self.q.claim(event_id="task1",available={R},max_deliveries=1)
        self.assertIsNotNone(claim)
        self.q.recover()
        self.assertEqual(self.state(),"UNCERTAIN")
        self.assertTrue(self.q.state()["paused"])
        self.assertEqual(self.bridge().dispatch_once(self.arm).queue_state,"NOT_ELIGIBLE")
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
