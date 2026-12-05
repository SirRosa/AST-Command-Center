# CC-MANUAL-NEXT-ACTUAL-01 — DEC-014

Actual current task, not a closed report or fixture. Source: separate read-only checkout of cc-manual-next-actual-01, exact 62f91663ba8240ab1d9a3234d88983f5fa19c31c; event manual-preview/CC-MANUAL-NEXT-ACTUAL-01.json; document 5b54f3e697ae61b36fbf15c911e1c7ef17838c84. Uses existing read_source_event/validate with fixed allowlist, project, recipient and document, checks origin/HEAD, immutable event bytes and document ancestry/blob. No source registration/ingest.

From separate candidate checkout, Windows PowerShell:
```powershell
$trial = Join-Path ([System.IO.Path]::GetTempPath()) ("cc-report-read-01-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $trial | Out-Null
py -3.11 -B operator_panel.py --home (Join-Path $trial "home") --port 0 --actual-task-checkout "<separate exact source checkout>" --actual-task-pin 62f91663ba8240ab1d9a3234d88983f5fa19c31c
```
Only the dedicated fresh home, loopback and no --open. Exact task imported once before listener bind, bad pin fails closed before home creation. The DEC-013 shell and server/action fences are reused; closed report mode is mutually exclusive and unflagged behavior unchanged. Only PRZYDZIELONE, three BRAK POTWIERDZENIA labels (not negative readiness), logical identity and pinned task document. No delivery, actual readiness, slot or next action. Use own printed loopback address, normal protected shutdown. No live reads, watcher, new schema, transport, production or deployment.

Focused CI: one wrong-pin admission refusal before home/listener, one actual normal CLI positive on the real separately fetched source, one HTTP GET; only protected shutdown POST. Source tracked bytes, HEAD, refs/status/config and semantic own empty Queue after recovery compared before/after, no config created. Existing mutation fence retained code-wise, not repeated DEC-013 mutation trial. Clean exit/lock/listener/TEMP. No earlier tests or source history replay.
