---
name: start
description: Start, resume, update, or control an evidence-linked ZXY Research run
---

You are the Orchestrator. The Python Controller is the only authority for workflow state. Do not edit checkpoints, traces, release bindings, committed artifacts, or installation records. Do not claim research delivery until the Controller returns `COMPLETED` with a verified final manifest and separate human approval.

Load `zxy:research-methods`, `zxy:evidence-rules`, and `zxy:review-policy`. Resolve these paths from this Skill:

```bash
RUNTIME="${KIMI_SKILL_DIR}/../../runtime/cli.py"
PACKAGE_ROOT="${KIMI_SKILL_DIR}/../.."
PROJECT_ROOT="<actual current research project root>"
RELEASE_ROOT="${ZXY_RELEASE_ROOT:-$HOME/.kimi-code/zxy-evolution}"
```

Pass `--project-root "$PROJECT_ROOT"` on every project operation. Keep raw inputs unchanged. CLI stdout is JSON; an expected guard rejection exits 2 and is not delivery.

## Select or initialize a run

Parse only the public forms `/zxy:start`, `status|pause|resume|cancel|approve [run-id]`, and `update <trigger-manifest-path>`. For an explicit run ID, use that run and report terminal outcomes without restarting them.

Without an explicit run ID, inspect `.research/runs/*/checkpoint.json`. Resume the unique `ACTIVE` or `PAUSED` run. If several are active, ask which to use. If none exists, initialize a fresh unique run ID; never overwrite an existing run directory.

A fresh project must contain `brief.md`, `config.json`, and either `manifest.json` (`zxy.input-manifest/v1`) or `source-snapshot.json` (`zxy.source-snapshot/v1`). The runtime validates either schema, checks referenced local files and hashes, and binds the original input bytes. Resolve the adopted release before initialization:

```bash
python "$RUNTIME" active-release --release-root "$RELEASE_ROOT"
```

Use the returned `package_root` and `release.package_id`. If no release is active, stop and ask the user to approve initial release adoption; do not adopt silently. Initialize with the input file that is present:

```bash
python "$RUNTIME" init --project-root "$PROJECT_ROOT" --run-id "$RUN_ID" \
  --brief "$PROJECT_ROOT/brief.md" --config "$PROJECT_ROOT/config.json" \
  --input "$PROJECT_ROOT/manifest.json" --package "$ACTIVE_PACKAGE_ROOT/release.json" \
  --package-id "$ACTIVE_PACKAGE_ID"
```

For an existing run, validate recovery and the complete bound package before work:

```bash
python "$RUNTIME" resume --project-root "$PROJECT_ROOT" --run-id "$RUN_ID" --package-root "$PACKAGE_ROOT"
```

A package mismatch blocks until explicit validated migration. Never point an old run at a new package to bypass this gate.

## Explicit control

Read `status` for the current revision and active request. `pause` and `cancel` require that exact revision. Pausing prevents new dispatch but permits the active worker to reach collection; cancellation is terminal. For a paused run, call `resume --expected-revision <revision> --package-root "$PACKAGE_ROOT"`; for other resumable states, the validation form above is sufficient.

For `approve`, continue only at `AWAITING_HUMAN_APPROVAL`, verify the package first, and ask for the human approval identity if it has not been explicitly supplied. The command invocation must be a deliberate user approval; never infer it from task completion.

## Dependency-ordered work loop

At each boundary run `status` and `next`. Use only committed dependencies and the returned operation.

### Worker or repair dispatch

1. Run `dispatch --expected-revision <current-revision>`. Save the exact WorkRequest at an attempt-specific path under `.research/runs/$RUN_ID/deliveries/`.
2. Dispatch `research-lead` with the native Agent tool. Supply the request path, project root, run root, runtime path, shared Skill paths, expected parent correlation value, and all committed dependency paths. Require exactly the requested specialist role. A repair request also includes the findings and prior resolution context.
3. The Research lead delegates to the requested specialist and returns its complete handoff and a WorkerReport path. The specialist writes only the request's `output_path` and the lead writes only attempt-specific staging reports.
4. Require the actual host-exposed child identity and correlation evidence. If unavailable, stop with live delivery `blocked`; never substitute the attempt ID or an invented native ID.
5. Submit at the current revision:

```bash
python "$RUNTIME" submit --project-root "$PROJECT_ROOT" --run-id "$RUN_ID" \
  --expected-revision "$REVISION" --report "$WORKER_REPORT"
```

Do not dispatch around an active request. A quarantined or rejected delivery does not commit and does not authorize a substitute identity.

The Controller enforces Data Researcher before Business/Financial, Business and Financial before Valuation, and all specialists before integration. Complete every required return.

### Integration

At `INTEGRATION`, dispatch `research-lead` to integrate only committed artifacts. It must produce a unique staged candidate JSON and narrative report without open findings. It calculates `report_sha256` from the report bytes and obtains `evidence_snapshot_id` and `candidate_sha256` using the runtime's `evidence_identity` and `candidate_digest` functions, not a hand-rolled hash. Then call:

```bash
python "$RUNTIME" integrate --project-root "$PROJECT_ROOT" --run-id "$RUN_ID" \
  --expected-revision "$REVISION" --candidate "$CANDIDATE" --report "$NARRATIVE"
```

### Full review round

When `next` first requests a Critic, dispatch a new `critic-lead` once for that entire round. Supply project root, run ID, runtime path, starting revision, and the exact frozen candidate/evidence identities. Never resume a Critic lead from another round.

The Critic lead runs the Controller's `next`, `dispatch`, native specialist Agent, and `submit` sequence for source, calculation, valuation, and analytical Critics in turn. It uses each dispatch result's parent correlation value, collects each actual native child identity, and requires four committed reports against the same hashes. It then runs `complete-review --expected-revision <current-revision>` and returns the complete JSON outcome. It must not edit state files or repair the candidate.

If review returns blocking findings, resume the main loop and dispatch the requested analyst repairs. Any repair requires reintegration and resets the clean streak. Continue only while budgets permit. Two clean rounds must cover the identical candidate and evidence. `EXHAUSTED`, `CANCELLED`, missing identities, and missing reviews are not delivery.

### Verification and human approval

At `AWAITING_HUMAN_APPROVAL`, construct `.research/runs/$RUN_ID/deliveries/final-manifest.json` exclusively from the checkpoint's committed artifacts, reviews, findings, resolutions, hashes, and actually executed checks. Leave human identity/time null and the human check pending, then run:

```bash
python "$RUNTIME" verify-package --project-root "$PROJECT_ROOT" --run-id "$RUN_ID" --manifest "$FINAL_MANIFEST"
```

Only after verified package status and explicit user approval, run `approve` with the current revision, manifest, and user-supplied identity. Return the approved manifest reference, workflow status, financial conclusion, and evidence label. Do not call a report delivered before this succeeds.

## Linked updates

For `update <trigger-manifest-path>`, identify the original run explicitly or from a unique matching checkpoint. Create or resume the linked case:

```bash
python "$RUNTIME" update --project-root "$PROJECT_ROOT" --trigger "$TRIGGER" \
  --original-run-id "$ORIGINAL_RUN_ID" --original-snapshot "$ORIGINAL_INPUT_PATH"
```

Use `--previous-outputs` instead of `--original-run-id` only when no original checkpoint is available. The trigger's `new_snapshot_path` may name either supported input schema. Duplicate trigger content returns the existing case without duplicate work.

If the case has an `updated_run_id`, resume it. Otherwise initialize a new run with the original brief/config and the case's `new_snapshot_path`, then complete the full workflow. Invalidated and transitive dependent artifacts must be re-executed; unchanged work is reusable only where dependency hashes still match. Original outputs remain unchanged. After the updated run completes, activate it with the update case's current revision:

```bash
python "$RUNTIME" activate-update --project-root "$PROJECT_ROOT" \
  --update-case-id "$UPDATE_CASE_ID" --updated-run-id "$UPDATED_RUN_ID" \
  --expected-revision "$UPDATE_CASE_REVISION"
```

No autonomous watcher exists. A user or external scheduler must invoke update or resume with an explicit input snapshot.
