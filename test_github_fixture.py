"""Read-only real GitHub fetch; isolated temporary queue; no browser traffic."""
import json,tempfile
from pathlib import Path
from command_center import Queue,poll
def main():
    with tempfile.TemporaryDirectory(prefix="ast-cc-git-") as directory:
        q=Queue(Path(directory)/"queue.db")
        for a in ("C","W"):
            q.register("POC-GITHUB-ONLY",a,"http://127.0.0.1:8765/fixture/"+a.lower(),fixture=True)
        source={"checkout":str(Path(__file__).parent.resolve()),"repository":"SirRosa/AST-Command-Center","branch":"main","project":"POC-GITHUB-ONLY","event_directory":"tests/fixtures/events"}
        first=poll(q,source)
        assert first["accepted"]==1 and first["rejected"]==1,first
        second=poll(q,source)
        assert second["duplicates"]==1 and second["accepted"]==0 and second["rejected"]==1,second
        assert q.claim(True) is None
        q.pause(False)
        a=q.claim(True)
        assert a["event_id"]=="github-fixture-task-001" and "/blob/893813d900b9fab04f21a6d145ca1a9b0e6f1e3a/" in a["prompt"]
        q.finish(a["event_id"],a["lease"],"SENT")
        assert q.claim(True) is None
        print(json.dumps({"result":"PASS","first":first,"second":second},indent=2))
if __name__=="__main__":main()
