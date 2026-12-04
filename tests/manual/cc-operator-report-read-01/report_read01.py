"""One real source-to-ordinary-panel integration, not the VIS harness."""
import argparse
from contextlib import ExitStack
import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
from unittest.mock import patch

from closed_coop_report import FINAL, D2, PINS, REPOSITORY, BRANCH
from operator_panel import Operator, exclusive_home, make_server


def check(ok,label):
    if not ok:
        raise RuntimeError(label)


def emit(event,**fields):
    print(json.dumps({"report_read01":event,**fields},sort_keys=True),flush=True)


def snapshot(op):
    with op.q.db() as c:
        c.execute("PRAGMA query_only=ON")
        tables=[row[0] for row in c.execute("""SELECT name FROM sqlite_master
            WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name""")]
        return {name:[list(row) for row in c.execute('SELECT * FROM "'+name+'" ORDER BY rowid')]
                for name in tables}


def digest(state):
    return hashlib.sha256(json.dumps(state,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def get(port):
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
    try:
        conn.request("GET","/")
        response=conn.getresponse()
        check(response.status==200,"HTTP GET failed")
        return response.read().decode("utf-8")
    finally:
        conn.close()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,required=True)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="cc-report-read-01-") as temp:
        home=Path(temp)/"home"
        check(not home.exists(),"home must be fresh")
        with exclusive_home(home):
            op=Operator(home,closed_report_trial=True)
            check(op.fixture is False and op.dispatcher.adapter is None
                  and not op._fixture_dispatch and op.config=={"sources":[],"voice_files":{}}
                  and not op.config_path.exists(),"manual isolation")
            check(op.q.path==home/"operator-queue.sqlite3","unexpected Queue path")
            with make_server(op,0) as server:
                port=server.server_port
                check(server.server_address[0]=="127.0.0.1" and port not in (0,8765,8876),
                      "unexpected listener")
                with op.running():
                    # Ordinary monitor/runtime, ordinary make_server; no replacement handler.
                    thread=threading.Thread(target=server.serve_forever)
                    thread.start()
                    try:
                        before=snapshot(op)
                        check(not before["events"] and not before["agents"] and
                              not before["cc_turn_reservations"],"unexpected seed")
                        with ExitStack() as stack:
                            # Effect tripwires only, not a mock of the renderer/runtime.
                            mocks=[stack.enter_context(patch(target,side_effect=AssertionError(target)))
                                for target in ("operator_panel.poll","operator_panel.play_notices",
                                     "cc_shared_transport.SharedMV3Adapter.observe",
                                     "cc_shared_transport.SharedMV3Adapter.deliver",
                                     "cc_mv3_bridge.MV3CCBridge.dispatch_once")]
                            for name in ("ingest","claim","finish","reconcile","confirm_turn_end"):
                                mocks.append(stack.enter_context(patch.object(op.q,name,
                                    side_effect=AssertionError(name))))
                            for wrong in ("0"*40,None):
                                try:
                                    op.import_closed_report(args.source,wrong)
                                except ValueError:
                                    pass
                                else:
                                    raise RuntimeError("wrong/missing pin accepted")
                            check(op.render_closed_report()=="","bad pin produced confirmation")
                            emit("BAD_PINS_REJECTED",wrong=True,missing=True,confirmed=False)
                            # Actual one-time read of objects fetched from GitHub by CI.
                            with patch("closed_coop_report.read_closed_report",
                                       wraps=__import__("closed_coop_report").read_closed_report) as read:
                                view=op.import_closed_report(args.source,FINAL)
                                check(op.import_closed_report(args.source,FINAL) is view,
                                      "duplicate projection not idempotent")
                                check(read.call_count==1,"repeated source import")
                            check(view.ready is False and view.final_pin==FINAL,"terminal not closed")
                            emit("SOURCE_PROJECTED",repository=REPOSITORY,branch=BRANCH,
                                 pins=[{"commit":c,"blob":b} for c,_,b in PINS],
                                 authority=D2,imports=1,ready=False)
                            pages=[get(port),get(port)]
                            sections=[]
                            for page in pages:
                                check("Globalnie: PAUSED" in page and "Runtime: MANUAL_ONLY" in page
                                      and page.count('id="closed-coop-report"')==1
                                      and 'id="recipient-preview"' not in page,"normal panel render mismatch")
                                section=page.split('<section id="closed-coop-report">',1)[1].split("</section>",1)[0]
                                for value in ("<strong>READY</strong>","<strong>ODEBRANE</strong>",
                                              "<strong>GOTOWE</strong>","<strong>ready=false</strong>",
                                              view.recipient,view.task,view.correlation,
                                              'href="'+view.result_link+'"',"brak automatyzacji"):
                                    check(value in section,"projection missing allowed value")
                                check("<form" not in section and "<button" not in section
                                      and "challenge" not in section and "binding-" not in section
                                      and "chatgpt.com/c/" not in section and "address_digest" not in section,
                                      "unexpected private or effect field")
                                sections.append(section)
                            check(sections[0]==sections[1],"duplicate render changed projection")
                            after=snapshot(op)
                            check(before==after,"Queue changed on import/render")
                            check(op.config=={"sources":[],"voice_files":{}} and
                                  not op.config_path.exists(),"configuration changed")
                            for mock in mocks:
                                mock.assert_not_called()
                            emit("HTTP_PROJECTED",status=200,renders=2,sections_per_render=1,
                                 statuses=["READY","ODEBRANE","GOTOWE"],ready=False,
                                 recipient=view.recipient,task=view.task,correlation=view.correlation,
                                 result_link=view.result_link,private_fields=False,manual_only=True,
                                 paused=True,queue_unchanged=True,queue_before=digest(before),
                                 queue_after=digest(after),external_effects=0)
                    finally:
                        server.shutdown()
                        thread.join(timeout=10)
                        check(not thread.is_alive(),"server thread not closed")
                check(op.runtime_status()=="STOPPED" and not op._runtime_thread.is_alive(),
                      "runtime not joined")
            emit("OWN_CLOSED",runtime_joined=True,listener_closed=True)
    emit("PASS",verdict="REPORT_READ_OPERATOR_PASS_SCOPED",temp_cleaned=True)


if __name__=="__main__":
    main()
