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

## CC-A5 continuation — shared operator queue, lifecycle and update safety

Latest main consulted: SELF_HOSTING_FIRST, no actual authorization change for the refused operation. Exact execution pin 98c969dab14027b223864c4b5f57327023e66e8f; cumulative changes since prior checkpoint ad94abbd5f11736f37709476ff21d7559962188f are confined to nine Queue/panel/lifecycle/test/workflow/documentation files, no extension payload or transport change.

Implemented and committed:
- 0303b29397ad51778fb9ce4534d9c54d15e0cd3e: actual operator panel controls operate on its existing operator-queue.sqlite3; budget/service CLI now requires exact existing database path, not implicit legacy queue.sqlite3. Shared role/cap/reservation display, actual operator confirmation, service latch, manual pre-start/cancel. No new transport; retained existing HTTP origin/CSRF checks. Run 46804692951 both jobs SUCCESS.
- d61ed12da4cf2911ed14b0ea99e4210af3cf94bd: fixture lifecycle PREPARED atomically reserves the same global slot before successor preparation; role ceilings, service latch, uncertainty/restart and exact cutover/no-effect settlement; no generic release/manual cancel can clear it. Existing pending unbudgeted handoff blocks activation of guard. PREPARED in PAUSED is metadata only, not permission to send. Initial real chat creation/bootstrap remains unproven; existing initial adoption enrolls a pre-registered fixture route only.
- 866f2ddc930ca43c86c546493f6c479e7bcf32cc: serialized Queue schema initialization (previous executescript implicitly committed BEGIN IMMEDIATE), concurrent upgrade preserves prior reservations; explicit CLI activation confirmation, unknown resources fence admission. Run 46805302580 both jobs SUCCESS: Linux 19 budget/handoff + 11 panel + 21 lifecycle + 1 finite V017 integration; Windows 151/151.
- 98c969dab14027b223864c4b5f57327023e66e8f: transactional SQLite compatibility fences reject ordinary stale writer unbudgeted active events/agents, dropping still-reserved resources, or unpausing while service limit latched; inconsistent recovery pauses without overwriting uncertain state. Not a security boundary or substitute for exclusive process ownership during actual update.

Exact latest verification: run 46805619402, Linux job 143202775252 SUCCESS. Raw log TESTED_SHA=98c969dab14027b223864c4b5f57327023e66e8f, 21/21 budget/handoff, 11/11 panel, 21/21 fixture lifecycle, 1/1 existing finite V017 integration with guard disabled = 54/54 scoped fixture tests. Windows job 143202775703: IN_PROGRESS at checkpoint.
Prior pending Windows result from f0d585620f65f1871681e3379924fb524126032a: run 46803983570/job 143197242453 actual SUCCESS, raw log 151 tests. All reported CI scopes are synthetic/fixture; no real user browser or service effects.

Existing exact V017 payload candidate 6f36ff80401bad9ace9f7a7c08d0a1efd0dbdcfb/artifact 15566951540 remains separate; do not treat the later Queue code as proof of deployment or mix releases/checkout dependencies without verification. Evidence branch cc-dynamic-ab-v017 still 268f83b75f19e09df6d1867f2d7ddd60dd22b49d. No host mutation, no PWG action, no reroute/retry of rejected operation, no historical denial analysis. Actual installation, loaded version, self-hosting cycle, real A→B→A/native close, live bootstrap and autonomous service/turn-end observation remain NOT_RUN / BLOCKED_UNRESOLVED. D2 can review existing exact changed-code/CI evidence without rerunning accepted transport tests; no chat start claimed. Guard remains explicitly activated, actual deployment must maintain exclusive current process/checkout and genuine authorization. No claim that guard satisfies actual service limits or that SELF_HOSTING is accepted.
