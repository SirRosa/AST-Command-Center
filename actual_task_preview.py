"""DEC-014: one immutable current assignment, never a Queue source."""
import hashlib
from pathlib import Path
import subprocess

from command_center import git, read_source_event, require

REPOSITORY = "SirRosa/AST-Command-Center"
BRANCH = "cc-manual-next-actual-01"
PIN = "62f91663ba8240ab1d9a3234d88983f5fa19c31c"
EVENT = "CC-MANUAL-NEXT-ACTUAL-01"
PATH = "manual-preview/"+EVENT+".json"
BLOB = "9bb3dfb390c8665e75c5e1f70d4b93f9a13eae8a"
DOCUMENT = {"repository":REPOSITORY,
            "commit":"5b54f3e697ae61b36fbf15c911e1c7ef17838c84",
            "path":"tasks/"+EVENT+".md"}
DOCUMENT_BLOB = "eff049a8dde749ebd7af83bec1a9acf70b94a49b"


def read_actual_task(checkout, pin):
    """Use the existing v2 read/validation, not fetch_source, poll or ingest."""
    require(pin == PIN,"Actual task pin mismatch.")
    root=Path(checkout).resolve(strict=True)
    require(root.is_dir() and (root/".git").is_dir(),"Actual task checkout required.")
    require(Path(git(root,"rev-parse","--show-toplevel")).resolve()==root,
            "Actual task checkout root mismatch.")
    require(git(root,"remote","get-url","origin") in
            ("https://github.com/"+REPOSITORY,"https://github.com/"+REPOSITORY+".git"),
            "Actual task origin mismatch.")
    require(git(root,"rev-parse","HEAD")==PIN,"Actual task checkout HEAD mismatch.")
    require(git(root,"rev-parse",PIN+":"+PATH)==BLOB,"Actual task blob pin mismatch.")
    data=subprocess.run(["git","--no-optional-locks","-C",str(root),"cat-file","blob",BLOB],
                        check=True,capture_output=True,timeout=15).stdout
    require(hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data,
                         usedforsecurity=False).hexdigest()==BLOB,"Actual task bytes mismatch.")
    # Existing read_source_event enforces validate(), filename, project,
    # allowlist, document object type and ancestry before returning metadata.
    event=read_source_event((root,REPOSITORY,"CC","manual-preview",{EVENT},PIN),PATH)
    require(event["schema_version"]==2 and event["type"]=="TASK_ASSIGNED"
            and event["event_id"]==EVENT and event["task_id"]==EVENT
            and event["project_id"]=="CC" and event["sender"]=="CC-4"
            and event["recipient"]=="CC-A6" and event["correlation_id"]==EVENT+"-T1"
            and event["release_turn"] is False and event["requires_user"] is False
            and event["release_correlation_id"] is None
            and event["document"]==DOCUMENT,"Actual task identity or document mismatch.")
    require(git(root,"rev-parse",DOCUMENT["commit"]+":"+DOCUMENT["path"])==DOCUMENT_BLOB,
            "Actual task document blob mismatch.")
    return event
