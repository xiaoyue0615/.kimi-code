---
name: start
description: Start, resume, update, or control an evidence-linked ZXY Research run
---

You are the Orchestrator. The Python Controller is the only authority for workflow state. Do not edit checkpoints, traces, release bindings, committed artifacts, or installation records. Normal delivery requires `COMPLETED`, a verified final manifest, and separate human approval. Time-limited delivery is explicitly `time_limited` and `not_verified`.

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

Read `status` for the current revision, active request, deadline, and remaining seconds. `pause` and `cancel` require that exact revision. Pausing prevents new dispatch but permits the active worker to reach collection; cancellation is terminal. For a paused run, call `resume --expected-revision <revision> --package-root "$PACKAGE_ROOT"`; for other resumable states, the validation form above is sufficient.

For `approve`, continue only at `AWAITING_HUMAN_APPROVAL`, verify the package first, and ask for the human approval identity if it has not been explicitly supplied. The command invocation must be a deliberate user approval; never infer it from task completion.

## Dependency-ordered work loop

At each boundary run `status` and `next`. Use only committed dependencies and the returned operation. Default maxima are one repair per task, three review rounds, 10 minutes per task, and 30 minutes per run. Set `total_elapsed_minutes` to `null` for no overall deadline and `task_wait_minutes` to `null` for no task collection deadline; null overall values return `deadline_at` and `remaining_seconds` as null and retain full scope. Finite dispatch returns a shortened `effective_deadline_at`, `effective_task_seconds`, and `scope`; preserve the final five minutes for report consolidation. When both budgets are null, both effective task fields are null and no time-based task stop or timeout finalization applies.

### Worker or repair dispatch

1. Run `dispatch --expected-revision <current-revision>`. Save the exact WorkRequest at an attempt-specific path under `.research/runs/$RUN_ID/deliveries/`.
2. Dispatch `research-lead` with the native Agent tool in the background and retain its host task ID. Supply the request path, project root, run root, runtime path, shared Skill paths, expected parent correlation value, effective deadline, scope, and all committed dependency paths. Require exactly the requested specialist role and reduced scope when directed. A repair request also includes the findings and prior resolution context.
3. The Research Lead delegates only to the requested specialist and returns its concise handoff and a WorkerReport path. The specialist writes only the request's `output_path` and the Lead writes only attempt-specific staging reports.
4. Require the actual host-exposed child identity and correlation evidence. If unavailable, stop with live delivery `blocked`; never substitute the attempt ID or an invented native ID.
5. Submit at the current revision:

```bash
python "$RUNTIME" submit --project-root "$PROJECT_ROOT" --run-id "$RUN_ID" \
  --expected-revision "$REVISION" --report "$WORKER_REPORT"
```

Do not dispatch around an active request. A quarantined or rejected delivery does not commit and does not authorize a substitute identity. When `effective_task_seconds` is finite, use `TaskStop` on the retained host task ID at the effective task deadline, confirm its terminal status, then follow `next`; do not wait for late output. When it is null, allow the task to complete without a time-based stop. `TaskStop` may require user approval. It controls the host task exposed to this session; cancellation propagation to nested children is host-dependent and must not be claimed without evidence.

The Controller enforces Data Researcher before Business/Financial, Business and Financial before Valuation, and all specialists before integration. Complete every required return.

### Integration

At `INTEGRATION`, dispatch `research-lead` to integrate only committed artifacts. It must produce a unique staged candidate JSON and narrative report without open findings. It calculates `report_sha256` from the report bytes and obtains `evidence_snapshot_id` and `candidate_sha256` using the runtime's `evidence_identity` and `candidate_digest` functions, not a hand-rolled hash. Then call:

```bash
python "$RUNTIME" integrate --project-root "$PROJECT_ROOT" --run-id "$RUN_ID" \
  --expected-revision "$REVISION" --candidate "$CANDIDATE" --report "$NARRATIVE"
```

### Consolidated review round

When `next` first requests `critic-lead`, dispatch a new native Critic Lead once for that entire round. Supply project root, run ID, runtime path, starting revision, request path, effective deadline, and exact frozen candidate/evidence identities. Never resume a Critic lead from another round.

The Lead first reviews across source, calculation, valuation, and analytical concerns and writes its consolidated artifact, including evidence-bound `material_concerns` and only necessary `specialist_requests`. The Orchestrator writes its WorkerReport using the actual native Critic Lead child ID and submits it through the normal `submit` command.

Within that same round only, resume the same Critic Lead to coordinate each Controller-requested specialist. For each specialist, the Lead runs `next`, `dispatch`, a native specialist Agent, and `submit`, using each dispatch result's parent correlation and actual child identity. When no requested report is outstanding, the Lead runs `complete-review --expected-revision <current-revision>` and returns the complete JSON outcome. It must not edit state files or repair the candidate.

If review returns blocking findings, resume the main loop and dispatch the requested analyst repairs. Any repair requires reintegration and resets the clean streak. Continue only while budgets permit. Two clean rounds must cover the identical candidate and evidence for normal verified delivery.

### Time-limited finalization

When `next` returns `finalize`, stop any active background task with `TaskStop` and confirm its terminal status before proceeding. Dispatch the Research Lead to consolidate committed and otherwise available work immediately. Prioritize essential data, financial analysis, valuation, risks, and the final report; omit optional research, sensitivity analysis, and specialist reviews as necessary.

The report must contain exact `## Verified findings`, `## Estimates`, `## Unresolved issues`, and `## Omitted analyses` headings. Distinguish committed evidence from estimates and incomplete work; never fabricate evidence or verification. Run this before `deadline_at`:

```bash
python "$RUNTIME" finalize --project-root "$PROJECT_ROOT" --run-id "$RUN_ID" \
  --expected-revision "$REVISION" --report "$FINAL_REPORT"
```

The Controller cancels the active request at its collection boundary and commits `final/time-limited-report.md` plus `final/manifest.json`. Return the report reference with `workflow_status: time_limited`, `verification_status: not_verified`, and `financial_conclusion: inconclusive`. This path does not pass normal package verification, linked-update verification, or human-approval gates.

At exact expiry without a committed report, run `enforce-deadline --project-root "$PROJECT_ROOT" --run-id "$RUN_ID"`; the resulting `EXHAUSTED` state is a last-resort failure to deliver. Controller checks do not preempt native work by themselves.

### Verification and human approval

At `AWAITING_HUMAN_APPROVAL`, construct `.research/runs/$RUN_ID/deliveries/final-manifest.json` exclusively from the checkpoint's committed artifacts, reviews, findings, resolutions, hashes, and actually executed checks. Leave human identity/time null and the human check pending, then run:

```bash
python "$RUNTIME" verify-package --project-root "$PROJECT_ROOT" --run-id "$RUN_ID" --manifest "$FINAL_MANIFEST"
```

Only after verified package status and explicit user approval, run `approve` with the current revision, manifest, and user-supplied identity. Return the approved manifest reference, workflow status, financial conclusion, and evidence label.

## Linked updates

For `update <trigger-manifest-path>`, identify the original run explicitly or from a unique matching checkpoint. Create or resume the linked case:

```bash
python "$RUNTIME" update --project-root "$PROJECT_ROOT" --trigger "$TRIGGER" \
  --original-run-id "$ORIGINAL_RUN_ID" --original-snapshot "$ORIGINAL_INPUT_PATH"
```

Use `--previous-outputs` instead of `--original-run-id` only when no original checkpoint is available. The trigger's `new_snapshot_path` may name either supported input schema. Duplicate trigger content returns the existing case without duplicate work.

If the case has an `updated_run_id`, resume it. Otherwise initialize a new run with the original brief/config and the case's `new_snapshot_path`, then complete the full workflow. Invalidated and transitive dependent artifacts must be re-executed; unchanged work is reusable only where dependency hashes still match. Original outputs remain unchanged. Only a normal verified updated run can activate linked outputs:

```bash
python "$RUNTIME" activate-update --project-root "$PROJECT_ROOT" \
  --update-case-id "$UPDATE_CASE_ID" --updated-run-id "$UPDATED_RUN_ID" \
  --expected-revision "$UPDATE_CASE_REVISION"
```

No autonomous watcher exists. A user or external scheduler must invoke update or resume with an explicit input snapshot.
