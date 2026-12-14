# ZXY Research

ZXY Research is a resumable, evidence-linked, single-company research plugin for Kimi Code. A standard-library Python Controller owns state and delivery gates; native Agents perform source, business, financial, valuation, and independent review work. It does not trade securities or convert incomplete research into verified delivery.

## Install

From a Kimi Code interactive session:

```text
/plugins install ~/.kimi-code/plugin-src/zxy-research
/plugins reload
```

A new session after installation also loads the managed copy. Check diagnostics with `/plugins info zxy`. Do not edit `plugins/installed.json` or the managed copy directly. The public commands are exactly:

- `/zxy:start`
- `/zxy:start status|pause|resume|cancel|approve [run-id]`
- `/zxy:start update <trigger-manifest-path>`
- `/zxy:evo <evidence-manifest-path> [user correction or observation]`

Plugin changes require `/plugins reload`, `/reload`, or a fresh session. Local installation copies files to `~/.kimi-code/plugins/managed/zxy/`.

## Project inputs

Run `/zxy:start` from the research project, not from the plugin directory. A fresh project contains:

```text
brief.md
config.json
manifest.json              # zxy.input-manifest/v1
# or source-snapshot.json  # zxy.source-snapshot/v1
sources/ and data/ referenced by the input
```

The runtime accepts either input schema directly. For `manifest.json`, it maps `input_id` to the run's snapshot identity and `source_refs` to validated source references. It verifies referenced local paths, byte lengths, and SHA-256 hashes, then binds the original manifest bytes. No converted source snapshot is generated and raw inputs are never modified. Missing files, unsafe paths, hash mismatches, inconsistent synthetic flags, and unsupported schemas reject initialization or update processing.

`config.json` freezes the company/case, report contract, required checks, review policy, and budgets. Defaults and approved finite maxima are three review rounds, one repair per task, a 10-minute task collection budget, and a 30-minute total elapsed budget. Lower finite values are allowed; higher finite values reject initialization. Set `total_elapsed_minutes` to `null` for no overall deadline, `task_wait_minutes` to `null` for no task collection deadline, or both for unlimited execution. Null overall responses use null deadline/remaining fields and full scope; null effective task fields disable time-based task stops and timeout finalization. Finite dispatch shortens task deadlines as the run deadline approaches and reports `full`, `reduced`, or `essential` scope. The brief defines the mandate and report sections.

New runs resolve the active immutable release under `~/.kimi-code/zxy-evolution/`. If no initial release has been adopted, the workflow stops for explicit user approval rather than adopting silently. After approval, the release command is:

```bash
python ~/.kimi-code/plugins/managed/zxy/runtime/cli.py adopt-release \
  --release-root ~/.kimi-code/zxy-evolution \
  --package-root ~/.kimi-code/plugins/managed/zxy
```

Existing runs remain bound to their complete release manifest. A changed active or available package blocks resume until explicit validated migration.

## Workflow and state

The Controller commits Data before Business/Financial, Business and Financial before Valuation, and all specialist artifacts before integration. Each review round starts with one consolidated Critic Lead review over the frozen candidate/evidence and invokes only specialists tied to material concerns. Critical and major findings require repair and later Critic verification. Two consecutive clean full reviews of the identical candidate and evidence, complete package verification, and separate human approval are mandatory for verified delivery.

For finite overall budgets, the final five minutes are reserved for consolidation. At `finalize`, the Orchestrator stops any active background task and the Research Lead writes an available-work report with verified findings, estimates, unresolved issues, and omitted analyses. The Controller commits it with `workflow_status: time_limited`, `verification_status: not_verified`, and `financial_conclusion: inconclusive`. This is a separate delivery outcome and does not satisfy normal package or linked-update verification. Actual expiry without a committed report remains `EXHAUSTED`.

Project state is stored under:

```text
.research/runs/<run-id>/checkpoint.json
.research/runs/<run-id>/events.jsonl
.research/runs/<run-id>/attempts/<attempt-id>/
.research/runs/<run-id>/quarantine/
.research/release.json
.research/updates/
```

Checkpoints are authoritative, worker artifacts are immutable, and stale or invalid deliveries are quarantined. Pause stops new dispatch at a safe boundary; cancel is terminal. Updates create linked cases and new output identities while preserving original inputs and outputs. There is no autonomous watcher: a user or external scheduler must invoke update or resume.

Evidence is labeled `live`, `deterministic`, `recorded-reference`, or `pending`/`blocked` according to what was actually exercised. Native parent/child identities must come from the host. If live identity correlation is unavailable, verified live delivery remains blocked; deterministic fixture IDs are not substitutes.

## Evo workflow

`/zxy:evo` captures an explicit evidence manifest, records one reusable weakness diagnosis, stores a bounded and versioned candidate, and records externally executed baseline/candidate attempts under matched conditions. Development and regression cases are required; reserved cases run once at the final gate and cannot be reused for repeated tuning. A fresh read-only `evo-reviewer` reviews the exact candidate diff and evaluation hashes.

Only an explicit user decision can adopt or retain. Adoption requires a passing final evaluation, an approved independent review, the unchanged active baseline, and the exact tested/reviewed candidate hash. Retention records a reason without moving the active pointer. Adoption creates an immutable release and rollback record; explicit rollback restores the verified prior release snapshot without rebinding old runs.

Evo state is stored under `zxy-evolution/candidates/`, `evidence/`, `evaluations/`, `decisions/`, and `rollback/`, alongside the immutable release store. The runtime records evaluation evidence but does not execute models. Deterministic adoption tests are not model-improvement evidence. Actual model comparisons, live independent review, real candidate adoption/rollback, and managed-host installation/reload after an adoption remain pending until separately exercised.

## Deterministic checks

From `~/.kimi-code`:

```bash
PYTHONPATH=plugin-src/zxy-research python -m unittest discover -s plugin-src/zxy-research/tests -v
python plugin-src/zxy-research/runtime/cli.py verify-fixtures --manifest plugin-src/zxy-research/tests/resources/manifest.json
python plugin-src/zxy-research/runtime/cli.py --help
./bin/kimi.exe doctor
```

These checks are deterministic evidence, not proof of live delegation or improved model behavior. Live nested-Agent identity correlation, a real research run, and Evo model comparisons remain separate gates. The Orchestrator retains background task IDs and uses `TaskStop` at effective task or finalization deadlines. Host cancellation of the exposed task can be verified; propagation to nested children is host-dependent. Controller deadline checks alone do not preempt an in-flight native Agent.
