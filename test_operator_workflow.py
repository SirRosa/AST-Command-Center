"""DEC-010 Windows-only operator helper fixtures; no browser, network or real chats."""
import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import agent_control as ac
import agent_session as agent
import command_center as cc
import operator_workflow as ow
from cc_requests import route_digest
from operator_panel import Operator

REPO = "Fixture/OperatorWorkflow"
C = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
W = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000002"
X = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000003"
Y = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000004"


@unittest.skipUnless(os.name == "nt", "Windows ACL fixture")
class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "operator"
        self.op = Operator(self.home, fixture=True)
        self.q = self.op.q
        for p,a,u in (("P","C",C),("P","W",W),("OTHER","C",X),("OTHER","W",Y)):
            self.q.register(p,a,u)
        self.checkout = self.root / "source"
        self.checkout.mkdir()
        self.op.config = {"sources":[dict(project="P", repository=REPO, branch="main",
                           event_directory="events/p", checkout=str(self.checkout)),
                           dict(project="OTHER", repository=REPO, branch="main",
                           event_directory="events/other", checkout=str(self.checkout))],
                          "voice_files":{}}
        self.op.save()
        self.plan = dict(session="S1", ttl_minutes=60, grants=[
            dict(project="P",agent="C",role="coordinator",actions=["status","send"],
                 recipients=["W"],event_types=["TASK_ASSIGNED","TURN_RELEASED"]),
            dict(project="P",agent="W",role="worker",actions=["status","send"],
                 recipients=["C"],event_types=["REPORT_READY","TURN_RELEASED"]),
        ])

    def provision(self, plan=None):
        return ow.provision(self.home, plan or self.plan, approved=True)

    def cli(self, who, *args, session="S1", project="P"):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                code=agent.main(["--home",str(self.home),"--session",session,
                                 "--project",project,"--agent",who,*args])
            except SystemExit as exc:
                code=exc.code
        result=json.loads(out.getvalue())
        # Do not publish private output even on assertion failure.
        self.assertTrue(all(v not in out.getvalue() for v in (C,W,X,Y,str(self.root),
                        "token_sha256","route_sha256","scope_digest","grant_digest",
                        "credential_path",'"lease":')))
        return code,result

    def rejected(self, result):
        self.assertEqual(result[0],2)
        self.assertEqual(result[1]["result"],"REJECTED")

    def other_grant(self):
        return dict(project="OTHER",agent="C",role="coordinator",
                    actions=["status"],recipients=[],event_types=[],
                    expires_at=int(time.time())+600,
                    token_sha256=hashlib.sha256(("X"*43).encode()).hexdigest(),
                    route_sha256=route_digest(X))

    def publish(self,path,body):
        f=self.repo/path
        f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text(body if isinstance(body,str) else json.dumps(body),encoding="utf-8")
        cc.git(self.repo,"add",path)
        cc.git(self.repo,"commit","-m","fixture "+path)
        return cc.git(self.repo,"rev-parse","HEAD")

    def git_fixture(self):
        self.repo=self.root/"remote"
        self.repo.mkdir()
        cc.git(self.repo,"init","-b","main")
        cc.git(self.repo,"config","user.email","fixture@example.invalid")
        cc.git(self.repo,"config","user.name","Fixture")
        self.doc=self.publish("docs/task.md","Synthetic operator workflow")
        self.checkout.rmdir()
        cc.git(self.root,"clone",str(self.repo),str(self.checkout))
        original=cc.git
        def local_git(path,*args):
            if args==("remote","get-url","origin"):
                self.assertEqual(Path(path),self.checkout)
                self.assertEqual(Path(original(path,*args)).resolve(),self.repo.resolve())
                return "https://github.com/"+REPO+".git"
            return original(path,*args)
        mocked=patch.object(cc,"git",side_effect=local_git)
        mocked.start()
        self.addCleanup(mocked.stop)

    def event(self,eid,sender,recipient,correlation,kind,release=None):
        e=dict(schema_version=2,event_id=eid,project_id="P",sender=sender,recipient=recipient,
               type=kind,task_id="T",correlation_id=correlation,created_at="2026-12-01T00:00:00Z",
               document=dict(repository=REPO,commit=self.doc,path="docs/task.md"),
               release_turn=release is not None,release_correlation_id=release,requires_user=False)
        return self.publish("events/p/"+eid+".json",e)

    def send(self,sender,recipient,eid,corr,commit,release=None):
        args=["send","--recipient",recipient,"--event-id",eid,"--correlation-id",corr,"--commit",commit]
        if release is not None:args.extend(["--release-correlation-id",release])
        return self.cli(sender,*args)

    def test_batch_setup_acl_status_audit_revoke_preserves_unrelated(self):
        old=self.other_grant()
        ow.write_json(self.home/ac.POLICY,{"version":1,"grants":[old]})
        before=self.q.state()
        result=self.provision()
        self.assertEqual(result["result"],"PROVISIONED")
        self.assertEqual(len(result["actors"]),2)
        self.assertEqual(before,self.q.state())
        root,data=ow.manifest(self.home,"S1")
        paths=[ow.credential_path(root,"P",a) for a in ("C","W")]
        ow.windows_acl([root,root/"session.json",*paths])
        for a in ("C","W"):
            code,s=self.cli(a,"status")
            self.assertEqual(code,0)
            self.assertEqual(s["agent_id"],a)
            self.assertEqual(s["mode"],"MANUAL_ONLY")
            self.assertEqual(s["readiness"],"UNKNOWN")
        self.assertEqual([x["state"] for x in ow.audit(self.home,"S1")["actors"]],
                         ["ACTIVE_POLICY","ACTIVE_POLICY"])
        self.assertEqual(ow.revoke(self.home,"S1",approved=True)["removed_grants"],2)
        self.assertEqual(ow.policy(self.home)["grants"],[old])
        self.assertFalse(any(p.exists() for p in paths))
        self.rejected(self.cli("C","status"))
        self.assertEqual([x["state"] for x in ow.audit(self.home,"S1")["actors"]],
                         ["REVOKED","REVOKED"])
        self.assertEqual(ow.revoke(self.home,"S1",approved=True)["removed_grants"],0)
        self.assertEqual(before,self.q.state())

    def test_routine_task_report_release_same_session_and_panel(self):
        self.git_fixture()
        self.provision()
        task=self.event("task","C","W","turn1","TASK_ASSIGNED")
        self.assertEqual(self.send("C","W","task","turn1",task)[1]["result"],"ACCEPTED")
        self.assertEqual(self.send("C","W","task","turn1",task)[1]["result"],"DUPLICATE")
        self.assertEqual(self.q.state()["events"][0]["state"],"QUEUED")
        self.op.action(dict(action="pause",value="0"))
        self.op.fixture=False
        self.op.action(dict(action="claim",event="task",ready="yes"))
        with self.q.db() as c:
            lease=c.execute("SELECT lease FROM events WHERE id='task'").fetchone()[0]
        self.op.action(dict(action="finish",event="task",lease=lease,outcome="SENT",checked="yes"))
        report=self.event("report","W","C","report1","REPORT_READY","turn1")
        self.assertEqual(self.send("W","C","report","report1",report,"turn1")[1]["result"],"ACCEPTED")
        self.assertEqual(self.cli("W","status")[1]["agents"][0]["queue_state"],"IDLE")
        self.op.action(dict(action="claim",event="report",ready="yes"))
        with self.q.db() as c:
            lease=c.execute("SELECT lease FROM events WHERE id='report'").fetchone()[0]
        self.op.action(dict(action="finish",event="report",lease=lease,outcome="SENT",checked="yes"))
        release=self.event("release","C","W","release1","TURN_RELEASED","report1")
        self.assertEqual(self.send("C","W","release","release1",release,"report1")[1]["queue_state"],"RECORDED")
        with self.q.db() as c:
            self.assertEqual([tuple(r) for r in c.execute("SELECT id,state FROM events ORDER BY seq")],
                             [("task","DELIVERED"),("report","DELIVERED"),("release","RECORDED")])
            self.assertEqual([tuple(r) for r in c.execute("SELECT id,state FROM agents WHERE project='P' ORDER BY id")],
                             [("C","IDLE"),("W","IDLE")])
        self.assertFalse((self.home/"queue.sqlite3").exists())
        self.q.pause(True)
        ow.revoke(self.home,"S1",approved=True)

    def test_require_approval_pause_and_existing_home(self):
        with self.assertRaises(ValueError):ow.provision(self.home,self.plan)
        self.q.pause(False)
        with self.assertRaises(ValueError):self.provision()
        self.assertFalse(ow.session_dir(self.home,"S1").exists())
        self.assertFalse((self.home/ac.POLICY).exists())
        with self.assertRaises(OSError):ow.provision(self.root/"missing",self.plan,approved=True)
        self.assertFalse((self.root/"missing").exists())

    def test_invalid_plan_no_partial_grants(self):
        for changes in (dict(ttl_minutes=0),dict(ttl_minutes=ow.MAX_MINUTES+1),
                        dict(ttl_minutes=True),dict(session="../outside")):
            plan=dict(self.plan,**changes)
            with self.assertRaises(ValueError):self.provision(plan)
        for key,value in (("role","admin"),("actions",["claim"]),("recipients",["C"]),
                          ("event_types",["UNKNOWN"]),("project","missing")):
            plan=copy.deepcopy(self.plan)
            plan["grants"][0][key]=value
            with self.assertRaises(ValueError):self.provision(plan)
        plan=copy.deepcopy(self.plan)
        plan["grants"].append(plan["grants"][0])
        with self.assertRaises(ValueError):self.provision(plan)
        plan=copy.deepcopy(self.plan);plan["grants"][1]["event_types"]=["TASK_ASSIGNED"]
        with self.assertRaises(ValueError):self.provision(plan)
        self.assertFalse(ow.session_dir(self.home,"S1").exists())
        self.assertFalse((self.home/ac.POLICY).exists())

    def test_duplicate_actor_or_session_no_implicit_renewal(self):
        self.provision()
        old=ow.policy(self.home)
        with self.assertRaises(ValueError):self.provision()
        with self.assertRaises(ValueError):self.provision(dict(self.plan,session="S2"))
        self.assertEqual(ow.policy(self.home),old)
        self.assertFalse(ow.session_dir(self.home,"S2").exists())
        self.q.pause(False)
        with self.assertRaises(ValueError):ow.revoke(self.home,"S1",approved=True)
        self.assertEqual(ow.policy(self.home),old)
        self.q.pause(True)
        ow.revoke(self.home,"S1",approved=True)
        with self.assertRaises(ValueError):self.provision()
        self.assertEqual(ow.policy(self.home)["grants"],[])

    def test_expiry_no_renewal_and_operator_cleanup(self):
        self.provision()
        expiry=ow.audit(self.home,"S1")["expires_at"]
        with patch("time.time",return_value=expiry):
            self.rejected(self.cli("W","status"))
            self.assertEqual([x["state"] for x in ow.audit(self.home,"S1")["actors"]],
                             ["EXPIRED","EXPIRED"])
            with self.assertRaises(ValueError):self.provision(dict(self.plan,session="S2"))
            self.assertEqual(ow.revoke(self.home,"S1",approved=True)["removed_grants"],2)

    def test_actor_project_action_and_recipient_scope(self):
        self.provision()
        self.rejected(self.cli("C","status",project="OTHER"))
        self.rejected(self.cli("Other","status"))
        self.rejected(self.cli("C","status",session="missing"))
        self.rejected(self.cli("W","pause-project"))
        self.rejected(self.cli("W","send","--recipient","W","--event-id","e",
                              "--correlation-id","corr","--commit","a"*40))
        self.rejected(self.cli("C","send","--recipient","W","--event-id","../x",
                              "--correlation-id","corr","--commit","a"*40))
        self.rejected(self.cli("C","send","--recipient","W","--event-id","e",
                              "--correlation-id","corr","--commit","x"))
        self.assertEqual(self.q.state()["events"],[])
        ow.revoke(self.home,"S1",approved=True)

    def test_wrong_credential_never_impersonates_other_actor(self):
        self.provision()
        root,_=ow.manifest(self.home,"S1")
        a=ow.credential_path(root,"P","C")
        w=ow.credential_path(root,"P","W")
        # Synthetic local secrets only. Do not output or assert token values.
        a.write_bytes(w.read_bytes())
        self.rejected(self.cli("C","status"))
        self.assertEqual(self.cli("W","status")[1]["agent_id"],"W")
        ow.revoke(self.home,"S1",approved=True)

    def test_source_and_recipient_route_change_denied(self):
        self.provision()
        self.op.config["sources"][0]["event_directory"]="new-events"
        self.op.save()
        self.rejected(self.cli("W","status"))
        self.op.config["sources"][0]["event_directory"]="events/p"
        self.op.save()
        with self.q.db() as c:
            c.execute("UPDATE agents SET url=? WHERE project='P' AND id='W'",
                      ("https://chatgpt.com/c/00000000-0000-0000-0000-000000000009",))
        self.rejected(self.cli("C","status"))
        self.rejected(self.cli("W","status"))
        ow.revoke(self.home,"S1",approved=True)

    def test_managed_marker_denied_even_if_incomplete_and_after_setup(self):
        with self.q.db() as c:
            c.execute("INSERT INTO settings VALUES('ingress-managed:P','FIXTURE_ADMISSION_ONLY')")
        with self.assertRaises(ValueError):self.provision()
        self.assertFalse(ow.session_dir(self.home,"S1").exists())
        with self.q.db() as c:
            c.execute("DELETE FROM settings WHERE key='ingress-managed:P'")
        self.provision()
        with self.q.db() as c:
            c.execute("INSERT INTO settings VALUES('ingress-managed:P','FIXTURE_ADMISSION_ONLY')")
        self.rejected(self.cli("C","status"))
        self.rejected(self.cli("W","status"))
        self.assertEqual(ow.revoke(self.home,"S1",approved=True)["removed_grants"],2)

    def test_modified_grant_fails_closed_and_preserves_policy(self):
        self.provision()
        old=ow.policy(self.home)
        altered=copy.deepcopy(old)
        altered["grants"][0]["expires_at"]+=1
        ow.write_json(self.home/ac.POLICY,altered)
        self.rejected(self.cli("C","status"))
        with self.assertRaises(ValueError):ow.revoke(self.home,"S1",approved=True)
        self.assertEqual(ow.policy(self.home),altered)
        ow.write_json(self.home/ac.POLICY,old)
        ow.revoke(self.home,"S1",approved=True)

    def test_acl_failure_before_publication_removes_own_files(self):
        old=self.other_grant()
        ow.write_json(self.home/ac.POLICY,{"version":1,"grants":[old]})
        actual=ow.windows_acl
        def fail_final(paths,*,create=False):
            if create:return actual(paths,create=True)
            raise ValueError("fixture ACL failure")
        with patch.object(ow,"windows_acl",side_effect=fail_final):
            with self.assertRaises(ValueError):self.provision()
        self.assertEqual(ow.policy(self.home)["grants"],[old])
        self.assertFalse(ow.session_dir(self.home,"S1").exists())

    def test_operator_cli_redacted_and_status_only(self):
        plan=dict(session="S1",ttl_minutes=15,grants=[dict(project="P",agent="W",role="worker",
                   actions=["status"],recipients=[],event_types=[])])
        path=self.root/"plan.json"
        path.write_text(json.dumps(plan),encoding="utf-8")
        def op(*args):
            out=io.StringIO()
            with contextlib.redirect_stdout(out):
                try:code=ow.main(["--home",str(self.home),*args])
                except SystemExit as exc:code=exc.code
            return code,json.loads(out.getvalue())
        self.rejected(op("provision","--plan",str(path)))
        self.assertEqual(op("provision","--plan",str(path),"--approve")[1]["result"],"PROVISIONED")
        self.assertEqual(self.cli("W","status")[0],0)
        self.rejected(self.send("W","C","e","corr","a"*40))
        self.rejected(op("revoke","--session","S1"))
        self.assertEqual(op("audit","--session","S1")[1]["result"],"FOUND")
        self.assertEqual(op("revoke","--session","S1","--approve")[1]["result"],"REVOKED")

    def test_oversized_policy_rejected_without_overwrite(self):
        path=self.home/ac.POLICY
        old={"version":1,"grants":[self.other_grant()]}
        ow.write_json(path,old)
        with self.assertRaises(ValueError):
            ow.write_json(path,{"version":1,"grants":["x"*262144]})
        self.assertEqual(ow.policy(self.home),old)

    def test_acl_broadening_denied_before_credential_use(self):
        import subprocess
        self.provision()
        root,_=ow.manifest(self.home,"S1")
        cred=ow.credential_path(root,"P","W")
        p=subprocess.run(["icacls.exe",str(cred),"/grant","*S-1-1-0:R"],
                         capture_output=True,timeout=30)
        self.assertEqual(p.returncode,0)
        self.rejected(self.cli("W","status"))
        self.assertEqual(ow.audit(self.home,"S1")["actors"][1]["state"],"CONFLICT_OR_SCOPE_UNAVAILABLE")
        ow.revoke(self.home,"S1",approved=True)


if __name__=="__main__":
    unittest.main()
