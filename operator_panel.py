"""Local manual-only operator panel. No browser automation or ChatGPT API."""
import argparse
import contextlib
import html
import json
import os
import secrets
import sqlite3
import subprocess
import threading
import time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from command_center import HOME, ID, REPO, Queue, git, poll, prompt, require, play_notices

PORT = 8876
CSS = """body{font:15px system-ui,sans-serif;background:#111827;color:#e5e7eb;margin:0}
main{max-width:1100px;margin:auto;padding:24px} h1{font-size:25px;margin:0} h2{font-size:18px;margin:0 0 12px}
section{background:#1e293b;border:1px solid #334155;padding:16px;margin:16px 0;border-radius:8px}
form{display:flex;flex-wrap:wrap;gap:8px;align-items:end;margin:8px 0} label{display:grid;gap:4px;font-size:13px}
label.check{display:flex;align-items:center} button,input,textarea{font:inherit;border:1px solid #64748b;border-radius:5px;padding:8px}
input,textarea{background:#0f172a;color:#fff;max-width:100%;box-sizing:border-box} button{background:#334155;color:#fff;cursor:pointer}
button.primary{background:#1d4ed8} button:disabled{opacity:.5;cursor:default} a{color:#93c5fd}
table{width:100%;border-collapse:collapse;overflow-wrap:anywhere} td,th{text-align:left;padding:9px;border-bottom:1px solid #334155;vertical-align:top}
td form{margin:0} .muted{color:#cbd5e1;font-size:13px} .alert{border-left:4px solid #f59e0b;padding:10px;background:#302819}
textarea{width:100%;min-height:130px} .state{font-weight:bold} .scroll{overflow-x:auto} details{margin:12px 0}
input[type=checkbox]{width:auto} .header{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
"""
COPY_JS = """document.addEventListener('click',async e=>{if(e.target.id!=='copy')return;const t=document.getElementById('message');try{await navigator.clipboard.writeText(t.value);e.target.textContent='Skopiowano';}catch{t.focus();t.select();e.target.textContent='Naciśnij Ctrl+C';}});"""

def esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)

class Operator:
    def __init__(self, home, fixture=False):
        self.home = Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        self.fixture = fixture
        self.q = Queue(self.home / "operator-queue.sqlite3")
        self.config_path = self.home / "operator.json"
        self.config = json.loads(self.config_path.read_text(encoding="utf-8")) if self.config_path.exists() else {"sources": [], "voice_files": {}}
        self.csrf = secrets.token_urlsafe(32)
        self.lock = threading.RLock()
        self.poll_status = {}
        self.stop = threading.Event()

    def save(self):
        tmp = self.config_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.config, indent=2), encoding="utf-8")
        tmp.replace(self.config_path)

    def source(self, project, repo, branch, directory):
        require(bool(ID.fullmatch(project) and REPO.fullmatch(repo) and ID.fullmatch(branch)), "Nieprawidłowy projekt, repozytorium lub gałąź.")
        import re
        require(bool(re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", directory)), "Nieprawidłowy katalog zdarzeń.")
        with self.lock:
            require(self.q.state()["paused"], "Najpierw włącz pauzę globalną.")
            require(not any(s["project"] == project for s in self.config["sources"]), "Źródło projektu już istnieje.")
            checkout = self.home / ("source-" + project)
            remote = "https://github.com/" + repo + ".git"
            if not checkout.exists():
                checkout.mkdir()
            if not (checkout / ".git").exists():
                require(not any(checkout.iterdir()), "Katalog źródła nie jest pusty.")
                subprocess.run(["git", "init", "-q", str(checkout)], check=True, timeout=30, capture_output=True)
            remotes = git(checkout, "remote").splitlines()
            if "origin" not in remotes:
                subprocess.run(["git", "-C", str(checkout), "remote", "add", "origin", remote], check=True, timeout=30, capture_output=True)
            require(git(checkout, "remote", "get-url", "origin") == remote, "Inne repozytorium w lokalnym źródle.")
            self.config["sources"].append({"project": project, "repository": repo, "branch": branch, "event_directory": directory, "checkout": str(checkout)})
            self.save()

    def poll_all(self):
        with self.lock:
            for src in self.config["sources"]:
                try:
                    self.poll_status[src["project"]] = poll(self.q, src)
                except (ValueError, subprocess.SubprocessError, OSError, KeyError, TypeError) as exc:
                    self.poll_status[src["project"]] = {"error": type(exc).__name__}
            if not self.fixture and self.config.get("voice_files"):
                try:
                    play_notices(self.q, self.config["voice_files"], include_reports=True)
                except (ImportError, OSError, ValueError):
                    self.poll_status["voice"] = {"error": "voice unavailable"}

    def monitor(self):
        while not self.stop.is_set():
            self.poll_all()
            self.stop.wait(30)

    def snapshot(self):
        with self.q.db() as c:
            paused = c.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[0] == "1"
            agents = [dict(x) for x in c.execute("SELECT * FROM agents ORDER BY project,id")]
            events = [dict(x) for x in c.execute("SELECT e.*,a.url,a.state AS agent_state FROM events e JOIN agents a ON e.project=a.project AND e.recipient=a.id ORDER BY e.seq DESC")]
            projects = {x[0] for x in c.execute("SELECT project FROM project_pauses")}
            locks = [dict(x) for x in c.execute("SELECT * FROM resource_locks ORDER BY resource")]
            history = [dict(x) for x in c.execute("SELECT at,event,action FROM log ORDER BY seq DESC LIMIT 50")]
        return paused, agents, events, projects, locks, history

    def action(self, f):
        a = f.get("action", "")
        if a == "register":
            self.q.register(f["project"], f["agent"], f["url"], self.fixture)
        elif a == "source":
            self.source(f["project"], f["repo"], f["branch"], f["directory"])
        elif a == "pause":
            self.q.pause(f["value"] == "1")
        elif a == "project":
            self.q.pause_project(f["project"], f["value"] == "1")
        elif a == "resource":
            self.q.require_resource(f["project"], f["agent"], f["resource"])
        elif a == "claim":
            require(f.get("ready") == "yes", "Potwierdź gotowość odbiorcy.")
            with self.q.db() as c:
                row = c.execute("SELECT a.url FROM events e JOIN agents a ON e.project=a.project AND e.recipient=a.id WHERE e.id=?", (f["event"],)).fetchone()
            require(row is not None, "Nieznane zdarzenie.")
            require(self.q.claim(self.fixture, {row["url"]}, self.config.get("max_deliveries"), event_id=f["event"]) is not None,
                    "Zdarzenie niedostępne: pauza, aktywny odbiorca, blokada, limit lub okres ponowienia.")
        elif a == "finish":
            require(f.get("checked") == "yes", "Potwierdź rzeczywisty wynik.")
            self.q.finish(f["event"], f["lease"], f["outcome"])
        elif a == "reconcile":
            require(f.get("checked") == "yes", "Najpierw sprawdź stan rozmowy.")
            self.q.reconcile(f["event"], f["outcome"])
        elif a == "poll":
            self.poll_all()
        elif a == "voice":
            import re
            with self.lock:
                paths = {k: f.get(k, "").strip() for k in ("REPORT_READY", "BLOCKED", "UNCERTAIN")}
                require(all(not v or re.fullmatch(r"[A-Za-z]:[\\/].+\.wav", v, re.I) for v in paths.values()), "Wprowadź pełną lokalną ścieżkę WAV.")
                self.config["voice_files"] = {k:v for k,v in paths.items() if v}
                self.save()
        else:
            raise ValueError("Nieznana operacja.")

    def form(self, action, body, **fields):
        hidden = {"csrf": self.csrf, "action": action, **fields}
        return '<form method="post" action="/">' + "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k,v in hidden.items()) + body + '</form>'

    @staticmethod
    def field(name, label, value="", required=True):
        return f'<label>{esc(label)}<input name="{esc(name)}" value="{esc(value)}" {"required" if required else ""}></label>'

    @staticmethod
    def button(label, primary=False, disabled=False, **attrs):
        more = "".join(f' {esc(k)}="{esc(v)}"' for k,v in attrs.items())
        return f'<button {"class=primary" if primary else ""} {"disabled" if disabled else ""}{more}>{esc(label)}</button>'

    @staticmethod
    def chat(url):
        return f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">Otwórz rozmowę</a>'

    def render(self, message=""):
        paused, agents, events, projects, locks, history = self.snapshot()
        with self.lock:
            sources = list(self.config["sources"])
            voice = dict(self.config.get("voice_files", {}))
            status = dict(self.poll_status)
        b, f, field = self.button, self.form, self.field
        all_projects = sorted({a["project"] for a in agents} | {s["project"] for s in sources} | projects)
        current = next((e for e in events if e["state"] == "DISPATCHING"), None)
        out = ['<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AST Command Center</title><style>'+CSS+'</style><script src="/copy.js" defer></script><main>',
               '<div class="header"><h1>AST Command Center · panel ręczny</h1><a href="/">Odśwież</a></div>',
               '<p class="muted">Tylko ręczne dostarczanie. Nie wysyła wiadomości do ChatGPT. Zdarzenia GitHub są sprawdzane co 30 s; odśwież widok przed kolejną wysyłką.</p>',
               '<section><div class="header"><h2>Globalnie: '+("PAUSED" if paused else "RUNNING")+'</h2>'+f("pause",b("Wznów" if paused else "Wstrzymaj",True),value="0" if paused else "1")+f("poll",b("Sprawdź GitHub teraz"))+'</div>']
        if message:
            out.append('<p role="status" class="alert">'+esc(message)+'</p>')
        out.append('<p class="muted">Pauza blokuje nowe rezerwacje, nie cofa już skopiowanej wiadomości. Wstrzymaj przed rekoncyliacją.</p></section>')
        if current:
            out.append('<section><h2>1. Aktywna rezerwacja: '+esc(current["id"])+'</h2><p>'+esc(current["project"]+" / "+current["recipient"])+' · '+self.chat(current["url"])+'</p><p>Sprawdź, czy rozmowa nadal jest gotowa. Skopiuj wiadomość, wklej i wyślij samodzielnie. Nie wysyłaj ponownie, jeśli wynik jest niepewny. W razie pauzy nie wysyłaj nowej wiadomości.</p><textarea id="message" readonly>'+esc(prompt(json.loads(current["body"])))+'</textarea><button type="button" id="copy">Kopiuj wiadomość</button>'+f("finish",'<label class="check"><input type="checkbox" name="checked" value="yes" required> Sprawdziłem rzeczywisty wynik</label>'+''.join(b(t,primary=(v=="SENT"),name="outcome",value=v) for v,t in [("SENT","Wysłano"),("NOT_SENT","Na pewno nie wysłano"),("UNCERTAIN","Niepewne")]),event=current["id"],lease=current["lease"])+'</section>')
        out.append('<section><h2>2. Kolejka i rekoncyliacja</h2><div class="scroll"><table><thead><tr><th>Zdarzenie / typ</th><th>Odbiorca</th><th>Stan</th><th>Operacja</th></tr></thead><tbody>')
        active = [e for e in reversed(events) if e["state"] not in ("DELIVERED","RECORDED")]
        visible = active + [e for e in events if e["state"] in ("DELIVERED","RECORDED")][:30]
        for e in visible:
            body = json.loads(e["body"])
            op = ""
            if e["state"] == "QUEUED":
                disabled = paused or current is not None or e["project"] in projects or e["agent_state"] != "IDLE" or e["retry_after"] > time.time()
                op = self.chat(e["url"]) + f("claim", '<label class="check"><input type="checkbox" name="ready" value="yes" required> Agent gotowy</label>'+b("Rezerwuj",True,disabled),event=e["id"])
            elif e["state"] == "UNCERTAIN":
                op = self.chat(e["url"]) + f("reconcile",'<label class="check"><input type="checkbox" name="checked" value="yes" required> Sprawdziłem rozmowę</label>'+b("Wysłano",disabled=not paused,name="outcome",value="SENT")+b("Nie wysłano",disabled=not paused,name="outcome",value="NOT_SENT"),event=e["id"])
            elif e["state"] == "BLOCKED":
                op = '<span class="muted">Wymagana decyzja; brak wysyłki.</span>'
            from urllib.parse import quote
            doc = body["document"]
            link = "https://github.com/"+doc["repository"]+"/blob/"+doc["commit"]+"/"+quote(doc["path"],safe="/")
            out.append(f'<tr><td><a href="{esc(link)}" target="_blank" rel="noopener noreferrer">{esc(e["id"])}</a><br><span class="muted">{esc(body["type"])}</span></td><td>{esc(e["project"])} / {esc(e["recipient"])}<br><span class="muted">{esc(e["agent_state"])}</span></td><td class="state">{esc(e["state"])}<br><span class="muted">{esc(e["detail"])}</span></td><td>{op}</td></tr>')
        if not visible: out.append('<tr><td colspan="4">Brak zdarzeń. Zarejestruj agentów i źródło projektu.</td></tr>')
        out.append('</tbody></table></div></section><section><h2>3. Projekty i agenci</h2>')
        for p in all_projects:
            out.append(f'<div class="header"><strong>{esc(p)} · {"PAUSED (projekt)" if p in projects else "PAUSED (globalnie)" if paused else "RUNNING"}</strong>'+f("project",b("Wznów projekt" if p in projects else "Wstrzymaj projekt"),project=p,value="0" if p in projects else "1")+'</div>')
        out.append('<div class="scroll"><table><tr><th>Projekt / agent</th><th>Stan</th><th>Korelacja</th><th>Rozmowa</th></tr>')
        for a in agents:
            out.append(f'<tr><td>{esc(a["project"])} / {esc(a["id"])}</td><td>{esc(a["state"])}</td><td>{esc(a["correlation"])}</td><td>{self.chat(a["url"])}</td></tr>')
        out.append('</table></div>'+f("register",field("project","Projekt")+field("agent","Agent ID")+field("url","URL istniejącej rozmowy")+b("Zarejestruj",True)))
        out.append('<details><summary>Blokady zasobów</summary><p>'+esc("; ".join(x["resource"]+" → "+x["project"]+"/"+x["agent"] for x in locks) or "Brak aktywnych blokad")+'</p>'+f("resource",field("project","Projekt")+field("agent","Agent")+field("resource","Zasób")+b("Przypisz (w pauzie)"))+'</details></section>')
        out.append('<section><h2>4. Źródła GitHub</h2><p class="muted">Osobne lokalne repozytorium bez checkoutu. Zarejestruj nadawców i odbiorców przed wznowieniem.</p>')
        for s in sources:
            st = status.get(s["project"], {})
            out.append('<p>'+esc(s["project"]+" · "+s["repository"]+" · "+s["branch"]+"/"+s["event_directory"])+'<br><span class="muted">'+esc(json.dumps(st,ensure_ascii=False))+'</span></p>')
        out.append(f("source",field("project","Projekt")+field("repo","owner/repo")+field("branch","Gałąź","main")+field("directory","Katalog zdarzeń","events")+b("Dodaj źródło (w pauzie)",True))+'</section>')
        out.append('<section><details><summary>Powiadomienia WAV (Clementine) i historia</summary>'+f("voice","".join(field(k,k,voice.get(k,""),False) for k in ("REPORT_READY","BLOCKED","UNCERTAIN"))+b("Zapisz WAV"))+'<p class="muted">Puste ścieżki wyłączają dźwięk. Historia ostatnich 50 operacji:</p><table>')
        for h in history: out.append(f'<tr><td>{esc(h["at"])}</td><td>{esc(h["event"])}</td><td>{esc(h["action"])}</td></tr>')
        out.append('</table></details></section></main></html>')
        return "".join(out)

def make_server(operator, port=PORT):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def respond(self, code, body, content_type="text/html; charset=utf-8"):
            raw = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            # Chrome uses this policy for the Origin of native form POSTs.
            # Keep same-origin requests usable without disclosing referrers
            # to external conversation links or weakening Origin/CSRF checks.
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        def host_ok(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
        def do_GET(self):
            if not self.host_ok(): return self.respond(403, "Forbidden")
            if self.path == "/": return self.respond(200, operator.render())
            # Only the observed link decoration is accepted, only on GET /.
            # Render the same panel without reflecting or interpreting the value.
            if self.path.startswith("/?") and len(self.path) <= 1024:
                try:
                    query = parse_qs(self.path[2:], keep_blank_values=True,
                                     strict_parsing=True, max_num_fields=1)
                except ValueError:
                    query = {}
                if (set(query) == {"utm_source"} and len(query["utm_source"]) == 1
                        and 0 < len(query["utm_source"][0]) <= 256):
                    return self.respond(200, operator.render())
            if self.path == "/copy.js": return self.respond(200, COPY_JS, "text/javascript; charset=utf-8")
            return self.respond(404, "Not found")
        def do_POST(self):
            if not self.host_ok() or self.path != "/": return self.respond(403, "Forbidden")
            if self.headers.get("Origin") != f"http://127.0.0.1:{self.server.server_port}":
                return self.respond(403,"Forbidden")
            try:
                require(self.headers.get_content_type() == "application/x-www-form-urlencoded","Invalid content type")
                length = int(self.headers.get("Content-Length","0"))
                require(0 < length <= 16384, "Invalid request length")
                fields = parse_qs(self.rfile.read(length).decode("utf-8"), keep_blank_values=True, max_num_fields=24)
                require(all(len(v)==1 for v in fields.values()),"Duplicate field")
                f = {k:v[0] for k,v in fields.items()}
                if not secrets.compare_digest(f.get("csrf",""), operator.csrf): return self.respond(403,"Forbidden")
                operator.action(f)
                return self.respond(200, operator.render("Operacja wykonana."))
            except ValueError as exc:
                return self.respond(400, operator.render("Nie wykonano: "+str(exc)))
            except (KeyError, OSError, subprocess.SubprocessError, TypeError, sqlite3.IntegrityError) as exc:
                return self.respond(400, operator.render("Nie wykonano: "+type(exc).__name__))
    return ThreadingHTTPServer(("127.0.0.1",port),Handler)

@contextlib.contextmanager
def exclusive_home(home):
    """OS releases this lock on exit/crash; prevent recovery of a running panel."""
    home.mkdir(parents=True, exist_ok=True)
    with (home / "operator.lock").open("a+b") as lock:
        if lock.tell() == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise RuntimeError("Panel already running for this data directory.") from None
        else:
            import fcntl
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise RuntimeError("Panel already running for this data directory.") from None
        yield

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--home",type=Path,default=HOME/"operator")
    parser.add_argument("--port",type=int,default=PORT)
    parser.add_argument("--open",action="store_true",help="Open browser only when explicitly launched by operator")
    args = parser.parse_args()
    require(args.port != 8765, "Port 8765 is reserved for old POC.")
    with exclusive_home(args.home):
        operator = Operator(args.home)
        # Bind before recovery: an existing panel on this port must not be disrupted.
        with make_server(operator,args.port) as server:
            operator.q.recover()
            threading.Thread(target=operator.monitor,daemon=True).start()
            url = f"http://127.0.0.1:{server.server_port}/"
            print("AST Command Center — PAUSED — "+url,flush=True)
            if args.open:
                import webbrowser
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                operator.stop.set()

if __name__ == "__main__":
    main()
