"""Two-role transport fixture: actual git commits to a local bare remote, fake Codex."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from transports import poc
from transports.codex_exec import Blocked

class CycleTests(unittest.TestCase):
    def test_local_git_cycle(self):
        with tempfile.TemporaryDirectory(prefix="ast-cc-a-cycle-") as tmp:
            base=Path(tmp)
            root=base/"checkout";root.mkdir()
            remote=base/"remote.git";remote.mkdir()
            workspace=base/"sandbox";workspace.mkdir()
            poc.git(remote,"init","--bare")
            poc.git(root,"init","-b",poc.BRANCH)
            poc.git(root,"config","user.name","CC-A Fixture")
            poc.git(root,"config","user.email","fixture@example.invalid")
            poc.git(root,"remote","add","origin",str(remote))
            calls=[]
            def runner(exe,cwd,prompt):
                fields=json.loads(prompt.split("\nFields: ")[-1])
                calls.append(fields["release_correlation_id"])
                self.assertEqual(cwd,workspace)
                if len(calls)==1:
                    self.assertIn("Compute 6 times 9.",prompt)
                    return {"thread":"fixture-worker","message":json.dumps(dict(fields,answer=54))}
                self.assertIn('"answer": 54',prompt)
                return {"thread":"fixture-conductor","message":json.dumps(dict(fields,accepted=True))}
            with patch.object(poc,"verify"),patch.object(poc,"auth"),patch.object(poc,"quota",return_value={"used_percent":[1,2]}):
                poc.cycle(root,workspace,"fixture-exe",runner)
            self.assertEqual(len(calls),2)
            self.assertNotEqual(*calls)
            head=poc.git(root,"rev-parse","HEAD")
            self.assertEqual(poc.git(root,"ls-remote","--heads","origin","refs/heads/"+poc.BRANCH).split()[0],head)
            for name,doc,kind in [("task","task","TASK_ASSIGNED"),("report","report","REPORT_READY"),("release","final","TURN_RELEASED")]:
                ev=json.loads((root/poc.ROOT/"events"/(name+".json")).read_text())
                self.assertEqual(ev["type"],kind)
                self.assertEqual(ev["document"]["path"],(poc.ROOT/(doc+".json")).as_posix())
                published=poc.read_commit(root,Path(doc+".json"),ev["document"]["commit"])
                self.assertEqual(published,json.loads((root/poc.ROOT/(doc+".json")).read_text()))
            self.assertEqual(poc.git(root,"rev-list","--count","HEAD"),"6")
            self.assertEqual(poc.git(root,"status","--porcelain"),"")
    def test_quota_block_no_publication_or_turn(self):
        with patch.object(poc,"verify"),patch.object(poc,"auth"),patch.object(poc,"quota",side_effect=Blocked("limit")),patch.object(poc,"publish") as pub:
            with self.assertRaises(Blocked):
                poc.cycle(Path("."),Path("."),"fixture-exe",lambda *a: self.fail("model called"))
            pub.assert_not_called()

if __name__=="__main__":
    unittest.main()
