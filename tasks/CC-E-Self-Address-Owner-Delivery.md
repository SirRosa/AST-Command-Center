# CC-E — SELF_ADDRESS_OWNER / MAXIMUM ACCELERATION
2026-12-03. Delivery PASS_SCOPED / owner-source seam; live remains UNKNOWN.

## Exact delta for A5, independently reviewable by D2
- Assignment: main 325a31e531a2012fe49083b06d227ecea7832a96, tasks/CC-Maximum-Acceleration.md.
- Observed integration baseline A5 42fcb5ffc03791d6a61c3566625ebe012113d20d. At delivery A5 HEAD 42fcb5ffc03791d6a61c3566625ebe012113d20d.
- **Apply only these two exact files** from 0047745e541842a03d7209bc92c14abb904c217f, preserving A5's newer Python registry/budget/runtime. Prior CC-E is already integrated, so do not merge the entire historic branch or reapply the previous package.
  - transports/mv3_passive/self_address.js: old A5 blob bedab17712fbf68edec2af850ae4af9ddfa0a368; new f0dedb4a40fcc5d215563c235a67d6b1fce82d5e.
  - transports/mv3_passive/test_self_address.cjs: old A5 blob 56245e90e0944900774a7a8c1425420b0e57dcdc; new db100472cb3d4c0d3a7ca4be6ac44f042887da4e.
- Actual A5 observed file blobs at delivery: transports/mv3_passive/self_address.js bedab17712fbf68edec2af850ae4af9ddfa0a368; transports/mv3_passive/test_self_address.cjs 56245e90e0944900774a7a8c1425420b0e57dcdc. If changed since this observation, reconcile rather than overwrite.
- Code commits f0ad80ac17e319458c45daea30372216d93127e8, 8f73d8cc4c1af121d9c4eeba66c2a624f31dbd52, 872cf63d5a9f26d46125732917859096738599fa (test + CC-E branch-only CI), 0047745e541842a03d7209bc92c14abb904c217f.
- [CI run 47032111631](https://github.com/SirRosa/AST-Command-Center/actions/runs/47032111631), job 143999220622, SUCCESS. Verified downloaded job log: TESTED_SHA=0047745e541842a03d7209bc92c14abb904c217f; Node 21/21 PASS, 0 failed, 0 cancelled, 0 skipped. 13 new tests, 8 existing browser-identity regression tests affected by module delta. No new Python delta or repeat of previously accepted Python suites for the final candidate.
- `worker.js`, finite transport/temporary tabs, manifest, release builder, Queue, Python self_address.py, registry, permission and grant policy unchanged by this delivery. No desktop/host/browser operation.

## Executable integration contract (A5 owns worker/payload)
The new `SelfAddress.createOwner(chrome,{readOwner})` is an internal source-binding seam on the **existing** session-ownership controller. No new RPC route, queue, registry, bootstrap sender, browser listener endpoint or grant service. Legacy `create()` is preserved for the isolated historical fixture only; it cannot consume a record marked owner_mode.

For an A5-authorized **future shared worker candidate**, package self_address.js and import it synchronously at startup alongside the actual authorized owner provider. Example wiring (the provider name below is a proposed integration binding, NOT a currently available implementation):
```js
// A5: new candidate only, do not edit or repin the finite V017 payload.
importScripts("self_address.js");
// readAuthorizedBootstrapOwner must be supplied by the actual existing
// local lifecycle/binding owner and its verified sources, not a stub.
const ccSelfAddressOwner =
  typeof readAuthorizedBootstrapOwner === "function"
    ? SelfAddress.createOwner(chrome,{readOwner:readAuthorizedBootstrapOwner})
    : null;
```
Instantiate at startup, not lazily after navigation. One owner-aware controller; no legacy controller running alongside it. If actual provider unavailable, null/UNKNOWN; do not activate bootstrap. Do not expose this seam to runtime.onMessage, webpages, arbitrary JSON, other chats or a new unauthenticated endpoint. This patch/contract is deliberately not applied to the pinned finite worker. A5 may wire it only when the real owner/authorization/evidence exist.

### Source contract
`readOwner(ticket,phase,abortSignal)` is a private read-only adapter to the *actual* paired local owner, not a source of facts itself. It must return null if exact current evidence is absent. It must independently load its own durable initial reservation/owner record and compare the requested ticket; never echo caller-supplied fields, invent phase flags, derive from active tab/title, or treat user/agent JSON as authority. Before begin, prove that the tab/window was actually created by the authorized one-shot bootstrap owner, not an arbitrary matching tab. Require current grant/authorized scope and source of service-clear evidence. The owner continues to hold the existing initial reservation through actual completion; browser state is not a second reservation.

Exact object keys:
```text
ticket {project,agent,generation,request_id,manifest_digest,challenge}
phase
correlation_id
tab_id, window_id, document_id
input_request_id, prompt_sha256
observed_at_ms, expires_at_ms
owner_verified, grant_current, service_unrestricted
input_action_confirmed, receipt_verified, turn_inactive, no_draft
```
Correlation is byte-compatible with Python budget.initial_correlation(request_id): cc-initial- + SHA256(UTF-8 request_id). IDs and all flags are validated; timestamps must be current (<=5s), expiry bounded <=15min from observation; source deadline 2.5s and abort signal. `grant_current` is current preexisting bootstrap authorization, not a newly created agent grant. Source must use independently verified actual input action, exact receipt and actual end-of-turn/inactivity, not infer from clicks, lack of Stop, commits or fixture. Flags are validation of a *trusted source*, not authentication of arbitrary data.

| Phase | Existing owner prerequisites |
| --- | --- |
| RESERVED | Exact durable reservation/manifest, one-shot created tab/window and current grant; document_id, input_request_id, prompt_sha256 null. No confirmed action or receipt. |
| INPUT_AUTHORIZED | Actual authorized attempt and input digest bound to exact document returned at begin; no confirmed action/receipt yet. |
| COMPLETED | Exact same correlation, document, input request and prompt digest; input_action_confirmed, receipt_verified, turn_inactive, no_draft true; current grant/service-clear. |
| REGISTERED | Actual local registry/generation and existing reservation settled, matching prior receipt/attempt. Terminal browser cleanup only; no new grant/effect. |
| RECONCILED_NO_EFFECT | Existing durable cancellation/reconciliation with independently verified no effect, exact document/input (null input only if none), inactive/no draft; no input action/receipt. Terminal cleanup only. |

### Call sequence (no new transport)
1. Existing owner with durable one-shot reserved initial ticket and actual created exact tab calls `await ccSelfAddressOwner.begin(ticket.browser_binding(),ownedTab)`. Require DOCUMENT_BOUND, not UNKNOWN. Return contains ticket, correlation, tab/window/document IDs; **private** paired-owner only. Do not send/log this proof to GitHub. Register returned document with existing local owner's record.
2. Existing local owner obtains independent effect-time authorization for exact input (including request ID and prompt digest); `await ccSelfAddressOwner.claimInput(ticket,ownedTab)`. Require INPUT_BOUND; one-shot claim stored before result. The existing authorized input path must independently recheck grant, guard, exact document and exact prompt right at effect boundary; target exact tabId/documentIds, never arbitrary tab/current selection. This is binding metadata, **not** permission to send. No code in this package submits a prompt.
3. Only after actual independent completed evidence, `await ccSelfAddressOwner.capture(ticket,ownedTab)`. Must return CANDIDATE. Same root document, exactly one root-to-canonical-address transition after claim, no ambiguity/permission loss/navigation/replacement. CANDIDATE contains raw private address and has exact current Python self_address._capture schema (no extra correlation fields). Owner must associate it with the same locally retained claim; never put raw candidate in GitHub/console/status.
4. Existing local owner's `InitialAddress.register()` uses the private candidate through existing read_capture and its independently rechecked confirm_completed, preserving atomic Queue settlement. Current Python class is explicitly fixture-only; A5 cannot call a fixture proof or relax a gate to claim actual live. Real registration and existing scoped-grant provisioning must only happen after actual permitted independent evidence and exact registered generation. Never provision grant first. The agent's existing authenticated status/send/resume remains the same, URL stays private.
5. On durable successful settlement, `retire(ticket,ownedTab)` with verified REGISTERED; for a LOST/expired unsettled record, only after actual durable RECONCILED_NO_EFFECT (existing lifecycle cancel with independent no-effect confirmation). No restart/reissue if effect uncertain. No clearing of local durable tombstones or reservations merely because session ownership was retired.

### Limits / D2 acceptance
- **Actual owner source absent.** Current finite V017 owner starts from registered routes, not an independently authorized newly created root bootstrap. Its known A/B input results are not a source of general bootstrap identity or independent turn completion. Existing Python initial registration is fixture fenced. Thus no new live source/grant/transport has been established by this package. Current conversation's address remains UNKNOWN; no actual URL read, no actual bootstrap or deployment.
- Same-document root->canonical transition and exact documentIds behavior tested with synthetic Chrome API only. Full navigation, missing change events, browser process restart/reload, source timeout, storage failure, unknown proof must fail closed; source must independently validate continuity and durable one-shot state on restart. A failed session write followed by process loss cannot be treated as proof; do not recreate or reauthorize absent independent reconciliation.
- D2: independently inspect exact file delta and CI, validate source/phase semantics, no direct message handler or permission change, inspect A5 actual wired source separately. Do not rerun accepted old suites unless affected by changes. No fixture PASS may be promoted to live.
- A5: retain own source/build/deployment ownership; do not wait for full new-chat bootstrap to try the already authorized existing-route pilot if all independent conditions are met. Do not repin old V017 or claim readiness.
- CC-E delivery to A5/D2 is via GitHub; not an actual chat notification. No main/A5 write, merge, or deployment. No decisions requested from user.
