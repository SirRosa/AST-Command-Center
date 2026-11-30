"""Bounded Codex exec transport, using existing ChatGPT login only.

No browser automation, API keys, plugin assumptions, or implicit retries.
The caller owns leases, GitHub publication, and explicit release events.
"""
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import threading
import tomllib
import uuid

class Blocked(RuntimeError):
    """No turn started; operator intervention required."""

class Uncertain(RuntimeError):
    """A turn may have started; do not retry automatically."""

def env():
    e = dict(os.environ)
    for k in ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "OPENAI_API_BASE"):
        e.pop(k, None)
    return e

def overrides():
    home = Path(os.environ.get("CODEX_HOME", Path.home()/".codex"))
    cfg = home/"config.toml"
    data = tomllib.loads(cfg.read_text(encoding="utf-8")) if cfg.exists() else {}
    if data.get("model_provider", "openai") != "openai" or data.get("model_providers") or data.get("chatgpt_base_url"):
        raise Blocked("custom model provider or endpoint")
    # Per-process only. Never change config.toml or credentials.
    args = ["-c", 'model_provider="openai"', "-c", 'approval_policy="never"',
            "-c", 'sandbox_mode="read-only"', "-c", "notify=[]",
            "-c", 'model_reasoning_effort="low"']
    for table in ("mcp_servers", "plugins"):
        for name in data.get(table, {}):
            # CLI overrides split dotted paths literally; reject ambiguous keys.
            if not re.fullmatch(r"[a-zA-Z0-9_@\-]+", name):
                raise Blocked("unsupported integration config key")
            args += ["-c", f'{table}.{name}.enabled=false']
    return args

def binary(path):
    p = Path(path).resolve()
    if not p.is_file() or (os.name == "nt" and p.suffix.lower() != ".exe"):
        raise Blocked("provide native Codex executable, not a shell wrapper")
    return str(p)

def auth(exe, cwd):
    r = subprocess.run([exe, "login", "status"], cwd=cwd, env=env(),
                       capture_output=True, text=True, timeout=15)
    if r.returncode or "Logged in using ChatGPT" not in r.stdout + r.stderr:
        raise Blocked("existing ChatGPT login not confirmed")

def quota(exe, cwd, args):
    """Official app-server metadata only; never output account identity or raw responses."""
    p = subprocess.Popen([exe, *args, "app-server", "--listen", "stdio://"], cwd=cwd, env=env(),
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
    lines = queue.Queue()
    def read():
        try:
            for line in p.stdout:
                lines.put(line)
        finally:
            lines.put(None)
    threading.Thread(target=read, daemon=True).start()
    def send(message):
        p.stdin.write(json.dumps(message)+"\n")
        p.stdin.flush()
    def reply(i):
        import time
        end = time.monotonic()+30
        while True:
            try: line = lines.get(timeout=max(0, end-time.monotonic()))
            except queue.Empty: raise Blocked("app-server " + ("initialize" if i==1 else "rateLimits/read") + " timed out") from None
            if line is None: raise Blocked("app-server closed")
            try: msg = json.loads(line)
            except ValueError: continue
            if msg.get("id") != i: continue
            if "error" in msg or not isinstance(msg.get("result"), dict):
                raise Blocked("quota check unavailable")
            return msg["result"]
    try:
        send({"id":1,"method":"initialize","params":{"clientInfo":{"name":"ast_cc_a","title":"AST CC-A","version":"0.1.0"}}})
        reply(1)
        send({"method":"initialized","params":{}})
        send({"id":2,"method":"account/rateLimits/read","params":{}})
        data=reply(2)
        bucket=data.get("rateLimits") or {}
        windows=[bucket.get(k) for k in ("primary","secondary")]
        used=[w.get("usedPercent") for w in windows if isinstance(w,dict)]
        if not used or any(type(x) not in (int,float) or not 0<=x<=100 for x in used):
            raise Blocked("included Codex usage window unavailable")
        if any(x>=90 for x in used):
            raise Blocked("included Codex usage at or above safety margin: " + str(used))
        if bucket.get("rateLimitReachedType"):
            raise Blocked("Codex limit reached")
        # No credit purchase, no reset, no extra API billing.
        return {"plan":bucket.get("planType"),"used_percent":used}
    finally:
        p.terminate()
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: p.kill();p.wait()

def parse_events(raw, returncode):
    thread = None
    final = None
    completed = 0
    failed = bool(returncode)
    for line in raw.splitlines():
        try: e = json.loads(line)
        except ValueError: raise Uncertain("invalid JSONL event") from None
        if not isinstance(e, dict): raise Uncertain("invalid JSONL event")
        kind = e.get("type")
        if kind == "thread.started":
            try: candidate = str(uuid.UUID(e["thread_id"]))
            except (ValueError, KeyError, TypeError): raise Uncertain("invalid thread id") from None
            if thread is not None: raise Uncertain("multiple threads")
            thread = candidate
        if kind in ("turn.failed", "error"): failed = True
        if kind == "turn.completed": completed += 1
        if isinstance(kind,str) and kind.startswith("item."):
            item = e.get("item", {})
            if item.get("type") not in ("agent_message", "reasoning", "plan"):
                raise Uncertain("unexpected tool activity in bounded transport test")
            if kind == "item.completed" and item.get("type") == "agent_message":
                final = item.get("text")
    if failed or completed != 1 or not thread or not isinstance(final,str) or not final.strip():
        raise Uncertain("no confirmed successful turn")
    return {"thread":thread, "message":final}

def run_turn(executable, workspace, prompt, *, timeout=90):
    """One new ephemeral Codex turn. No existing conversations are resumed."""
    exe=binary(executable)
    cwd=Path(workspace).resolve()
    if not cwd.is_dir() or any(cwd.iterdir()):
        raise Blocked("use a dedicated empty sandbox directory")
    if not isinstance(prompt,str) or not 0<len(prompt)<=8192:
        raise Blocked("invalid bounded prompt")
    auth(exe,cwd)
    args=overrides()
    quota(exe,cwd,args)
    cmd=[exe,*args,"exec","--json","--ephemeral","--skip-git-repo-check",
         "--sandbox","read-only","-"]
    try:
        r=subprocess.run(cmd,cwd=cwd,env=env(),input=prompt,capture_output=True,
                         encoding="utf-8",timeout=timeout)
    except (subprocess.TimeoutExpired,OSError,UnicodeError):
        raise Uncertain("process interruption; do not retry") from None
    return parse_events(r.stdout,r.returncode)
