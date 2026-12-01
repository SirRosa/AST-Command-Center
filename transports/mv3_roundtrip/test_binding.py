"""Targeted offline tests of the existing Queue schema and one-shot bridge.
All URLs are synthetic; no actual ChatGPT request or Send is issued.
"""
import hashlib, json, sqlite3, subprocess, sys, tempfile, unittest, urllib.request, urllib.error
from pathlib import Path
from unittest.mock import patch
from bridge import PROJECT, CONTRACT, resolve_registered_route, route_matches, prepare, read
from register_test import register
ROOT=Path(__file__).parent
S="https://chatgpt.com/c/00000000-0000-0000-0000-000000000001"
R="https://chatgpt.com/c/00000000-0000-0000-0000-000000000002"
class Binding(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.db=self.root/"queue.sqlite3"
        # This is the existing agents table definition, used as an isolated fixture.
        with sqlite3.connect(self.db) as c:
            c.execute("CREATE TABLE agents(project TEXT,id TEXT,url TEXT UNIQUE,state TEXT NOT NULL,correlation TEXT,PRIMARY KEY(project,id))")
            c.executemany("INSERT INTO agents VALUES(?,?,?,'IDLE',NULL)",[(PROJECT,"S",S),(PROJECT,"R",R),("other","S","https://chatgpt.com/c/00000000-0000-0000-0000-000000000003")])
    def tearDown(self): self.temp.cleanup()
    def cfg(self,direction="rs"):
        return dict(project=PROJECT,contract=CONTRACT,recipient="S" if direction=="rs" else "R",direction=direction,url=S if direction=="rs" else R,registry=str(self.db))
    def test_exact_project_and_agent(self):
        self.assertEqual(resolve_registered_route(self.db,PROJECT,"S"),S)
        self.assertEqual(resolve_registered_route(self.db,PROJECT,"R"),R)
        self.assertNotEqual(resolve_registered_route(self.db,"other","S"),S)
    def test_missing_does_not_create(self):
        with self.assertRaises((ValueError,FileNotFoundError)):resolve_registered_route(self.root/"missing",PROJECT,"S")
        self.assertFalse((self.root/"missing").exists())
        with self.assertRaises(ValueError):resolve_registered_route(self.db,PROJECT,"unknown")
    def test_direction_binding(self):
        self.assertTrue(route_matches(self.cfg()))
        self.assertTrue(route_matches(self.cfg("sr")))
        self.assertFalse(route_matches({**self.cfg(),"recipient":"R"}))
        self.assertFalse(route_matches({**self.cfg(),"direction":"sr"}))
        self.assertFalse(route_matches({**self.cfg(),"url":R}))
        self.assertFalse(route_matches({**self.cfg(),"contract":"0"*40}))
    def test_registry_change_and_invalid_url(self):
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE agents SET url=? WHERE project=? AND id=?",("https://chatgpt.com/c/00000000-0000-0000-0000-000000000004",PROJECT,"S"))
        self.assertFalse(route_matches(self.cfg()))
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE agents SET url=? WHERE project=? AND id=?",("https://example.test/",PROJECT,"S"))
        with self.assertRaises(ValueError):resolve_registered_route(self.db,PROJECT,"S")
    def test_duplicate_route_fails_closed_even_if_schema_corrupt(self):
        db=self.root/"corrupt.sqlite3"
        with sqlite3.connect(db) as c:
            c.execute("CREATE TABLE agents(project TEXT,id TEXT,url TEXT)")
            c.executemany("INSERT INTO agents VALUES(?,?,?)",[(PROJECT,"S",S),(PROJECT,"R",S)])
        with self.assertRaises(ValueError):resolve_registered_route(db,PROJECT,"S")

if __name__=="__main__":unittest.main(verbosity=2)
