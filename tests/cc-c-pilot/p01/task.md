# CC-DEC009-P01 — bounded manual pilot task

Synthetic test only, project CC-DEC009-P01. No PWG, production, browser automation, history/output extraction, automatic transport or service-limit bypass.

Worker W: read this pinned document only after the operator has manually relayed the TASK_ASSIGNED for correlation p01-turn1. Confirm this exact test value: the three integers 12, 8, 21 have sum 41. Write a short report stating the input and calculated result (only synthetic data), on branch cc-pilot-dec009-p01 in tests/cc-c-pilot/p01/report.md. Create one immutable v2 REPORT_READY event in tests/cc-c-pilot/p01/events/p01-report.json addressed to C, task P01, correlation p01-report1, release_turn true, release_correlation_id p01-turn1, document pointing to the actual report commit. Use only the scoped agent CLI after the operator confirms the manual task receipt and the pilot credential is provisioned. Do not use any existing agent grants or routes. Do not mark SENT, claim/reconcile, infer readiness or listen for more work. End after reporting the exact commit and actual CLI result.

Coordinator C: after an explicitly confirmed manual delivery of p01-report, read the pinned report and independently verify the synthetic result; report receipt manually, then end. No additional task or automatic send.

The operator owns route registration and manual receipts; GitHub content alone is not receipt evidence. This document contains no real chat data.
