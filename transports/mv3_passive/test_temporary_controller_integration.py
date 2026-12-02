"""Assembled Python V017 controller integration, on disposable CI fixtures.

Real Queue, actual RegisteredSession loopback HTTP, C2 adapter, immutable
synthetic Git evidence, three sequential session lifetimes. No real Chrome,
ChatGPT, PWG, paired computer, remote Git fetch or actual delivery.
This is not the previous Chrome-mock orchestration.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from urllib.request import Request, urlopen

from agent_monitor import Target
from cc_mv3_bridge import Arm, Attempt, MV3CCBridge
from command_center import Queue
from transports.mv3_passive.run_temporary import (
    TemporaryPilotProtocol, TemporaryPilotSession, completed_chain,
    event_at, FILES, ORDER, PREFIX, PROJECT, REPO,
)
from transports.mv3_passive.test_completion_pin_reader import git, event


class TemporaryControllerIntegration(unittest.TestCase):
    def test_three_sequential_sessions_on_one_queue(self):
        with TemporaryDirectory() as td:
            root=Path(td)
            checkout=root/"evidence"
            checkout.mkdir()
            git(checkout,"init","-q")
            git(checkout,"config","user.name","V017 Fixture")
            git(checkout,"config","user.email","fixture@example.invalid")
            git(checkout,"remote","add","origin","https://github.com/"+REPO)
            git(checkout,"commit","--allow-empty","-qm","fixture baseline")

            def add(name,value):
                path=PREFIX+name
                f=checkout/path
                f.parent.mkdir(parents=True,exist_ok=True)
                with f.open("x",encoding="utf-8") as out:
                    out.write(value if isinstance(value,str) else json.dumps(value))
                git(checkout,"add","--",path)
                git(checkout,"commit","-qm","synthetic fixture "+name)
                return git(checkout,"rev-parse","HEAD")

            first=add("contract.md","Disposable synthetic fixture contract")
            e=event("v017-start","CONTROL","A","TASK_ASSIGNED",None,"contract.md",first)
            head=add("event-start.json",e)
            self.assertEqual(event_at(checkout,head,"v017-start","contract.md","event-start.json"),e)

            installation=root/"installation"
            installation.mkdir()
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port=sock.getsockname()[1]
            endpoint="http://127.0.0.1:"+str(port)
            token="fixture_"+"a"*32
            (installation/"local.json").write_text(json.dumps({"endpoint":endpoint,"token":token}))
            routes={
                "A":"https://chatgpt.com/c/00000000-0000-0000-0000-000000000001",
                "B":"https://chatgpt.com/c/00000000-0000-0000-0000-000000000002",
            }
            attempt_root=root/"attempt"
            attempt_root.mkdir()
            q=Queue(attempt_root/"queue.sqlite3",reference_format="plain")
            for agent,url in routes.items():
                q.register(PROJECT,agent,url)
            q.register(PROJECT,"CONTROL","http://127.0.0.1:8765/fixture/control",fixture=True)
            self.assertTrue(q.ingest(e,REPO))
            self.assertTrue(q.state()["paused"])

            def rpc(path,data):
                # Synthetic client only. Fixed loopback endpoint, never routes[].
                req=Request(endpoint+path,method="POST",
                            headers={"Authorization":"Bearer "+token,
                                     "Content-Type":"application/json"},
                            data=json.dumps(data).encode())
                with urlopen(req,timeout=4) as response:
                    return json.loads(response.read())

            next_specs={
                "v017-start":("v017-ab","A","B","TASK_ASSIGNED"),
                "v017-ab":("v017-ba","B","A","REPORT_READY"),
                "v017-ba":("v017-finish","A","CONTROL","TURN_RELEASED"),
            }
            for eid in ORDER:
                with self.subTest(event=eid):
                    self.assertEqual(e["event_id"],eid)
                    protocol=TemporaryPilotProtocol(attempt_root,e,checkout,routes)
                    with TemporaryPilotSession(installation,protocol) as session:
                        offer=rpc("/temporary-offer",{})
                        self.assertEqual(offer["event_id"],eid)
                        self.assertEqual(offer["route"],routes[e["recipient"]])
                        self.assertEqual(rpc("/temporary-offer",{}),{})
                        b=("a" if e["recipient"]=="A" else "b")*32
                        poll={"binding":b,"route":offer["route"]}
                        self.assertEqual(rpc("/poll",poll),{"request":None})
                        binding=session.wait_for_binding(timeout=2)
                        self.assertIsNotNone(binding)
                        arm=Arm(Target(PROJECT,e["recipient"],offer["route"]),
                                eid,e["correlation_id"],binding.binding,binding.expires_at,True)
                        adapter=MV3CCBridge(q,session.invoke,fixture_only=True,delivery_cap=3)
                        q.pause(False)
                        try:
                            with ThreadPoolExecutor(max_workers=1) as pool:
                                pending=pool.submit(adapter.dispatch_once,arm)
                                # wait_for may time out its first wait because the
                                # existing invoke() publishes command without notify.
                                with session.cv:
                                    self.assertTrue(session.cv.wait_for(
                                        lambda:session.command is not None,timeout=2))
                                command=rpc("/poll",poll)["request"]
                                self.assertIsNotNone(command)
                                self.assertEqual(command["event_id"],eid)
                                self.assertEqual(command["correlation_id"],e["correlation_id"])
                                self.assertEqual(command["prompt_sha256"],
                                    hashlib.sha256(command["prompt"].encode()).hexdigest())
                                request={"binding":b,"request_id":command["request_id"]}
                                self.assertEqual(rpc("/authorize",request),{"allowed":True})
                                result={"status":"INPUT_ACTION_CONFIRMED","reason":"SEND_CLICK_RETURNED",
                                        "compositionAttempted":True,"sendInvoked":True,"background":True}
                                self.assertEqual(rpc("/result",{**request,"result":result}),{"accepted":True})
                                attempt=pending.result(timeout=5)
                        finally:
                            q.pause(True)
                        self.assertEqual(attempt,Attempt("UNCERTAIN","INPUT_ACTION_CONFIRMED","TRANSPORT_RESULT"))
                        self.assertTrue(protocol.record_fixture_input(attempt))
                        # These documents/receipts are fixture data, not a real agent.
                        names=FILES[eid]
                        receipt={k:e[k] for k in ("project_id","task_id","event_id","correlation_id",
                                                  "sender","recipient","document")}
                        receipt.update(receipt_source="NEW_CHAT_INPUT",manual_relay=False,attempt=1)
                        add(names[2],receipt)
                        next_doc=add(names[3],"Synthetic next document "+eid)
                        n,s,r,t=next_specs[eid]
                        release=event(n,s,r,t,e["correlation_id"],names[3],next_doc)
                        head=add(names[4],release)
                        seen_head,pins,next_e=completed_chain(checkout,head,e)
                        self.assertEqual(seen_head,head)
                        self.assertEqual(next_e,release)
                        self.assertTrue(q.ingest(next_e,REPO))
                        q.reconcile(eid,"SENT")
                        protocol.prepare_close(head,pins)
                        proof=rpc("/temporary-close",{})
                        self.assertEqual(proof["receipt_commit"],pins[2])
                        self.assertEqual(proof["release_commit"],pins[4])
                        self.assertEqual(proof["nonce"],offer["nonce"])
                        self.assertEqual(rpc("/temporary-closed",{"event_id":eid,"nonce":offer["nonce"]}),
                                         {"accepted":True})
                        self.assertTrue(session.wait_closed_ack(timeout=2))
                        e=next_e
                    # Next session must acquire the same paired port without
                    # disturbing the retained per-event ownership marker.
                    self.assertTrue((attempt_root/eid/"temporary-closed-ack.json").is_file())
            state=q.state()
            self.assertTrue(state["paused"])
            self.assertEqual({x["id"]:x["state"] for x in state["events"]},
                             {**dict.fromkeys(ORDER,"DELIVERED"),"v017-finish":"RECORDED"})
            self.assertTrue(all(x["state"]=="IDLE" for x in state["agents"]))
            self.assertEqual(state["resource_locks"],[])


if __name__=="__main__":
    unittest.main()
