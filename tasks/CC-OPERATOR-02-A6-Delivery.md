# CC-OPERATOR-02 — A6 delivery for independent D2 review

Authority: CC-4 DEC-005, PROGRESS.md on main, fa9e84363b28caf5f233eb0ba5216901ae232e49. Base 5f5f3e9408abbd139d20d1a29a3e5da25de058d4, branch work/cc-a3-transport-poc. DEC-004 independently accepted by D2 e5e9f766f03d1957b64e8eac4c6bcd5a7704f5e2. Exact final code/test candidate **fafc1390f594c2b446018a691f4a1de9372da1f1** (initial 7e32d3f294d5c1eb5c8f0e3831bc79714b774ae7, then malformed input and effect-tripwire tightening). Compare base...candidate ahead 2, behind 0, eight files. Report commit docs-only.

## Scope / implementation

- recipient_preview.py blob 8cb3ff7e756622cf6ca399f03234e81db7296540: pure in-memory projection of a trusted explicit fixture manifest (task, recipient, repo, ordered receipt/result/terminal commit and blob pins) and immutable local record bytes. No Queue, files, network or transport access. Validate Git blob hashes, exact commit and expected identity, JSON object/unique keys, chronology, earlier pinned result and exact generated commit URL for GOTOWE. BLOKER requires earlier ODEBRANE and nonblank valid UTF-8 reason. Identical duplicate ignored, conflicting duplicate invalidates its stage. Missing receipt => UNKNOWN; invalid terminal preserves valid receipt but no terminal state. Errors displayed without accepting unsupported links. No platform witness, ingestion, release or readiness semantics.
- operator_panel.py blob 7673fa55865b25b8cde253e94414ab77af6a0551: constructor-only FixturePreview injection requires fixture is True, no injected dispatch, fresh home. Ordinary production runtime and ordinary uninjected fixture have no section/source. New read-only "Deklaracja odbiorcy (dane testowe)" section, separate receipt/terminal statuses, escaped text, link only to expected pinned result, no form or action. Existing operator declaration stays unchanged.
- Exact read-back comparison base vs candidate: command_center.py byte-for-byte unchanged (blob b2d5f832d29eb1e53e4505d3620400e71688eb5e); snapshot method, action/_action, next-task card and existing operator confirmation unchanged; make_server through end of file unchanged (Host/Origin/CSRF, startup). Operator01 O1–O5 class unchanged. No new configuration/CLI/HTTP enable, no permission, schema or queue rules changed.
- test_operator_panel.py blob 68e024208e87c2a8456d48df92b353526d0bca58: six new methods in RecipientPreviewTests. Each uses fresh TemporaryDirectory, copies four versioned local fixture files into its own fixture directory and uses a fresh sub-home for each variant. Direct render (no HTTP server or port needed for A1–A6); fictional loopback route records only, isolated Queue seeded with two events, one active claim/lease and enabled budget, nonempty reservation/log state. Compare entire semantic snapshot before/after repeated renders, including events, agents, leases, log, settings, project pauses, resources, budget roles/reservations, notices. Tripwires for Queue.ingest/claim/finish/reconcile/release_resources/confirm_turn_end/pause/reserve_manual_turn, poll, subprocess, voice, browser, Monitor.tick, SharedMV3Adapter.observe/deliver and MV3CCBridge.dispatch_once. All asserted not called. Tests for rejected nonfixture and nonfresh injection; ordinary temporary panel without injection does not expose the section. Only test setup mutates isolated Queue.
- OPERATOR.md blob 7c5e59ab71f70f0c295f66360c713a018fcb1fe2 documents fixture-only preview.

## Exact reproduced pilot files

Under tests/fixtures/cc-operator-02/; manifest.json blob 8e1cdca8025a53f25cac253f12d1baf92bd0dc14. All three copied from exact source commits (not latest branch, no contact with E1), source and committed fixture blob SHAs identical, checked on creation and in each test. Pilot files are existing fictional task data only. Synthetic malformed/blocked variants use explicit synthetic pins where required.

| File | Source commit | Identical Git blob |
|---|---|---|
| receipt.json | ae1ba35b17c5a7c10b1da592da556fc709921c86 | 692ae9b548c6b0cb44bfc17c16571fedffb65ea8 |
| result.txt (41 newline) | 7dd0b87ece88b006b4da5b4b097bdbc88e05d0be | 87523dd7a0632907d61799465827c3f08825fa47 |
| terminal.json | 0aca70a595912c6b670b0491172e29c2a1e71f | ebcf7380b19d0424ab413f2eb51020e92eba6dee |

## Execution evidence

[Actions run 47115935105](https://github.com/SirRosa/AST-Command-Center/actions/runs/47115935105), [Linux budget job 144286812818](https://github.com/SirRosa/AST-Command-Center/actions/runs/47115935105/job/144286812818) COMPLETED/SUCCESS, step 10 "Existing panel and budget actions on the same isolated Queue": python -B -m unittest -v test_operator_panel. Log TESTED_SHA=fafc1390f594c2b446018a691f4a1de9372da1f1 (13:27:49.7434650 UTC).
```
test_o1_next_read_only ... ok
test_o2_confirmed ... ok
test_o3_no_confirmation ... ok
test_o4_duplicate ... ok
test_o5_isolation ... ok
test_a1_receipt_only ... ok
test_a2_missing_receipt ... ok
test_a3_duplicate ... ok
test_a4_invalid_identity_format_pin_order ... ok
test_a5_done_and_exact_result ... ok
test_a6_blocker ... ok
Ran 23 tests in 10.130s
```
Step SUCCESS; six new tests 6/6 PASS, preserved O1–O5 5/5 PASS, complete panel suite 23/23 PASS. Existing push-triggered CI also runs unchanged fixture regressions automatically; Windows regression 144286813178 IN_PROGRESS at checkpoint (not evidence of A1–A6 on Windows). No manual full-suite rerun or pilot repeat.

| Case | Result | Evidence |
|---|---|---|
| A1 | PASS | exact ODEBRANE, terminal UNKNOWN, no action; ordinary panel absent and nonfixture/nonfresh injection rejected. |
| A2 | PASS | missing receipt including terminal alone and result/terminal without receipt; UNKNOWN. |
| A3 | PASS | identical receipt and terminal repeated => one declaration each; conflicting receipt rejected and conflicting terminal preserves receipt only, no result link. |
| A4 | PASS | task/recipient, malformed or duplicate-key JSON, wrong commit/blob, bad manifest order, invalid repository, wrong terminal identity/format, terminal before result and result before receipt all rejected. |
| A5 | PASS | real fixture bytes => ODEBRANE + GOTOWE, exact commit link; wrong host/commit/query, absent or changed result => terminal UNKNOWN. |
| A6 | PASS | pinned synthetic BLOKER and concrete reason, markup escaped; empty/whitespace/null/unpaired surrogate reason rejected. |

All cases assert unchanged full semantic Queue snapshot and no effect-path calls. No production host/DB/queue/configuration access, even read or hash; no E1 contact, real sends, browser operation, deployment, restart, permission change, Work/Codex or PWG. No browser visual test by design; tested HTML projection. No new platform evidence.

## Independent D2 handoff

A6 delivery 6/6 PASS_SCOPED; D2 independent acceptance still pending. D2 should review exact candidate fafc1390, run only `python -B -m unittest -v test_operator_panel.RecipientPreviewTests` on an isolated checkout with fresh temp homes, confirm six cases and no effects; report separate independent commit. Do not rerun pilot or old complete suites. User resumes D2 when available; this is a repository handoff, not a message to D2. Final RECIPIENT_STATUS_PREVIEW_OFFLINE_PASS_SCOPED requires D2 acceptance. CC-LIVE-FEAS-01 remains CLOSED_NO_GO, no actual delivery/readiness/end-of-turn, restart or SELF_HOSTING acceptance.
