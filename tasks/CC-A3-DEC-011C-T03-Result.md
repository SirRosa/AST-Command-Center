# CC-A3 — T03 actual transport result

**ONE_WAY_PASS_SCOPED (sender verification; D2 independent acceptance pending).** Actual new input from CC-A3 (S) to CC-C2 (R) via MV3 in background, followed by separate receiver receipt and ACK. No reciprocal UI transmission yet. Production MANUAL_ONLY; autonomous readiness UNKNOWN_BLOCKED.

Contract pin d170946e8f4d59f184d118c94203cdea001d8678; candidate 4d84304113c20f39c135f84c99a6b322b56ae7fa; preparation checkpoint a8857aa7afb70c8bb0746955c6cbec2958f81f7e. User confirmed dedicated receiver setup and browser grant. Both T03 branches initially verified at exact contract pin; T01/T02 remain retired.

## Actual source evidence
- Nonce generation ReMCP PID 17796 exit 0. Intent commit 95657aabea4e7ba1172dc079faf913b055c73173 independently read back before action. Only SHA-256 published before receipt.
- ReMCP PID 15732: T03_ONE_SHOT_LISTENING; {"taken":true,"result":{"background":true,"compositionAttempted":true,"reason":"SEND_CLICK_RETURNED","sendInvoked":true,"status":"INPUT_ACTION_CONFIRMED"},"status":"INPUT_ACTION_CONFIRMED"}; NONCE_FILE_ABSENT=True. Exit 0, runtime 19700 ms. No second command, no retry.
- Sender action commit 2cb1e22ae7000f03503c028ae53fda50980d6e0d. Actual branch head and file verified; exactly two added files (intent/action) relative to contract. No physical input issued; corrected worker has page visibility/focus guards and exact route/tab/document/form/composer/draft readback. Background at result true; continuous OS foreground invariant not independently measured (unknown). Do not generalize to automatic READY or all chats.

## Receiver proof (read by S from R's separate branch)
- Receipt commit 34f9cbc978369901955b5da011355659e83e18fc, blob 3a7d13ba170f66e4377b9e6a24d16b024fc09e8d. Matching project/task, S/R, challenge/correlation IDs, contract, attempt 1; receipt_source NEW_CHAT_INPUT, manual_relay false (receiver attestation), result 156. Received nonce format verified; actual SHA-256 recomputation ReMCP PID 22816 exit 0 matched sender digest e3c434cbc664e0a2edd79a1e502a9a929b3ab5d0d8d8819cc7137c5b72b865f3.
- ACK commit 84c9a3cd3f60f538e7035039793746b8e5e86135, blob adcd7ab1550afedffe87ef3ad16cde34dee4d4e7. Correct schema v2 REPORT_READY, R->S, ACK IDs, release_turn true, release_correlation_id t03-sr-turn, exact receipt document SHA/path. Receiver branch observed at ACK head; compare contract->ACK exactly two additions, receipt->ACK exactly one ACK addition. No unexpected edits. Sender did not manufacture either proof; no manual challenge relay, no history/output extraction. D2 should independently verify actual ReMCP source result, branch ancestry and proof scope before conductor acceptance.

## Remaining work
T03 sr success, no retry. R->S actual UI transport still NOT_RUN (GitHub ACK is not reciprocal UI delivery). Source turn must finish before reverse setup; R must invoke its own distinct bounded command with fresh nonce and exact S route/normal browser grant. Current prepared worker is sr-only; a reverse adaptation is needed, not another queue or new production infrastructure. Extension consumed; operator removal pending. Owned server exited; nonce absent; all owned ReMCP processes exited. No physical desktop input or PWG operation. No CI rerun. No claim of production readiness or unattended operation.
