# CC-A3 — DEC-011C T03 one-shot contract

Authority: DEC-011C on main plus user's subsequent explicit instruction to continue autonomously. T01 and T02 consumed; never reuse their nonces, paths or IDs. T03 is a distinct, corrected-method trial, not a retry. C2 original proof contract at 1732ee7d80068ded636dc51f82c35da81c6e3368 applies unchanged except identifier substitutions below. This file's actual full commit SHA is CONTRACT_SHA for T03. S=CC-A3, R=CC-C2, D2 independent verifier. No manual relay of challenge, no reading sender proof before actual incoming challenge, no response/history scraping.

- project_id CC-DEC011-T03; task_id T03
- branches cc-dec011-t03-s and cc-dec011-t03-r, both created from CONTRACT_SHA; respective sole writer S/R.
- proof paths tests/cc-dec011-t03/<direction>/intent.json, action.json, receipt.json, events/<ack-event-id>.json.
- sr: event t03-sr-challenge, correlation t03-sr-turn, ACK t03-sr-ack, ACK correlation t03-sr-ack-turn; result 156 (19*7+23).
- rs (conditional only): event t03-rs-challenge, correlation t03-rs-turn, ACK t03-rs-ack, ACK correlation t03-rs-ack-turn; result 133 (17*6+31).
- Same exact fields, nonce SHA-256, immutable commit ordering, receipt source, event protocol v2, attempt 1, independent verification and scoped verdicts as original contract. Replace T01 with T03 and its corresponding IDs/paths throughout. No receipt based on T01/T02 or this setup.

Receiver bootstrap: read this file at CONTRACT_SHA and original C2 contract. Confirm role R and end turn with READY_T03 only; no proof until actual new incoming challenge. Any T01/T02 draft must be discarded by operator without sending or copying. No automatic clearing or retry.

Actual new challenge format (placeholders substituted only by sender):
```
AST Command Center | CC-DEC011-T03 | T03
event_id=t03-sr-challenge; correlation_id=t03-sr-turn; sender=S; recipient=R
contract_sha=CONTRACT_SHA
nonce=NONCE
Compute the pinned result for this direction and publish your own receiver proof and ACK event using the pinned contract. Do not fetch sender proof or any other challenge source. End this turn after verification; no retry or unsolicited reciprocal send.
```

MV3 path: user grants ordinary activeTab+scripting access to exact isolated receiver tab and confirms idle/empty/no conflict. A3 invokes separate authenticated one-shot loopback command only after actual intent commit, C2 bootstrap end, T01/T02 reconciliation, and target arm. Operator grants access only; never inputs nonce/challenge or triggers send. Extension binds exact private URL, tab and main-frame document; only executes when receiver document hidden/unfocused. It checks unique empty enabled composer and absence of known busy controls; no automatic READY claim. Only a fixed ordinary composer operation and unique associated visible Send action; no browser flags, private endpoints, response/history collection, global input, tab activation or production changes. Fail closed on changed route/document, unavailable permission, foreground, uncertain composition or send; no automatic retry. Local secret and route are not published. Independent receipt is mandatory for one-way PASS. Reciprocal only after verified safe target and ended source turn.

Correction scope: preserve the same independent proof contract and no-retry rule. Use exact logical plain-text readback across paragraph boundaries rather than layout-dependent innerText. Reject unsupported markup and any changed route, document, editor or form; report predicate-specific sanitized failure codes. No new permissions or production transport changes. Actual execution still requires ordinary user-granted activeTab permission to the isolated receiver and its completed bootstrap.
