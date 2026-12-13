---
name: evidence-rules
description: Enforce ZXY citations, immutable artifacts, evidence labels, and identity gates
---

## Evidence and claims

Material reported claims require citations containing `source_id`, `document_id`, exact `locator`, and `sha256`. Derived claims require a reproducible `calculation_id`. Label assumptions, forecasts, estimates, and judgments explicitly. A citation to a document without a specific locator is insufficient for a material reported figure.

Never modify raw sources or the frozen input manifest. Normalize figures only with traceable source identities, periods, units, currencies, scales, definitions, and limitations. Preserve conflicting values and unsupported areas as gaps.

Label each result according to what was actually exercised:

- `live`: a real host/model execution with correlatable native identities and returned artifacts.
- `deterministic`: executable local fixtures and runtime checks.
- `recorded-reference`: a prerecorded example, not a new execution.
- `pending` or `blocked`: not exercised, or prevented by an unresolved gate.

Documentation, deterministic tests, and scripted artifacts are not live model evidence. Incomplete evidence, reviews, or packages never count as delivery.

## Attempts and identities

Every artifact includes the exact `run_id`, `task_id`, `request_id`, `attempt_id`, `role`, `package_id`, and `input_snapshot_id` from its WorkRequest. Write only the attempt-specific `output_path`; never overwrite another attempt or edit the checkpoint, trace, release, or committed artifact directly.

A WorkerReport repeats all request identities and adds `parent_agent_id`, the host-observed `child_agent_id`, timestamps, dependencies, artifact path, and SHA-256. Use the Controller-supplied parent correlation value exactly; do not describe it as a native host ID unless the host actually confirms it. Never invent, guess, or reuse a native parent or child identity. If native correlation is unavailable, leave live delivery blocked and report that limitation. Logical IDs and deterministic test IDs are not proof of live correlation.

Hash the bytes actually submitted. The Controller quarantines stale, duplicate, malformed, or hash-mismatched deliveries; do not resubmit under another attempt to bypass a rejection or repair allowance.
