# CC-A4 — V017 deployment handoff (DEPLOYMENT FIRST)

## Release status

Candidate 0.1.7, based on the A3 extension payload unchanged from fc9bf73f8bbb355facfc2e574a33ee386e68ff66. The release package contains the four public extension source files and the current controller delta, together with exact Git blob pins and SHA-256 checksums. It excludes routes.js, config.js, local.json, any browser profile, database, or credential. This is not a standalone installed extension: the paired configuration remains local; the controller delta uses the existing Command Center checkout and Python/Node. Do not copy the candidate over the existing installation while the live controller is not complete.

## Deployment sequence

1. Preserve the current V016 installation and its pending v016-ba event. Current checkpoint verified the historical zero-contact result and the actual unclaimed, paused Queue. The V016 reverse is not yet a completed delivery. Do not reset or recreate Queue.
2. Finish the actual V017 controller lifecycle using the existing Queue, RegisteredSession and C2 adapter. The three endpoint handlers are presently bound to a synthetic localhost fixture. The existing live runner has no V017 lifecycle owner, cannot issue an actual temporary offer, and closes its broker after dispatch. The candidate extension will not have an operational live temporary-tab controller until this is addressed. This is the actual code blocker, not a missing validation suite.
3. Before any installation, compare installed V016 public files with release-index.json install_base_git_blobs and ensure the existing candidate pins match. Back up exactly the replaced files under a new versioned backup directory. Preserve local route and pairing files in place; do not export them. Keep a safe rollback to the complete V016 payload.
4. Only with a working, independently scoped controller and current actual authorization, stage the four V017 files (new temporary_tabs.js, transport.js, worker.js, manifest.json last), verify exact payload, and reload the existing extension normally. No change to optional origin permission or local routes. Do not activate if V016 state/ownership or current restriction is uncertain. Check loaded version, exact target, no active service alert, and only then run a bounded authorized trial. Retain the old no-effect marker and stop on ambiguous effect or acknowledgement.
5. Native removal and independent receipt/release are required for an actual lifecycle acceptance. The fixture endpoint suite is not proof of Chrome closure or autonomous readiness. Do not deploy to PWG.

## Authorization boundary

User changed priority to DEPLOYMENT FIRST and lifted organizational restrictions. This is not a global ReMCP block. Prior A3 explicitly denied operation was a combined transfer and execution of V017; exact refusal text unavailable in the recorded handoff. Do not repeat or route around that denied operation. Read-only host inspection was independently permitted. No new tool denial occurred in this packaging step. Package build does not use a paired host, remote ChatGPT, browser or controller dispatch. No further validation framework has been added.
