# CC-A3 — V017 static review and pure validation checkpoint

Reviewed exact candidate commit 4830a8a2e8a45737102dd9a5a127a452619ece64. The previous combined ReMCP source transfer and execution was explicitly blocked; it was not repeated, rerouted, or substituted with another browser execution. No files on Windows were changed. No live ChatGPT action, browser automation, extension reload, dispatch, or previous uncertain event reissue was performed.

## Independently executed data-only checks

Pure JavaScript validators `dynamicOffer` and `validCloseProof` were compared verbatim with source blob 353181b6925c408610cf18c59e37f763420de019, then exercised in a standalone JavaScript isolate, with synthetic UUIDs and hashes. No browser APIs, service calls, OS commands, transport execution, or blocked test suite were used.

18/18 expected results matched:
- Offer: valid; wrong project; wrong recipient; wrong route; wrong correlation; unknown event; short nonce; extra field; absent registry entry (9 cases).
- Closure proof shape: valid; wrong nonce; malformed release hash; malformed receipt hash; wrong recipient; wrong correlation; extra field; wrong route; missing proof (9 cases).

Additional counterexample: both receipt_commit and release_commit equal to 40 zeroes satisfy validCloseProof. This establishes that this function verifies format and identity only, not existence or authenticity of the underlying receipt or release.

## Integration audit and required corrections

- The three temporary-tab protocol endpoints are not implemented by any of the inspected existing controllers: run_samewindow.py (blob e4c4dcbacdc97387165e24702467ccb37e2680d4), queue_view.py (0b6c94f62bc670d3a372f8a06c13972d3a414a66), and mv3_registered/bridge.py (ee4accba760da9755662108760e8e792145b86dc). The existing controllers expose /test-target, /passive-view, /target, /observe, /inspect, /poll, /authorize and /result, but not /temporary-offer, /temporary-close or /temporary-closed. V017 is therefore incomplete, not an operational extension.
- A syntactically valid hash is insufficient for closure. A genuine receipt and a matching release must be independently verified against immutable evidence and the existing queue before a closure decision can be trusted.
- The candidate clears the stored ownership record before receiving acknowledgement of closure. If acknowledgement is unknown, the next cycle could accept another offer. Stop rather than proceed when closure confirmation is ambiguous.
- A thrown tabs.get error is not conclusive evidence that a tab was removed: error type is not distinguished. No claim of verified tab closure may be made on that basis alone.
- Chrome lifecycle and ownership checks are non-atomic. Browser/user activity between final validation and tab removal remains a residual race. Do not claim unconditional protection of every user-adopted tab. The correct default for ambiguous ownership is leaving the tab open.

PURE_VALIDATION_PASS_SCOPED (18/18). STATIC_INTEGRATION_INCOMPLETE. The V017 Chrome-mock orchestration suite, real browser integration, and V016 reverse continuation remain NOT_RUN in this turn. No changes were made to the deployed V016 extension. Do not classify V017 as delivered or install it on the basis of these results. The blocked operation is not to be repeated or circumvented.
