"""DEC-005 synthetic telemetry fixtures. No actual conversation or host data."""
import json
import sqlite3
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import command_center as cc
from context_telemetry import Telemetry, METRICS, CAL_METRICS, MAX_COUNT

REPO = "Fixture/Telemetry"
SOURCE = "OPERATOR_REPORT"


def git(path,*args):
    return subprocess.check_output(["git","-C",str(path),*args],stderr=subprocess.DEVNULL,text=True).strip()


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.path=self.root/"telemetry.sqlite3"
        self.t=Telemetry(self.path)
        self.k=("P","W","G1")
        self.reg(*self.k)

    def reg(self,p,a,g,**changes):
        options=dict(role="worker",model="model-a",mode="mode-a",work_kind="code")
        options.update(changes)
        return self.t.register_generation(p,a,g,**options)

    def value(self,metric,source,k=None):
        return self.t.snapshot(*(k or self.k))["metrics"][metric]["sources"][source]["value"]

    def metrics(self,n,coverage="FULL_GENERATION"):
        return {m:{"value":n*(i+1),"coverage":coverage} for i,m in enumerate(CAL_METRICS)}

    def report(self,n,k=None,source=SOURCE,sequence=1,coverage="FULL_GENERATION"):
        return self.t.report(*(k or self.k),source=source,sequence=sequence,metrics=self.metrics(n,coverage))

    def sample(self,g,n,reason,assessment,*,agent="W",project="P",source=SOURCE,**meta):
        k=(project,agent,g)
        self.reg(*k,**meta)
        self.report(n,k,source)
        self.t.checkpoint(*k,"cp-"+agent+"-"+g,reason=reason,assessment=assessment,assessor="CONDUCTOR")
        return k

    def cohorts(self,count=3,risk_start=100,normal_start=10):
        for i in range(count):
            self.sample("R"+str(i),risk_start+i,"CONTEXT_RISK","CONTEXT_RISK_CONFIRMED")
            self.sample("N"+str(i),normal_start+i,"IN_PROGRESS","NORMAL_OBSERVED")

    def calibrate(self):
        return self.t.calibrate(*self.k,source=SOURCE)

    def test_unknown_not_zero_and_explicit_zero(self):
        s=self.t.snapshot(*self.k)
        self.assertEqual(set(s["metrics"]),set(METRICS))
        self.assertTrue(all(v=={"state":"UNKNOWN","sources":{}} for v in s["metrics"].values()))
        self.assertEqual(s["context_usage"],"UNKNOWN")
        self.t.report(*self.k,source="AGENT_REPORT",sequence=1,metrics={
            "user_messages":{"value":0,"coverage":"FULL_GENERATION"},
            "assistant_messages":{"value":None,"coverage":"UNKNOWN"}})
        s=self.t.snapshot(*self.k)["metrics"]
        self.assertEqual(s["user_messages"]["state"],"AVAILABLE")
        self.assertEqual(s["user_messages"]["sources"]["AGENT_REPORT"]["value"],0)
        self.assertEqual(s["assistant_messages"]["state"],"UNKNOWN")

    def test_generations_and_projects_isolated(self):
        for k in (("P","W","G2"),("P","C","G1"),("OTHER","W","G1")):
            self.reg(*k)
        self.report(5)
        for k in (("P","W","G2"),("P","C","G1"),("OTHER","W","G1")):
            self.assertEqual(self.t.snapshot(*k)["metrics"]["input_chars"]["state"],"UNKNOWN")
        self.assertFalse(self.reg(*self.k))
        with self.assertRaises(ValueError): self.reg(*self.k,model="changed")
        with self.assertRaises(ValueError): self.t.snapshot("P","W","missing")

    def test_sources_separate_not_added(self):
        self.report(10,source="AGENT_REPORT")
        self.report(20,source=SOURCE)
        self.t.record_delivery(*self.k,"e1",outcome="SENT",verified=True,char_count=50)
        self.t.report(*self.k,source="AGENT_REPORT",sequence=2,metrics={
            "dispatcher_messages":{"value":4,"coverage":"FULL_GENERATION"}})
        m=self.t.snapshot(*self.k)["metrics"]["dispatcher_messages"]["sources"]
        self.assertEqual(m["CC_DISPATCHER"]["value"],1)
        self.assertEqual(m["AGENT_REPORT"]["value"],4)
        self.assertEqual(m["CC_DISPATCHER"]["coverage"],"PARTIAL")
        self.assertEqual(m["AGENT_REPORT"]["quality"],"DECLARED")
        self.assertEqual(self.t.snapshot(*self.k)["metrics"]["input_chars"]["sources"],{
            SOURCE:dict(value=20,coverage="FULL_GENERATION",quality="OPERATOR_SUPPLIED")})

    def test_delivery_only_verified_sent_and_known_length(self):
        self.assertFalse(self.t.record_delivery(*self.k,"e",outcome="UNCERTAIN",verified=False))
        self.assertFalse(self.t.record_delivery(*self.k,"e",outcome="SENT",verified=False))
        self.assertFalse(self.t.record_delivery(*self.k,"e",outcome="NOT_SENT",verified=True))
        self.assertEqual(self.t.snapshot(*self.k)["metrics"]["dispatcher_messages"]["state"],"UNKNOWN")
        self.assertTrue(self.t.record_delivery(*self.k,"e",outcome="SENT",verified=True))
        self.assertEqual(self.value("dispatcher_messages","CC_DISPATCHER"),1)
        self.assertEqual(self.t.snapshot(*self.k)["metrics"]["dispatcher_chars"]["state"],"UNKNOWN")
        self.assertTrue(self.t.record_delivery(*self.k,"e2",outcome="SENT",verified=True,char_count=12))
        self.assertEqual(self.value("dispatcher_chars","CC_DISPATCHER"),12)
        self.assertEqual(self.t.snapshot(*self.k)["metrics"]["dispatcher_chars"]["sources"]["CC_DISPATCHER"]["coverage"],"PARTIAL")
        self.assertEqual(self.t.snapshot(*self.k)["metrics"]["assistant_messages"]["state"],"UNKNOWN")

    def test_receipt_dedup_restart_and_reattribution(self):
        self.t.record_delivery(*self.k,"e",outcome="SENT",verified=True,char_count=12)
        self.t=Telemetry(self.path)
        self.assertFalse(self.t.record_delivery(*self.k,"e",outcome="SENT",verified=True,char_count=12))
        with self.assertRaises(ValueError):
            self.t.record_delivery(*self.k,"e",outcome="SENT",verified=True,char_count=13)
        self.reg("P","W","G2")
        with self.assertRaises(ValueError):
            self.t.record_delivery("P","W","G2","e",outcome="SENT",verified=True,char_count=12)
        self.assertEqual(self.value("dispatcher_messages","CC_DISPATCHER"),1)

    def test_concurrent_receipts(self):
        def run(_):
            return self.t.record_operation(*self.k,"op",kind="REPO_READ",elapsed_ms=20)
        with ThreadPoolExecutor(max_workers=8) as pool:
            result=list(pool.map(run,range(8)))
        self.assertEqual(result.count(True),1)
        self.assertEqual(self.value("repo_reads","LOCAL_INSTRUMENTATION"),1)
        self.assertEqual(self.value("tool_calls","LOCAL_INSTRUMENTATION"),1)
        self.assertEqual(self.value("tool_ms","LOCAL_INSTRUMENTATION"),20)

    def test_operations_explicit_and_partial(self):
        for i,kind in enumerate(("REPO_READ","REPO_WRITE","COMMIT","CI_RUN","TOOL")):
            self.t.record_operation(*self.k,"op"+str(i),kind=kind,elapsed_ms=10,
                                    input_bytes=2,result_bytes=None if i==0 else 4)
        for m,v in (("repo_reads",1),("repo_writes",1),("commits",1),("ci_runs",1),
                    ("tool_calls",5),("tool_ms",50),("tool_input_bytes",10),("tool_result_bytes",16)):
            self.assertEqual(self.value(m,"LOCAL_INSTRUMENTATION"),v)
        self.assertEqual(self.t.snapshot(*self.k)["metrics"]["turns"]["state"],"UNKNOWN")

    def test_cumulative_report_not_delta_and_missing_reset(self):
        self.report(5)
        self.assertFalse(self.report(5))
        self.assertTrue(self.report(6,sequence=2))
        self.assertEqual(self.value("input_chars",SOURCE),6)
        self.t.report(*self.k,source=SOURCE,sequence=3,metrics={
            "turns":{"value":2,"coverage":"PARTIAL"}})
        self.assertEqual(self.t.snapshot(*self.k)["metrics"]["input_chars"]["state"],"UNKNOWN")
        self.assertEqual(self.value("turns",SOURCE),2)

    def test_report_collision_stale_and_decrease(self):
        self.report(10,sequence=2)
        for n,seq in ((11,2),(11,1),(9,3)):
            with self.assertRaises(ValueError): self.report(n,sequence=seq)
        self.assertEqual(self.value("input_chars",SOURCE),10)

    def test_reject_text_secret_urls_or_invalid_numbers(self):
        for value in (True,-1,1.2,MAX_COUNT+1,"SECRET"):
            with self.assertRaises(ValueError):
                self.t.report(*self.k,source=SOURCE,sequence=1,metrics={
                    "input_chars":{"value":value,"coverage":"FULL_GENERATION"}})
        for m in ("https://chatgpt.com/c/private","raw_text","secret"):
            with self.assertRaises(ValueError):
                self.t.report(*self.k,source=SOURCE,sequence=1,metrics={
                    m:{"value":1,"coverage":"FULL_GENERATION"}})
        with self.assertRaises(ValueError): self.reg("P","W","https://chatgpt.com/c/private")
        with self.assertRaises(ValueError): self.t.record_operation(*self.k,"op",kind="raw output")
        with self.assertRaises(ValueError): self.t.record_delivery(*self.k,"e",outcome="SENT",verified=True,char_count=True)
        with self.assertRaises(ValueError): self.t.report(*self.k,source="GITHUB_VERIFIED",sequence=1,metrics=self.metrics(1))
        with self.assertRaises(ValueError): self.t.report(*self.k,source=SOURCE,sequence=1,metrics={"commits":{"value":None,"coverage":"PARTIAL"}})
        self.assertEqual(self.t.snapshot(*self.k)["metrics"]["input_chars"]["state"],"UNKNOWN")

    def test_overflow_rolls_back_receipt(self):
        self.t.record_operation(*self.k,"big",kind="TOOL",result_bytes=MAX_COUNT)
        with self.assertRaises(ValueError): self.t.record_operation(*self.k,"next",kind="TOOL",result_bytes=1)
        self.assertEqual(self.value("tool_calls","LOCAL_INSTRUMENTATION"),1)
        self.assertTrue(self.t.record_operation(*self.k,"next",kind="TOOL",result_bytes=0))

    def test_checkpoint_snapshot_stable_and_dedup(self):
        self.report(10)
        self.assertTrue(self.t.checkpoint(*self.k,"cp",reason="IN_PROGRESS",assessment="NORMAL_OBSERVED",assessor="AGENT"))
        self.report(20,sequence=2)
        self.assertFalse(self.t.checkpoint(*self.k,"cp",reason="IN_PROGRESS",assessment="NORMAL_OBSERVED",assessor="AGENT"))
        self.assertEqual(self.value("checkpoints","LOCAL_INSTRUMENTATION"),1)
        cp=self.t.history(*self.k)["items"][0]
        self.assertEqual(cp["snapshot"]["input_chars"][SOURCE]["value"],10)
        self.assertEqual(cp["assessor"],"AGENT")
        with self.assertRaises(ValueError): self.t.checkpoint(*self.k,"cp",reason="TASK_COMPLETE")

    def test_checkpoint_label_integrity(self):
        for reason in ("TIME_CHECKPOINT","SERVICE_LIMIT","TASK_COMPLETE"):
            with self.assertRaises(ValueError):
                self.t.checkpoint(*self.k,"cp",reason=reason,assessment="CONTEXT_RISK_CONFIRMED",assessor="OPERATOR")
        with self.assertRaises(ValueError): self.t.checkpoint(*self.k,"cp",reason="CONTEXT_RISK",assessment="CONTEXT_RISK_CONFIRMED")
        self.assertTrue(self.t.checkpoint(*self.k,"cp",reason="CONTEXT_RISK"))
        self.assertEqual(self.t.history(*self.k)["items"][0]["assessment"],"UNKNOWN")

    def test_history_pagination_and_scope(self):
        for i in range(5): self.t.checkpoint(*self.k,"cp"+str(i),reason="TIME_CHECKPOINT")
        self.reg("P","W","G2")
        self.t.checkpoint("P","W","G2","other",reason="OTHER")
        first=self.t.history(*self.k,limit=2)
        second=self.t.history(*self.k,limit=2,before=first["next_before"])
        last=self.t.history(*self.k,limit=2,before=second["next_before"])
        self.assertEqual([x["checkpoint"] for x in first["items"]+second["items"]+last["items"]],
                         ["cp4","cp3","cp2","cp1","cp0"])
        self.assertIsNone(last["next_before"])

    def test_queue_coexistence_without_mutation(self):
        q=cc.Queue(self.path)
        q.register("P","W","https://chatgpt.com/c/00000000-0000-0000-0000-000000000001")
        before=q.state()
        self.report(10)
        self.t.checkpoint(*self.k,"cp",reason="IN_PROGRESS")
        self.assertEqual(q.state(),before)
        with q.db() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM ct_generations").fetchone()[0],1)

    def test_calibration_unknown_current_or_metadata(self):
        self.assertEqual(self.calibrate()["state"],"UNKNOWN")
        self.report(1,coverage="PARTIAL")
        self.assertEqual(self.calibrate()["state"],"UNKNOWN")
        k=("P","W","unknown")
        self.reg(*k,model=None)
        self.report(2,k)
        self.assertEqual(self.t.calibrate(*k,source=SOURCE)["state"],"UNKNOWN")

    def test_insufficient_distinct_generations_and_no_fake_percent(self):
        self.report(20)
        self.sample("R",100,"CONTEXT_RISK","CONTEXT_RISK_CONFIRMED")
        for i in range(5): self.t.checkpoint("P","W","R","r"+str(i),reason="LOST_CONTEXT",
                    assessment="CONTEXT_RISK_CONFIRMED",assessor="AGENT")
        self.sample("N",10,"IN_PROGRESS","NORMAL_OBSERVED")
        s=self.calibrate()
        self.assertEqual((s["state"],s["risk_generations"],s["normal_generations"]),("CALIBRATING",1,1))
        self.assertEqual(s["context_usage"],"UNKNOWN")

    def test_non_context_causes_and_unconfirmed_excluded(self):
        self.report(20)
        for i,reason in enumerate(("SERVICE_LIMIT","TIME_CHECKPOINT","TASK_COMPLETE","OTHER","CONTEXT_RISK")):
            self.sample("X"+str(i),100,reason,"UNKNOWN")
        self.assertEqual(self.calibrate()["risk_generations"],0)
        self.assertEqual(self.calibrate()["normal_generations"],0)

    def test_cohort_model_mode_work_role_project_source_isolation(self):
        self.report(20)
        for i,meta in enumerate((dict(model="other"),dict(mode="other"),dict(work_kind="other"),
                                 dict(role="coordinator"),dict(project="OTHER"),dict(source="AGENT_REPORT"))):
            self.sample("X"+str(i),100,"CONTEXT_RISK","CONTEXT_RISK_CONFIRMED",**meta)
        self.assertEqual(self.calibrate()["risk_generations"],0)

    def test_risk_generations_not_reused_as_normal(self):
        self.report(20)
        k=self.sample("R",10,"IN_PROGRESS","NORMAL_OBSERVED")
        self.report(100,k,sequence=2)
        self.t.checkpoint(*k,"risk",reason="CONTEXT_RISK",assessment="CONTEXT_RISK_CONFIRMED",assessor="OPERATOR")
        s=self.calibrate()
        self.assertEqual((s["risk_generations"],s["normal_generations"]),(1,0))

    def test_partial_samples_excluded(self):
        self.report(20)
        k=("P","W","partial")
        self.reg(*k)
        self.report(100,k,coverage="PARTIAL")
        self.t.checkpoint(*k,"cp",reason="CONTEXT_RISK",assessment="CONTEXT_RISK_CONFIRMED",assessor="OPERATOR")
        self.assertEqual(self.calibrate()["risk_generations"],0)

    def test_empirical_normal_watch_handoff(self):
        self.cohorts()
        for seq,n,state in ((1,10,"NORMAL"),(2,50,"WATCH"),(3,110,"HANDOFF_RECOMMENDED")):
            self.report(n,sequence=seq)
            s=self.calibrate()
            self.assertEqual(s["state"],state)
            self.assertEqual(s["bands"]["input_chars"],dict(normal_max=12,risk_min=100,risk_max=102))
            self.assertEqual(s["context_usage"],"UNKNOWN")
            self.assertEqual(s["backtest"]["state"],"INSUFFICIENT_HOLDOUT_GENERATIONS")
            self.assertEqual(len(s["evidence"]["risk"]),3)

    def test_overlapping_empirical_bands_abstain(self):
        self.cohorts(risk_start=11)
        self.report(15)
        s=self.calibrate()
        self.assertEqual((s["state"],s["reason"]),("CALIBRATING","OVERLAPPING_EMPIRICAL_BANDS"))

    def test_descriptive_holdout_counts(self):
        self.cohorts(count=4)
        self.report(20)
        b=self.calibrate()["backtest"]
        self.assertEqual(b["state"],"DESCRIPTIVE_ONLY")
        self.assertEqual((b["normal_cases"],b["risk_cases"]),(4,4))
        self.assertEqual(b["false_alert"],1)
        self.assertEqual(b["risk_watch_only"],1)
        self.assertEqual(b["missed_risk"],0)

    def init_git(self):
        repo=self.root/"repo";repo.mkdir()
        git(repo,"init","-b","main")
        git(repo,"config","user.name","Fixture")
        git(repo,"config","user.email","fixture@example.invalid")
        (repo/"docs").mkdir();(repo/"docs"/"cp.md").write_text("Synthetic",encoding="utf-8")
        git(repo,"add",".");git(repo,"commit","-m","doc")
        doc=git(repo,"rev-parse","HEAD")
        (repo/"events").mkdir()
        e=dict(schema_version=2,event_id="github-cp",project_id="P",sender="W",recipient="C",
               type="CHECKPOINT_READY",task_id="T",correlation_id="report",created_at="2026-12-01T00:00:00Z",
               document=dict(repository=REPO,commit=doc,path="docs/cp.md"),release_turn=True,
               release_correlation_id="turn1",requires_user=False)
        (repo/"events"/"github-cp.json").write_text(json.dumps(e),encoding="utf-8")
        git(repo,"add",".");git(repo,"commit","-m","event")
        sha=git(repo,"rev-parse","HEAD")
        checkout=self.root/"checkout";git(self.root,"clone",str(repo),str(checkout))
        sources=[dict(project="P",repository=REPO,branch="main",event_directory="events",checkout=str(checkout))]
        ref=dict(project="P",sender="W",recipient="C",event_id="github-cp",correlation_id="report",
                 release_correlation_id="turn1",repository=REPO,commit=sha,path="events/github-cp.json")
        original=cc.git
        def fixture_git(path,*args):
            if args==("remote","get-url","origin"): return "https://github.com/"+REPO+".git"
            return original(path,*args)
        guard=patch.object(cc,"git",side_effect=fixture_git);guard.start();self.addCleanup(guard.stop)
        return repo,sources,ref,e

    def test_github_verified_artifact_dedup_no_commit_attribution(self):
        repo,sources,ref,e=self.init_git()
        self.assertTrue(self.t.record_github_event(*self.k,sources=sources,reference=ref))
        self.assertFalse(self.t.record_github_event(*self.k,sources=sources,reference=ref))
        self.assertEqual(self.value("github_events","GITHUB_VERIFIED"),1)
        self.assertEqual(self.value("github_checkpoint_events","GITHUB_VERIFIED"),1)
        for m in ("commits","repo_reads","ci_runs","turns","assistant_messages"):
            self.assertEqual(self.t.snapshot(*self.k)["metrics"][m]["state"],"UNKNOWN")
        self.t.checkpoint(*self.k,"cp",reason="TIME_CHECKPOINT",github_event="github-cp")
        cp=self.t.history(*self.k)["items"][0]
        self.assertEqual((cp["github_repo"],cp["github_commit"],cp["github_event"]),(REPO,ref["commit"],"github-cp"))
        with self.assertRaises(ValueError):
            self.t.checkpoint(*self.k,"cp2",reason="TIME_CHECKPOINT",github_event="github-cp")

    def test_github_wrong_binding_source_and_mutation_rejected(self):
        repo,sources,ref,e=self.init_git()
        self.reg("P","Other","G1")
        with self.assertRaises(ValueError):
            self.t.record_github_event("P","Other","G1",sources=sources,reference=ref)
        with self.assertRaises(ValueError):
            self.t.record_github_event(*self.k,sources=[],reference=ref)
        with self.assertRaises(ValueError):
            self.t.record_github_event(*self.k,sources=sources,reference=dict(ref,repository="Other/Repo"))
        e["correlation_id"]="changed"
        (repo/"events"/"github-cp.json").write_text(json.dumps(e),encoding="utf-8")
        git(repo,"add",".");git(repo,"commit","-m","rewrite")
        with self.assertRaises(ValueError):
            self.t.record_github_event(*self.k,sources=sources,reference=ref)
        self.assertEqual(self.t.snapshot(*self.k)["metrics"]["github_events"]["state"],"UNKNOWN")

    def test_no_unverified_checkpoint_pointer(self):
        with self.assertRaises(ValueError):
            self.t.checkpoint(*self.k,"cp",reason="IN_PROGRESS",github_event="not-verified")
        self.assertEqual(self.t.history(*self.k)["items"],[])


    def test_completed_turn_requires_verified_receipt_and_dedup(self):
        self.t.record_delivery(*self.k,"event1",outcome="SENT",verified=True)
        self.assertFalse(self.t.record_turn(*self.k,"turn1",verified=False))
        self.assertEqual(self.t.snapshot(*self.k)["metrics"]["turns"]["state"],"UNKNOWN")
        self.assertTrue(self.t.record_turn(*self.k,"turn1",verified=True))
        self.t=Telemetry(self.path)
        self.assertFalse(self.t.record_turn(*self.k,"turn1",verified=True))
        self.assertEqual(self.value("turns","CC_DISPATCHER"),1)
        self.reg("P","W","G2")
        with self.assertRaises(ValueError):
            self.t.record_turn("P","W","G2","turn1",verified=True)
        self.assertEqual(self.t.snapshot("P","W","G2")["metrics"]["turns"]["state"],"UNKNOWN")

    def test_generation_discovery_paged_and_scoped(self):
        self.reg("P","W","G2")
        self.reg("P","W","G3")
        self.reg("P","C","other")
        self.reg("OTHER","W","other")
        first=self.t.generations("P","W",limit=2)
        second=self.t.generations("P","W",after=first["next_after"],limit=2)
        self.assertEqual([x["generation"] for x in first["items"]+second["items"]],["G1","G2","G3"])
        self.assertIsNone(second["next_after"])
        self.assertEqual(self.t.generations("P","missing")["items"],[])
        with self.assertRaises(ValueError): self.t.generations("P","W",limit=0)

if __name__=="__main__":
    unittest.main(verbosity=2)
