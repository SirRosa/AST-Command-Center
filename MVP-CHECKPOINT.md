# Command Center — checkpoint MVP 0.3 (2026-11-30)

Status: PARTIAL / PASS_SCOPED. Extension installed in Chrome; actual hidden localhost tab delivery verified. No live automatic ChatGPT dispatch.

## Delivered
- Python standard-library dispatcher, SQLite persistent queue, local bearer-authenticated HTTP interface bound to loopback.
- Explicit registration by conversation URL, pause on startup, duplicate detection, correlation-aware release, uncertain delivery state and manual reconciliation. Late matching releases retain the claim watermark through restart.
- Global and project-specific pause, explicit per-agent shared resource requirements, atomic resource ownership. Uncertain deliveries retain locks until verified reconciliation.
- GitHub polling of explicitly trusted checkout, repository, branch, project and event directory. Invalid or foreign-project events rejected; poll returns accepted/duplicate/rejected counts.
- Manifest V3 prototype restricted to registered non-active tabs. No tab activation or OS input. No conversation-output collection. Manual transport is the default.
- Optional local WAV voice alerts for BLOCKED and UNCERTAIN; queued REPORT_READY only in manual mode. Durable deduplication, no system volume changes. Audio files are explicitly configured locally.

## Verification
- `python -B -m unittest -v test_command_center test_resources test_recovery`: 24/24 PASS, including cross-project resource exclusivity, restart, late-release reconciliation and mocked voice playback.
- `python -B test_github_fixture.py`: PASS, real GitHub fetch at commit 9abe0f7da25ae107b06412b04e5ffef5e9070e97; first poll accepted 1/rejected 1, second duplicate 1/rejected 1.
- `python -B test_http_fixture.py`: PASS, real HTTP loopback and SQLite, token and Host guard, pause, dispatch lease, duplicate acknowledgement and round trip.
- `python -B test_service_worker.py`: PASS, actual background.js + real HTTP and SQLite with simulated Chrome APIs. This is not a loaded-extension lifecycle test.
- `python -B test_chrome_fixture.py`: PASS, real isolated headless Chrome with synthetic local page, background DOM transport; foreground visibility unchanged, busy/draft/wrong URL blocked. Prior temporary-profile cleanup issue fixed.
- JS syntax checks: PASS. No live ChatGPT background dispatch, actual voice playback, production startup or live Unreal interaction tested.
- `python -B test_installed_extension.py`: PASS on third attempt, process exit 0. Chrome 158, installed unpacked MV3 extension, fixture-only HTTP server and temporary SQLite queue, one verified receipt with `hidden=true`, matching GitHub reference and count=1. First attempt timed out during pairing; second attempt was UNCERTAIN (multiline draft inserted, no send). Fixed comparison to normalized `innerText`; added multiline regression in headless Chrome and verified exact received text. Re-ran 24 unit tests and the four previous integration checks, all PASS. The fixture server exited and test transport was toggled off. No live ChatGPT job was sent.

## Local setup (manual mode)
From the repository:
```powershell
python command_center.py init
python command_center.py register PROJECT CONDUCTOR https://chatgpt.com/c/CONVERSATION-UUID
python command_center.py register PROJECT WORKER https://chatgpt.com/c/CONVERSATION-UUID
python command_center.py require-resource PROJECT WORKER UNREAL
python command_center.py serve
```
Replace placeholders with actual authorized, idle conversations. Local config: `%LOCALAPPDATA%/AST-Command-Center/config.json`. The server starts paused. Configure sources explicitly, e.g.
```json
{"repository":"OWNER/REPO","checkout":"D:/path/to/checkout","branch":"main","project":"PROJECT","event_directory":"events"}
```
The sources list and optional voice_files object belong in local config. Voice keys: BLOCKED, UNCERTAIN, REPORT_READY. Values: absolute local WAV paths, <=20 seconds. Never commit config, tokens, private conversation URLs or databases. No voice files are assumed.
Second terminal: status, poll-once, pause/resume, pause-project/resume-project PROJECT, manual-next/manual-finish, reconcile. Configure shared resources only while paused and the agent is idle.

Event documents: `events/<event_id>.json` with schema_version=1, event_id, project_id, sender, recipient, type, task_id, correlation_id, created_at, document (repository, full commit SHA, path), release_turn, requires_user. Use a unique correlation for each authorized turn. Referenced commit must be in the trusted branch. Event and document must be committed separately if the event references a new document. Trust is scoped to the configured repository/branch/project, not cryptographic per-agent identity. Do not mix fixtures with production sources.

## Remaining
- Installed unpacked extension and verified one actual localhost dispatch in a hidden tab. Alarm-only lifecycle/restart behavior, actual ChatGPT transport and applicable service permission remain unverified; manual mode is default.
- Test actual chat background readiness, automatic creation/registration/naming, and lifecycle before enabling live project agents.
- Panel is minimal popup, not visually verified; voice playback not tested on real audio hardware. No automatic startup.
- User desktop focus was not taken during implementation. No active project conversations or Unreal files were modified.
