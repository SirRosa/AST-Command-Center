"""New focused C2 fixture, two successive resumes with the canonical renderer.
Run only against the candidate Queue supporting reference_format and turn budget.
No browser, live agent, remote service, actual readiness or actual receipt.
"""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from agent_monitor import Observation, Target
from command_center import Queue
from cc_requests import reserve_resume, send
from transports.cc_a2 import Target as FixtureTarget, authorize_claim

REPO = "Fixture/Command-Center"
P = "SELF-HOST-FIXTURE"
W = "http://127.0.0.1:8765/fixture/w"
C = "http://127.0.0.1:8765/fixture/c"

def event(eid, sender, recipient, correlation, kind="TASK_ASSIGNED", release=None):
    return dict(schema_version=2, event_id=eid, project_id=P, sender=sender, recipient=recipient,
                type=kind, task_id="T", correlation_id=correlation,
                release_turn=release is not None, release_correlation_id=release,
                requires_user=False, created_at="2026-12-02T00:00:00Z",
                document=dict(repository=REPO, commit="a"*40, path="docs/task.md"))

class CanonicalResumeTests(unittest.TestCase):
    def run_cycle(self, reference_format):
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/"queue.sqlite3"
            q=Queue(db, reference_format=reference_format)
            q.register(P,"W",W,True)
            q.register(P,"C",C,True)
            q.set_turn_role(P,"W","executor")
            q.set_turn_role(P,"C","conductor")
            q.enable_turn_budget(6)
            q.pause(False)
            q.ingest(event("initial","C","W","turn0"),REPO)
            job=q.claim(True,available={W},event_id="initial")
            self.assertIsNotNone(job)
            q.finish("initial",job["lease"],"SENT")  # fixture receipt, not a click
            corr="turn0"
            resumes=[]
            for n in (1,2):
                cp=event("cp"+str(n),"W","C","checkpoint"+str(n),"CHECKPOINT_READY",corr)
                with patch("cc_requests.verified_event", return_value=cp):
                    result=reserve_resume(q,[],repository=REPO)
                self.assertEqual(result["result"],"ACCEPTED")
                self.assertEqual(q.turn_budget_status()["active"],1)
                # Independent synthetic lifecycle ground truth, not a real observation.
                q.confirm_turn_end(P,"W",corr,operator_confirmed_inactive=True)
                self.assertEqual(q.turn_budget_status()["active"],0)
                if n==2:
                    q=Queue(db,reference_format=reference_format)
                    q.recover()
                    q.pause(False)
                def obs():
                    return Observation(Target(P,"W",W),"READY",time.monotonic(),
                                       "fixture-generation-1",True,True,True,True)
                eid=q.promote_resume(obs(),lifecycle_clear=True)
                self.assertIsNotNone(eid)
                self.assertNotIn(eid,resumes)
                resumes.append(eid)
                job=q.claim(True,available={W},event_id=eid,
                            resume_observation=obs(),resume_lifecycle_clear=True)
                self.assertIsNotNone(job)
                self.assertTrue(job["local_resume"])
                with q.db() as c:
                    body=json.loads(c.execute("SELECT body FROM events WHERE id=?",(eid,)).fetchone()[0])
                self.assertEqual(job["prompt"],q.render_prompt(body))
                with q.db() as c:
                    claim_at=c.execute("SELECT claim_at FROM cc_resume_intents WHERE promoted_event=?",(eid,)).fetchone()[0]
                until=time.monotonic()+1
                while time.monotonic()<=claim_at and time.monotonic()<until:time.sleep(.001)
                self.assertFalse(q.authorize_resume(dict(job,prompt="tampered"),obs(),lifecycle_clear=True))
                self.assertTrue(q.authorize_resume(job,obs(),lifecycle_clear=True),
                                "CANONICAL_RESUME_PROMPT_REJECTED")
                self.assertFalse(q.authorize_resume(job,obs(),lifecycle_clear=True))
                q.finish(eid,job["lease"],"SENT")
                corr=body["correlation_id"]
                self.assertEqual(q.turn_budget_status()["active"],1)
            report=event("final","W","C","final-report","REPORT_READY",corr)
            with patch("cc_requests.verified_event",return_value=report):
                self.assertEqual(send(q,[],repository=REPO)["result"],"ACCEPTED")
            q.confirm_turn_end(P,"W",corr,operator_confirmed_inactive=True)
            self.assertEqual(q.turn_budget_status()["active"],0)
            self.assertEqual(q.resume_targets(),[])
            with q.db() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM events WHERE local_resume=1").fetchone()[0],2)
                self.assertEqual(c.execute("SELECT state FROM events WHERE id='final'").fetchone()[0],"QUEUED")

    def test_plain_two_resumes(self):
        self.run_cycle("plain")

    def test_url_two_resumes(self):
        self.run_cycle("url")

    def test_plain_fixture_transport_claim(self):
        with tempfile.TemporaryDirectory() as td:
            q=Queue(Path(td)/"queue.sqlite3",reference_format="plain")
            q.register(P,"W",W,True)
            q.register(P,"C",C,True)
            q.pause(False)
            q.ingest(event("task","C","W","turn0"),REPO)
            job=q.claim(True,available={W})
            self.assertIsNotNone(job)
            target=FixtureTarget(P,"W",W)
            self.assertFalse(authorize_claim(q,dict(job,prompt="tampered"),target))
            self.assertTrue(authorize_claim(q,job,target),"CANONICAL_FIXTURE_PROMPT_REJECTED")

if __name__=="__main__":
    unittest.main()
