"""Explicit local desktop handover. Never controls mouse, keyboard or window focus."""
import argparse, json, os, re, secrets, subprocess, sys, time
from pathlib import Path
from command_center import HOME, Queue, require

LABEL=re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
DEFAULT_NOTIFY=Path("D:/Clementine-Voice/project/notify.py")

class Desktop:
    def __init__(self,q,voice,clock=time.time):
        self.q,self.voice,self.clock=q,voice,clock
        with q.db() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS desktop_slot (
              singleton INTEGER PRIMARY KEY CHECK(singleton=1), project TEXT NOT NULL,
              task TEXT NOT NULL, session TEXT NOT NULL, state TEXT NOT NULL,
              last_notice REAL NOT NULL, detail TEXT)""")
            c.execute("""CREATE TABLE IF NOT EXISTS desktop_log (
              seq INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT NOT NULL,
              kind TEXT NOT NULL, notice TEXT NOT NULL, created REAL NOT NULL,
              outcome TEXT NOT NULL, UNIQUE(session,notice))""")
    def status(self):
        with self.q.db() as c:
            r=c.execute("SELECT project,task,session,state,last_notice,detail FROM desktop_slot").fetchone()
            return dict(r) if r else None
    def _play(self,kind,task,message):
        try:return self.voice(kind,task,message) is True
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):return False
    def request(self,project,task):
        require(all(isinstance(x,str) and LABEL.fullmatch(x) for x in (project,task)),"invalid project/task")
        session=secrets.token_hex(16)
        with self.q.db() as c:
            require(c.execute("SELECT 1 FROM desktop_slot").fetchone() is None,"desktop already reserved or uncertain")
            c.execute("INSERT INTO desktop_slot VALUES(1,?,?,?,'REQUESTING',?,NULL)",(project,task,session,self.clock()))
        ok=self._play("DESKTOP_REQUEST",task,"")
        with self.q.db() as c:
            c.execute("UPDATE desktop_slot SET state=?,last_notice=?,detail=? WHERE session=? AND state='REQUESTING'",
                      ("RESERVED" if ok else "REQUEST_UNCERTAIN",self.clock(),None if ok else "voice not confirmed; no input",session))
            c.execute("INSERT INTO desktop_log(session,kind,notice,created,outcome) VALUES(?,?,?,?,?)",
                      (session,"DESKTOP_REQUEST","request",self.clock(),"PLAYED" if ok else "UNCERTAIN"))
        return {"session":session,"state":"RESERVED" if ok else "REQUEST_UNCERTAIN",
                "input_permitted":False,"next":"verify user has relinquished input and target focus before using desktop"}
    def progress(self,session,notice,finished,next_test,stage=None,total=None,periodic=False):
        require(isinstance(notice,str) and LABEL.fullmatch(notice),"invalid notice ID")
        for value in (finished,next_test):
            require(isinstance(value,str) and 0<len(value)<=140 and not any(ord(ch)<32 for ch in value),"invalid stage text")
        require((stage is None and total is None) or (type(stage) is int and type(total) is int and 1<=stage<=total<=1000),"invalid stage count")
        now=self.clock()
        with self.q.db() as c:
            r=c.execute("SELECT * FROM desktop_slot WHERE session=? AND state='RESERVED'",(session,)).fetchone()
            require(r is not None,"not current desktop owner")
            if c.execute("SELECT 1 FROM desktop_log WHERE session=? AND notice=?",(session,notice)).fetchone():return "DUPLICATE"
            if periodic and now-r["last_notice"]<300:return "TOO_SOON"
            require(not c.execute("SELECT 1 FROM desktop_log WHERE session=? AND outcome='PLAYING'",(session,)).fetchone(),"voice already playing or uncertain")
            c.execute("INSERT INTO desktop_log(session,kind,notice,created,outcome) VALUES(?,?,?,?,?)",(session,"DESKTOP_PROGRESS",notice,now,"PLAYING"))
        message=f"Zadanie {r['task']}. Zakończyłam {finished}. Przechodzę do {next_test}."
        if stage is not None:message+=f" Etap {stage} z {total}."
        message+=" Nadal potrzebuję dostępu do pulpitu."
        ok=self._play("DESKTOP_PROGRESS",r["task"],message)
        with self.q.db() as c:
            c.execute("UPDATE desktop_log SET outcome=? WHERE session=? AND notice=?",("PLAYED" if ok else "UNCERTAIN",session,notice))
            if ok:c.execute("UPDATE desktop_slot SET last_notice=? WHERE session=?",(self.clock(),session))
        return "PLAYED" if ok else "UNCERTAIN"
    def release(self,session,*,input_stopped):
        require(input_stopped is True,"confirm all owned input stopped before release")
        with self.q.db() as c:
            r=c.execute("SELECT * FROM desktop_slot WHERE session=?",(session,)).fetchone()
            require(r is not None and r["state"] in ("RESERVED","REQUEST_UNCERTAIN","RELEASE_UNCERTAIN"),"not current owner or handover in flight")
            require(not c.execute("SELECT 1 FROM desktop_log WHERE session=? AND outcome='PLAYING'",(session,)).fetchone(),"voice playback in flight; reconcile first")
            c.execute("UPDATE desktop_slot SET state='RELEASING',detail=NULL WHERE session=?",(session,))
        ok=self._play("DESKTOP_RELEASE",r["task"],"")
        with self.q.db() as c:
            c.execute("INSERT OR REPLACE INTO desktop_log(session,kind,notice,created,outcome) VALUES(?,?,?,?,?)",(session,"DESKTOP_RELEASE","release",self.clock(),"PLAYED" if ok else "UNCERTAIN"))
            if ok:c.execute("DELETE FROM desktop_slot WHERE session=? AND state='RELEASING'",(session,))
            else:c.execute("UPDATE desktop_slot SET state='RELEASE_UNCERTAIN',detail='input stopped; spoken release not confirmed' WHERE session=?",(session,))
        return "RELEASED" if ok else "RELEASE_UNCERTAIN"
    def recover(self,session,*,verified_quiet):
        """Explicit operator recovery, never a timer-based release."""
        require(verified_quiet is True,"verify physical input and previous voice process stopped")
        with self.q.db() as c:
            r=c.execute("SELECT * FROM desktop_slot WHERE session=?",(session,)).fetchone()
            require(r is not None,"not current owner")
            require(r["state"]!="RESERVED" or c.execute("SELECT 1 FROM desktop_log WHERE session=? AND outcome='PLAYING'",(session,)).fetchone(),"normal release required")
            c.execute("UPDATE desktop_log SET outcome='UNCERTAIN' WHERE session=? AND outcome='PLAYING'",(session,))
            c.execute("UPDATE desktop_slot SET state='RELEASE_UNCERTAIN',detail='operator verified no input; announce release' WHERE session=?",(session,))
        return self.release(session,input_stopped=True)

def clementine_voice(script=DEFAULT_NOTIFY):
    script=Path(script)
    def play(kind,task,message):
        require(script.is_file(),"local Clementine notify.py unavailable")
        cmd=[sys.executable,str(script),"decision"]
        if kind=="DESKTOP_PROGRESS":cmd+=["--message",message]
        elif re.fullmatch(r"[A-Za-z0-9_-]{1,32}",task):
            cmd+=["--action","controls" if kind=="DESKTOP_REQUEST" else "release","--agent-id",task]
        else:
            phrase="Puść proszę mysz i klawiaturę. Przejmuję teraz kontrolę nad komputerem." if kind=="DESKTOP_REQUEST" else "Zakończyłam testy wymagające pulpitu. Możesz znowu korzystać z komputera."
            cmd+=["--message",f"Zadanie {task}. {phrase}"]
        result=subprocess.run(cmd,cwd=script.parent,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=30,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        return result.returncode==0 and "NOTIFY_OK" in result.stdout.split()
    return play

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--home",type=Path,default=HOME)
    p.add_argument("--notify-script",type=Path,default=DEFAULT_NOTIFY)
    s=p.add_subparsers(dest="cmd",required=True)
    s.add_parser("status")
    r=s.add_parser("request");r.add_argument("project");r.add_argument("task")
    r=s.add_parser("progress");r.add_argument("session");r.add_argument("notice");r.add_argument("finished");r.add_argument("next_test");r.add_argument("--stage",type=int);r.add_argument("--total",type=int);r.add_argument("--periodic",action="store_true")
    for cmd in ("release","recover"):
        r=s.add_parser(cmd);r.add_argument("session");r.add_argument("--input-stopped",action="store_true",required=True)
    a=p.parse_args();a.home.mkdir(parents=True,exist_ok=True)
    desktop=Desktop(Queue(a.home/"queue.sqlite3"),clementine_voice(a.notify_script))
    try:
        if a.cmd=="status":result=desktop.status()
        elif a.cmd=="request":result=desktop.request(a.project,a.task)
        elif a.cmd=="progress":result=desktop.progress(a.session,a.notice,a.finished,a.next_test,a.stage,a.total,a.periodic)
        elif a.cmd=="release":result=desktop.release(a.session,input_stopped=a.input_stopped)
        else:result=desktop.recover(a.session,verified_quiet=a.input_stopped)
        print(json.dumps(result,ensure_ascii=True,indent=2))
        uncertain=(result in ("UNCERTAIN","RELEASE_UNCERTAIN") if isinstance(result,str)
                   else isinstance(result,dict) and result.get("state")=="REQUEST_UNCERTAIN")
        if uncertain:raise SystemExit(2)
    except ValueError as exc:
        print(str(exc),file=sys.stderr);raise SystemExit(2)

if __name__=="__main__":main()
