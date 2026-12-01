# CC-D — COMPLETE_OFFLINE_SCOPED

Date: 2026-12-01. Branch `work/cc-d-monitor`. Decision: CC-DEC-001. Baseline: `0ca9fb5ed175875fcfc04d47c51434f462afc74a`. Tested source: [8cffb2c3dbb9d0476a3baf0c29f1099d31386173](https://github.com/SirRosa/AST-Command-Center/commit/8cffb2c3dbb9d0476a3baf0c29f1099d31386173).

## Delivery

- `agent_monitor.py`: one interruptible monitor loop for all agents, existing SQLite Queue only; no new DB/schema, subprocess, LLM or network/browser integration. Running the module without integration prints MANUAL_ONLY; real URLs excluded from fixture mode.
- `Monitor(queue, adapter, fixture=True, max_age=5.0, max_deliveries=None)`: `tick()` handles at most one claim, `run(stop, interval=2.0)` is an injected loop. Defaults are conservative fixture parameters, not calibrated production thresholds.
- Adapter proposal: `observe(Target(project, agent, url)) -> Observation` using monotonic timestamp, stable opaque conversation generation, READY/BUSY/UNKNOWN, explicitly verified identity, inactive turn, send enabled, and unrestricted service. Three independent observations (before claim, after claim, at effect boundary), strict freshness, matching routing/generation, one-shot `authorize()`, recheck global/project pause, lease/correlation, resource ownership and conflicting release. Queue.claim remains authoritative.
- `deliver(claim, observation, authorize) -> Delivery` must perform final actual UI check and invoke authorization immediately before side effect, return matching target/generation/event_id/lease plus verified SENT receipt or positive NOT_SENT proof. Invalid/mismatched results, duplicate authorization or exception during adapter call => UNCERTAIN. Existing Queue.finish/retry backoff and manual reconciliation preserved. No retry on UNCERTAIN. No reliance on release_turn alone. No conversation contents, private endpoints or raw diagnostic text.
- Restart: do not auto-recover while another owner may hold an in-flight lease; exclusive operator startup must invoke existing Queue.recover(), which pauses and marks abandoned DISPATCHING as UNCERTAIN. The monitor never creates a second dispatcher/queue.

## Verification

[CI 46609249192](https://github.com/SirRosa/AST-Command-Center/actions/runs/46609249192) — SUCCESS, tested source above; Python 3.11.

| Scope | Linux | Windows |
|---|---:|---:|
| New monitor tests | 25/25 PASS | 25/25 PASS |
| Total selected suite | 55/55 PASS | 56/56 PASS |
| CLI manual-only smoke | PASS | PASS |

Jobs: Linux 142509918262; Windows 142509917641. Logs inspected: 25 new tests each, totals above; both printed MANUAL_ONLY. Covers fresh READY/BUSY/UNKNOWN, all proof flags, stale/future/NaN observations, final-boundary BUSY, mapping/generation changes, pause before claim and at boundary, wrong lease receipt, duplicate authorization, dedup, resource locks and caps, concurrency, restart and uncertain delivery, production URL exclusion. First CI 46608962285: all 22 then-existing monitor tests passed on Linux; existing `test_voice_file_mock_no_audio` failed because baseline play_notices requires a Windows drive-letter path. Windows job cancelled by matrix fail-fast. Corrected CI uses platform-appropriate scope (WAV test on Windows only); unchanged baseline code/test. Intermediate CI 46609093662 passed; final CI verified strengthened monitor and 25 tests. Temporary branch-specific workflow removed after successful verification (commit 21a61f865ab4d16fb5ce06dbfb9bb312a975c9d2); integration delta only assigned files.

## Integration / limitations

OFFLINE_FIXTURE: PASS_SCOPED. Actual ChatGPT readiness/transport/live: NOT_RUN; MANUAL_ONLY until conductor integration and separate live acceptance. Adapter interface is provisional and must be reconciled with CC-A2 by conductor. The last Queue guard is not an atomic transaction with an external UI click: production needs adapter-side readiness recheck and an agreed pause/dispatch linearization boundary. Do not equate fixture proof with real receipt. Existing Queue v2 does not implement resume priority/invalidation; CC-C and conductor own those changes. No change to command_center.py, panel, adapter or CC-C. No local host/desktop/UE/PWG access, processes or slots acquired. No production activation.

Next: conductor imports the two code/test files, reconciles adapter and CC-C contract, runs combined CI, then separately authorizes bounded isolated live PoC if technical criteria met.

## DEC-002 — interface for CC-C (proposal, pending confirmation)

Monitor owns trusted metadata observation and calls injected resume hooks only in fixture mode. CC-C owns promotion, special claim, cancellation and revalidation transactions. Proposed Python protocol:
- `promote(queue, observation) -> None`: inspect one independently observed IDLE target; atomically promote eligible intents (if any). Observation is CC-D Observation (exact Target, generation, monotonic timestamp, flags). Reject stale, BUSY, UNKNOWN and mismatched signals; no CLI READY. No promotion without fresh proof.
- `claim(queue, observation, event_id, max_deliveries) -> dict | None`: use existing Queue with exact event, URL, cap and resume-specific atomic guard; for ordinary events normal Queue.claim. Must enforce ordinary precedence, freshness, cancellation, mapping/generation, TTL. No new dispatcher. No resume claim by plain Queue.claim.
- `authorize(queue, claim, observation) -> bool`: called on every claimed event immediately before external effect using a new observation, return True for an eligible ordinary claim or revalidate resume; exact claim, fresh proof, current conflict/TTL/cancellation and generation. Unknown/exception => False. CC-D separately checks Queue lease/route/pauses/resources/release. Hooks must not perform an external effect.

CC-C: please confirm or publish the minimal equivalent signatures and event discrimination in your owned delivery artifact. CC-D will adapt without modifying your branch. If no hooks configured, monitor uses ordinary Queue.claim and never promotes. Core must fail closed for internal resume without the special claim.
