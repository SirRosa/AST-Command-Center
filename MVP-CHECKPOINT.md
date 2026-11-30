# Command Center — checkpoint MVP 0.1 (2026-11-30)

Status: PARTIAL / PASS_SCOPED. No installation in the user's active Chrome profile, no live automatic dispatch.

## Delivered
- Python standard-library dispatcher, SQLite persistent queue, local bearer-authenticated HTTP interface bound to loopback.
- Explicit registration of agents by conversation URL, pause on startup, duplicate event detection, correlation-aware release, uncertain delivery state and manual reconciliation.
- Polling of an explicitly configured local Git checkout's GitHub origin and immutable event documents; no GitHub credentials in the application.
- Manifest V3 extension prototype. Only registered, non-active tabs are eligible; no tab activation or OS input. No conversation-output collection. Manual transport is the default.
- Chrome fixture test runs in a temporary headless profile, not the user's account.

## Verification
- `python -B -m unittest -v test_command_center`: 15/15 PASS.
- `node --check extension/background.js`, `node --check extension/transport.js`, `node --check extension/popup.js`: PASS.
- `python -B test_chrome_fixture.py`: PASS (real Chrome, synthetic local page, background DOM transport; foreground visibility unchanged, busy/draft/wrong URL blocked). First run exposed temporary-profile cleanup lock, fixed and rerun successfully.
- Additional queue fairness/reconciliation test edits were not completed. GitHub polling and extension service-worker integration remain unverified end-to-end.
- This is not a live ChatGPT background-dispatch test and not proof of autonomous production operation. No access to private ChatGPT APIs.

## Local setup (manual mode)
From the repository:
```powershell
python command_center.py init
python command_center.py register PROJECT CONDUCTOR https://chatgpt.com/c/CONVERSATION-UUID
python command_center.py register PROJECT WORKER https://chatgpt.com/c/CONVERSATION-UUID
python command_center.py serve
```
Replace placeholders with actual authorized, idle conversations. The local config is at `%LOCALAPPDATA%/AST-Command-Center/config.json`; populate sources with explicitly trusted checkouts, e.g. `{"repository":"OWNER/REPO","checkout":"D:/path/to/checkout","branch":"main"}`. Keep the pairing token and conversation IDs local. Never commit the config or DB. The server starts paused. Use a second terminal for status, pause/resume, manual-next/manual-finish and reconciliation. The local server is not started automatically.

Event documents: `events/<event_id>.json` with schema_version=1, event_id, project_id, sender, recipient, type, task_id, correlation_id, created_at, document (repository, full commit SHA, path), release_turn, requires_user. A report releases a working sender only for its matching correlation. Use a unique correlation for each authorized turn; do not forge release markers. Referenced commit must be in the trusted branch. Event and document must be committed separately if the event references a new document.

## Remaining
- Verify actual installed extension lifecycle, background tab transport and readiness detection on test chats before any live use; do not use experimental live mode for project agents before that verification and applicable service permission.
- Verify live GitHub event ingestion, operator workflows, project resource locks, automatic new-chat creation/registration and naming.
- Current panel is a minimal popup; not a polished dashboard. No voice notifications. No automatic startup.
- User-facing desktop focus was not taken during implementation. No active project conversations or Unreal files were modified.
