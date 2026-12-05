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
from urllib.parse import parse_qs, quote

from command_center import HOME, ID, REPO, Queue, git, poll, require, play_notices, valid_branch
import turn_budget as budget
from agent_monitor import Monitor, QueueResumeHooks, Tick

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
    def __init__(self, home, fixture=False, *, fixture_adapter=None, fixture_sources=None,
                 fixture_turn_end=None, fixture_lifecycle_clear=None, recipient_preview=None,
                 closed_report_trial=False, pinned_readonly=False, actual_task_trial=False):
        # Internal disposable-fixture injection only. No CLI, HTTP or
        # persisted setting enables external execution. Live stays closed.
        injected=any(x is not None for x in (fixture_adapter,fixture_sources,fixture_turn_end,fixture_lifecycle_clear))
        require(not injected or (fixture is True
                and ((fixture_adapter is None)!=(fixture_sources is None))
                and callable(fixture_turn_end) and callable(fixture_lifecycle_clear)),
                "only complete, explicitly isolated fixture transport is supported")
        if fixture_sources is not None:
            require(type(fixture_sources) is dict
                    and set(fixture_sources) in (
                        {"observe_fixture","bind_fixture","invoke_fixture","receipt_fixture"},
                        {"observe_fixture","bind_fixture","invoke_fixture","witness_fixture"})
                    and all(callable(v) for v in fixture_sources.values()),
                    "exact fixture source set required")
        # Explicit test-only dependency; never read it from config, HTTP or CLI.
        self.home = Path(home)
        if recipient_preview is not None:
            from recipient_preview import FixturePreview
            require(fixture is True and not injected and type(recipient_preview) is FixturePreview,
                    "recipient preview requires an isolated manual fixture")
            require(not self.home.exists() or (self.home.is_dir() and not any(self.home.iterdir())),
                    "recipient preview requires a fresh fixture home")
        # DEC-012/013: explicit one-pilot import; never config/HTTP.
        # Only a fresh owned OS temp home with no existing Queue is admitted.
        self._closed_report_trial = closed_report_trial is True
        self._pinned_readonly = pinned_readonly is True
        self._actual_task_trial = actual_task_trial is True
        require(not (self._closed_report_trial and self._actual_task_trial),
                "pinned preview modes are exclusive")
        require(not self._pinned_readonly or self._closed_report_trial or self._actual_task_trial,
                "pinned read-only requires a pinned trial")
        require(not self._actual_task_trial or self._pinned_readonly,
                "actual task trial requires read-only")
        self._closed_report = None
        self._closed_report_source = None
        self._actual_task = None
        if self._closed_report_trial or self._actual_task_trial:
            import tempfile
            root = self.home.resolve()
            require(fixture is False and not injected and recipient_preview is None,
                    "closed report trial requires ordinary manual panel")
            require(root.name == "home" and root.parent.parent == Path(tempfile.gettempdir()).resolve()
                    and root.parent.name.startswith("cc-report-read-01-")
                    and root.parent.is_dir()
                    and (not root.exists() or (root.is_dir() and
                         {p.name for p in root.iterdir()} <= {"operator.lock"})),
                    "closed report trial requires fresh owned temp home")
        self._recipient_preview = recipient_preview
        self.home.mkdir(parents=True, exist_ok=True)
        self.fixture = fixture
        self.q = Queue(self.home / "operator-queue.sqlite3")
        self.config_path = self.home / "operator.json"
        self.config = json.loads(self.config_path.read_text(encoding="utf-8")) if self.config_path.exists() else {"sources": [], "voice_files": {}}
        self.csrf = secrets.token_urlsafe(32)
        self.lock = threading.RLock()
        self.poll_status = {}
        self.stop = threading.Event()
        if fixture_sources is not None:
            from cc_shared_transport import SharedMV3Adapter
            # The C2 adapter is composed here AFTER the sole Queue is opened.
            # No public constructor path installs a real browser source.
            sources=dict(fixture_sources)
            if "witness_fixture" in sources:
                from cc_receipt_source import ReceiptSource
                # Existing trusted fixture Git configuration, same Queue.
                # This is not a production source or a public enable switch.
                sources["receipt_source"]=ReceiptSource(self.q,self.config["sources"],
                    witness_reader=sources.pop("witness_fixture"))
            fixture_adapter=SharedMV3Adapter(self.q,fixture_only=True,**sources)
        self.dispatcher = Monitor(self.q, fixture_adapter, fixture=injected,
            resume_hooks=QueueResumeHooks(fixture_lifecycle_clear) if injected else None,
            fixture_turn_end=fixture_turn_end,stop_event=self.stop)
        self._fixture_dispatch=injected
        self._runtime_lock=threading.Lock()
        self._runtime_thread=None
        self._runtime_status=Tick("MANUAL_ONLY" if not injected else "STOPPED")

    def save(self):
        tmp = self.config_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.config, indent=2), encoding="utf-8")
        tmp.replace(self.config_path)

    def source(self, project, repo, branch, directory):
        require(bool(ID.fullmatch(project) and REPO.fullmatch(repo) and valid_branch(branch)), "Nieprawidłowy projekt, repozytorium lub gałąź.")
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
                    from cooperative import invalidate
                    invalidate(self.q,src["project"])
                    self.poll_status[src["project"]] = {"error": type(exc).__name__}
            if not self.fixture and self.config.get("voice_files"):
                try:
                    play_notices(self.q, self.config["voice_files"], include_reports=True)
                except (ImportError, OSError, ValueError):
                    self.poll_status["voice"] = {"error": "voice unavailable"}

    def monitor(self):
        # One loop owns Git polling and the existing dispatcher. In normal
        # mode tick is MANUAL_ONLY; no adapter/observation is invoked.
        next_poll=0.0
        terminal={"RECONCILE_REQUIRED","RESUME_POLICY_ERROR","BUDGET_REQUIRED"}
        try:
            while not self.stop.is_set():
                now=time.monotonic()
                if now>=next_poll:
                    self.poll_all()
                    with self.q.db() as c:
                        cooperative_enabled=c.execute("SELECT 1 FROM cc_coop_sources LIMIT 1").fetchone() is not None
                    next_poll=time.monotonic()+(5 if cooperative_enabled else 30)
                if self.stop.is_set():
                    break
                tick=self.dispatcher.tick()
                self._runtime_status=tick
                if tick.status in terminal:
                    self.q.pause(True)
                    return
                self.stop.wait(0.1 if self._fixture_dispatch else max(0.1,next_poll-time.monotonic()))
        except Exception:
            self._runtime_status=Tick("RECONCILE_REQUIRED")
            self.q.pause(True)

    @contextlib.contextmanager
    def running(self):
        """Caller holds existing exclusive_home lock and bound server.
        A stopped owner cannot be restarted in place; reopen/recover under
        the same OS lock. Join before letting that lock go.
        """
        with self._runtime_lock:
            require(self._runtime_thread is None and not self.stop.is_set(),"runtime already started")
            self.q.recover()
            self._runtime_thread=threading.Thread(target=self.monitor,name="cc-shared-runtime",daemon=False)
            self._runtime_thread.start()
        try:
            yield self
        finally:
            self.stop.set()
            try:
                # Any HTTP mutation already admitted completes first;
                # no later action can unpause during shutdown.
                with self._runtime_lock:
                    self.q.pause(True)
            finally:
                self._runtime_thread.join()
            # Preserve terminal reconciliation state; do not imply recovery.
            if self._runtime_status.status not in {"RECONCILE_REQUIRED","RESUME_POLICY_ERROR","BUDGET_REQUIRED"}:
                self._runtime_status=Tick("STOPPED")

    def runtime_status(self):
        # Metadata only; not a readiness observation or authorization.
        return self._runtime_status.status

    def snapshot(self, *, with_budget=False, with_next=False):
        with self.q.db() as c:
            # Render uses one consistent snapshot; the connection cannot write.
            c.execute("PRAGMA query_only=ON")
            paused = budget.paused(c)
            agents = [dict(x) for x in c.execute("SELECT * FROM agents ORDER BY project,id")]
            events = [dict(x) for x in c.execute("SELECT e.*,a.url,a.state AS agent_state FROM events e JOIN agents a ON e.project=a.project AND e.recipient=a.id ORDER BY e.seq DESC")]
            projects = {x[0] for x in c.execute("SELECT project FROM project_pauses")}
            locks = [dict(x) for x in c.execute("SELECT * FROM resource_locks ORDER BY resource")]
            history = [dict(x) for x in c.execute("SELECT at,event,action FROM log ORDER BY seq DESC LIMIT 50")]
            if with_budget:
                guard=budget.status(c)
                assigned={(x["project"],x["agent"]):x["role"] for x in c.execute("SELECT * FROM cc_turn_roles")}
                result = paused, agents, events, projects, locks, history, guard, assigned
                if with_next:
                    candidate = None
                    if not self._fixture_dispatch and not self.stop.is_set():
                        candidate = self.q._select_claim(c,self.fixture,max_deliveries=self.config.get("max_deliveries"))
                    return (*result, dict(candidate) if candidate is not None else None)
                return result
        return paused, agents, events, projects, locks, history

    def prepare_shutdown(self, confirmed):
        """Stop the existing manual owner for maintenance, without new effects."""
        with self._runtime_lock:
            require(not self.stop.is_set(), "runtime stopping")
            require(not self._fixture_dispatch, "fixture runtime owns its lifecycle")
            require(confirmed is True, "Potwierdź zatrzymanie panelu.")
            paused, agents, events, _, _, _, guard, _ = self.snapshot(with_budget=True)
            require(paused, "Najpierw włącz pauzę globalną.")
            require(guard["consistent"] and not guard["reservations"]
                    and all(a["state"] == "IDLE" for a in agents)
                    and not any(e["state"] in {"DISPATCHING", "UNCERTAIN"} for e in events),
                    "Najpierw rozlicz aktywne lub niepewne tury.")
            # Same admission lock as HTTP mutations. The owning main context
            # joins its existing worker before releasing the OS home lock.
            self.stop.set()

    def action(self, f):
        with self._runtime_lock:
            require(not self.stop.is_set(),"runtime stopping")
            return self._action(f)

    def _action(self, f):
        require(not self._pinned_readonly, "Pinned report is read-only.")
        a = f.get("action", "")
        # One writer of dispatch effects. A disposable fixture runtime may
        # not race the manual copy/settlement controls in this panel.
        if self._fixture_dispatch:
            require(a not in {"claim","finish","reconcile","budget-manual-start",
                              "budget-confirm-end","budget-manual-cancel"},
                    "fixture runtime owns dispatch; stop and reopen manual operator for reconciliation")
        if a == "register":
            self.q.register(f["project"], f["agent"], f["url"], self.fixture)
        elif a == "source":
            self.source(f["project"], f["repo"], f["branch"], f["directory"])
        elif a == "cooperative-enable":
            from cooperative import enable
            require(not self.fixture and f.get("checked")=="yes","Potwierdź zaufanie do raportów projektu.")
            with self.lock:
                src=next((s for s in self.config["sources"] if s["project"]==f["project"]),None)
                require(src is not None,"Brak źródła projektu.")
                enable(self.q,src)
        elif a == "pause":
            self.q.pause(f["value"] == "1")
        elif a == "budget-enable":
            require(f.get("checked")=="yes","Potwierdź rozliczenie wszystkich tur zespołu.")
            self.q.enable_turn_budget(int(f["maximum"]))
        elif a == "budget-role":
            self.q.set_turn_role(f["project"],f["agent"],f["role"])
        elif a == "budget-confirm-end":
            self.q.confirm_turn_end(f["project"],f["agent"],f["correlation"],
                                    operator_confirmed_inactive=f.get("checked")=="yes")
        elif a == "budget-manual-start":
            self.q.reserve_manual_turn(f["project"],f["agent"],f["task"],f["correlation"],
                                       operator_confirmed=f.get("checked")=="yes")
        elif a == "budget-manual-cancel":
            self.q.cancel_manual_turn(f["project"],f["agent"],f["correlation"],
                                      operator_confirmed_no_effect=f.get("checked")=="yes")
        elif a == "service-limit":
            self.q.record_service_limit()
        elif a == "service-clear":
            self.q.clear_service_limit(operator_confirmed=f.get("checked")=="yes")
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

    def manual_claim_form(self, event, *, disabled=False):
        return self.chat(event["url"]) + self.form("claim",
            '<label class="check"><input type="checkbox" name="ready" value="yes" required> Agent gotowy — deklaracja operatora</label>'
            + self.button("Rezerwuj",True,disabled),event=event["id"])

    @staticmethod
    def document_link(body):
        from urllib.parse import quote
        doc = body["document"]
        return "https://github.com/"+doc["repository"]+"/blob/"+doc["commit"]+"/"+quote(doc["path"],safe="/")

    def import_closed_report(self, checkout, pin):
        """One explicit, pinned local Git read, not an event or readiness source."""
        from closed_coop_report import FINAL, read_closed_report
        require(self._closed_report_trial and not self.fixture and not self._fixture_dispatch,
                "closed report trial not enabled")
        require(pin == FINAL, "closed report final pin mismatch")
        source = Path(checkout).resolve(strict=True)
        with self.lock:
            require(self.runtime_status() == "MANUAL_ONLY" and self.config == {"sources": [], "voice_files": {}}
                    and not self.config_path.exists(),
                    "closed report trial requires empty manual configuration")
            if self._closed_report is not None:
                require(source == self._closed_report_source, "closed report source already fixed")
                return self._closed_report
            view = read_closed_report(source, pin)
            self._closed_report = view
            self._closed_report_source = source
            return view

    def import_actual_task(self, checkout, pin):
        from actual_task_preview import read_actual_task
        require(self._actual_task_trial and self._pinned_readonly and not self.fixture
                and not self._fixture_dispatch, "actual task trial not enabled")
        with self.lock:
            require(self._actual_task is None and self.runtime_status()=="MANUAL_ONLY"
                    and self.config=={"sources": [], "voice_files": {}}
                    and not self.config_path.exists(),
                    "actual task requires one import in empty manual configuration")
            self._actual_task = read_actual_task(checkout,pin)

    def render_actual_task(self):
        with self.lock:
            e = self._actual_task
        if not self._actual_task_trial or e is None:
            return ""
        return "".join((
            '<section id="actual-task-preview"><h2>Aktualny przypięty przydział (DEC-014)</h2>',
            '<p>Projekt: '+esc(e["project_id"])+' · Nadawca: '+esc(e["sender"])+' → Odbiorca logiczny: '+esc(e["recipient"])+'</p>',
            '<p>Zdarzenie: '+esc(e["event_id"])+' · Zadanie: '+esc(e["task_id"])+' · Korelacja: '+esc(e["correlation_id"])+'</p>',
            '<p>Stan przydziału: <strong>PRZYDZIELONE</strong> (TASK_ASSIGNED v2)</p>',
            '<p>READY: <strong>BRAK POTWIERDZENIA</strong></p>',
            '<p>ODEBRANE: <strong>BRAK POTWIERDZENIA</strong></p>',
            '<p>GOTOWE: <strong>BRAK POTWIERDZENIA</strong></p>',
            '<p><a href="'+esc(self.document_link(e))+'" target="_blank" rel="noopener noreferrer">Przypięty dokument zadania</a></p>',
            '<p class="muted">Tylko podgląd źródła. Nie potwierdza doręczenia ani gotowości rozmowy; nie rezerwuje kolejki i nie wysyła wiadomości.</p></section>'))

    def render_closed_report(self):
        with self.lock:
            view = self._closed_report
        if not self._closed_report_trial or view is None:
            return ""
        return "".join((
            '<section id="closed-coop-report"><h2>Raport kooperacyjny GitHub (zamknięta próba DEC-010)</h2>',
            '<p class="muted">Odrębne od deklaracji operatora. Wyłącznie odczyt przypiętego raportu; brak automatyzacji i dowodu gotowości platformy lub dostawy. Nie zwalnia kolejki.</p>',
            '<p>Odbiorca: '+esc(view.recipient)+' · Zadanie: '+esc(view.task)+' · Korelacja: '+esc(view.correlation)+'</p>',
            '<p>Historia: <strong>READY</strong> → <strong>ODEBRANE</strong> → <strong>GOTOWE</strong></p>',
            '<p>Przydział zamknięty · <strong>ready=false</strong> · brak następnego przydziału.</p>',
            '<p><a href="'+esc(view.result_link)+'" target="_blank" rel="noopener noreferrer">Przypięty wynik</a></p></section>'))

    def render_recipient_preview(self):
        if not self.fixture or self._fixture_dispatch or self._recipient_preview is None:
            return ""
        from recipient_preview import project
        data = self._recipient_preview
        view = project(data)
        out = ['<section id="recipient-preview"><h2>Deklaracja odbiorcy (dane testowe)</h2>',
               '<p class="muted">Odrębne od deklaracji operatora. Wyłącznie lokalne fixture; nie jest to dowód dostawy, gotowości ani końca tury.</p>',
               '<p>Zadanie: '+esc(data.task_id)+' · Odbiorca: '+esc(data.recipient)+'</p>',
               '<p>Odbiór: <strong>'+esc(view.receipt)+'</strong> — deklaracja odbiorcy</p>',
               '<p>Stan końcowy: <strong>'+esc(view.terminal)+'</strong></p>']
        if view.result_link:
            out.append('<p><a href="'+esc(view.result_link)+'" target="_blank" rel="noopener noreferrer">Przypięty commit wyniku</a></p>')
        if view.reason:
            out.append('<p>Powód: '+esc(view.reason)+'</p>')
        for error in view.errors:
            out.append('<p class="alert">Błąd danych: '+esc(error)+'</p>')
        return "".join(out)+'</section>'

    def render(self, message=""):
        if self._pinned_readonly:
            # No actionable ordinary controls or misleading next-task hints.
            # Same renderer for the already validated, immutable projection.
            paused, agents, events, _, _, _, guard, _ = self.snapshot(with_budget=True)
            out = ['<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AST Command Center</title><style>'+CSS+'</style><main>',
                   '<div class="header"><h1>AST Command Center · '+("przypięty przydział" if self._actual_task_trial else "przypięty raport")+', tylko odczyt</h1><a href="/">Odśwież</a></div>',
                   '<section><h2>Globalnie: '+("PAUSED" if paused else "RUNNING")+'</h2>',
                   '<p class="muted">Runtime: '+esc(self.runtime_status())+' · live admission zamknięte.</p>',
                   '<p>Brak źródeł zdarzeń i wysyłek. Dozwolone wyłącznie odczyt i zamknięcie.</p>']
            if message:
                out.append('<p role="status" class="alert">'+esc(message)+'</p>')
            settled = (paused and guard["consistent"] and not guard["reservations"]
                       and all(a["state"]=="IDLE" for a in agents)
                       and not any(e["state"] in {"DISPATCHING","UNCERTAIN"} for e in events))
            out.append(self.form("shutdown", '<label class="check"><input type="checkbox" name="checked" value="yes" required> Potwierdzam zatrzymanie panelu</label>'
                                 +self.button("Zatrzymaj panel",disabled=not settled)))
            out.append('</section>')
            out.append(self.render_actual_task() if self._actual_task_trial else self.render_closed_report())
            out.append('</main></html>')
            return "".join(out)
        paused, agents, events, projects, locks, history, guard, assigned, candidate = self.snapshot(with_budget=True,with_next=True)
        with self.lock:
            sources = list(self.config["sources"])
            voice = dict(self.config.get("voice_files", {}))
            status = dict(self.poll_status)
        b, f, field = self.button, self.form, self.field
        from cooperative import eligible as cooperative_eligible
        with self.q.db() as c:
            cooperative_blocked={e["id"] for e in events if e["state"]=="QUEUED" and not cooperative_eligible(c,self.q,e)}
        all_projects = sorted({a["project"] for a in agents} | {s["project"] for s in sources} | projects)
        current = next((e for e in events if e["state"] == "DISPATCHING"), None)
        out = ['<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AST Command Center</title><style>'+CSS+'</style><script src="/copy.js" defer></script><main>',
               '<div class="header"><h1>AST Command Center · panel ręczny</h1><a href="/">Odśwież</a></div>',
               '<p class="muted">Tylko ręczne dostarczanie. Nie wysyła wiadomości do ChatGPT. Zdarzenia GitHub: co 30 s, po włączeniu raportów kooperacyjnych co 5 s. Odśwież widok przed wysyłką.</p>',
               '<section><div class="header"><h2>Globalnie: '+("PAUSED" if paused else "RUNNING")+'</h2>'+f("pause",b("Wznów" if paused else "Wstrzymaj",True,disabled=guard["service_limit_latched"]),value="0" if paused else "1")+f("poll",b("Sprawdź GitHub teraz"))+'</div>']
        out.append('<p class="muted">Runtime: '+esc(self.runtime_status())+' · live admission zamknięte.</p>')
        if message:
            out.append('<p role="status" class="alert">'+esc(message)+'</p>')
        out.append('<p class="muted">Pauza blokuje nowe rezerwacje, nie cofa już skopiowanej wiadomości. Wstrzymaj przed rekoncyliacją.</p>')
        if not self._fixture_dispatch:
            out.append(f("shutdown", '<label class="check"><input type="checkbox" name="checked" value="yes" required> Potwierdzam zatrzymanie panelu do aktualizacji</label>'+b("Zatrzymaj panel",disabled=not paused)))
        out.append('</section>')
        # This is the operator's existing database, not the legacy CLI home.
        # These forms never send or authorize browser automation.
        check=lambda label:'<label class="check"><input type="checkbox" name="checked" value="yes" required> '+esc(label)+'</label>'
        role_options='<label>Rola<select name="role">'+''.join('<option value="'+esc(k)+'">'+esc(k)+'</option>' for k in budget.LIMITS)+'</select></label>'
        reservations={(x["project"],x["agent"]):x for x in guard["reservations"]}
        out.append('<section><h2>Budżet tur</h2>')
        if guard["service_limit_latched"]:
            out.append('<p role="status" class="alert">SERVICE_LIMIT — globalna blokada nowych wysyłek.</p>'+
                f("service-clear",check("Potwierdzam ustanie ograniczenia usługi")+b("Usuń blokadę (pozostań w pauzie)")))
        else:
            out.append(f("service-limit",b("Wstrzymaj po ograniczeniu usługi")))
        if guard["enabled"]:
            out.append('<p class="state">'+esc(str(guard["active"])+"/"+str(guard["cap"]))+' aktywnych lub nierozliczonych tur</p>')
            out.append('<p>'+esc(" · ".join(k+" "+str(guard["roles"][k])+"/"+str(v) for k,v in budget.LIMITS.items()))+'</p>')
            if not guard["consistent"]:
                out.append('<p class="alert">Niespójne rezerwacje — nowe przydziały zablokowane.</p>')
            if reservations:
                out.append('<table><tr><th>Agent / rola</th><th>Zadanie / korelacja</th><th>Rozliczenie</th></tr>')
                for (p,a),r in reservations.items():
                    fields=dict(project=p,agent=a,correlation=r["correlation"])
                    logical=next((x for x in agents if x["project"]==p and x["id"]==a),{})
                    if r["handoff_request"] is not None:
                        done='<span class="muted">Handoff '+esc(r["handoff_request"])+' — rozliczenie wyłącznie w lifecycle.</span>'
                    elif self._fixture_dispatch:
                        done='<span class="muted">Rozliczenie przez właściciela runtime.</span>'
                    else:
                        done=f("budget-confirm-end",check("Niezależnie potwierdzam koniec generowania")+b("Rozlicz koniec tury",disabled=logical.get("state")!="IDLE"),**fields)
                        if r["event_id"] is None:
                            done+=f("budget-manual-cancel",check("Potwierdzam brak skutku ręcznego startu")+b("Anuluj niewykorzystaną rezerwację",disabled=not paused),**fields)
                    out.append('<tr><td>'+esc(p+"/"+a+" · "+r["role"])+'</td><td>'+esc(r["task"]+" / "+r["correlation"])+'</td><td>'+done+'</td></tr>')
                out.append('</table>')
            if not self._fixture_dispatch:
                out.append(f("budget-manual-start",field("project","Projekt")+field("agent","Agent")+field("task","Zadanie")+field("correlation","Nowa korelacja")+check("Rezerwuję przed ręcznym uruchomieniem")+b("Zarezerwuj turę",disabled=paused or not guard["consistent"])))
        else:
            out.append('<p class="alert">Strażnik wyłączony — tryb ręczny, nie gotowość autonomiczna.</p>')
        out.append('<details><summary>Konfiguracja budżetu (w pauzie)</summary>'+
            f("budget-role",field("project","Projekt")+field("agent","Agent")+role_options+b("Przypisz rolę",disabled=not paused))+
            f("budget-enable",field("maximum","Maks. tur (1–6)",str(guard["cap"] or 6))+check("Wszystkie tury CC rozliczone")+b("Ustaw budżet",disabled=not paused or bool(reservations)))+'</details></section>')
        out.append('<section id="next-task"><h2>Następne zadanie</h2>')
        if self._fixture_dispatch:
            out.append('<p>Własność runtime fixture — brak ręcznej sugestii.</p>')
        elif current:
            out.append('<p>Aktywna rezerwacja — oczekiwanie na jawne rozliczenie.</p>')
        elif self.stop.is_set():
            out.append('<p>Panel zatrzymywany — brak nowej sugestii.</p>')
        elif paused:
            out.append('<p>PAUSED — brak sugestii do wysyłki.</p>')
        elif any(e["state"] == "UNCERTAIN" for e in events) or any(a["state"] == "UNCERTAIN" for a in agents):
            out.append('<p>Nierozliczony wynik — najpierw sprawdź rekoncyliację.</p>')
        elif candidate is None:
            out.append('<p>Brak dopuszczalnego zdarzenia według reguł kolejki.</p>')
        else:
            body = json.loads(candidate["body"])
            doc = body["document"]
            out.append('<p class="muted">Podgląd kolejki, nie rezerwacja ani pomiar gotowości rozmowy. Stan może się zmienić; rezerwacja ponownie sprawdzi warunki.</p>'
                +'<p><strong>Zdarzenie: '+esc(candidate["id"])+'</strong><br>Projekt: '+esc(candidate["project"])
                +'<br>Adresat: '+esc(candidate["recipient"])+'<br>Zadanie: '+esc(body["task_id"])
                +'<br>Korelacja: '+esc(body["correlation_id"])+'<br><a href="'+esc(self.document_link(body))
                +'" target="_blank" rel="noopener noreferrer">Przypięte zadanie: '+esc(doc["path"])+'</a><br>Commit: '+esc(doc["commit"])+'</p>'
                +self.manual_claim_form(candidate))
        out.append('</section>')
        if current and self._fixture_dispatch:
            out.append('<section><h2>1. Aktywna rezerwacja: '+esc(current["id"])+'</h2><p>Własność wspólnego runtime fixture. Brak ręcznego przekazywania lub rozliczenia.</p></section>')
        elif current:
            out.append('<section><h2>1. Aktywna rezerwacja: '+esc(current["id"])+'</h2><p>'+esc(current["project"]+" / "+current["recipient"])+' · '+self.chat(current["url"])+'</p><p>Sprawdź, czy rozmowa nadal jest gotowa. Skopiuj wiadomość, wklej i wyślij samodzielnie. Nie wysyłaj ponownie, jeśli wynik jest niepewny. W razie pauzy nie wysyłaj nowej wiadomości.</p><textarea id="message" readonly>'+esc(self.q.render_prompt(json.loads(current["body"])))+'</textarea><button type="button" id="copy">Kopiuj wiadomość</button>'+f("finish",'<label class="check"><input type="checkbox" name="checked" value="yes" required> Deklaracja operatora: sprawdziłem wynik ręcznej czynności (nie jest to niezależny dowód odbioru ani końca tury)</label>'+''.join(b(t,primary=(v=="SENT"),name="outcome",value=v) for v,t in [("SENT","Wysłano"),("NOT_SENT","Na pewno nie wysłano"),("UNCERTAIN","Niepewne")]),event=current["id"],lease=current["lease"])+'</section>')
        if self._recipient_preview is not None:
            out.append(self.render_recipient_preview())
        out.append(self.render_closed_report())
        out.append('<section><h2>2. Kolejka i rekoncyliacja</h2><div class="scroll"><table><thead><tr><th>Zdarzenie / typ</th><th>Odbiorca</th><th>Stan</th><th>Operacja</th></tr></thead><tbody>')
        active = [e for e in reversed(events) if e["state"] not in ("DELIVERED","RECORDED")]
        visible = active + [e for e in events if e["state"] in ("DELIVERED","RECORDED")][:30]
        for e in visible:
            body = json.loads(e["body"])
            op = ""
            if self._fixture_dispatch and e["state"] in ("QUEUED","DISPATCHING","UNCERTAIN"):
                op = '<span class="muted">Własność runtime fixture; brak ręcznej wysyłki.</span>'
            elif e["state"] == "QUEUED":
                disabled = paused or current is not None or e["project"] in projects or e["agent_state"] != "IDLE" or e["retry_after"] > time.time()
                if guard["enabled"]:
                    key=(e["project"],e["recipient"])
                    role=assigned.get(key)
                    disabled = (disabled or not guard["consistent"] or key in reservations
                        or role is None or guard["active"]>=guard["cap"]
                        or (role is not None and guard["roles"][role]>=budget.LIMITS[role])
                        or body["schema_version"]!=2)
                disabled = disabled or e["id"] in cooperative_blocked
                op = self.manual_claim_form(e,disabled=disabled)
                if e["id"] in cooperative_blocked:
                    op+='<span class="muted"> · oczekuje na świeże READY i 15 s.</span>'
            elif e["state"] == "UNCERTAIN":
                op = self.chat(e["url"]) + f("reconcile",'<label class="check"><input type="checkbox" name="checked" value="yes" required> Deklaracja operatora: sprawdziłem rozmowę</label>'+b("Wysłano",disabled=not paused,name="outcome",value="SENT")+b("Nie wysłano",disabled=not paused,name="outcome",value="NOT_SENT"),event=e["id"])
            elif e["state"] == "BLOCKED":
                op = '<span class="muted">Wymagana decyzja; brak wysyłki.</span>'
            link = self.document_link(body)
            out.append(f'<tr><td><a href="{esc(link)}" target="_blank" rel="noopener noreferrer">{esc(e["id"])}</a><br><span class="muted">{esc(body["type"])}</span></td><td>{esc(e["project"])} / {esc(e["recipient"])}<br><span class="muted">{esc(e["agent_state"])}</span></td><td class="state">{esc(e["state"])}<br><span class="muted">{esc(e["detail"])}</span></td><td>{op}</td></tr>')
        if not visible: out.append('<tr><td colspan="4">Brak zdarzeń. Zarejestruj agentów i źródło projektu.</td></tr>')
        out.append('</tbody></table></div></section><section><h2>3. Projekty i agenci</h2>')
        for p in all_projects:
            out.append(f'<div class="header"><strong>{esc(p)} · {"PAUSED (projekt)" if p in projects else "PAUSED (globalnie)" if paused else "RUNNING"}</strong>'+f("project",b("Wznów projekt" if p in projects else "Wstrzymaj projekt"),project=p,value="0" if p in projects else "1")+'</div>')
        out.append('<div class="scroll"><table><tr><th>Projekt / agent</th><th>Stan</th><th>Korelacja</th><th>Rozmowa</th></tr>')
        for a in agents:
            out.append(f'<tr><td>{esc(a["project"])} / {esc(a["id"])}</td><td>{esc(a["state"])}{" · REZERWACJA" if (a["project"],a["id"]) in reservations else ""}</td><td>{esc(a["correlation"])}</td><td>{self.chat(a["url"])}</td></tr>')
        out.append('</table></div>'+f("register",field("project","Projekt")+field("agent","Agent ID")+field("url","URL istniejącej rozmowy")+b("Zarejestruj",True)))
        out.append('<details><summary>Blokady zasobów</summary><p>'+esc("; ".join(x["resource"]+" → "+x["project"]+"/"+x["agent"] for x in locks) or "Brak aktywnych blokad")+'</p>'+f("resource",field("project","Projekt")+field("agent","Agent")+field("resource","Zasób")+b("Przypisz (w pauzie)"))+'</details></section>')
        out.append('<section><h2>4. Źródła GitHub</h2><p class="muted">Osobne lokalne repozytorium bez checkoutu. Zarejestruj nadawców i odbiorców przed wznowieniem.</p>')
        for s in sources:
            st = status.get(s["project"], {})
            out.append('<p>'+esc(s["project"]+" · "+s["repository"]+" · "+s["branch"]+"/"+s["event_directory"])+'<br><span class="muted">'+esc(json.dumps(st,ensure_ascii=False))+'</span></p>')
        out.append(f("source",field("project","Projekt")+field("repo","owner/repo")+field("branch","Gałąź","main")+field("directory","Katalog zdarzeń","events")+b("Dodaj źródło (w pauzie)",True)))
        with self.q.db() as c:
            enabled={r["project"] for r in c.execute("SELECT project FROM cc_coop_sources")}
            reports=[dict(r) for r in c.execute("""SELECT a.project,a.agent,a.state,a.task,a.correlation,a.report,
                r.commit_sha,r.result_commit,r.result_path,s.repository FROM cc_coop_agents a
                LEFT JOIN cc_coop_reports r ON r.project=a.project AND r.path=a.report
                JOIN cc_coop_sources s ON s.project=a.project ORDER BY a.project,a.agent""")]
        if enabled:
            out.append('<p>Raporty kooperacyjne GitHub: '+esc(", ".join(sorted(enabled)))+' · 15 s, jedna rezerwacja na deklarację. Transport ręczny.</p>')
            for report in reports:
                base="https://github.com/"+report["repository"]+"/blob/"
                links=""
                if report["commit_sha"]:
                    links+=' · <a target="_blank" rel="noopener noreferrer" href="'+esc(base+report["commit_sha"]+"/"+quote(report["report"],safe="/"))+'">Raport</a>'
                if report["result_commit"] and report["result_path"]:
                    links+=' · <a target="_blank" rel="noopener noreferrer" href="'+esc(base+report["result_commit"]+"/"+quote(report["result_path"],safe="/"))+'">Wynik</a>'
                out.append('<p>'+esc(" / ".join(str(report[k] or "") for k in ("project","agent","state","task","correlation")))+links+'</p>')
        out.append(f("cooperative-enable",field("project","Projekt")+check("Ufam kooperacyjnym raportom z tego źródła")+b("Włącz raporty READY (w pauzie)",disabled=not paused or not guard["enabled"]))+'</section>')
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
                if f.get("action") == "shutdown":
                    operator.prepare_shutdown(f.get("checked") == "yes")
                    # The handler is not the serve_forever thread. Always
                    # stop even if the client disconnects after acceptance.
                    try:
                        self.respond(200, "Zatrzymywanie panelu. Przed aktualizacją sprawdź zakończenie procesu.")
                    finally:
                        self.server.shutdown()
                    return
                if operator._pinned_readonly:
                    return self.respond(403, "Pinned report is read-only.")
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

def pinned_start_paths(home, checkout):
    """Validate before exclusive_home can create anything; no existing home.

    Caller must supply the dedicated new home beneath an existing OS TEMP
    namespace. Reject symlinks/junctions by comparing absolute and resolved
    paths; require distinct non-overlapping source, code and home namespace.
    """
    import tempfile
    require(home is not None and checkout is not None,
            "Pinned report requires explicit home and checkout.")
    temp = Path(tempfile.gettempdir()).resolve(strict=True)
    home = Path(os.path.abspath(home))
    source = Path(os.path.abspath(checkout))
    code = Path(__file__).resolve().parent
    require(home.name == "home" and home.parent.parent == temp
            and home.parent.name.startswith("cc-report-read-01-")
            and home.parent.is_dir() and home.parent.resolve(strict=True) == home.parent
            and not home.exists() and not home.is_symlink()
            and home.resolve() == home,
            "Pinned report requires new dedicated OS TEMP home.")
    require(source.is_dir() and source.resolve(strict=True) == source
            and (source/".git").is_dir() and not (source/".git").is_symlink()
            and (source/".git").resolve(strict=True) == source/".git",
            "Pinned report requires a separate ordinary checkout.")
    def overlaps(a,b):
        return a == b or a in b.parents or b in a.parents
    require(not overlaps(home.parent,source) and not overlaps(home.parent,code)
            and not overlaps(source,code),
            "Pinned report home, code and source must be separate.")
    return home,source


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--home",type=Path)
    parser.add_argument("--port",type=int,default=PORT)
    parser.add_argument("--open",action="store_true",help="Open browser only when explicitly launched by operator")
    parser.add_argument("--closed-report-checkout",type=Path,
                        help="Read-only isolated preview of the closed DEC-010 report")
    parser.add_argument("--closed-report-pin",
                        help="Exact full closed DEC-010 final SHA")
    parser.add_argument("--actual-task-checkout",type=Path,
                        help="Read-only isolated preview of the DEC-014 assignment")
    parser.add_argument("--actual-task-pin",help="Exact full DEC-014 assignment SHA")
    args = parser.parse_args()
    closed = args.closed_report_checkout is not None or args.closed_report_pin is not None
    actual = args.actual_task_checkout is not None or args.actual_task_pin is not None
    require(not (closed and actual), "Pinned preview modes are exclusive.")
    pinned = closed or actual
    if actual:
        from actual_task_preview import PIN
        require(args.actual_task_pin == PIN and args.port == 0 and not args.open,
                "Actual task requires exact pin, port 0 and no --open.")
        args.home, args.actual_task_checkout = pinned_start_paths(args.home,args.actual_task_checkout)
    elif closed:
        from closed_coop_report import FINAL
        require(args.closed_report_pin == FINAL and args.port == 0 and not args.open,
                "Pinned report requires exact final pin, port 0 and no --open.")
        args.home, args.closed_report_checkout = pinned_start_paths(args.home,args.closed_report_checkout)
    elif args.home is None:
        args.home = HOME/"operator"
    require(args.port != 8765, "Port 8765 is reserved for old POC.")
    with exclusive_home(args.home):
        operator = Operator(args.home,closed_report_trial=closed,pinned_readonly=pinned,
                            actual_task_trial=actual)
        if actual:
            operator.import_actual_task(args.actual_task_checkout,args.actual_task_pin)
            print("ACTUAL_TASK_IMPORTED "+args.actual_task_pin,flush=True)
        elif closed:
            # Fail closed before make_server; no confirmed view or listener
            # if origin, checkout, immutable pin, record or result is invalid.
            operator.import_closed_report(args.closed_report_checkout,args.closed_report_pin)
            print("PINNED_REPORT_IMPORTED "+args.closed_report_pin,flush=True)
        # Bind before recovery: an existing panel on this port must not be disrupted.
        with make_server(operator,args.port) as server:
            if pinned:
                require(server.server_port not in (0,8765,8876),
                        "Pinned report acquired reserved port.")
            with operator.running():
                url = f"http://127.0.0.1:{server.server_port}/"
                print("AST Command Center — PAUSED — "+url,flush=True)
                if args.open:
                    import webbrowser
                    webbrowser.open(url)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass

if __name__ == "__main__":
    main()
