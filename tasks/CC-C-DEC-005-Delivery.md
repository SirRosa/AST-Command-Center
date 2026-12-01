# CC-C DEC-005 — CONTEXT_TELEMETRY_BASE

Baseline e95800dc1dc4e78cac266fbb5023e9275bc700a3. Independent module, trusted local numeric-only API, no integration file edits. No local slot or actual data accessed.

Design: per project/logical agent/generation with immutable role/model/mode/work codes; SQLite ct_* tables only. No new queue or dispatcher. Sources remain separate, missing is UNKNOWN (not zero), counters/measurements carry coverage and quality. Dispatcher accepts positively confirmed receipts and supplied length only; own instrumented operations explicit; Git protocol events verified through existing immutable authorized source check, not inferred account author/commits/CI activity. Report snapshots cumulative per source, checkpoint label from explicit assessor; empirical comparison requires comparable fully reported metrics and independent labelled generations. No real context percentage or automatic handoff. Windows fixture tests pending.
