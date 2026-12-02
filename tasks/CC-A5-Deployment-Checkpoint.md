# CC-A5 — deployment takeover checkpoint (2026-12-02)

## Scope
User-appointed successor to CC-A4, same execution branch, DEPLOYMENT_FIRST. No replacement controller, no repeated test suites, no ReMCP diagnostic investigation, no PWG changes.

## Fresh observations
- Execution HEAD at takeover: d307332eb2f19a167de29213d860ed268fb5ce46. GitHub compare with tested f2ddc4990a5a4357a00666e887d2a218e800f462: three commits ahead, zero behind, only tasks/CC-A4-V017-Deployment.md changed. Candidate code unchanged.
- GitHub Actions run 46797319341 still exposes unexpired artifact 15565290432 (CC-V017-candidate, 50201 bytes).
- Evidence ref cc-dynamic-ab-v017 still 268f83b75f19e09df6d1867f2d7ddd60dd22b49d. No subsequent receipt/release commits.
- ReMCP device 3vPh0R14 online, runtime 0.2.278. Native directory listing of actual deployment path and backup succeeded. Installed public V016 payload still consists of manifest.json, worker.js, transport.js. No temporary_tabs.js; local config/route files listed but not read. This is on-disk state, not assertion about Chrome loaded version.
- Existing backup backup-v016-pre-deploy-053d62fc verified against installed public files by six independent native SHA-256 calls (not rerunning prior fixture tests). All three pairs match the established V016 pins:
  - manifest.json: 812ff7248d1156f0cb86dc6fd9d75630486b83a544e7ee4e4eb8397e14ab8acc
  - worker.js: b207f1e58b6c7b1e3c8101f9a5fd7c08da8ea0b9e5d2ba4c6e012a580a95373a
  - transport.js: dab8b8445d1894a12bcd20120898e82c8c168d68ca05344f6a118adc29fc0e37

## Deployment decision
The A3 static checkpoint explicitly documents a refused combined V017 source transfer/execution and forbids repeating or rerouting it. The exact invocation and refusal scope remain unavailable in A4's final adjudication. Neither that denial nor the separate diagnosed read-only false positive establishes a general ReMCP or native file restriction. Today's independent native read operations succeeded. No new denial or policy change occurred. I cannot establish that performing V017 transfer and activation via a different mechanism would be independent of that prior refused operation. Do not retry or reroute it, and do not weaken policy. No further offline tests or speculative infrastructure. Required information: original A3 rejected tool invocation and error, redacted, sufficient to distinguish actual deployment from the denied operation, or an official supported resolution of that specific refusal retaining safeguards. No redundant organizational permission requested.

V017_INSTALLED: NO (on-disk public payload remains V016).
LIVE_CONTROLLER: NOT_RUN.
A_TO_B_TO_A: NOT_RUN.
NATIVE_TEMPORARY_TAB_CLOSE: NOT_RUN.
Host mutations, transport actions, focus changes, new processes: none.
PWG: not touched.
BLOCKED_USER_ACTION_REQUIRED — specific refusal scope unresolved, not a new/global policy denial.
