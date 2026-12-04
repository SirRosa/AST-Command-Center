# CC-OPERATOR-PINNED-START-01 / DEC-013

Only the closed DEC-010 pinned report, not a live reader or installer.
Separate clean code checkout and separately fetched exact source checkout of
test/cc-coop-report-01 at 5ed344bdf3a44296ae13bd0b88f8b533d763d813.
No Git credentials/configuration created by the panel.

From the candidate checkout on Windows PowerShell, with Python 3.11:
```powershell
$trial = Join-Path ([System.IO.Path]::GetTempPath()) ("cc-report-read-01-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $trial | Out-Null
py -3.11 -B operator_panel.py --home (Join-Path $trial "home") --port 0 --closed-report-checkout "<separate exact source checkout>" --closed-report-pin 5ed344bdf3a44296ae13bd0b88f8b533d763d813
```
The namespace must be fresh, directly under OS TEMP; home must not already
exist and paths must be separate from code/source, not junction/symlink aliases.
No --open. Exact pinned report imported before binding and readiness.
Use only the printed own loopback address, no result link opening in trial.
Read-only view exposes only the existing protected shutdown form; every
other HTTP action is refused after normal Host/Origin/CSRF verification.
Close via confirmed "Zatrzymaj panel", verify exit0 and listener/lock release;
then clean only the owned temporary directory. No default launcher changes.

The existing DEC-012 reader and projection remain unchanged. The ordinary
unflagged CLI behavior is unchanged; new mode is expressly isolated, no
persistent config, queue source, watcher, transport or real delivery.
Focused Windows proof launches the actual CLI once as its direct child, uses
one HTTP GET and one valid-token negative source mutation POST, then the
ordinary shutdown. Snapshots of complete semantic owned Queue after recovery,
before/after mutation and after closure must match; no config created, exact
source checkout files/refs/config unchanged. No old suite, Linux, VIS-01 or
DEC-011 replay. No production or user's PC access.
