"""Windows-only focused broker and readiness contract tests; no ChatGPT access."""
import concurrent.futures
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from test_transport import ROOT
from transports.cc_a2 import FixtureAdapter, Target, _SCRIPT
from transports.mv3_port import MV3Port

class BrokerTests(unittest.TestCase):
    def setUp(self):
        if os.name!="nt":
            self.skipTest("Windows only")
        self.target=Target("P","W","http://127.0.0.1:8765/fixture/w")
        self.port=MV3Port([self.target],timeout=.5)
        self.addCleanup(self.port.close)
        self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self.addCleanup(self.pool.shutdown)
        self.args={"url":self.target.url,"project":"P","agent":"W","action":"observe"}

    def post(self,path,body,token=None):
        auth=self.port._token if token is None else token
        req=Request(self.port.endpoint+path,data=json.dumps(body).encode(),
                    headers={"Authorization":"Bearer "+auth,"Content-Type":"application/json"})
        with urlopen(req,timeout=2) as res:return json.load(res)

    def test_authentication(self):
        with self.assertRaises(HTTPError) as cm:self.post("/take",{},"wrong")
        self.assertEqual(cm.exception.code,403)

    def test_one_take_and_matched_result(self):
        f=self.pool.submit(self.port,self.target.url,_SCRIPT,self.args)
        r=self.post("/take",{})["request"]
        self.assertIsNotNone(r)
        self.assertFalse(self.post("/result",{"id":"wrong","value":{"state":"UNKNOWN","reason":"TAB_NOT_READY"}})["accepted"])
        value={"state":"READY","reason":"READY","instance":"doc:instance","revision":"1"}
        self.assertTrue(self.post("/result",{"id":r["id"],"value":value})["accepted"])
        self.assertEqual(f.result(timeout=2),value)
        self.assertIsNone(self.post("/take",{})["request"])
        self.assertFalse(self.post("/result",{"id":r["id"],"value":value})["accepted"])

    def test_lost_reply_is_not_reissued(self):
        f=self.pool.submit(self.port,self.target.url,_SCRIPT,self.args)
        r=self.post("/take",{})["request"]
        with self.assertRaises(TimeoutError):f.result(timeout=2)
        self.assertIsNone(self.post("/take",{})["request"])
        self.assertFalse(self.post("/result",{"id":r["id"],"value":{"state":"READY","reason":"READY"}})["accepted"])

    def test_denies_arbitrary_script_and_unregistered_route(self):
        for url,script,args in [(self.target.url,"arbitrary",self.args),
              ("http://127.0.0.1:8765/fixture/x",_SCRIPT,self.args),
              (self.target.url,_SCRIPT,dict(self.args,agent="C")),
              (self.target.url,_SCRIPT,dict(self.args,extra="payload"))]:
            with self.assertRaises(ValueError):self.port(url,script,args)

    def test_generated_extension_loopback_only(self):
        with tempfile.TemporaryDirectory() as d:
            ext=self.port.prepare_extension(Path(d)/"ext")
            m=json.loads((ext/"manifest.json").read_text())
            self.assertEqual(m["host_permissions"],["http://127.0.0.1/*"])
            self.assertNotIn("debugger",m["permissions"])
            self.assertNotIn("tabs",m["permissions"])
            script=(ext/"fixture.js").read_text()
            self.assertIn("rpcDeadline",script)
            self.assertIn(_SCRIPT,script)
            with self.assertRaises(FileExistsError):self.port.prepare_extension(ext)

    def test_result_rejects_unexpected_data(self):
        f=self.pool.submit(self.port,self.target.url,_SCRIPT,self.args)
        r=self.post("/take",{})["request"]
        self.assertFalse(self.post("/result",{"id":r["id"],"value":{"state":"UNKNOWN","raw":"forbidden"}})["accepted"])
        with self.assertRaises(TimeoutError):f.result(timeout=2)

if __name__=="__main__":unittest.main(verbosity=2)
