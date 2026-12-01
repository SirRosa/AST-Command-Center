# CC-A2 REF03 — one manual acceptance event

Project: CC-A2-REF03. Sender: C. Recipient: W. Event: cc-a2-ref03-task1. Task: REF03. Correlation: cc-a2-ref03-turn1. Source branch: cc-a2-readiness-reference.

This is a new isolated, single-delivery reference, not the old POC, not PWG, not production. Operator sends the Queue-generated notification manually once only. No desktop, local tooling or browser automation by the receiving chat. Do not execute before receiving that exact notification with its pinned document URL. Do not accept unrelated events or a mere bootstrap message.

## Receiver W

1. Confirm the notification matches the project, recipient, task, event and correlation above and this document's pinned Git commit. Verify the trusted branch/event file at `tests/cc-a2/ref03/events/cc-a2-ref03-task1.json` through GitHub. If mismatch, stop without publishing ACK.
2. Compute 7 × 9. On branch `cc-a2-readiness-reference`, create `tests/cc-a2/ref03/ack.md` containing project, recipient W, original event ID, original correlation ID, original pinned document commit, result, and explicit acknowledgement of the exact notification. No chat URLs, lease tokens, secrets, other messages or response history. If ACK already exists, verify it, do not overwrite or duplicate.
3. Verify the actual ACK document commit SHA. In a separate subsequent commit, create `tests/cc-a2/ref03/events/cc-a2-ref03-ack1.json` using exactly the schema below, with the verified full ACK document commit and current UTC timestamp. If the event already exists, verify its fields; do not overwrite. This is a standalone release (RECORDED, not a second notification).
4. Confirm the commits and end the turn. No retry or follow-up delivery; no active waiting.

```json
{
  "schema_version": 2,
  "event_id": "cc-a2-ref03-ack1",
  "project_id": "CC-A2-REF03",
  "sender": "W",
  "recipient": "C",
  "type": "TURN_RELEASED",
  "task_id": "REF03",
  "correlation_id": "cc-a2-ref03-closed",
  "release_turn": true,
  "release_correlation_id": "cc-a2-ref03-turn1",
  "created_at": "CURRENT_UTC",
  "requires_user": false,
  "document": {
    "repository": "SirRosa/AST-Command-Center",
    "commit": "VERIFIED_FULL_ACK_DOCUMENT_COMMIT",
    "path": "tests/cc-a2/ref03/ack.md"
  }
}
```

The operator's local Queue lease is never included in the message or ACK. CC-A2 checks the actual reservation and finish locally by event ID, recipient, correlation, lease continuity and trusted ACK; a matching ACK is evidence of receipt of this exact event, not of independent automated readiness or automation.
