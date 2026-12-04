# CC-OPERATOR-RELEASE-01 — actual ordinary Windows start/release

Authority: CC-4 DEC-011, 9c8206e3. Base 36cf2d2f249795f29268723cafee4b8c81d53e17. Exact candidate fafc1390f594c2b446018a691f4a1de9372da1f1, operator_panel.py blob 7673fa55865b25b8cde253e94414ab77af6a0551. No candidate/runtime modifications. Exact previous Actions 47115935105 has zero artifacts; clean pinned checkout used instead of new installer. Prior VIS-01 acceptance not repeated.

## Actual single cycle

Chosen environment: disposable GitHub Actions Windows runner, not Paweł's paired PC. Independent isolated operation on a new home and listener; not an alternate route to the earlier denied old-installation operation. No paired-host command, no browser/focus, no production or PWG inspection. The normal entrypoint starts its usual runtime thread and empty polling loop; absent config means no GitHub sources or voice; ordinary constructor means no adapter and no fixture preview. No network effect beyond repository checkout and own loopback requests; no instrumentation claim about OS-wide network activity.

Package commit 9141421bce3be4c65fe4d7bd4aa81c6d29ab6ed3, [Actions 47359560502](https://github.com/SirRosa/AST-Command-Center/actions/runs/47359560502), job 145133127251. Raw log:
- 14:58:24.9619593Z PREFLIGHT: exact candidate, panel blob, pristine checkout, normal entrypoint, no --open, no source/voice, documented confirmed shutdown form, direct owned child handle.
- 14:58:24.9648718Z START: one direct Python child, PID 7196 on disposable runner, explicit new TemporaryDirectory/home, port 0. No preexisting DB/config.
- 14:58:25.3642353Z OWNED: netstat confirmed own PID listening exclusively 127.0.0.1:59024, neither reserved port. New own DB exists, config absent, same byte-range lock unavailable while child holds it.
- 14:58:25.3934526Z HTTP_READY: GET=200, PAUSED, MANUAL_ONLY, empty events, no active reservation, shutdown form available, no fixture preview.
- 14:58:25.4094726Z SHUTDOWN_ACCEPTED: ordinary same-origin confirmed shutdown form POST=200. CSRF field retained only in process memory, no token logged, no other action or request.
- 14:58:25.9394246Z RELEASED: actual child exit_code=0, listener absent, own lock successfully reacquired/released, config still absent. Read-only inspection of **own new DB after exit**: agents=events=cc_turn_reservations=notices=resource_locks=0; paused=true. No forced termination or second start.
- 14:58:25.9400043Z FAIL: outer evidence script PermissionError during final temporary-directory cleanup, step/job exit 1. This happened **after** actual ordinary child exit, listener/lock release and empty queue readback. Do not label Actions SUCCESS or temp cleanup verified. The exact error path was not logged; inspection found a concrete open SQLite readback handle (Connection context manager does not close it), consistent with Windows cleanup failure.
- Minimal correction 3dc6248ff553b56d5236c94051adacbaf9f43057 closes that read-only connection explicitly using contextlib.closing before the temp directory exits. Only evidence helper changed, not panel. Verified commit diff and no new workflow run ([skip ci]); correction not re-executed because the requested single panel cycle was consumed. Temporary-directory deletion on original run remains unverified; disposable runner ended, no user-host residue. No second panel start to improve CI color.

## Repeatable card

[Start/release instructions](../tests/manual/cc-operator-release-01/README.md), corrected release01.py at 3dc6248f. Ordinary exact pinned checkout command: `py -3.11 -B operator_panel.py --home "<fresh separate temp directory>/home" --port 0`. Use reported own loopback address, no --open. Confirm own PID/lock, one HTTP readiness check, use documented confirmed shutdown form or own console Ctrl+C. Actual tested mechanism was form, not Ctrl+C. Wait for actual exit0, listener absence and own lock reacquisition. Never use existing installation's default launcher/home or ports 8765/8876. Stop if ownership or authorized release unavailable; no retry or alternate denied operation. Reproducible verification wrapper documented, no new installer, no deployment.

## Verdict

NORMAL_OPERATOR_START_RELEASE_PASS_SCOPED — **actual ordinary panel lifecycle criteria met on disposable Windows**. Wrapper job FAILURE / TEMP_CLEANUP_UNVERIFIED, minimal handle fix committed but not runtime retested. No claim of actual user's host cycle, installation update, production readiness, live report ingestion, autonomous transport, real chat delivery, or SELF_HOSTING. No prior accepted suites repeated. No main/production/permissions/PWG/Work/Codex changes. One cycle consumed, own process closed. Independent CC-4 review of actual raw log and correction possible without repeating trial.
