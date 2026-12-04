"""DEC-012 closed cooperative report: one pinned local Git read, no Queue.

The only accepted source is the already closed DEC-010 pilot. Never read a
live ref on a timer, execute a Git write or return private record fields.
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import subprocess

REPOSITORY = "SirRosa/AST-Command-Center"
BRANCH = "test/cc-coop-report-01"
FOLDER = "pilot/cc-coop-report-01/"
STATUS = FOLDER+"status/CC-E1/"
FINAL = "5ed344bdf3a44296ae13bd0b88f8b533d763d813"
D2 = "67e2e3309bd5cfd873223c046c0276e6718a393c"
PINS = (
    ("e0146648b94a0749cbdf2e8598aa1e02ce7cacc3",FOLDER+"registry.json","2cdc6a9d619d02362817785041b8b4643071f1bb"),
    ("55a70c25abb8baeae1502dc2c81ee1a76111c8b9",STATUS+"READY-CC-E1-COOP-0312-P01-7B9C2E.json","679e06fedb23d6c57ba54028b29a4393554f1199"),
    ("0d118219869ba36bc97ee5929e1b6b1072a21ed7",STATUS+"RECEIPT-CC-E1-COOP-0312-P01-T1-302A18B1.json","7b0dff2d06b188f15efdc00c508e74027ac420da"),
    ("12be181d1c0a925463608f2ce2268a480a6969fd",STATUS+"result.txt","797bc3a626e89949187fe1c78c46395c427571c1"),
    (FINAL,STATUS+"DONE-CC-E1-COOP-0312-P01-T1-302A18B1.json","723b278dc70f487fe090d66550a688cd44f00c2e"),
)


@dataclass(frozen=True)
class ClosedReport:
    recipient: str
    task: str
    correlation: str
    ready: bool
    result_link: str
    final_pin: str


def check(ok, label):
    if not ok:
        raise ValueError("closed report: "+label)


def _json(raw):
    def pairs(items):
        result={}
        for k,v in items:
            check(k not in result,"duplicate JSON key")
            result[k]=v
        return result
    obj=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs)
    check(type(obj) is dict,"record is not object")
    return obj


def _blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data,
                        usedforsecurity=False).hexdigest()


def read_closed_report(checkout, pin):
    """Read immutable objects in a separately fetched checkout, once.

    No fetch, credentials, subprocess shell, working-tree record content, or
    caller-selected repository/file names. Only safe projection leaves here.
    """
    check(pin == FINAL,"wrong/missing final pin")
    root=Path(checkout).resolve(strict=True)
    check(root.is_dir() and (root/".git").is_dir(),"separate Git checkout required")

    def git(*args):
        try:
            return subprocess.run(["git","--no-optional-locks","-C",str(root),*args],
                check=True,capture_output=True,timeout=15).stdout
        except (OSError,subprocess.SubprocessError):
            raise ValueError("closed report: Git read failed") from None

    check(Path(git("rev-parse","--show-toplevel").decode().strip()).resolve()==root,
          "checkout root mismatch")
    origin=git("remote","get-url","origin").decode().strip()
    check(origin in ("https://github.com/"+REPOSITORY,"https://github.com/"+REPOSITORY+".git"),
          "unexpected origin")
    check(git("rev-parse","HEAD").decode().strip()==FINAL,"checkout HEAD mismatch")
    records=[]
    for i,(commit,path,blob) in enumerate(PINS):
        # Direct, single-parent append-only sequence in immutable objects.
        raw_commit=git("cat-file","commit",commit)
        parents=[line[7:].decode() for line in raw_commit.split(b"\n\n",1)[0].splitlines()
                 if line.startswith(b"parent ")]
        if i:
            check(parents==[PINS[i-1][0]],"unexpected parent/order")
            delta=git("diff-tree","--no-commit-id","--name-status","-r",PINS[i-1][0],commit)
            check(delta.decode().splitlines()==["A\t"+path],"unexpected changed path")
        for rev in (commit,FINAL):
            check(git("rev-parse",rev+":"+path).decode().strip()==blob,"blob pin mismatch")
        data=git("cat-file","blob",blob)
        check(_blob(data)==blob,"record bytes mismatch")
        records.append(data)
    registry,ready,receipt,done=(_json(records[i]) for i in (0,1,2,4))
    check(registry["schema_version"]==1 and registry["pilot"]=="CC-COOP-REPORT-01"
          and registry["folder"]==STATUS and registry["recipient"]=="CC-E1"
          and registry["task_id"]=="COOP-E1-0312-P01"
          and registry["correlation"]=="COOP-E1-0312-P01-T1"
          and registry["assignment_state"]=="BOUND_AWAITING_READY"
          and registry["decision"]=="bea6dc82cea823356877f20bcc18ef53086cb25e",
          "registry mismatch")
    check(registry["confirmation"]["status"]=="CONFIRMED_COOPERATIVE"
          and registry["confirmation"]["commit"]=="f9c9b77bb9b046b53c1976ee41af68192c9f761d"
          and registry["confirmation"]["blob_sha"]=="3ff2b2052bb2b6de4cb3fad5ecaca08261115b06",
          "registry confirmation pin mismatch")
    for report in (ready,receipt,done):
        check(all(report[k]==registry[k] for k in ("recipient","binding_ref","epoch")),
              "report identity mismatch")
    for report in (receipt,done):
        check(all(report[k]==registry[k] for k in ("task_id","correlation")),
              "task/correlation mismatch")
    check(ready["declaration_id"]=="READY-CC-E1-COOP-0312-P01-7B9C2E"
          and ready["status"]=="READY" and ready["ready"] is True
          and ready["previous_task_id"] is None,"initial declaration mismatch")
    check(receipt["receipt_id"]=="RECEIPT-CC-E1-COOP-0312-P01-T1-302A18B1"
          and receipt["status"]=="ODEBRANE" and receipt["route"]=="MANUAL_RELAY",
          "receipt mismatch")
    # Hash only; never decode, log or return the challenge/result bytes.
    check(hashlib.sha256(records[3]).hexdigest()==receipt["challenge_sha256"],
          "result hash mismatch")
    result_commit,result_path,result_blob=PINS[3]
    link="https://github.com/"+REPOSITORY+"/blob/"+result_commit+"/"+result_path
    check(done["declaration_id"]=="DONE-CC-E1-COOP-0312-P01-T1-302A18B1"
          and done["status"]=="GOTOWE" and done["ready"] is False
          and done["result_commit"]==result_commit and done["result_path"]==result_path
          and done["result_blob_sha"]==result_blob and done["result_url"]==link,
          "terminal/result pin mismatch")
    return ClosedReport(registry["recipient"],registry["task_id"],registry["correlation"],
                        False,link,FINAL)
