import tempfile,unittest
from pathlib import Path
from command_center import Queue
from desktop_control import Desktop

class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.q=Queue(Path(self.temp.name)/"queue.db")
        self.calls=[]
        self.now=1000
        self.ok=True
        def play(kind,task,message):
            self.calls.append((kind,task,message))
            return self.ok
        self.d=Desktop(self.q,play,lambda:self.now)
    def tearDown(self):self.temp.cleanup()
    def acquire(self):return self.d.request("PWGv3","GP-020-A")["session"]
    def test_request_release(self):
        s=self.acquire()
        self.assertEqual(self.d.status()["state"],"RESERVED")
        with self.assertRaises(ValueError):self.d.request("other","B")
        with self.assertRaises(ValueError):self.d.release(s,input_stopped=False)
        self.assertEqual(self.d.release(s,input_stopped=True),"RELEASED")
        self.assertIsNone(self.d.status())
        self.assertEqual([x[0] for x in self.calls],["DESKTOP_REQUEST","DESKTOP_RELEASE"])
    def test_progress_dedup(self):
        s=self.acquire()
        self.assertEqual(self.d.progress(s,"p1","test A","test B",1,3),"PLAYED")
        self.assertIn("Etap 1 z 3.",self.calls[-1][2])
        self.assertIn("Nadal potrzebuję dostępu do pulpitu.",self.calls[-1][2])
        self.assertEqual(self.d.progress(s,"p1","test A","test B",1,3),"DUPLICATE")
        self.assertEqual(len(self.calls),2)
    def test_periodic(self):
        s=self.acquire();self.now+=299
        self.assertEqual(self.d.progress(s,"p1","test A","test B",periodic=True),"TOO_SOON")
        self.now+=1
        self.assertEqual(self.d.progress(s,"p1","test A","test B",periodic=True),"PLAYED")
    def test_failed_request(self):
        self.ok=False
        a=self.d.request("P","A")
        self.assertEqual(a["state"],"REQUEST_UNCERTAIN")
        self.assertFalse(a["input_permitted"])
        with self.assertRaises(ValueError):self.d.request("P","B")
        with self.assertRaises(ValueError):self.d.progress(a["session"],"p1","A","B")
        self.ok=True;self.assertEqual(self.d.release(a["session"],input_stopped=True),"RELEASED")
    def test_failed_release_retains_slot(self):
        s=self.acquire();self.ok=False
        self.assertEqual(self.d.release(s,input_stopped=True),"RELEASE_UNCERTAIN")
        with self.assertRaises(ValueError):self.d.request("Q","B")
        self.ok=True;self.assertEqual(self.d.release(s,input_stopped=True),"RELEASED")
    def test_restart_does_not_release(self):
        s=self.acquire()
        second=Desktop(Queue(self.q.path),self.d.voice)
        with self.assertRaises(ValueError):second.request("Q","B")
        self.assertEqual(second.status()["session"],s)
    def test_stale_session_cannot_release(self):
        s=self.acquire();self.d.release(s,input_stopped=True)
        s2=self.acquire()
        with self.assertRaises(ValueError):self.d.release(s,input_stopped=True)
        self.assertEqual(self.d.status()["session"],s2)
    def test_recover_requires_explicit_confirmation(self):
        s=self.acquire()
        with self.q.db() as c:c.execute("UPDATE desktop_slot SET state='REQUESTING'")
        with self.assertRaises(ValueError):self.d.recover(s,verified_quiet=False)
        self.assertEqual(self.d.recover(s,verified_quiet=True),"RELEASED")
    def test_concurrent_progress_blocks_release(self):
        s=self.acquire()
        with self.q.db() as c:c.execute("INSERT INTO desktop_log(session,kind,notice,created,outcome) VALUES(?,?,?,?,?)",(s,"DESKTOP_PROGRESS","p1",self.now,"PLAYING"))
        with self.assertRaises(ValueError):self.d.release(s,input_stopped=True)
        self.assertEqual(self.d.recover(s,verified_quiet=True),"RELEASED")
    def test_bad_stage(self):
        s=self.acquire()
        with self.assertRaises(ValueError):self.d.progress(s,"p1","A","B",4,3)
        self.assertEqual(len(self.calls),1)
    def test_report_does_not_release_desktop(self):
        from test_command_center import event,REPO
        s=self.acquire()
        for a in ("C","W"):self.q.register("P",a,"http://127.0.0.1:8765/fixture/"+a.lower(),True)
        self.q.ingest(event(),REPO)
        self.assertEqual(self.d.status()["session"],s)
if __name__=="__main__":unittest.main(verbosity=2)
