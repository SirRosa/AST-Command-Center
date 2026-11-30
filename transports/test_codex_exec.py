import json
import unittest
from unittest.mock import patch
from transports.codex_exec import parse_events, Uncertain, Blocked, env
from transports.poc import parse_message,event

THREAD="00000000-0000-4000-8000-000000000001"
def stream(*items):
    return "\n".join(json.dumps(x) for x in items)
START={"type":"thread.started","thread_id":THREAD}
TURN={"type":"turn.started"}
MESSAGE={"type":"item.completed","item":{"type":"agent_message","text":"ok"}}
DONE={"type":"turn.completed"}

class AdapterTests(unittest.TestCase):
    def test_completed(self):
        self.assertEqual(parse_events(stream(START,TURN,MESSAGE,DONE),0),
                         {"thread":THREAD,"message":"ok"})
    def test_incomplete(self):
        for raw,code in [(stream(START,TURN,MESSAGE),0),(stream(START,MESSAGE,DONE),1),
                         (stream(START,MESSAGE,DONE,{"type":"error"}),0),
                         (stream(START,MESSAGE,DONE,DONE),0),("broken",0)]:
            with self.subTest(raw=raw,code=code), self.assertRaises(Uncertain):
                parse_events(raw,code)
    def test_tool_activity(self):
        with self.assertRaises(Uncertain):
            parse_events(stream(START,{"type":"item.started","item":{"type":"mcp_tool_call"}},MESSAGE,DONE),0)
    def test_credentials_not_inherited(self):
        with patch.dict("os.environ",{"OPENAI_API_KEY":"fake","CODEX_API_KEY":"fake",
                                      "OPENAI_BASE_URL":"fake"}):
            self.assertNotIn("OPENAI_API_KEY",env())
            self.assertNotIn("CODEX_API_KEY",env())
            self.assertNotIn("OPENAI_BASE_URL",env())
    def test_release_validation(self):
        expected={"run_id":"r","release_correlation_id":"turn1","release_turn":True}
        obj=dict(expected,answer=54)
        self.assertEqual(parse_message(json.dumps(obj),expected,"answer"),obj)
        for changes in [{"release_correlation_id":"turn2"},{"release_turn":False},{"answer":True},
                        {"unknown":"x"},{"release_turn":1}]:
            with self.subTest(changes=changes), self.assertRaises(Uncertain):
                parse_message(json.dumps(dict(obj,**changes)),expected,"answer")
    def test_event_has_distinct_correlation_and_release(self):
        from pathlib import Path
        e=event("run","report","W","C","REPORT_READY","c","w",Path("report.json"),"a"*40)
        self.assertEqual(e["correlation_id"],"c")
        self.assertEqual(e["release_correlation_id"],"w")
        self.assertTrue(e["release_turn"])
        self.assertEqual(e["document"]["commit"],"a"*40)

if __name__=="__main__":
    unittest.main()
