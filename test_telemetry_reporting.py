"""DEC-006: authorized telemetry via the existing CLI and SQLite transaction."""
import contextlib
import hashlib
import io
import json
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import agent_control as ac
import telemetry_reporting as tr
from cc_requests import route_digest
from context_telemetry import Telemetry
from operator_panel import Operator


W_TOKEN = "W"*43
C_TOKEN = "C"*43
X_TOKEN = "X"*43
W_URL = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
C_URL = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000002"
X_URL = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000003"
NEW_URL = "https://chatgpt.com/c/00000000-0000-0000-0000-000000000004"


class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)/"operator"
        self.op=Operator(self.home,fixture=True)
        self.op.config={"sources":[],"private":"PRIVATE_CONFIG"}
        self.op.save()
        self.q=self.op.q
        self.t=Telemetry(self.home/ac.DB)
        self.k=("P","W","G1")
        self.bindings={}
        self.register("P","W","G1",W_URL,"worker")
        self.register("P","C","GC",C_URL,"coordinator")
        self.register("OTHER","X","GX",X_URL,"worker")
        self.t.register_generation("P","W","G2",role="worker",model="model-a",
                                   mode="mode-a",work_kind="code")
        self.policy={"version":1,"grants":[
            self.grant("P","W",W_URL,W_TOKEN,"worker"),
            self.grant("P","C",C_URL,C_TOKEN,"coordinator"),
            self.grant("OTHER","X",X_URL,X_TOKEN,"worker")]}
        self.write_policy()

    def register(self,p,a,g,url,role):
        self.q.register(p,a,url)
        self.t.register_generation(p,a,g,role=role,model="model-a",mode="mode-a",work_kind="code")
        self.bindings[p,a,route_digest(url)]=g

    def grant(self,p,a,url,token,role):
        return dict(project=p,agent=a,role=role,token_sha256=hashlib.sha256(token.encode()).hexdigest(),
                    route_sha256=route_digest(url),expires_at=int(time.time())+600,
                    actions=["status",*sorted(tr.TELEMETRY_ACTIONS)],recipients=[],event_types=[])

    def write_policy(self):
        (self.home/ac.POLICY).write_text(json.dumps(self.policy),encoding="utf-8")

    def resolver(self,c,p,a,d):
        self.assertTrue(c.in_transaction)
        row=c.execute("SELECT url FROM agents WHERE project=? AND id=?",(p,a)).fetchone()
        self.assertEqual(route_digest(row["url"]),d)
        return self.bindings.get((p,a,d))

    def cli(self,*argv,token=W_TOKEN,resolver="fixture"):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                code=ac.main(["--home",str(self.home),*argv],stdin=io.StringIO(token+"\n"),
                             generation_resolver=self.resolver if resolver=="fixture" else resolver)
            except SystemExit as exc:
                code=exc.code
        return code,json.loads(out.getvalue())

    def rejected(self,result):
        self.assertEqual(result[0],2)
        self.assertEqual(result[1]["result"],"REJECTED")

    def report(self,seq=1,*metrics,**kwargs):
        args=["telemetry-report","--sequence",str(seq)]
        for m in metrics: args.extend(("--metric",m))
        return self.cli(*args,**kwargs)

    def checkpoint(self,seq=1,*metrics,reason="TIME_CHECKPOINT",assessment="UNKNOWN",**kwargs):
        args=["telemetry-checkpoint","--sequence",str(seq),"--reason",reason,"--assessment",assessment]
        for m in metrics: args.extend(("--metric",m))
        return self.cli(*args,**kwargs)

    def counts(self):
        with self.q.db() as c:
            return tuple(c.execute("SELECT COUNT(*) FROM "+name).fetchone()[0]
                         for name in ("ct_reports","ct_checkpoints","ct_counts"))

    def value(self,metric,k=None):
        return self.t.snapshot(*(k or self.k))["metrics"][metric]["sources"]["AGENT_REPORT"]["value"]

    def test_existing_grant_does_not_gain_telemetry(self):
        self.policy["grants"][0]["actions"]=["status"]
        self.write_policy()
        self.assertEqual(self.cli("status")[0],0)
        self.rejected(self.report(1,"input_chars=1:PARTIAL"))
        self.rejected(self.checkpoint())
        self.rejected(self.cli("telemetry-status"))
        self.rejected(self.cli("telemetry-history"))
        self.assertEqual(self.counts(),(0,0,0))

    def test_actions_independently_granted(self):
        self.policy["grants"][0]["actions"]=["telemetry-report"]
        self.write_policy()
        self.assertEqual(self.report(1,"input_chars=10:PARTIAL")[0],0)
        self.rejected(self.checkpoint(2))
        self.rejected(self.cli("telemetry-status"))
        self.rejected(self.cli("telemetry-history"))

    def test_report_counts_coverage_source_and_missing(self):
        code,s=self.report(1,"user_messages=0:FULL_GENERATION","input_chars=1200:PARTIAL",
                           "assistant_messages=UNKNOWN","repo_reads=3:PARTIAL","tool_calls=5:PARTIAL")
        self.assertEqual((code,s["result"],s["source"],s["quality"],s["generation_id"]),
                         (0,"ACCEPTED","AGENT_REPORT","DECLARED","G1"))
        code,s=self.cli("telemetry-status")
        self.assertEqual(code,0)
        self.assertEqual(s["last_report_sequence"],1)
        self.assertEqual(s["context_usage"],"UNKNOWN")
        self.assertEqual(s["metrics"]["user_messages"]["sources"]["AGENT_REPORT"]["value"],0)
        self.assertEqual(s["metrics"]["input_chars"]["sources"]["AGENT_REPORT"]["coverage"],"PARTIAL")
        self.assertEqual(s["metrics"]["assistant_messages"]["state"],"UNKNOWN")
        self.assertEqual(s["metrics"]["commits"]["state"],"UNKNOWN")
        self.assertEqual(s["metrics"]["github_events"]["sources"],{})
        self.assertEqual(s["metrics"]["repo_reads"]["sources"]["AGENT_REPORT"]["value"],3)
        self.assertEqual(s["metrics"]["tool_calls"]["sources"]["AGENT_REPORT"]["value"],5)

    def test_report_duplicate_conflict_out_of_order_and_restart(self):
        self.assertEqual(self.report(1,"input_chars=10:PARTIAL")[0],0)
        self.t=Telemetry(self.home/ac.DB)
        self.assertEqual(self.report(1,"input_chars=10:PARTIAL")[1]["result"],"DUPLICATE")
        self.rejected(self.report(1,"input_chars=11:PARTIAL"))
        self.assertEqual(self.report(3,"input_chars=30:PARTIAL")[0],0)
        self.rejected(self.report(2,"input_chars=20:PARTIAL"))
        self.rejected(self.report(4,"input_chars=29:PARTIAL"))
        self.assertEqual(self.counts()[0],2)
        self.assertEqual(self.value("input_chars"),30)

    def test_missing_values_do_not_retain_old_totals(self):
        self.report(1,"input_chars=10:PARTIAL")
        self.report(2,"tool_calls=2:FULL_GENERATION")
        self.assertIsNone(self.value("input_chars"))
        self.assertEqual(self.value("tool_calls"),2)
        self.report(3)
        self.assertIsNone(self.value("tool_calls"))

    def test_invalid_metrics_and_privacy_fail_closed(self):
        for arg in ("context_usage=80:FULL_GENERATION","github_events=1:PARTIAL",
                    "input_chars=-1:PARTIAL","input_chars=9007199254740992:PARTIAL",
                    "input_chars=1.5:PARTIAL","input_chars=1:UNKNOWN",
                    "input_chars=SECRET_TOKEN:PARTIAL","input_chars="+W_URL,
                    "raw_text=UNKNOWN","tool_calls=1:FULL_GENERATION:secret"):
            result=self.report(1,arg)
            self.rejected(result)
            for private in ("SECRET_TOKEN",W_URL,"secret"):
                self.assertNotIn(private,json.dumps(result))
        self.rejected(self.report(1,"input_chars=1:PARTIAL","input_chars=2:PARTIAL"))
        self.rejected(self.report(-1))
        self.assertEqual(self.counts(),(0,0,0))

    def test_agent_cannot_forge_source_assessor_generation_or_project(self):
        for flag,value in (("--source","CC_DISPATCHER"),("--assessor","OPERATOR"),
                           ("--generation","G2"),("--project","OTHER"),("--agent","C"),
                           ("--checkpoint-id","PRIVATE_TOKEN"),("--github-event","forged")):
            self.rejected(self.cli("telemetry-checkpoint","--sequence","1",
                                   "--reason","TIME_CHECKPOINT",flag,value))
        self.rejected(self.cli("telemetry-report","--sequence","1","--source","LOCAL_INSTRUMENTATION"))
        self.rejected(self.cli("telemetry-status","--generation","G2"))
        self.assertEqual(self.counts(),(0,0,0))

    def test_worker_read_scope_and_coordinator_same_project_read(self):
        self.report(1,"input_chars=10:PARTIAL")
        self.report(1,"input_chars=22:PARTIAL",token=C_TOKEN)
        self.report(1,"input_chars=33:PARTIAL",token=X_TOKEN)
        self.rejected(self.cli("telemetry-status","--agent","C"))
        self.rejected(self.cli("telemetry-history","--agent","C"))
        code,s=self.cli("telemetry-status","--agent","W",token=C_TOKEN)
        self.assertEqual((code,s["project_id"],s["agent_id"],s["generation_id"]),(0,"P","W","G1"))
        self.assertEqual(s["metrics"]["input_chars"]["sources"]["AGENT_REPORT"]["value"],10)
        self.rejected(self.cli("telemetry-status","--agent","X",token=C_TOKEN))
        self.rejected(self.cli("telemetry-report","--agent","W","--sequence","2",token=C_TOKEN))
        self.assertEqual(self.value("input_chars"),10)

    def test_coordinator_checkpoint_still_self_assessment(self):
        code,s=self.checkpoint(1,"input_chars=10:PARTIAL",reason="CONTEXT_RISK",
                               assessment="CONTEXT_RISK_CONFIRMED",token=C_TOKEN)
        self.assertEqual(code,0)
        code,h=self.cli("telemetry-history",token=C_TOKEN)
        self.assertEqual(h["items"][0]["assessor"],"AGENT")
        self.assertEqual(h["items"][0]["assessment"],"CONTEXT_RISK_CONFIRMED")
        self.assertEqual(h["agent_id"],"C")

    def test_checkpoint_atomic_report_and_duplicate(self):
        before=self.q.state()
        code,s=self.checkpoint(1,"input_chars=100:PARTIAL")
        self.assertEqual((code,s["result"]),(0,"ACCEPTED"))
        self.assertTrue(s["checkpoint_id"].startswith("ct-"))
        self.assertEqual(self.checkpoint(1,"input_chars=100:PARTIAL")[1]["result"],"DUPLICATE")
        self.assertEqual(self.counts()[:2],(1,1))
        self.assertEqual(self.q.state(),before)
        self.assertFalse((self.home/"queue.sqlite3").exists())
        code,h=self.cli("telemetry-history")
        self.assertEqual((code,len(h["items"])),(0,1))
        self.assertEqual(h["items"][0]["assessor"],"AGENT")
        self.assertEqual(h["items"][0]["metrics"]["input_chars"]["sources"]["AGENT_REPORT"]["value"],100)
        self.assertEqual(h["items"][0]["metrics"]["checkpoints"]["sources"]["LOCAL_INSTRUMENTATION"]["value"],1)

    def test_checkpoint_label_conflict_rolls_back(self):
        self.rejected(self.checkpoint(1,"input_chars=100:PARTIAL",reason="TIME_CHECKPOINT",
                                      assessment="CONTEXT_RISK_CONFIRMED"))
        self.assertEqual(self.counts(),(0,0,0))
        self.assertEqual(self.checkpoint(1,"input_chars=100:PARTIAL")[0],0)
        self.rejected(self.checkpoint(1,"input_chars=100:PARTIAL",reason="TASK_COMPLETE"))
        self.assertEqual(self.counts()[:2],(1,1))

    def test_checkpoint_same_report_and_stale_creation(self):
        self.report(1,"input_chars=100:PARTIAL")
        self.assertEqual(self.checkpoint(1,"input_chars=100:PARTIAL")[1]["result"],"ACCEPTED")
        self.report(2,"input_chars=200:PARTIAL")
        self.report(3,"input_chars=300:PARTIAL")
        self.rejected(self.checkpoint(2,"input_chars=200:PARTIAL"))
        self.assertEqual(self.checkpoint(1,"input_chars=100:PARTIAL")[1]["result"],"DUPLICATE")
        h=self.cli("telemetry-history")[1]
        self.assertEqual(len(h["items"]),1)
        self.assertEqual(h["items"][0]["metrics"]["input_chars"]["sources"]["AGENT_REPORT"]["value"],100)

    def test_unknown_counts_checkpoint_valid(self):
        self.assertEqual(self.checkpoint(1)[0],0)
        h=self.cli("telemetry-history")[1]["items"][0]
        self.assertEqual(h["metrics"]["assistant_messages"]["state"],"UNKNOWN")
        self.assertEqual(h["assessment"],"UNKNOWN")

    def test_history_pagination_and_coordinator_scope(self):
        for i in range(1,5): self.assertEqual(self.checkpoint(i,"tool_calls="+str(i)+":PARTIAL")[0],0)
        self.checkpoint(1,token=C_TOKEN)
        self.checkpoint(1,token=X_TOKEN)
        first=self.cli("telemetry-history","--agent","W","--limit","2",token=C_TOKEN)[1]
        second=self.cli("telemetry-history","--agent","W","--limit","2","--before",str(first["next_before"]),token=C_TOKEN)[1]
        self.assertEqual(len(first["items"]+second["items"]),4)
        self.assertIsNone(second["next_before"])
        self.assertTrue(all(x["assessor"]=="AGENT" for x in first["items"]+second["items"]))
        self.rejected(self.cli("telemetry-history","--limit","51"))
        self.rejected(self.cli("telemetry-history","--before","-1"))

    def test_unknown_default_or_unregistered_generation_denied(self):
        with patch("telemetry_reporting.default_resolver",side_effect=ValueError("private "+W_URL)):
            self.rejected(self.report(1,resolver=None))
        for value in (None,"UNKNOWN","missing",W_URL):
            self.rejected(self.report(1,resolver=lambda *a:value))
        self.assertEqual(self.counts(),(0,0,0))

    def test_missing_telemetry_schema_does_not_initialize(self):
        with self.q.db() as c:
            c.execute("DROP TABLE ct_generations")
        self.rejected(self.report(1))
        with self.q.db() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE name='ct_generations'").fetchone())

    def test_stale_route_credential_and_new_generation_isolation(self):
        self.report(1,"input_chars=12:PARTIAL")
        self.checkpoint(1,"input_chars=12:PARTIAL")
        with self.q.db() as c:
            c.execute("UPDATE agents SET url=? WHERE project='P' AND id='W'",(NEW_URL,))
        self.bindings["P","W",route_digest(NEW_URL)]="G2"
        self.rejected(self.report(2,"input_chars=20:PARTIAL"))
        self.rejected(self.cli("telemetry-status"))
        self.policy["grants"][0]=self.grant("P","W",NEW_URL,"N"*43,"worker")
        self.write_policy()
        self.rejected(self.report(2,"input_chars=20:PARTIAL"))
        code,s=self.report(1,"input_chars=2:PARTIAL",token="N"*43)
        self.assertEqual((code,s["generation_id"]),(0,"G2"))
        self.assertEqual(self.value("input_chars"),12)
        self.assertEqual(self.value("input_chars",("P","W","G2")),2)
        self.assertEqual(self.cli("telemetry-history",token="N"*43)[1]["items"],[])
        self.assertEqual(len(self.t.history(*self.k)["items"]),1)

    def test_changed_generation_at_revalidation_rolls_back_both(self):
        seen=0
        def changing(c,p,a,d):
            nonlocal seen
            seen+=1
            return "G1" if seen==1 else "G2"
        self.rejected(self.checkpoint(1,"input_chars=1:PARTIAL",resolver=changing))
        self.assertEqual(self.counts(),(0,0,0))

    def test_revocation_at_revalidation_rolls_back_both(self):
        original=tr.TransactionTelemetry.checkpoint
        def revoke(t,*args,**kwargs):
            result=original(t,*args,**kwargs)
            self.policy["grants"].pop(0)
            self.write_policy()
            return result
        with patch.object(tr.TransactionTelemetry,"checkpoint",revoke):
            self.rejected(self.checkpoint(1,"input_chars=1:PARTIAL"))
        self.assertEqual(self.counts(),(0,0,0))

    def test_target_generation_changes_during_coordinator_read(self):
        calls=0
        def resolver(c,p,a,d):
            nonlocal calls
            if a=="W":
                calls+=1
                return "G1" if calls==1 else "G2"
            return self.resolver(c,p,a,d)
        self.rejected(self.cli("telemetry-status","--agent","W",token=C_TOKEN,resolver=resolver))

    def test_invalid_actor_role_fails_closed(self):
        with self.q.db() as c:
            c.execute("UPDATE ct_generations SET role='coordinator' WHERE project='P' AND agent='W'")
        self.rejected(self.report(1))
        self.assertEqual(self.counts(),(0,0,0))

    def test_expired_or_invalid_token_denied(self):
        self.rejected(self.report(1,token="bad"))
        self.policy["grants"][0]["expires_at"]=int(time.time())-1
        self.write_policy()
        self.rejected(self.report(1))
        self.assertEqual(self.counts(),(0,0,0))

    def test_concurrent_atomic_checkpoint_dedup(self):
        # Direct authenticated operation to avoid concurrent stdout redirection.
        grant=self.policy["grants"][0]
        def run(_):
            q=ac.ScopedQueue(self.home,grant["token_sha256"],grant,"telemetry-checkpoint")
            return tr.execute_telemetry(q,"telemetry-checkpoint",
                dict(sequence=1,metric=["input_chars=10:PARTIAL"],reason="TIME_CHECKPOINT",assessment="UNKNOWN"),
                resolver=self.resolver)["result"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            result=list(pool.map(run,range(4)))
        self.assertEqual(result.count("ACCEPTED"),1)
        self.assertEqual(result.count("DUPLICATE"),3)
        self.assertEqual(self.counts()[:2],(1,1))

    def test_output_whitelist_and_source_separation(self):
        self.t.record_delivery(*self.k,"event1",outcome="SENT",verified=True,char_count=50)
        self.report(1,"dispatcher_messages=4:PARTIAL")
        self.checkpoint(1,"dispatcher_messages=4:PARTIAL")
        with self.q.db() as c:
            c.execute("UPDATE ct_generations SET model=? WHERE project='P' AND agent='W'",(W_URL,))
            c.execute("UPDATE ct_checkpoints SET github_repo=?,github_commit=?,github_event=?",
                      ("PRIVATE_REPO",W_URL,"PRIVATE_EVENT"))
        s=self.cli("telemetry-status")[1]
        h=self.cli("telemetry-history")[1]
        sources=s["metrics"]["dispatcher_messages"]["sources"]
        self.assertEqual(sources["CC_DISPATCHER"]["value"],1)
        self.assertEqual(sources["AGENT_REPORT"]["value"],4)
        self.assertIsNone(s["model"])
        for private in (W_URL,C_URL,X_URL,"PRIVATE_CONFIG","PRIVATE_REPO","PRIVATE_EVENT",W_TOKEN,
                        route_digest(W_URL),str(self.home)):
            self.assertNotIn(private,json.dumps([s,h]))
        self.assertEqual(s["context_usage"],"UNKNOWN")

    def test_no_routing_or_handoff_effect(self):
        before=self.q.state()
        self.assertEqual(self.checkpoint(1,reason="CONTEXT_RISK",assessment="CONTEXT_RISK_CONFIRMED")[0],0)
        self.assertEqual(self.q.state(),before)
        self.rejected(self.cli("handoff"))
        self.rejected(self.cli("READY"))


if __name__=="__main__":
    unittest.main(verbosity=2)
