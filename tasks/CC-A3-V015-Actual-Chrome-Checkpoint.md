# CC-A3 — 0.1.5 actual Chrome verification

Previous implementation/checkpoint: 7e9a124d5a443fdb2e8b020b6bb961c66dd84ef5 / 15bd209f47b933baceb2831f97e3d00ebc0286e9. User confirmed reload. Prior fixtures 22/22 PASS preserved.

Actual bounded local broker PID 14592, isolated CC-PASSIVE-AB-V014 test Queue: exit code 0, runtime 20354 ms, PASSIVE_QUEUE_VIEW_LISTENING_READ_ONLY then PASSIVE_QUEUE_VIEW_SAMPLE_RECEIVED. No operator click requested or initiated; no desktop input, focus switch or page operation performed by executor. Exact registered A/B routes remain local.

Native Chrome UI snapshot before: 70 nodes, not truncated, extension button title "CC passive: A BACKGROUND; B BACKGROUND; same window; local Queue awaiting sample; no send". After: 70 nodes, not truncated, exact title "CC passive: A BACKGROUND; B BACKGROUND; same window; Queue sample PAUSED; A IDLE q=0 blocked=1 uncertain=0; B IDLE q=1 blocked=0 uncertain=0; no send". This independently verifies actual Chrome inventory and actual authenticated automatic localhost Queue sampling, including correct display of the isolated paused Queue counts, with both test tabs inactive in one window.

AUTOMATIC_LOCAL_VIEW: PASS_SCOPED. Browser metadata and Queue state are distinct. No claim, send, production Queue mutation, remote page access or PWG mutation. Broker exited; no remaining owned processes. Continuous operation over multiple alarm cycles not verified by this one-shot broker. Live A/B task exchange and autonomous dispatch NOT_RUN; v0.1.5 intentionally read-only. No claim of production readiness. No additional extension reload needed for the completed test.

Next independent scope: explicit finite A/B transport test design on the established registry, with Queue as single authority and exact scoped authorization, independent receipt evidence, no automatic reissue on uncertainty, and stop on service restriction. Do not equate tab presence or an IDLE Queue row with actual chat readiness.
