"""DEC-004: local CLI capability, scope, same operator DB and Git ingress fixtures."""
import contextlib
import hashlib
import io
import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import agent_control as ac
import command_center as cc
from cc_requests import route_digest
from operator_panel import Operator

REPO = "Fixture/Command-Center"
W_TOKEN = "W" * 43
C_TOKEN = "C" * 43
OTHER_TOKEN = "X" * 43
URL_W = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
URL_C = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000002"
URL_PEER = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000003"
URL_X = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000004"
URL_Y = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000005"


def sha(s):
    return hashlib.sha256(s.encode("ascii")).hexdigest()


def git(path, *args):
    return subprocess.check_output(["git","-C",str(path),*args],
                                   stderr=subprocess.DEVNULL,text=True).strip()


class ControlTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "operator"
        self.op = Operator(self.home, fixture=True)
        self.q = self.op.q
        for p,a,u in (("P","W",URL_W),("P","C",URL_C),("P","Peer",URL_PEER),
                      ("OTHER","W",URL_X),("OTHER","C",URL_Y)):
            self.q.register(p,a,u)
        self.source = dict(project="P",repository=REPO,branch="main",
                           event_directory="events",checkout=str(self.root/"source"))
        self.op.config = {"sources":[self.source],"voice_files":{},
                          "token":"PRIVATE_CONFIG_VALUE"}
        self.op.save()
        self.policy = {"version":1,"grants":[
            self.grant(W_TOKEN,"P","W",URL_W,"worker",
                       ["status","send","reserve","resume-status","cancel-resume"],["C"],
                       ["REPORT_READY","CHECKPOINT_READY","TURN_RELEASED","BLOCKED"]),
            self.grant(C_TOKEN,"P","C",URL_C,"coordinator",
                       ["status","send","pause-project"],["W","Peer"],["TASK_ASSIGNED","REPORT_READY"]),
            self.grant(OTHER_TOKEN,"OTHER","W",URL_X,"worker",["status"],["C"],["REPORT_READY"]),
        ]}
        self.write_policy()

    def grant(self,token,project,agent,url,role,actions,recipients,event_types):
        return dict(token_sha256=sha(token),project=project,agent=agent,role=role,
                    route_sha256=route_digest(url),expires_at=int(time.time())+600,
                    actions=actions,recipients=recipients,event_types=event_types)

    def write_policy(self):
        (self.home/ac.POLICY).write_text(json.dumps(self.policy),encoding="utf-8")

    def cli(self,token,*args,home=None):
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            try:
                code=ac.main(["--home",str(home or self.home),*args],
                             stdin=io.StringIO(token+"\n"))
            except SystemExit as exc:
                code=exc.code
        return code,json.loads(output.getvalue())

    def assert_rejected(self,value):
        self.assertEqual(value[0],2)
        self.assertEqual(value[1]["result"],"REJECTED")

    def event(self,id="report",sender="W",recipient="C",corr="report1",release=None,
              kind="REPORT_READY",project="P",doc=None,requires=False):
        return dict(schema_version=2,event_id=id,project_id=project,sender=sender,
                    recipient=recipient,type=kind,task_id="T",correlation_id=corr,
                    created_at="2026-12-01T00:00:00Z",
                    document=doc or dict(repository=REPO,commit="a"*40,path="docs/task.md"),
                    release_turn=release is not None,release_correlation_id=release,requires_user=requires)

    def argv(self,e,action="send",commit="b"*40):
        result=[action,"--recipient",e["recipient"],"--event-id",e["event_id"],
                "--correlation-id",e["correlation_id"],"--repository",REPO,
                "--commit",commit,"--path","events/"+e["event_id"]+".json"]
        if e["release_turn"]:
            result.extend(["--release-correlation-id",e["release_correlation_id"]])
        return result

    def submit(self,e,token=W_TOKEN,action="send"):
        with patch("cc_requests.verified_event",return_value=e) as verify:
            result=self.cli(token,*self.argv(e,action))
        if verify.called:
            self.assertEqual(verify.call_args.kwargs["project"],"P")
            self.assertEqual(verify.call_args.kwargs["sender"],"C" if token==C_TOKEN else "W")
        return result

    def start_worker(self):
        self.q.pause(False)
        self.q.ingest(self.event("task","C","W","turn1",kind="TASK_ASSIGNED"),REPO)
        job=self.q.claim(False)
        self.assertEqual(job["event_id"],"task")
        self.q.finish(job["event_id"],job["lease"],"SENT")

    def event_state(self,id):
        with self.q.db() as c:
            row=c.execute("SELECT state FROM events WHERE id=?",(id,)).fetchone()
            return None if row is None else row[0]

    def test_same_operator_queue_and_duplicate(self):
        e=self.event()
        self.assertEqual(self.submit(e),(0,dict(result="ACCEPTED",event_id="report",queue_state="QUEUED")))
        self.assertEqual(self.submit(e)[1]["result"],"DUPLICATE")
        self.assertEqual(self.event_state("report"),"QUEUED")
        self.assertEqual(len(self.op.snapshot()[2]),1)
        self.assertFalse((self.home/"queue.sqlite3").exists())
        self.assertTrue(self.q.state()["paused"])

    def test_poll_first_duplicate_and_collision(self):
        e=self.event()
        self.q.ingest(e,REPO)
        self.assertEqual(self.submit(e)[1]["result"],"DUPLICATE")
        self.assert_rejected(self.submit(dict(e,correlation_id="changed")))
        self.assertEqual(len(self.q.state()["events"]),1)

    def test_worker_status_scope_and_no_private_fields(self):
        self.q.ingest(self.event(),REPO)
        self.q.ingest(self.event("peer","Peer","C","other"),REPO)
        self.q.ingest(self.event("foreign","W","C","foreign",project="OTHER"),REPO)
        with self.q.db() as c:
            c.execute("UPDATE events SET detail=?,lease=? WHERE id='report'",
                      ("PRIVATE_DETAIL_"+URL_W,"PRIVATE_LEASE"))
        code,s=self.cli(W_TOKEN,"status")
        self.assertEqual(code,0)
        self.assertEqual(s["project_id"],"P")
        self.assertEqual([a["agent_id"] for a in s["agents"]],["W"])
        self.assertEqual([e["event_id"] for e in s["events"]],["report"])
        self.assertEqual((s["mode"],s["readiness"]),("MANUAL_ONLY","UNKNOWN"))
        self.assertEqual(s["allowed_recipients"],["C"])
        self.assertNotIn("pause-project",s["allowed_actions"])
        self.assertNotIn("TASK_ASSIGNED",s["allowed_event_types"])
        encoded=json.dumps(s)
        for private in (URL_W,URL_C,URL_PEER,URL_X,URL_Y,"PRIVATE_DETAIL","PRIVATE_LEASE",
                        "PRIVATE_CONFIG_VALUE",W_TOKEN,sha(W_TOKEN),route_digest(URL_W),str(self.root),
                        "docs/task.md","foreign"):
            self.assertNotIn(private,encoded)
        self.assertTrue(s["global_paused"])

    def test_coordinator_status_own_project_only(self):
        self.q.ingest(self.event(),REPO)
        self.q.ingest(self.event("peer","Peer","C","peer1"),REPO)
        self.q.ingest(self.event("foreign","W","C","foreign",project="OTHER"),REPO)
        code,s=self.cli(C_TOKEN,"status")
        self.assertEqual(code,0)
        self.assertEqual({a["agent_id"] for a in s["agents"]},{"W","C","Peer"})
        self.assertEqual({e["event_id"] for e in s["events"]},{"peer","report"})
        self.assertNotIn("OTHER",json.dumps(s))

    def test_other_project_credential_not_interchangeable(self):
        code,s=self.cli(OTHER_TOKEN,"status")
        self.assertEqual((code,s["project_id"],s["agent_id"]),(0,"OTHER","W"))
        self.assert_rejected(self.cli(OTHER_TOKEN,*self.argv(self.event())))
        self.assert_rejected(self.cli(OTHER_TOKEN,"status","--project","P"))

    def test_status_bounded_and_unknown_state_redacted(self):
        for i in range(ac.PAGE_LIMIT+4):
            self.q.ingest(self.event("e"+str(i),corr="r"+str(i)),REPO)
        with self.q.db() as c:
            c.execute("UPDATE agents SET state=? WHERE project='P' AND id='W'",("PRIVATE_STATE",))
        code,s=self.cli(W_TOKEN,"status")
        self.assertEqual(code,0)
        self.assertEqual(len(s["events"]),ac.PAGE_LIMIT)
        self.assertTrue(s["events_truncated"])
        self.assertEqual(s["agents"][0]["queue_state"],"UNKNOWN")
        self.assertNotIn("PRIVATE_STATE",json.dumps(s))

    def test_missing_bad_expired_credentials(self):
        for token in ("", "bad", "A"*43, "Z"*257):
            self.assert_rejected(self.cli(token,"status"))
        self.policy["grants"][0]["expires_at"]=int(time.time())-1
        self.write_policy()
        self.assert_rejected(self.cli(W_TOKEN,"status"))

    def test_invalid_or_duplicate_policy_fail_closed(self):
        original=list(self.policy["grants"])
        self.policy["grants"].append(dict(original[0],project="OTHER"))
        self.write_policy()
        self.assert_rejected(self.cli(W_TOKEN,"status"))
        self.policy["grants"]=original
        self.policy["grants"][0]["role"]="admin"
        self.write_policy()
        self.assert_rejected(self.cli(W_TOKEN,"status"))
        (self.home/ac.POLICY).write_text('{"version":1,"version":1,"grants":[]}',encoding="utf-8")
        self.assert_rejected(self.cli(W_TOKEN,"status"))

    def test_worker_cannot_forge_role_permissions(self):
        self.policy["grants"][0]["actions"].append("pause-project")
        self.write_policy()
        self.assert_rejected(self.cli(W_TOKEN,"pause-project"))
        self.policy["grants"][0]["actions"].remove("pause-project")
        self.policy["grants"][0]["event_types"].append("TASK_ASSIGNED")
        self.write_policy()
        self.assert_rejected(self.cli(W_TOKEN,"status"))

    def test_role_pause_is_scoped_monotonic_and_idempotent(self):
        self.q.pause(False)
        self.assert_rejected(self.cli(W_TOKEN,"pause-project"))
        self.assertEqual(self.cli(C_TOKEN,"pause-project"),
                         (0,dict(result="ACCEPTED",project_id="P",project_paused=True)))
        self.assertEqual(self.cli(C_TOKEN,"pause-project")[0],0)
        s=self.q.state()
        self.assertFalse(s["paused"])
        self.assertEqual(s["paused_projects"],["P"])
        self.assert_rejected(self.cli(C_TOKEN,"resume-project"))
        self.assert_rejected(self.cli(C_TOKEN,"pause-project","--project","OTHER"))
        self.assertEqual(self.q.state()["paused_projects"],["P"])

    def test_role_without_explicit_action_denied(self):
        self.policy["grants"][1]["actions"].remove("pause-project")
        self.write_policy()
        self.assert_rejected(self.cli(C_TOKEN,"pause-project"))
        self.assertEqual(self.q.state()["paused_projects"],[])

    def test_no_operator_or_ready_sent_reconcile_controls(self):
        for action in ("register","source","unpause","pause","manual-next","claim",
                       "finish","reconcile","READY","SENT","recover","serve","promote"):
            self.assert_rejected(self.cli(C_TOKEN,action))
        self.assert_rejected(self.cli(C_TOKEN,"status","--sender","W"))
        self.assert_rejected(self.cli(W_TOKEN,"status","--token","PRIVATE_ARG"))
        self.assertTrue(self.q.state()["paused"])

    def test_wrong_recipient_is_denied_before_git_fetch(self):
        e=self.event(recipient="Peer")
        with patch("cc_requests.verified_event") as verify:
            self.assert_rejected(self.cli(W_TOKEN,*self.argv(e)))
            verify.assert_not_called()
        self.assertIsNone(self.event_state("report"))

    def test_verified_event_outside_grant_denied(self):
        for e in (self.event(kind="TASK_ASSIGNED"),
                  self.event(sender="Peer"),
                  self.event(project="OTHER"),
                  self.event(kind="RESUME_LOCAL")):
            self.assert_rejected(self.submit(e))
        self.assertIsNone(self.event_state("report"))

    def test_coordinator_can_submit_authorized_task(self):
        e=self.event("task","C","W","turn1",kind="TASK_ASSIGNED")
        self.assertEqual(self.submit(e,C_TOKEN)[0],0)
        self.assertEqual(self.event_state("task"),"QUEUED")
        self.assertIsNone(self.q.claim(False)) # global pause preserved

    def test_coordinator_cannot_submit_ungranted_event_type(self):
        e=self.event("block","C","W","b1",kind="BLOCKED")
        self.assert_rejected(self.submit(e,C_TOKEN))
        self.assertIsNone(self.event_state("block"))

    def test_mapping_changed_denies_and_never_fetches(self):
        with self.q.db() as c:
            c.execute("UPDATE agents SET url=? WHERE project='P' AND id='W'",
                      ("https://chatgpt.com/c/00000000-0000-0000-0000-000000000006",))
        with patch("cc_requests.verified_event") as verify:
            self.assert_rejected(self.cli(W_TOKEN,*self.argv(self.event())))
            verify.assert_not_called()
        self.assert_rejected(self.cli(W_TOKEN,"status"))

    def test_grant_revoked_between_fetch_and_ingest(self):
        e=self.event()
        def verify(*a,**kw):
            self.policy["grants"].pop(0)
            self.write_policy()
            return e
        with patch("cc_requests.verified_event",side_effect=verify):
            self.assert_rejected(self.cli(W_TOKEN,*self.argv(e)))
        self.assertIsNone(self.event_state("report"))

    def test_route_changed_between_fetch_and_ingest(self):
        e=self.event()
        def verify(*a,**kw):
            with self.q.db() as c:
                c.execute("UPDATE agents SET url=? WHERE project='P' AND id='W'",
                          ("https://chatgpt.com/c/00000000-0000-0000-0000-000000000006",))
            return e
        with patch("cc_requests.verified_event",side_effect=verify):
            self.assert_rejected(self.cli(W_TOKEN,*self.argv(e)))
        self.assertIsNone(self.event_state("report"))

    def test_missing_source_and_ambiguous_source(self):
        for sources in ([],[self.source,self.source]):
            self.op.config["sources"]=sources
            self.op.save()
            with patch("cc_requests.verified_event") as verify:
                self.assert_rejected(self.cli(W_TOKEN,*self.argv(self.event())))
                verify.assert_not_called()

    def test_no_initialization_recovery_or_other_database(self):
        missing=self.root/"missing"
        missing.mkdir()
        (missing/ac.POLICY).write_text(json.dumps(self.policy),encoding="utf-8")
        (missing/ac.CONFIG).write_text("{}",encoding="utf-8")
        self.assert_rejected(self.cli(W_TOKEN,"status",home=missing))
        self.assertFalse((missing/ac.DB).exists())
        self.assertFalse((missing/"queue.sqlite3").exists())
        self.q.pause(False)
        self.q.ingest(self.event("task","C","W","turn1",kind="TASK_ASSIGNED"),REPO)
        job=self.q.claim(False)
        self.assertEqual(self.cli(W_TOKEN,"status")[0],0)
        self.assertEqual(self.event_state("task"),"DISPATCHING")
        self.assertFalse(self.q.state()["paused"])
        self.q.finish(job["event_id"],job["lease"],"NOT_SENT")

    def test_resume_registration_only_own_turn_and_duplicate(self):
        self.start_worker()
        e=self.event("cp",release="turn1",kind="CHECKPOINT_READY")
        code,s=self.submit(e,action="reserve")
        self.assertEqual((code,s["result"],s["resume_state"]),(0,"ACCEPTED","PENDING_APPROVAL"))
        self.assertEqual(self.submit(e,action="reserve")[1]["result"],"DUPLICATE")
        code,s=self.cli(W_TOKEN,"resume-status","--release-correlation-id","turn1")
        self.assertEqual((code,s["resume_state"]),(0,"PENDING_APPROVAL"))
        self.assertIsNone(self.q.claim(False,available={URL_W}))
        self.assertEqual(self.event_state("cp"),"QUEUED")
        self.assert_rejected(self.cli(OTHER_TOKEN,"resume-status","--release-correlation-id","turn1"))

    def test_resume_cancel_tombstone_known_turn_only(self):
        self.start_worker()
        self.assert_rejected(self.cli(W_TOKEN,"cancel-resume","--release-correlation-id","not-a-turn",
                                      "--reason","SERVICE_LIMIT"))
        code,s=self.cli(W_TOKEN,"cancel-resume","--release-correlation-id","turn1",
                        "--reason","SERVICE_LIMIT")
        self.assertEqual((code,s["resume_state"],s["reason"]),(0,"INVALIDATED","SERVICE_LIMIT"))
        e=self.event("cp",release="turn1",kind="CHECKPOINT_READY")
        code,s=self.submit(e,action="reserve")
        self.assertEqual((code,s["result"],s["reason"]),(2,"REJECTED","SERVICE_LIMIT"))

    def test_resume_cannot_use_ungranted_recipient(self):
        self.start_worker()
        e=self.event("cp",recipient="Peer",release="turn1",kind="CHECKPOINT_READY")
        self.assert_rejected(self.submit(e,action="reserve"))
        self.assertEqual(self.event_state("task"),"DELIVERED")
        self.assertIsNone(self.event_state("cp"))

    def test_error_and_resume_result_redaction(self):
        with patch("cc_requests.verified_event",side_effect=ValueError("PRIVATE_EXCEPTION "+URL_W)):
            code,s=self.cli(W_TOKEN,*self.argv(self.event()))
        self.assertEqual(code,2)
        self.assertNotIn("PRIVATE_EXCEPTION",json.dumps(s))
        code,s=self.cli(W_TOKEN,"status","--bogus","PRIVATE_ARG")
        self.assertEqual(code,2)
        self.assertNotIn("PRIVATE_ARG",json.dumps(s))
        with patch("agent_control.inspect_resume",return_value=dict(result="FOUND",
                checkpoint_event_id=URL_W,resume_state="PRIVATE_STATE",reason="PRIVATE_REASON")):
            code,s=self.cli(W_TOKEN,"resume-status","--release-correlation-id","turn1")
        self.assertEqual(code,0)
        self.assertEqual(s,dict(result="FOUND",checkpoint_event_id=None,resume_state="UNKNOWN",reason="UNKNOWN"))

    def init_git(self):
        self.git_repo=self.root/"gitrepo"
        self.git_repo.mkdir()
        git(self.git_repo,"init","-b","main")
        git(self.git_repo,"config","user.name","Fixture")
        git(self.git_repo,"config","user.email","fixture@example.invalid")
        (self.git_repo/"docs").mkdir()
        (self.git_repo/"docs"/"task.md").write_text("Fixture",encoding="utf-8")
        git(self.git_repo,"add",".")
        git(self.git_repo,"commit","-m","document")
        doc=git(self.git_repo,"rev-parse","HEAD")
        (self.git_repo/"events").mkdir()
        checkout=Path(self.source["checkout"])
        git(self.root,"clone",str(self.git_repo),str(checkout))
        original=cc.git
        def fixture_git(path,*args):
            if args==("remote","get-url","origin"):
                return "https://github.com/"+REPO+".git"
            return original(path,*args)
        guard=patch.object(cc,"git",side_effect=fixture_git)
        guard.start()
        self.addCleanup(guard.stop)
        return dict(repository=REPO,commit=doc,path="docs/task.md")

    def publish(self,e):
        path="events/"+e["event_id"]+".json"
        (self.git_repo/path).write_text(json.dumps(e),encoding="utf-8")
        git(self.git_repo,"add",path)
        git(self.git_repo,"commit","-m",e["event_id"])
        return git(self.git_repo,"rev-parse","HEAD")

    def test_real_git_cli_then_panel_poll_dedup(self):
        doc=self.init_git()
        e=self.event(doc=doc)
        commit=self.publish(e)
        code,s=self.cli(W_TOKEN,*self.argv(e,commit=commit))
        self.assertEqual((code,s["result"]),(0,"ACCEPTED"))
        self.op.poll_all()
        self.assertEqual(self.op.poll_status["P"]["duplicates"],1)
        self.assertEqual(len(self.op.snapshot()[2]),1)
        self.assertEqual(self.event_state("report"),"QUEUED")

    def test_real_git_poll_then_cli_identity_and_immutable_reference(self):
        doc=self.init_git()
        e=self.event(doc=doc)
        commit=self.publish(e)
        self.op.poll_all()
        self.assertEqual(self.op.poll_status["P"]["accepted"],1)
        self.assertEqual(self.cli(W_TOKEN,*self.argv(e,commit=commit))[1]["result"],"DUPLICATE")
        self.assert_rejected(self.cli(W_TOKEN,*self.argv(dict(e,correlation_id="wrong"),commit=commit)))
        self.assert_rejected(self.cli(W_TOKEN,*self.argv(e,commit="f"*40)))
        changed=dict(e,correlation_id="rewritten")
        self.publish(changed)
        self.assert_rejected(self.cli(W_TOKEN,*self.argv(e,commit=commit)))
        self.assertEqual(len(self.op.snapshot()[2]),1)

    def test_real_git_forged_sender_rejected(self):
        doc=self.init_git()
        e=self.event(sender="Peer",doc=doc)
        commit=self.publish(e)
        self.assert_rejected(self.cli(W_TOKEN,*self.argv(e,commit=commit)))
        self.assertIsNone(self.event_state("report"))


    def test_source_changed_between_fetch_and_ingest(self):
        e=self.event()
        def verify(*a,**kw):
            self.op.config["sources"]=[dict(self.source,repository="Other/Repo")]
            self.op.save()
            return e
        with patch("cc_requests.verified_event",side_effect=verify):
            self.assert_rejected(self.cli(W_TOKEN,*self.argv(e)))
        self.assertIsNone(self.event_state("report"))

    def test_concurrent_scoped_submissions_use_single_queue_row(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from cc_requests import send
        e=self.event()
        grant=ac.authenticate(self.home,sha(W_TOKEN),"send")
        barrier=Barrier(4)
        def run(_):
            q=ac.ScopedQueue(self.home,sha(W_TOKEN),grant,"send")
            q.bound_sources=ac.sources_for(self.home,"P")
            barrier.wait(timeout=10)
            return send(q,q.bound_sources,project="P",sender="W",recipient="C",
                        event_id="report",correlation_id="report1",release_correlation_id=None,
                        repository=REPO,commit="b"*40,path="events/report.json")["result"]
        with patch("cc_requests.verified_event",return_value=e):
            with ThreadPoolExecutor(max_workers=4) as pool:
                results=list(pool.map(run,range(4)))
        self.assertEqual(results.count("ACCEPTED"),1)
        self.assertEqual(results.count("DUPLICATE"),3)
        self.assertEqual(len(self.op.snapshot()[2]),1)


if __name__=="__main__":
    unittest.main(verbosity=2)
