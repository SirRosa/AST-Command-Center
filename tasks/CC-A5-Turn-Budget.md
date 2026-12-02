# CC-A5 — global turn budget / checkpoint (2026-12-02)

Implemented on existing Queue, candidate code pin f0d585620f65f1871681e3379924fb524126032a. C2's accepted renderer + adapter already integrated; no duplicate cherry-pick. D2's prior V017 scoped acceptance remains pinned separately. V017 extension payload/package not changed by this work.

## Delivered

- Explicit persistent activation with global capacity 1–6, role ceilings 1 conductor / 4 executors / 1 tester across projects. Same SQLite write transaction reserves before claim; manual pre-start uses the same budget; unassigned roles and unaccounted active turns fence new work.
- Dispatching, working, uncertain and logically released but not independently confirmed inactive turns retain capacity, including resources. Exact v2 correlation/task release and separately confirmed actual inactivity required. Reconciliation of positively established NOT_SENT returns capacity; uncertainty survives restart. Resume and managed fixture claim use the existing reservation path. Role changes and lifecycle cutover fenced while reserved.
- Durable global service-limit latch, explicit confirmed clear that stays paused, separate resume. Trusted fixture monitor recognizes a fresh explicit SERVICE_LIMIT observation; UNKNOWN is not a limit. CLI/operator instructions in OPERATOR.md. No new dispatcher, queue, browser transport, or automatic observation of private chats.

## Verification

Run 46803983570, exact tested SHA f0d585620f65f1871681e3379924fb524126032a:
- Linux job 143197242865 SUCCESS; actual raw log: 12/12 new budget tests PASS, existing three-hop V017 controller integration with guard disabled PASS 1/1.
- Windows job 143197242453: IN_PROGRESS at checkpoint.
- Initial run 46803538799 failed two monitor integration cases (omitted import and service-limit hook), repaired 905158438ddf836fa61bdb05058b419956e22af3. Next run 46803645902: 11/11 new cases pass; legacy regression 150/151 on Linux, sole failure Windows WAV-path expectation. Kept legacy test unchanged and moved regression to Windows rather than suppressing it. Added targeted managed-turn test and status visibility, now 12/12.
- Exact V017 evidence branch remains 268f83b75f19e09df6d1867f2d7ddd60dd22b49d. No real deployment, new live delivery or native closure evidence.
- Compared candidate against e2be7925a7aaec1791c9cc266e903f22eda4546c: nine expected files, no extension payload change.

## Limits and next step

Guard remains opt-in in existing manual-only installations. No live service-limit detector or independent automatic proof of inactive generation proven; trusted operator confirmation is currently required. Actual bootstrap/handoff accounting in live chat lifecycle is not delivered; existing fixture lifecycle is fenced while a turn is reserved. Before autonomous pilot, verify these remaining surfaces and enforce activation on the shared queue. D2 may independently inspect this exact new guard and its existing CI results; do not repeat accepted transport attempts. No new assignment to C2 needed for already accepted adapter.

V017 installation and actual A→B→A remain NOT_RUN / BLOCKED_UNRESOLVED. No historical denial reanalysis, prohibited retry, paired-host mutation, or PWG changes. No claim of product completion or elapsed time measurement.