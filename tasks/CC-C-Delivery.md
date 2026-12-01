# CC-C — contract proposal / checkpoint 1

Base: 0ca9fb5ed175875fcfc04d47c51434f462afc74a. Scope: offline script ingress; no local host, transport, monitor, panel, production or PWG mutation.

## Candidate
- Both CLI entrypoints take configured immutable GitHub event references and exact IDs/correlation, never arbitrary prompt text. JSON output and exit 0 accepted/duplicate, 2 rejected. Existing Queue.ingest is the single deduplication path. Source validation is factored from polling, including branch ancestry, immutable event blob, document existence and allowlist. No SENT claim.
- Resume accepts a v2 CHECKPOINT_READY with release_turn, no requires_user, verified prior delivered task and matching release correlation. A local metadata row (cc_resume_intents, keyed project/agent/release_id) attaches to the existing checkpoint event. It contains no delivery payload and is not a second delivery queue. Duplicate does not extend 900-second TTL; cancellation is irreversible and survives restart. Conflict checks run at registration and status. Status PENDING_APPROVAL is intentionally non-dispatchable.
- Proposed integration for conductor approval: atomically revalidate expiry, routing, priority, pause, independent READY, manual action/service-limit invalidation and checkpoint/turn at reservation; promote at most once to an internal queue event with deterministic ID, new correlation and fixed checkpoint-based prompt, using existing claim/finish/reconcile (no new transport). Prefer ordinary task/decision; no autonomous retry after uncertain result. Need explicit operator/monitor signal for manual activity, handoff, completion and service limits; absence of such evidence is UNKNOWN. Current contract v2 unchanged, no promotion yet. Manual cancel/status available. No live actions.
- Explicit CLI source errors are redacted; acceptance is not delivery. A rejected resume can still ingest its independently valid checkpoint notification. No configured CI workflow in baseline tree; tests and verification pending.

## Checkpoint
No local slots acquired. No main writes. Next: fixture tests and verify branch/ref/diff, then conductor approval of resume promotion. 
