# CC-A5 — SELF_HOSTING_FIRST shared monitor integration (2026-12-02)

**Scope: FIXTURE / PARTIAL_VERIFIED_SCOPED. Actual self-hosting and deployment not accepted.**
Authority tasks/CC-Self-Hosting-First.md, main 6796453061cf2c73de43399687041d39499e7306. Execution branch work/cc-a3-transport-poc, code pin f58b14822f3a690a59dd35cc306c0aa471beb205. No reset or merge of stale C2 code. No host mutations, no repeated or rerouted denied operation, no PWG action.

## Delivered actual implementation
- 54df1bc6ae294fcec65ba66099e398429e16026f: exact C2 renderer patch integrated after checking both original blobs; C2 source 9ad8f37f2178804dc5b067193e156284629289ff, test blob 82461c6d83486fb8b314ebd7ae72c35cd57c9829 unchanged. Existing Queue renderer now canonical in resume and fixture transport claim authorization. Existing admission fences retained.
- 4b4cae36ee5ca925e5a2f519cae3ff106acafea1: existing Monitor/QueueResumeHooks/Queue connected to exact independent fixture turn-end observer; durable generation+route binding of actual reservation before effect. DELIVERED, exact v2 release, actual independently simulated turn-end evidence, current route and generation required. No extra monitor, broker or queue. Unknown/mismatched/stale/uncertain evidence cannot free capacity. Guarded monitor halts/pauses on uncertain delivery. Live sources not enabled.
- 6dcae10af82a875bd9266fbdd31db6fc79b9bd3d: explicit scoped mode in send_message.py and resume_agent.py delegates existing agent_control auth, same operator-queue.sqlite3, no legacy DB creation or self-declared identity. Wrong actor rejected. Previous generation checked on promotion and authorization, even after old end observed but before new readiness. Existing fixture integration now uses these actual script entrypoints and local pinned Git verification (origin assertion stub only).
- f58b14822f3a690a59dd35cc306c0aa471beb205: exact bound guarded fixture reservation can retain an early checkpoint as AWAITING_RECEIPT. Checkpoint admission and durable intent are atomic in existing Queue transaction; ScopedQueue grant checked inside same transaction. No receipt inferred, no dispatch until DELIVERED and exact release/end/ready. Legacy or live unbound routes still reject unconfirmed turn. Cancellation/handoff/expiry and generation change retain normal guards, uncertainty survives restart, no automatic retry.

## Verified CI
Prior 98c969dab14027b223864c4b5f57327023e66e8f run 46805619402 both jobs SUCCESS, supersedes IN_PROGRESS in previous checkpoint. C2 integration run 46806260382 Linux SUCCESS. Shared monitor run 46806505891 both jobs SUCCESS. Scoped scripts/generation run 46806842847 both jobs SUCCESS, Windows 151/151 exact SHA 6dcae10af82a875bd9266fbdd31db6fc79b9bd3d.
Latest run 46807286000 exact pin f58b14822f3a690a59dd35cc306c0aa471beb205. Linux job 143208382167: completed/success; Windows job 143208382781: in_progress/pending.
2026-12-02T04:05:17.4962719Z ##[group]Run echo "TESTED_SHA=$(git rev-parse HEAD)"
2026-12-02T04:05:17.4965357Z [36;1mecho "TESTED_SHA=$(git rev-parse HEAD)"[0m
2026-12-02T04:05:17.5224176Z TESTED_SHA=f58b14822f3a690a59dd35cc306c0aa471beb205
2026-12-02T04:05:20.3651799Z Ran 21 tests in 2.323s
2026-12-02T04:05:20.6832886Z Ran 3 tests in 0.130s
2026-12-02T04:05:21.0682349Z test_awaiting_receipt_cancel_is_durable_and_not_promoted (test_self_hosting_monitor.SelfHostingMonitorTests.test_awaiting_receipt_cancel_is_durable_and_not_promoted) ... ok
2026-12-02T04:05:21.2435930Z test_checkpoint_arrives_before_delivery_settlement (test_self_hosting_monitor.SelfHostingMonitorTests.test_checkpoint_arrives_before_delivery_settlement) ... ok
2026-12-02T04:05:21.3930187Z test_generation_changes_after_exact_end_but_before_promotion (test_self_hosting_monitor.SelfHostingMonitorTests.test_generation_changes_after_exact_end_but_before_promotion) ... ok
2026-12-02T04:05:22.4087684Z test_two_resumes_report_next_assignment_same_monitor_and_queue (test_self_hosting_monitor.SelfHostingMonitorTests.test_two_resumes_report_next_assignment_same_monitor_and_queue) ... ok
2026-12-02T04:05:22.5942643Z test_uncertain_delivery_pauses_and_never_promotes_resume (test_self_hosting_monitor.SelfHostingMonitorTests.test_uncertain_delivery_pauses_and_never_promotes_resume) ... ok
2026-12-02T04:05:22.5944977Z Ran 9 tests in 1.713s
2026-12-02T04:05:28.6234151Z Ran 11 tests in 5.877s
2026-12-02T04:05:36.3147785Z Ran 21 tests in 7.492s
2026-12-02T04:05:43.8925850Z Ran 1 test in 7.389s

Observed latest steps for Linux: Set up job=success; Run actions/checkout@v4=success; Run actions/setup-python@v5=success; Verify tested SHA=success; Global role, capacity, recovery and service-limit acceptance (fixture)=success; C2 canonical renderer integration on shared candidate=success; Shared fixture monitor self-hosting cycle=success; Existing panel and budget actions on the same isolated Queue=success; Existing fixture lifecycle regression on changed reservation boundary=success; Existing finite V017 controller on changed Queue with budget disabled=success; Post Run actions/setup-python@v5=success; Post Run actions/checkout@v4=success; Complete job=success.

New monitor fixture proves one persistent operator queue and existing monitor across initial TASK_ASSIGNED, two distinct same-task checkpoint/resume turns, restart preserving pending request and bound generation, final REPORT_READY delivery and next TASK_ASSIGNED. Existing checkpoint notifications are preserved FIFO and settled as ordinary notifications, not silently discarded. Tests use actual scoped script entrypoints and disposable Git pins, but adapter receipts and lifecycle observations are synthetic. No actual user chat / true independent live receipt / native tab closure proven. No manual relay in fixture; explicit fixture restart resume is not a live autonomy claim. Early receipt race proof covers DISPATCHING, uncertainty pause, restart, duplicate and cancellation. The system never treats checkpoint as receipt.

## D2 / CC-3
D2: independently inspect exact new code/CI evidence, including latest receipt state and shared runtime test; no duplicate CI or live attempts. Prior review ea47bc169cb0237f3930f0b6d3b1b4ecec3438fd remains valid only at prior pins. C2 patch consumed, no overlapping ownership. CC-3: retain planning ownership and minimal real pilot only once authorized and actual transport/ready evidence exists. These are repository instructions, not proof another chat received a notification.

## Remaining real gates
Existing V017 evidence branch 268f83b75f19e09df6d1867f2d7ddd60dd22b49d; no new live proof. V017 install/loaded version, independent actual ready/inactive observations, actual delivery receipt/reconciliation integration, real shared monitor transport, actual two resumes, final report and next task receipt, self-update/rollback on actual host remain NOT_RUN / BLOCKED_UNRESOLVED. Existing finite V017 runner is not the shared production monitor; retain its finite scope, do not remove fixture/live fences to manufacture readiness. No live-enabled extension or monitor generated by this work. Old package and current Queue must not be conflated. Actual service restrictions and existing permission boundary remain. This is progress toward user-free development, not user-free operation achieved.
