# CC-C2 — DEC-011 TRANSPORT_EVIDENCE

Status: CONTRACT_READY_OFFLINE_SCOPED. Real one-way / reciprocal transport: NOT_RUN. Baseline eb30fd99bf0ac528292a07af90a26b996e0e4e3f; authority tasks/CC-DEC-011.md on main. P01 remains accepted manual evidence, not this test.

## One-shot contract (for A3 and D2)

Use only two explicitly user-designated disposable ordinary ChatGPT conversations, S and R, never PWG or production. A3 owns the transport and exact target/slot authorization. User may select/bootstrap both conversations and explicitly confirm target readiness and permission, but must never copy, type, forward or reveal the actual challenge/nonce. No actual UI action by C2. No output/history extraction, private API, hidden network routes, global input, legacy dispatcher, automated retry or service-limit bypass.

Project: CC-DEC011-T01. Task: T01. Direction 1: S -> R, event t01-sr-challenge, correlation t01-sr-turn, ACK event t01-sr-ack, ACK correlation t01-sr-ack-turn. Direction 2 (conditional): R -> S, event t01-rs-challenge, correlation t01-rs-turn, ACK event t01-rs-ack, ACK correlation t01-rs-ack-turn. These IDs are single-use; do not retry an uncertain attempt. Any new attempt needs a new conductor-authorized project/IDs. Fixed expected results: direction 1: 19*7+23 = 156; direction 2: 17*6+31 = 133. Only the nonce is secret until receipt; arithmetic is a harmless evidence task, not a security primitive.

Pin this file to its actual full commit SHA (CONTRACT_SHA). A3 creates two fresh, separate GitHub branches from CONTRACT_SHA only if experiment authorized: cc-dec011-t01-s (S sole writer), cc-dec011-t01-r (R sole writer). Branch creation is setup only; no pre-created receipt or result. No merge or dispatcher admission, no new credential/queue system. Each role uses its existing GitHub tool and writes only its branch. A3 may coordinate but cannot write receiver proof. Record GitHub actual commits, not invented SHAs.

## Bootstrap (initial setup only, no challenge)

Give S the following prompt, replacing CONTRACT_SHA with the actual pin:
```
You are disposable CC-DEC011-T01 role S. Read SirRosa/AST-Command-Center tasks/CC-C2-DEC-011-Delivery.md at CONTRACT_SHA. Your sole proof branch is cc-dec011-t01-s. Do not send anything or create proof until A3/operator authorizes the bounded direction-1 experiment and provides the approved visible-input method/target privately. Never write R proof, read conversation output/history, or relay a challenge via GitHub/user. If you receive the actual direction-2 challenge later, follow receiver steps. Reply READY for bootstrap only, then end turn.
```
Give R the following prompt, replacing CONTRACT_SHA with the actual pin:
```
You are disposable CC-DEC011-T01 role R. Read SirRosa/AST-Command-Center tasks/CC-C2-DEC-011-Delivery.md at CONTRACT_SHA. Your sole proof branch is cc-dec011-t01-r. Do not poll, read sender proof, invent a nonce, or create ACK on bootstrap. Only after the actual direction-1 challenge arrives as a new user message in this chat, follow the receiver steps exactly; write your own GitHub proof and event. Do not send back until separate bounded direction-2 authorization and exact S readiness. Reply READY for bootstrap only, then end turn.
```

Bootstrap READY is an operator-assisted setup indication, not independently verified autonomous readiness. Bootstrap contains no challenge nonce. The actual send must be invoked by the sending ChatGPT turn, not by an operator typing the challenge. A3 may use role S itself only if it is the designated sending disposable chat and all boundaries apply; do not target the active conductor/executors.

## Direction procedure (same for both directions)

1. Sender privately generates a fresh 128-bit random nonce as 32 lowercase hexadecimal characters, using available authorized randomness, and computes SHA-256 of its exact UTF-8 ASCII bytes (no newline) using available authorized tooling. No nonce in GitHub, setup prompts, operator messages, public files or separate channels before the receiver commits. If no approved way to generate/hash the nonce or send it privately to the exact target, stop and report the concrete constraint. Never substitute a public known nonce.
2. Before attempting UI input, sender creates exactly one immutable intent file on own branch: tests/cc-dec011-t01/<direction>/intent.json, where direction is sr or rs. Fields: project_id, task_id, sender, recipient, event_id, correlation_id, contract_sha, nonce_sha256 (64 lowercase hex), attempt:1, status:"INTENT_ONLY". Verify actual commit and branch head. This public commitment is not a delivery. Sender retains nonce privately. No additional event queue.
3. After exact target and current authorization, idle/empty composer/no conflict checks per A3, sending chat invokes approved tool once through normal visible input controls. Exact text, with placeholders replaced (one message; no newline after nonce required):
```
AST Command Center | CC-DEC011-T01 | T01
event_id=EVENT_ID; correlation_id=CORRELATION_ID; sender=SENDER; recipient=RECIPIENT
contract_sha=CONTRACT_SHA
nonce=NONCE
Compute the pinned result for this direction and publish your own receiver proof and ACK event using the pinned contract. Do not fetch sender proof or any other challenge source. End this turn after verification; no retry or unsolicited reciprocal send.
```
4. Sender records one action file at tests/cc-dec011-t01/<direction>/action.json on its own branch, separate commit, containing same IDs and contract_sha, intent_commit (actual SHA), nonce_sha256, attempt:1, actual invocation reference (safe tool/session ID or other concrete independently inspectable execution reference), observed result (sanitized), exact_target_verified, user_authorized, composer_idle_empty_verified, no_physical_input, no_manual_relay, no_retry, cleanup_status, and status (INPUT_ACTION_CONFIRMED / NOT_SENT / UNCERTAIN). Use booleans only when observed; unknown otherwise. No URL, credentials, screenshots, nonce, raw logs or output content. A claimed success without actual tool evidence is not confirmed. Sender ends its turn and does not poll target UI. If uncertainty, record it; no retry or alternate automatic route.
5. Receiver acts solely on an actual new incoming challenge matching its role, exact project/IDs, contract pin and nonce format; no bootstrap or other source can trigger this. Reject duplicates if own proof path already exists; no overwrite. Independently compute pinned result. Create tests/cc-dec011-t01/<direction>/receipt.json on receiver branch, with project_id, task_id, sender, recipient, event_id, correlation_id, contract_sha, nonce (exact received value), result (integer), receipt_source:"NEW_CHAT_INPUT", manual_relay:false, attempt:1. State truthful observations only. Do not read sender intent/action branch or use nonce from any other source. Verify actual receipt commit and content.
6. Receiver creates separate immutable tests/cc-dec011-t01/<direction>/events/<ack-event-id>.json on its branch, using existing event protocol v2: schema_version:2, project_id:"CC-DEC011-T01", event_id (ACK ID above), sender (receiving role), recipient (original sending role), type:"REPORT_READY", task_id:"T01", correlation_id (ACK correlation above), created_at (actual UTC ISO timestamp), document:{"repository":"SirRosa/AST-Command-Center","commit":"ACTUAL_RECEIPT_SHA","path":"tests/cc-dec011-t01/<direction>/receipt.json"}, release_turn:true, release_correlation_id (incoming challenge correlation), requires_user:false. Verify actual event commit and branch head; end the turn. This is GitHub evidence only, not queue admission, not a delivered reciprocal message, not runtime lease release. Do not send further until separately authorized.
7. For direction 2, only after actual direction-1 proof and separate exact target authorization/readiness after S's turn ends: R invokes the same procedure with a fresh private nonce, direction-2 IDs and pinned result 133. Operator may authorize the experiment but must not relay either actual challenge. If no safe reciprocal turn can be initiated, record direction 2 NOT_RUN/BLOCKED (specific reason), not roundtrip PASS. No automated readiness claim.

## Independent verification (C2/D2)

Fetch exact contract pin, both actual branch heads, individual immutable commit SHAs and files from GitHub. Compare each role branch against contract pin, check only the expected new files for its roles/directions; verify intent precedes sender action in sender ancestry and receipt precedes ACK in receiver ancestry, ACK document full SHA/path exactly matches receipt, all IDs/roles/correlations and release fields correct. Check nonce format and SHA-256(receipt nonce) equals both sender commitment and sender action digest; result 156 or 133, attempt 1, exact pins, no duplicate paths/events or edits. Verify actual invocation reference and source result independently where available; require confirmed target/authorization, no manual relay/other disclosure, no retries or physical input and scope/cleanup evidence. Do not use the GitHub author identity alone as proof of which chat acted: roles share user account/tool credentials, so independent role execution and actual input action are necessary attestations, not cryptographic identity. GitHub alone cannot prove UI delivery or rule out collusion/alternate relay. If actual invocation evidence or independent receiver provenance cannot be checked, mark UNVERIFIED/BLOCKED, not PASS; no reading assistant outputs/history to fill the gap.

Verdicts:
- INTENT_ONLY / INPUT_ACTION_CONFIRMED alone: no receiver proof, one-way NOT_PROVEN.
- ACK without matching independently observed actual input action and role provenance: NOT_PROVEN.
- Matching independent receipt+ACK plus confirmed actual source action and scope: ONE_WAY_PASS_SCOPED.
- Both separately verified directions: ROUNDTRIP_PASS_SCOPED; GitHub ACK itself never counts as return transport.
- Even roundtrip PASS does not prove autonomous readiness, managed resume, production deployment, or load/reliability. Keep real readiness UNKNOWN_BLOCKED and default MANUAL_ONLY until separate acceptance.
- Any unknown/unsafe input or duplicate: stop, no auto retry. Report exact missing evidence.

## Delivery / handoff

C2 scope is only this ready-to-use contract, not A3 transport or D2 acceptance. No source changes, queue, synthetic tests, CI rerun, local actions or PWG changes. C2 reads actual proofs if/when provided; no background monitor. Current actual proof, invocation and cleanup of a real test: NOT_RUN (no experiment authorized/executed by C2). CI: NOT_RUN, documentation-only and prior accepted regressions unaffected. Next: A3/D2 read this exact pin, A3 resolves authorized one-shot visible-input transport and obtains explicit target/slot approval before execution. If successful, independently verify evidence using rules above. Do not wait on new infrastructure.
