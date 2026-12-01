"""One-time registration via existing Queue API in a fresh isolated test instance.
Requires exact operator-designated S/R URLs and pinned Queue modules on sys.path.
No production registry mutation, no new registry schema, no dispatch.
"""
import argparse, sys
from pathlib import Path
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from bridge import PROJECT, ROUTE, resolve_registered_route

def register(queue_source, s, r):
    if not ROUTE.fullmatch(s) or not ROUTE.fullmatch(r) or s==r:
        raise SystemExit("INVALID_DISTINCT_OPERATOR_ROUTES")
    # Only caller-selected, pinned local source snapshot, not mutable global import paths.
    sys.path.insert(0,str(queue_source.resolve(strict=True)))
    from command_center import Queue
    root=Path(tempfile.mkdtemp(prefix="cc-dec012-report-queue-"))
    db=root/"queue.sqlite3"
    q=Queue(db)
    q.register(PROJECT,"S",s)
    q.register(PROJECT,"R",r)
    assert resolve_registered_route(db,PROJECT,"S")==s
    assert resolve_registered_route(db,PROJECT,"R")==r
    with q.db() as c:
        assert c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0]=="1"
        assert c.execute("SELECT count(*) FROM events").fetchone()[0]==0
    print(str(db),flush=True)

if __name__=="__main__":
    a=argparse.ArgumentParser()
    a.add_argument("queue_source",type=Path)
    a.add_argument("s")
    a.add_argument("r")
    v=a.parse_args()
    register(v.queue_source,v.s,v.r)
