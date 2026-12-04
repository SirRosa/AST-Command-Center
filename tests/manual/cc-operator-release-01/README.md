# CC-OPERATOR-RELEASE-01 — ordinary panel start/release card

Authority DEC-011 (CC-4 9c8206e3). Exact panel **fafc1390f594c2b446018a691f4a1de9372da1f1**. The previously accepted VIS-01 is not repeated. The existing Actions run 47115935105 has no artifacts; the exact clean checkout is sufficient, no new installer.

Scope: actual ordinary entrypoint on disposable Windows, not the existing installation. No production home/config/db/port, no --open, no real source/voice/adapter, no browser/transport. No new public feature or runtime change. Normal runtime's empty poll loop exists; no configured external source or audio. Do not equate this with a production or live integration release.

## Start / stop

With Python 3.11 and a pristine separate checkout of the exact candidate (preserve file bytes; core.autocrlf=false in that checkout), ordinary command:
```text
py -3.11 -B operator_panel.py --home "<fresh separate temp directory>/home" --port 0
```
Never use default launcher or port 8765/8876. The startup line gives actual assigned loopback port. No --open. Confirm own PID and exclusive home lock, PAUSED/MANUAL_ONLY/empty queue through the one ordinary GET. Stop by documented "Zatrzymaj panel" confirmed form in this own instance (ordinary same-origin Host/Origin/CSRF; no secret output), or Ctrl+C in the confirmed own foreground console. The response is only start of shutdown: require clean process exit, listener gone and reacquire own byte-range lock. No touch to another process. Missing ownership, HTTP, lock or close proof is STOP, not PASS; no retry.

## Reproducible one-cycle evidence

From a separate package checkout, run on a disposable Windows environment with the exact clean candidate:
```text
py -3.11 -B release01.py --checkout "<exact candidate checkout>"
```
The script launches the real ordinary `operator_panel.py` as a direct owned child (not VIS-01, not a mock/harness replacing the panel runtime), creates a fresh OS temp home, uses port 0, verifies its actual Windows listener PID and actual lock held, GETs only that own panel once, submits its ordinary confirmed shutdown form once, verifies exit0, no listener, same lock reacquirable and empty own DB after exit. The CSRF field stays in process memory. No real request to external services. If failure, clean only own direct child; forced cleanup is never accepted as clean release. No second start. Workflow path is scoped to this package, contents read-only, no prior suites. No user-host operations or permissions changes. Do not use this as a route around any denial on another installation.
