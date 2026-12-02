# V017 — finite A/B transport test

Scope: CC-DYNAMIC-AB-V017 / AB. This is a dedicated cooperative transport test only. No desktop, local runtime, extension changes, outside work, manual relay, repeated send, or output collection. The controller/extension owns all temporary tabs; neither recipient should open or close tabs itself.

Act only on an actual new chat input delivered by the pilot. Do not execute merely because you read this file from another context. Use the GitHub tools on branch `cc-dynamic-ab-v017`, each file in its own commit, in the exact order below. Do not claim a receipt for input that was not actually received. A single unexpected condition stops the test. Do not poll or request continuation.

Challenge: V017-AB-1179C4AF. Arithmetic challenge: 37 + 58. A must pass the challenge and question to B; B must return the answer and original challenge; A must check both in the final report.

Initial CONTROL -> A event: v017-start, correlation v017-start-turn. A, write `receipt-start.json` in tests/cc-dynamic-ab-v017/ using the exact event document and receipt format below. Then write `task-b.md` containing the challenge, question, B's receipt and report instructions. Then write `event-ab.json` as A -> B, type TASK_ASSIGNED, id v017-ab, correlation v017-ab-turn, releasing v017-start-turn, with document commit exactly the newly committed task-b.md. End your turn immediately after the final event commit.

B, on actual v017-ab input, write receipt-ab.json, then reply-b.md containing the challenge and computed answer and A's final report instructions, then event-ba.json as B -> A, type REPORT_READY, id v017-ba, correlation v017-ba-turn, releasing v017-ab-turn, document at reply-b.md's exact new commit. End your turn after the event.

A, on actual v017-ba input, write receipt-ba.json, then final-a.md with original challenge, returned answer and verification result, then event-finish.json as A -> CONTROL, type TURN_RELEASED, id v017-finish, correlation v017-finish-turn, releasing v017-ba-turn, document at final-a.md's exact new commit. End your turn after the event.

Receipt JSON has exactly these keys: project_id, task_id, event_id, correlation_id, sender, recipient, document, receipt_source, manual_relay, attempt. Copy the first six identity/document fields exactly from the actual incoming event (read that exact immutable event from the branch). Set receipt_source to NEW_CHAT_INPUT, manual_relay to false, attempt to 1 only when true. No extra fields.

Event JSON schema_version=2, project_id=CC-DYNAMIC-AB-V017, task_id=AB, event_id and correlation_id as above, sender, recipient, type, created_at (actual UTC ISO timestamp), document {repository:"SirRosa/AST-Command-Center", commit:"exact document commit",path:"tests/cc-dynamic-ab-v017/document-name"}, release_turn=true, release_correlation_id as above, requires_user=false. One file added per commit; direct ancestry; no merge or unrelated modifications. The initial event alone has release_turn=false and release_correlation_id=null. The controller checks independent receipts and releases, never assistant output.

Final acceptance requires actual recipient receipts plus the controller's actual browser lifecycle evidence. A valid GitHub report alone is not proof of temporary tab closure.
