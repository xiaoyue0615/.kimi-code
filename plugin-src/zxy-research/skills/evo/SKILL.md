---
name: evo
description: Capture, evaluate, review, and explicitly decide evidence-linked ZXY Research changes
---

Run the Evo state machine only when the actual working directory is the development workspace `$HOME/.kimi-code`; otherwise reject and ask the user to change directory. Never infer a research project from the current directory. Do not run this workflow from a managed plugin copy or edit `plugins/managed/`, installation records, research checkpoints, or raw inputs.

Require `/zxy:evo <evidence-manifest-path> [user correction or observation]`. Resolve the runtime from this Skill and use explicit paths:

```bash
RUNTIME="${KIMI_SKILL_DIR}/../../runtime/cli.py"
PACKAGE_ROOT="${KIMI_SKILL_DIR}/../.."
WORKSPACE_ROOT="$HOME/.kimi-code"
RELEASE_ROOT="${ZXY_RELEASE_ROOT:-$WORKSPACE_ROOT/zxy-evolution}"
EVALUATION_CASES="$WORKSPACE_ROOT/evaluation-cases.json"
```

The development package is `$WORKSPACE_ROOT/plugin-src/zxy-research`. Use the active immutable release as the baseline, not an assumed source directory:

```bash
python "$RUNTIME" active-release --release-root "$RELEASE_ROOT"
```

Every Evo command requires `--workspace-root "$WORKSPACE_ROOT"` and `--release-root "$RELEASE_ROOT"`. The runtime rejects a different actual current directory. CLI stdout is JSON; expected validation failures exit 2 and are not successful transitions.

## Capture and diagnose

Verify that the explicitly supplied evidence manifest exists. It must use `zxy.evo-evidence/v1` and identify the project, run, case, package, state, and artifacts with hashes, plus observation/correction, source kind, timestamp, and evidence label. Missing identities or hashes are validation failures, not implicit signals. Capture without modifying the supplied evidence:

```bash
python "$RUNTIME" evo-capture --workspace-root "$WORKSPACE_ROOT" --release-root "$RELEASE_ROOT" \
  --evidence "<explicit-evidence-manifest-path>" --observation "<optional command observation>"
```

Diagnose exactly one reusable weakness from the captured signal. Write a new `zxy.evo-diagnosis/v1` request outside immutable Evo records with the signal ID, weakness and analyst identities, root cause, rationale, bounded allowed package paths and change limits, and development case IDs. Reserved cases cannot be used for diagnosis or tuning. V1 diagnoses remain bounded to at most six files and support policy amendments being reviewed under the existing process.

For an interrelated atomic change that cannot be split or reduced without omitting necessary work, use `zxy.evo-diagnosis/v2` with `candidate_mode: atomic`, a nonempty `atomic_rationale`, an exact path whitelist, and development coverage for the affected behavior. Atomic mode requires 7–24 changed files; `bounded` V2 mode retains the six-file limit. Every changed file must be necessary to the single diagnosed weakness. Atomic mode does not permit unrelated edits, partial delivery, broader evidence exceptions, or reduced review. Then record either schema:

```bash
python "$RUNTIME" evo-diagnose --workspace-root "$WORKSPACE_ROOT" --release-root "$RELEASE_ROOT" \
  --signal "<returned signal_path>" --diagnosis "<diagnosis-request-path>" \
  --evaluation-cases "$EVALUATION_CASES"
```

## Create and evaluate a bounded candidate

Preserve the baseline and completed files. Copy the baseline to a new staging directory and change only paths allowed by the diagnosis. Bounded candidates allow at most 6 changed files. Atomic V2 candidates allow 7–24 changed files and their complete diff must exactly equal the declared path whitelist. Both modes retain the 262,144 changed-byte limit. Increase the numeric `major.minor.patch` version. Declare the complete before/after path hashes and a reason for every change in a `zxy.evo-candidate-change/v1` manifest. Undeclared additions, removals, edits, excess whitelist entries, missing atomic rationale, and unrelated changes reject the candidate.

```bash
python "$RUNTIME" evo-candidate --workspace-root "$WORKSPACE_ROOT" --release-root "$RELEASE_ROOT" \
  --signal "<returned signal_path>" --diagnosis "<returned diagnosis_path>" \
  --baseline-package "<active baseline package_root>" --candidate-package "<new staging directory>" \
  --changes "<candidate-change-manifest-path>"
```

The returned immutable `candidate_root` contains the candidate descriptor and verified package snapshot. Do not alter it.

The runtime records evaluations; it does not execute a model or fabricate attempts. Externally execute both baseline and candidate on every development and regression case under identical model, input, config, budget, and prompt conditions. Preserve actual artifacts and executed checks. Construct a `zxy.evo-evaluation/v1` request with one matched baseline/candidate attempt per case, package IDs, pass/fail status, timestamps, execution mode, and evidence labels. At the development gate, omit reserved cases. Only after development evidence supports a final decision, execute all reserved cases once at the final gate and include them with the full development/regression set. A consumed reserved case cannot be reused for repeated tuning in the same evaluation set.

```bash
python "$RUNTIME" evo-evaluate --workspace-root "$WORKSPACE_ROOT" --release-root "$RELEASE_ROOT" \
  --candidate "<returned candidate_root/candidate.json>" --evaluation "<evaluation-request-path>" \
  --evaluation-cases "$EVALUATION_CASES"
```

A passing record requires at least one improved case, no regressions, and no failed candidate cases. Deterministic evaluation is supporting contract evidence only and always leaves `model_improvement_status` as `pending`. Live-model cases require `live` evidence; never substitute fixture IDs, deterministic checks, or review comments for actual model comparisons.

## Independently review and decide

After recording the exact evaluation, dispatch a fresh `evo-reviewer` through the native Agent tool. Give it only the explicit evidence, diagnosis, candidate change, candidate package/release, evaluation request/result, evaluation cases, reserved usage, and active baseline release paths and hashes. Never resume a reviewer context from another evaluation. It is read-only and has no adoption authority.

Have it return a `zxy.evo-review/v1` document at a new explicit path with the evaluation ID and SHA-256, candidate package ID, candidate change-manifest SHA-256, fresh reviewer/agent/context identities, findings, reviewed timestamp, and evidence label. Record the returned review without altering it:

```bash
python "$RUNTIME" evo-review --workspace-root "$WORKSPACE_ROOT" --release-root "$RELEASE_ROOT" \
  --evaluation "<returned evaluation_path>" --review "<independent-review-path>"
```

Stop and present the evaluation and independent review to the user. Only an explicit user decision may select `adopt` or `retain`; never infer adoption from passing tests or a review. Retention requires a reason and leaves the active pointer unchanged. Adoption requires a passing **final** evaluation, approved independent review, the unchanged evaluated baseline still active, and the exact tested/reviewed candidate hash:

```bash
python "$RUNTIME" evo-decide --workspace-root "$WORKSPACE_ROOT" --release-root "$RELEASE_ROOT" \
  --evaluation "<returned evaluation_path>" --review "<recorded evaluation-directory/review.json>" \
  --candidate-package "<unchanged candidate_root>" --decision "<adopt|retain>" \
  --reason "<explicit user decision reason>" --expected-active-package "<evaluated baseline package_id>"
```

Adoption stores and verifies the immutable release and writes a rollback record. It does not reload the host plugin or prove model improvement. Host installation/reload and identity checks remain separate, explicit live gates after user review.

Rollback also requires an explicit user request and the currently active package ID from the adoption decision:

```bash
python "$RUNTIME" evo-rollback --workspace-root "$WORKSPACE_ROOT" --release-root "$RELEASE_ROOT" \
  --rollback "<returned rollback_path>" --reason "<explicit rollback reason>" \
  --expected-active-package "<adopted candidate package_id>"
```

Rollback verifies and restores the retained prior release snapshot; it does not rewrite old runs. Old runs remain bound to their original package and require explicit validated migration when their bound release differs. Report all unexecuted model comparisons, independent live reviews, host installations, and rollback exercises as `pending` or `blocked`.

## Research-workflow isolation

Evo diagnosis modes and atomic candidates are plugin-development mechanisms only. Normal `/zxy:start` research must never automatically trigger Evo signal capture, diagnosis, candidate generation, matched evaluation, or independent review. Do not add Evo calls to research Agents, the research Controller, plugin hooks, or the start Skill. The amendment must not increase normal research token consumption, Agent calls, review rounds, or budgets.
