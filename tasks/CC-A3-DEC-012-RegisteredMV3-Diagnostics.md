# CC-A3 — reusable MV3 diagnostics and lifecycle checkpoint

Implementation dca76ba8a077e57b40343ae3862171ca3d82599a, based on 99f9df325a4e280b030f8e113f5aeef9e57baf63. User requested continuation, reusable install and no manual report relay. REPORT01 stays retired NOT_SENT (action f09f9ad95f2d449ef8e40ee1582c9051f2e44b09); no new live delivery.

## Changes

- Existing registered transport now exposes authenticated, allowlisted, redacted advisory broker diagnostics: no contact, no matching grant, foreground target, unavailable/document-changed/preflight-blocked target, binding observed, take/authorization/result stages and result timeout. Observations never admit a chat or establish autonomous readiness.
- Strict JS field types and UTF-8 prompt length agree with broker; no missing ID coercion. Exact Queue prompt, per-document grant and final existing authorization remain mandatory. If result acknowledgement is missing or negative, revoke grant and require reconciliation; no automatic retry. Prior proven composer operate() implementation remains byte-for-byte unchanged.
- Actual worker orchestration fixture runs real worker JS with simulated Chrome/RPC, covering distinct fresh events on one grant, immediate replay rejection, authorization-before-effect, denied authorization, result acknowledgement uncertainty, wrong/missing grant, foreground/preflight blocks, and no contact with unrelated tabs when broker absent. No real browser/ChatGPT action in these tests.

## Verified evidence

ReMCP PID 1328 exit 0, runtime 3096 ms:
5/5_GIT_BLOBS_MATCH; Python broker 5/5 PASS; assembled existing Queue+C2 3/3 PASS; node --check PASS; GRANTED_TARGET_ONLY_AND_COMMAND_BINDING_PASS; WORKER_REUSES_GRANT_FOR_DISTINCT_EVENTS_AND_REJECTS_REPLAY_PASS; WORKER_AUTH_DENIAL_AND_UNACKNOWLEDGED_RESULT_REVOKE_PASS; WORKER_TARGET_ONLY_AND_ADVISORY_NO_TAKE_DIAGNOSTICS_PASS; REGISTERED_WORKER_AND_ASSEMBLY_DIAGNOSTICS_FIXTURE_PASS.

Stable preview location (same directory, no new installation per event): %LOCALAPPDATA%/AST-Command-Center/MV3-Registered-Preview/extension. Baseline worker blob ec62e80cf041870437252072dc27df1b791b136e, updated worker blob 71b57c3262f387135d13e61f9426ae44ecf52560, manifest unchanged blob 8d36a576b562a0eb1cc8c1a6dd43d6c3155fb087. Actual checks PID 23972 exit 0; update PID 11004 exit 0, exact own baseline backup in %TEMP%/cc-registered-source-jp9qi6n8/preview_worker_baseline_ec62e80.js, atomic targeted replacement and verified unchanged private config. BROWSER_INSTALL_OR_RELOAD_NOT_PERFORMED. No Chrome profile, permission, production database or PWG mutation. All owned processes exited.

## Remaining scope

Actual browser run of permanent extension is NOT_RUN. Standard one-time user installation (or reload if already installed), normal exact-tab grant and separately scoped pilot acceptance remain necessary; do not silently install or modify browser policies. Reusable grants last only for the existing bound document/session, not indefinite permissions. Independent first self-route acquisition remains open: no trustworthy direct current-chat identity exposed by discovered tools; do not infer own URL from foreground tab or guess titles. Existing registration lookup is not initial self-identification. Prefer one-time explicitly selected tab enrollment into existing Queue and verified identity binding; no broad discovery, new registry or automatic unknown-chat admission. D2 reciprocal acceptance and assembled/live integration gates remain. No unsolicited report send; the user explicitly chose delivery through the working system or no delivery. Production MANUAL_ONLY; autonomous readiness UNKNOWN_BLOCKED.
