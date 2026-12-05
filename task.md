# QT implementation plan

## 1. Status, objective, and boundaries

Status: approved design translated into an implementation plan. This file does not
authorize skipping the preflight checks or claiming that live host behavior has
already been verified.

Build a Kimi Code plugin named `qt` in `plugin-src/qt/`. QT coordinates an
AI-native quantitative research team through two public commands:

- `/qt:start`: create, resume, inspect, pause, or cancel a research run in the
  current research project.
- `/qt:evo`: capture explicitly identified evidence in the development workspace,
  evaluate a bounded system improvement, and adopt or retain a complete tested
  release.

The bundled research example evaluates monthly momentum using the supplied frozen
synthetic inputs. Delivery requires executable strategy code or an executable code
reference, reproducible calculations, executed required robustness checks, two
clean full reviews of the same candidate and evidence bundle, a reviewed report,
and a validated final manifest. QT does not place orders. A negative or
inconclusive financial result can still be a successfully completed research
workflow.

Non-goals:

- No brokerage connectivity, order placement, or unrelated sizing/trade-sheet
  fixture.
- No company-wide intake, prioritization, or scheduling service.
- No autonomous background daemon and no claim that a plugin wakes itself.
- No shared-board implementation; native custom Agent delegation is the required
  coordination mechanism.
- No claim that fresh contexts provide independent errors, operating-system
  filesystem isolation, or proof of improved model behavior from unit tests alone.

## 2. Preflight gates and currently missing inputs

The following paths were not present when this plan was written:

- `evaluation-cases.json`
- `classroom-inputs/qtdemo/`
- `plugin-src/`

Before implementation:

1. Locate or obtain `evaluation-cases.json` and `classroom-inputs/qtdemo/` from
   the classroom inputs. If they remain unavailable, stop before numerical,
   fixture, Evo-evaluation, or live-qtdemo implementation and request them. Do
   not invent substitute bars, manifests, hashes, expected results, or behavioral
   evaluation cases.
2. Inspect the qtdemo brief, configuration, synthetic bars, data manifest, and
   supplied hashes. Record the exact required checks, configured budgets, input
   paths, and expected data semantics in the implementation notes.
3. Copy the required frozen fixture unchanged into
   `plugin-src/qt/tests/fixtures/qtdemo/`. Verify every supplied hash and add a
   fixture manifest with relative paths, byte lengths, SHA-256 hashes, source
   path, and copy verification result. Never edit the copied raw data to make a
   test pass.
4. Discover the available Python 3 executable and record its version. Use only
   the Python standard library for runtime and deterministic tests unless an
   existing project toolchain explicitly provides another dependency.
5. Confirm the current Kimi version and perform the early host probe in build
   increment 1 before relying on nested custom delegation.

## 3. Verified host constraints and remaining live checks

The current official documentation establishes the following:

- `kimi.plugin.json` supports `name`, `version`, `description`, `skills`,
  `agents`, and `commands`. Command Markdown files are namespaced by plugin ID,
  so `commands/start.md` and `commands/evo.md` provide `/qt:start` and `/qt:evo`.
- Custom agents are Markdown profiles. A custom lead can dispatch nested custom
  specialists only when its `subagents` allowlist explicitly permits them.
- Local plugin installation copies the package to
  `$KIMI_CODE_HOME/plugins/managed/<id>/`; the host runs the managed copy, not the
  source directory. Installation or agent/profile changes require `/reload` or a
  new session before they can be relied upon.
- Native `Agent` supports foreground/background dispatch, custom
  `subagent_type`, task resumption, and returned task/agent identities. Background
  task tools provide explicit waiting and best-effort stopping.
- Plugin cron tasks or watchers only inject an explicit prompt into a session;
  they are not an autonomous Python scheduler.

Documentation sources:

- https://www.kimi.com/code/docs/en/kimi-code-cli/customization/plugins.html
- https://www.kimi.com/code/docs/en/kimi-code-cli/customization/agents.html
- https://www.kimi.com/code/docs/en/kimi-code-cli/reference/tools.html
- https://www.kimi.com/code/docs/en/kimi-code-cli/reference/slash-commands.html

The early host probe must still verify, on the actual installed host:

1. Manifest diagnostics are clean and exactly two QT commands are registered.
2. All custom agent profiles are discovered with their intended names and tool
   boundaries.
3. A custom Generator lead can dispatch its three custom children, and a fresh
   Critic lead can dispatch its three custom children.
4. The actual `Agent` result shape exposes the parent/child task and agent IDs
   used by the report contract. If the host exposes only a subset, record that
   limitation and tighten the live validation procedure; never fabricate IDs.
5. A returned artifact exists at the claimed path and its hash matches the
   returned report.
6. `/plugins info qt` shows the installed identity after installation and reload.

Until those checks pass, nested dispatch and installed identity remain `pending`,
not `verified`.

## 4. Approved architecture decisions

1. The main Kimi agent is the only scheduler. It synchronously drives the loop:
   read state, obtain eligible work, dispatch native agents, collect outputs,
   invoke Python validation, and commit or reject the result.
2. Python is the sole authoritative state-transition and numerical-calculation
   layer. The model never directly edits `state.json`, advances a phase, changes
   a counter, or marks delivery complete.
3. One active orchestrator lease is allowed per research project. Every mutation
   also checks the expected state revision. Separate projects may run
   concurrently.
4. Candidate identity is a strict content hash of strategy code/reference,
   research configuration, frozen input manifest, and QT release identity.
5. Evidence identity is a separate strict content hash covering the candidate ID,
   numerical outputs, executed robustness evidence, integrated evidence manifest,
   and reviewed report. Review reports and the final manifest are outside this
   hash to avoid circularity.
6. Two clean full reviews must cover the same candidate ID and evidence ID. Any
   change to either bundle resets the clean-review streak to zero.
7. A full review requires point-in-time, robustness, and backtest-execution
   specialists. Clean means every required specialist returned a valid report
   and no blocking finding remains open. Advisory findings are retained and
   disclosed but do not block delivery.
8. A repair or evidence-based rebuttal is evaluated by the next fresh Critic
   team, not accepted by the Generator. A rebuttal that changes the evidence
   bundle creates a new evidence ID and resets the clean streak.
9. Overall active elapsed time, review rounds, attempts, repairs, and per-task
   waits are bounded. Overall elapsed time is checked at controller transitions;
   Python-owned subprocesses have hard timeouts, while native agent cancellation
   is best effort. Intentional paused intervals are excluded from active time.
10. `/qt:start` accepts `new`, `pause`, `cancel`, and `status` arguments. Plain
    `/qt:start` resumes the current run or returns its recorded terminal outcome.
    `/qt:start new` requires a fresh mandate and retains prior run history.
11. Inputs are immutable for a run. New information creates a deduplicated linked
    update case; it never changes the active run's snapshot. The active run
    continues unless the user explicitly cancels it.
12. Evo adoption is automatic only after all evaluation and independent-review
    gates pass. Each candidate gets one reserved-set evaluation. Reserved failure
    rejects that candidate rather than triggering repeated tuning on those cases.
13. Existing runs are pinned to an immutable release. Adoption and rollback alter
    only the default for new runs; they never rewrite an existing run's release.

## 5. Component architecture

### 5.1 Thin host adapters and versioned behavior

Host-facing command, skill, and custom-agent files are stable compatibility
adapters. Their version is recorded as `agent_api_version` and
`bootstrap_api_version`.

- The command selects the project or Evo skill and passes `$ARGUMENTS` without
  implementing workflow logic in the command body.
- The project skill resolves or creates the run, loads the run's pinned
  `dispatch/project-loop.md`, and drives native Agent calls.
- The Evo skill loads `dispatch/evo-loop.md` and coordinates capture, candidate
  construction, evaluation, review, adoption, retention, and rollback.
- Host agent adapters define tool boundaries and stable nested delegation
  allowlists. They read the exact versioned role contract path supplied in the
  dispatch prompt.
- Role behavior, review procedures, and detailed dispatch instructions live in
  `roles/` and `dispatch/`, which are hashed into each immutable release.

This separation lets old and new runs use different role/runtime content without
registering every historical release as another host plugin. If an Evo candidate
changes host-facing adapters, manifest commands, or the bootstrap contract,
activation requires reinstallation and reload. An old run whose required adapter
version is unavailable blocks until an explicit validated migration; it must not
silently use incompatible active instructions.

### 5.2 Controller and orchestration boundary

The orchestrator may choose which valid native tool call to make for a controller
action, but it may not choose a different state transition. All controller
operations return structured JSON with the next eligible action or a blocking
error.

Top-level Generator and Critic leads are dispatched as native custom agents,
preferably as background tasks so the orchestrator can record the host task ID,
wait within bounded intervals, and request best-effort cancellation. Each lead
uses its explicit custom `subagents` allowlist for its required specialists.

Workers write only within their own attempt directories. Critics receive frozen
candidate/evidence paths and are instructed not to modify them. Because native
agents do not guarantee filesystem isolation, the controller rehashes all frozen
inputs after collection and rejects the attempt if any protected artifact changed.

### 5.3 Release store

Use the already Git-ignored development-local store:

```text
~/.kimi-code/.qt/
  active-release.json
  releases/
    <release_id>/
      <complete verified plugin package>
  evo/
    <evo_round_id>/
      signals/
      candidate/
      evaluations/
      reviews/
      decision.json
      adoption-journal.json
```

A release manifest lists every included relative path, byte length, and SHA-256
hash, including runtime, commands, skills, host adapters, role contracts,
dispatch instructions, schemas, tests, and frozen test resources. The manifest
excludes only itself and generated caches. `release_id` is the SHA-256 of the
canonical release-manifest payload plus the release and compatibility schema
versions.

Fresh runs resolve `active-release.json` once and copy the resolved release ID and
verified path into their initial state. Resume always resolves the recorded
release ID, never the current active pointer. Missing or tampered release content
blocks the run.

## 6. File layout

```text
plugin-src/qt/
  kimi.plugin.json
  README.md
  release-manifest.json              # generated, verified, and treated as immutable

  commands/
    start.md                         # /qt:start; forwards $ARGUMENTS
    evo.md                           # /qt:evo; development-workspace only

  skills/
    project-runner/
      SKILL.md                       # stable bootstrap and command parsing
    evo-runner/
      SKILL.md                       # stable Evo bootstrap and evidence rules

  agents/
    qt-generator-lead.md             # subagents: three Generator specialists
    qt-data-specialist.md
    qt-feature-specialist.md
    qt-backtest-specialist.md
    qt-critic-lead.md                # subagents: three Critic specialists
    qt-point-in-time-critic.md
    qt-robustness-critic.md
    qt-execution-critic.md
    qt-evo-developer.md
    qt-evo-reviewer.md               # fresh independent reviewer; no candidate edits

  roles/
    generator-lead.md
    data-specialist.md
    feature-specialist.md
    backtest-specialist.md
    critic-lead.md
    point-in-time-critic.md
    robustness-critic.md
    execution-critic.md
    evo-developer.md
    evo-reviewer.md

  dispatch/
    project-loop.md                  # eligible-action to native-call mapping
    review-protocol.md               # frozen bundles, fresh teams, severity rules
    evo-loop.md                      # matched evaluation and adoption procedure

  runtime/
    qt_cli.py                        # executable entry point; no install required
    qt/
      __init__.py
      __main__.py
      cli.py                         # argument parsing and JSON output envelope
      models.py                      # validated dataclasses and enums
      schemas.py                     # stdlib JSON-schema-like field validation
      ids.py                         # canonical JSON, UUIDs, content hashes
      storage.py                     # atomic writes, immutable publish, path safety
      state.py                       # snapshot loading and revision checks
      controller.py                  # guards and authoritative transitions
      dispatch.py                    # request/attempt preparation and collection
      artifacts.py                   # artifact binding, quarantine, manifests
      budgets.py                     # reservations, consumption, active time
      recovery.py                    # lease, crash reconciliation, trace repair
      releases.py                    # resolve, verify, activate, migrate, rollback
      updates.py                     # trigger snapshots and linked update cases
      research/
        __init__.py
        data.py                      # frozen-input validation and monthly alignment
        momentum.py                  # signal construction and point-in-time rules
        backtest.py                  # returns, costs, execution assumptions
        robustness.py                # configured required checks
        numerics.py                  # deterministic helpers and invariants
      delivery.py                    # final package and manifest validation
      evo.py                         # signals, rounds, decisions, exact adoption
      evaluation.py                  # matched conditions and comparison records

  schemas/
    state.schema.json
    request.schema.json
    worker-report.schema.json
    finding.schema.json
    evidence-manifest.schema.json
    final-manifest.schema.json
    release-manifest.schema.json
    evo-signal.schema.json
    evaluation-record.schema.json
    update-trigger.schema.json

  scripts/
    build_release.py                 # canonical file inventory and release ID
    verify_package.py                # hashes, schemas, commands, release binding
    run_tests.py                     # stdlib unittest discovery with runtime path

  tests/
    fixtures/
      qtdemo/                        # byte-for-byte copied frozen classroom inputs
      controller/                    # small synthetic JSON states/reports
      numerics/                      # hand-checkable deterministic data
    test_numerics.py
    test_research_gates.py
    test_state_transitions.py
    test_reports.py
    test_budgets.py
    test_pause_recovery.py
    test_stale_duplicates.py
    test_concurrency.py
    test_interrupted_writes.py
    test_delivery.py
    test_releases.py
    test_evo.py
    test_updates.py
    test_cli.py
```

Add `.qt/` to each generated research project's `.gitignore`. The development
root already ignores `/.qt/`; do not broaden or remove existing ignore rules.

## 7. Research-project and artifact layout

The original project brief, configuration, and data remain outside `.qt/` and are
never edited. A fresh run copies the configured input files into its immutable
snapshot and verifies them against the source manifest.

```text
qtdemo/
  <original classroom brief, configuration, and data>
  .gitignore                         # contains .qt/
  .qt/
    current-run.json                 # atomic pointer; not a second state authority
    lease.json                       # recoverable single-runner lease
    control/
      <run_id>.pause.json
      <run_id>.cancel.json
    runs/
      <run_id>/
        state.json                   # sole authoritative checkpoint
        events.jsonl                 # post-commit audit trace; not authoritative
        mandate.json                 # immutable mandate snapshot and hash
        config.json                  # immutable effective configuration
        inputs/
          manifest.json
          files/                     # frozen input copies
        requests/
          <request_id>.json
        attempts/
          <attempt_id>/
            dispatch.json
            worker-output/           # only this attempt's workers write here
            collection.json
        candidates/
          <candidate_id>/
            candidate.json
            strategy/                # generated code or executable reference
        evidence/
          <evidence_id>/
            evidence.json
            numerical/
            robustness/
            report.md
        reviews/
          <review_id>/
            lead-report.json
            specialist-reports/
        quarantine/
          <delivery_id>/
        final/
          manifest.json
        tmp/                         # same-filesystem atomic-write staging
    updates/
      <update_case_id>/
        trigger.json
        invalidated-work.json
        linked-run.json              # created only when the update run is started
```

All paths stored in JSON are normalized relative paths. Absolute paths may be
held only in transient dispatch instructions where necessary. Artifact loaders
reject path traversal, symlink escapes, unexpected absolute paths, and writes
outside the owning attempt or content-addressed destination.

## 8. Exact data and identity contracts

### 8.1 Canonicalization and IDs

- Canonical JSON is UTF-8, sorted object keys, no insignificant whitespace, and
  explicit schema versions.
- File hashes are SHA-256 over raw bytes. Manifest paths use `/` separators.
- `candidate_id = SHA256(canonical_candidate_payload)`.
- `evidence_id = SHA256(canonical_evidence_payload)`.
- `release_id = SHA256(canonical_release_inventory_and_compatibility_payload)`.
- Run, request, attempt, review, Evo-round, and delivery IDs are generated UUIDs.
  Trigger and artifact identities are content-derived to support deduplication.
- A content ID is never accepted from a report without recomputing it from the
  referenced artifacts.

Candidate payload:

```json
{
  "candidate_schema": 1,
  "strategy_artifacts": [{"path": "strategy/strategy.py", "sha256": "..."}],
  "executable_reference": null,
  "config_sha256": "...",
  "input_manifest_sha256": "...",
  "release_id": "..."
}
```

Evidence payload:

```json
{
  "evidence_schema": 1,
  "candidate_id": "...",
  "integrated_evidence_manifest_sha256": "...",
  "numerical_artifacts": [{"path": "numerical/returns.json", "sha256": "..."}],
  "robustness_artifacts": [{"path": "robustness/checks.json", "sha256": "..."}],
  "report_sha256": "..."
}
```

### 8.2 Authoritative state

`state.json` contains at least:

```text
schema_version, project_id, run_id, parent_run_id, update_case_id
status, phase, revision, outcome
release_id, release_path, bootstrap_api_version, agent_api_version
mandate_path, mandate_sha256
config_path, config_sha256
input_manifest_path, input_manifest_sha256
candidate_id, evidence_id
review_round, consecutive_clean_reviews, required_clean_reviews = 2
required_generator_roles, required_critic_roles, required_checks
requests, attempts, active_request_ids, pending_work
open_blocking_findings, advisory_findings, finding_history
artifacts, clean_review_ids, final_manifest_path
budget_limits, budget_used, budget_reserved
active_segment_started_at, accumulated_active_seconds, paused_intervals
pause_request, cancel_request, recovery_status
created_at, updated_at, completed_at
```

Run status values:

- `active`: eligible work or an in-flight attempt exists.
- `paused`: deliberate safe-boundary pause; resumable.
- `blocked`: cannot advance without correction, more budget, migration, or other
  explicit action. Budget exhaustion is `blocked`, never `completed`.
- `cancelled`: terminal user cancellation with recorded outcome.
- `completed`: terminal validated delivery with recorded workflow outcome.

Phases:

```text
INITIALIZING
GENERATION_PENDING
GENERATION_IN_FLIGHT
EVIDENCE_PENDING
REVIEW_PENDING
REVIEW_IN_FLIGHT
REPAIR_PENDING
FINALIZING
PAUSED
BLOCKED
CANCELLED
COMPLETED
```

A review round is one complete full-review cycle. Initial generation precedes
round 1. A repair after round 1 followed by clean reviews in rounds 2 and 3
therefore satisfies the specified minimum of three rounds. An initially clean
candidate still needs rounds 1 and 2. Repeated clean review dispatches use fresh
Critic lead instances and do not modify the candidate or evidence.

### 8.3 Request and attempt contract

Every dispatch request is durably created before native agent dispatch:

```json
{
  "schema_version": 1,
  "request_id": "...",
  "run_id": "...",
  "release_id": "...",
  "state_revision": 12,
  "round": 2,
  "work_kind": "generation|repair|full_review|finalization",
  "lead_role": "qt-critic-lead",
  "required_child_roles": [
    "qt-point-in-time-critic",
    "qt-robustness-critic",
    "qt-execution-critic"
  ],
  "expected_candidate_id": "...",
  "expected_evidence_id": "...",
  "input_manifest_sha256": "...",
  "config_sha256": "...",
  "attempt_id": "...",
  "attempt_artifact_root": "attempts/<attempt_id>/worker-output/",
  "budget_reservation": {"task_wait_seconds": 600, "repair_allowance": 1},
  "role_contract_paths": {"qt-critic-lead": "roles/critic-lead.md"},
  "request_sha256": "..."
}
```

Attempt states are `prepared`, `dispatched`, `returned`, `validated`,
`committed`, `rejected`, `interrupted`, or `quarantined`. Record top-level host
task/agent IDs as soon as the native tool exposes them. The lead report supplies
actual child IDs returned by its nested Agent calls.

### 8.4 Worker and lead report contract

Every lead and specialist returns a UTF-8 JSON report at the exact requested
path, with this common envelope:

```json
{
  "schema_version": 1,
  "run_id": "...",
  "request_id": "...",
  "attempt_id": "...",
  "state_revision_dispatched": 12,
  "round": 2,
  "release_id": "...",
  "candidate_id": "...",
  "evidence_id": "...",
  "input_manifest_sha256": "...",
  "config_sha256": "...",
  "role": "qt-critic-lead",
  "status": "completed|failed",
  "worker_identity": {"agent_id": "...", "task_id": "..."},
  "parent_identity": {"agent_id": "...", "task_id": "..."},
  "children": [
    {
      "role": "qt-point-in-time-critic",
      "agent_id": "...",
      "task_id": "...",
      "report_path": "specialist-reports/point-in-time.json",
      "report_sha256": "..."
    }
  ],
  "artifacts": [
    {"path": "...", "kind": "review|code|numerical|robustness|report", "sha256": "..."}
  ],
  "findings": [
    {
      "finding_id": "...",
      "severity": "blocking|advisory",
      "category": "point_in_time|robustness|execution|reproducibility|evidence|other",
      "summary": "...",
      "evidence_paths": ["..."],
      "required_resolution": "..."
    }
  ],
  "started_at": "...",
  "completed_at": "...",
  "summary": "..."
}
```

Specialists have an empty `children` array. A lead must return exactly one valid
report for every required child role, with no duplicate roles and no substitution.
The controller validates request, attempt, round, role, release, candidate,
evidence, input, configuration, dispatched revision, artifact hashes, and identity
fields. Live host verification additionally cross-checks IDs against actual
session agent/task records.

Blocking severity is mandatory for any issue affecting correctness,
point-in-time validity, reproducibility, required-check execution, simulated
execution validity, numerical support for report claims, or final-manifest
integrity. Advisory severity is only for optional improvements that do not alter
those properties.

### 8.5 Controller JSON interface

The agent-facing executable is:

```text
python <verified-release-path>/runtime/qt_cli.py <command> <arguments>
```

Every invocation emits one JSON object and uses a nonzero exit code for rejected
or blocked operations:

```json
{
  "schema_version": 1,
  "ok": true,
  "project_id": "...",
  "run_id": "...",
  "revision": 13,
  "action": "dispatch_generator|dispatch_critic|wait|finalize|return_terminal|none",
  "payload": {},
  "errors": []
}
```

Commands:

```text
project start       --project <path> --mandate <path> --config <path>
project resume      --project <path>
project new         --project <path> --mandate <path> --config <path>
project status      --project <path>
project control     --project <path> --run-id <id> --action pause|cancel
project next        --project <path> --runner-id <id>
project dispatched  --project <path> --request-id <id> --attempt-id <id>
                    --expected-revision <n> --host-task-id <id> --host-agent-id <id>
project collect     --project <path> --request-id <id> --attempt-id <id>
                    --expected-revision <n> --report <path>
project finalize    --project <path> --expected-revision <n>
project trigger     --project <path> --source-event <path> --input-snapshot <path>

release resolve     --package-root <path> [--release-id <id>]
release verify      --release-id <id>
release activate    --candidate <path> --expected-active <id>
release rollback    --target-release <id> --reason <path>

evo start           --home <path> --evidence <path> [--evidence <path> ...]
evo status          --home <path> --evo-round-id <id>
evo collect         --home <path> --evo-round-id <id> --report <path>
evo evaluate        --home <path> --evo-round-id <id> --evaluation <path>
evo decide          --home <path> --evo-round-id <id> --review <path>
evo rollback        --home <path> --target-release <id> --reason <path>
```

`project next` performs recovery checks, safe-boundary control handling, budget
checks, and eligible-work selection. `project collect` either commits exactly one
valid transition or rejects/quarantines without advancing state. `release
activate` uses a transaction journal and leaves the prior active release in place
until the complete candidate is verified and durably published.

### 8.6 Final delivery manifest

The final manifest links:

- Run, project, release, candidate, evidence, configuration, and input identities.
- Exact strategy code/reference and all numerical outputs.
- Every required robustness check, its executed status, output hash, and runtime
  provenance.
- The reviewed report and its hash.
- Both clean full-review IDs, all specialist reports, and all advisory findings.
- Prior blocking findings and their repair/rebuttal disposition.
- Workflow status separately from the financial conclusion.
- Execution provenance labeled `live_model`, `deterministic_fixture`, or
  `recorded_reference` as appropriate. Recorded references and pending work can
  never satisfy a live completion claim.

`project finalize` rehashes and validates the entire package before atomically
marking the run completed. A negative financial conclusion does not fail this
validation if all workflow requirements are satisfied.

## 9. Transition, durability, and recovery protocol

### 9.1 Normal transition

1. Acquire or validate the project runner lease. A second active runner receives
   current status and cannot dispatch work.
2. Load and schema-validate `state.json`; verify its release and immutable input
   snapshot.
3. Reconcile any in-flight or interrupted attempt before selecting new work.
4. At a controller safe boundary, honor pause/cancel and check active elapsed,
   round, repair, and attempt budgets.
5. Create and atomically commit the request/attempt in `prepared` state with its
   expected revision and reserved budget.
6. Dispatch the required custom native agent. Record exposed host IDs with
   another expected-revision transition.
7. Workers write separate attempt outputs. The orchestrator waits within the
   bounded per-task interval and collects all returned reports.
8. Validate the complete report set and protected-artifact hashes. Publish valid
   artifacts to immutable content-addressed locations using same-filesystem
   temporary files and atomic replacement.
9. Commit `state.json` with `expected_revision`; append the audit event after the
   state commit. Release the reservation or record actual consumption.
10. Recompute the next eligible action. Do not mark completion until the final
    manifest gate passes.

### 9.2 Atomicity rules

- Write temporary files in the destination directory, flush and `fsync` file
  contents where supported, atomically replace the destination, and flush the
  directory where the platform supports it.
- `state.json` is authoritative. `events.jsonl` and `current-run.json` are
  derived pointers/traces and never override a valid state snapshot.
- A corrupt authoritative snapshot blocks recovery for explicit repair; do not
  silently reconstruct a different state from logs.
- Artifacts published before a crash but absent from the committed state are
  orphaned and quarantined after validation. They are never treated as committed
  work solely because their files exist.
- An audit event cannot exist without its state commit in normal operation. A
  missing trace tail is recorded as a recovery annotation; a trace referring to
  an unknown future revision is quarantined.

### 9.3 Crash reconciliation

On resume after unexpected exit:

1. Recover an expired lease only after its ownership and heartbeat are checked;
   never allow two live runners to proceed simultaneously.
2. Verify release, candidate, evidence, and input hashes before reusing work.
3. Reconcile each `prepared`, `dispatched`, or `returned` attempt with actual
   host-task information and attempt artifacts available in the current session.
4. If a complete valid result already exists, validate and commit it once. If the
   attempt outcome is unknowable, mark it interrupted and create a new attempt
   with a new ID. Never reuse the old attempt ID.
5. Late results from interrupted attempts are stale deliveries and are
   quarantined. They cannot overwrite a newer attempt or charge the newer
   worker's repair allowance.
6. Reuse only verified committed work. Recompute missing or invalid derived
   artifacts. Record all trace gaps and recovery decisions.
7. Do not assume a final save ran. Terminal status comes only from the durable
   authoritative state.

### 9.4 Pause, cancellation, stale delivery, and updates

- Pause/cancel commands atomically create durable control requests without
  mutating the state snapshot directly. The active runner honors them before any
  new dispatch. Cancellation is terminal; pause is resumable.
- Killing a process is handled as unexpected exit, not relabeled as deliberate
  pause.
- Stale or duplicate deliveries are content-hashed into quarantine with a reason.
  They cause no state advancement, no new clean review, and no unrelated budget
  or repair charge. Exact duplicate collection returns the already recorded
  outcome rather than committing twice.
- Update triggers hash the source-event identity and new input snapshot. The same
  trigger returns the existing update case. The update case links the parent run,
  new versions, and affected artifacts; it does not mutate the parent run.

## 10. Budget contract

Required effective configuration fields:

```text
max_review_rounds
max_repairs_per_run
max_attempts_per_request
max_task_wait_seconds
max_active_elapsed_seconds
required_clean_reviews = 2
lease_stale_after_seconds
```

Rules:

1. The qtdemo configuration must allow at least three review rounds if it permits
   a repair, and enough active time for generation, repair, and two subsequent
   clean full reviews.
2. Native agent calls are bounded by repeated short waits and best-effort stop at
   the per-task limit. Overall elapsed limits are checked at transitions, so an
   in-flight model call can finish after the limit; this is reported explicitly.
3. Python subprocesses use hard timeouts and capture return code, stdout/stderr
   paths, executable/version, and duration.
4. Intentional pause intervals are excluded. Resume continues the accumulated
   active-time total and never resets budgets.
5. Reservations prevent in-flight work from overspending another request's
   allowance. Actual consumption is recorded once per valid attempt. Stale and
   duplicate delivery does not consume the current attempt's repair allowance.
6. Exhaustion blocks new dispatch and records the exhausted dimension. It never
   sets `completed` and never converts missing checks/reviews into passes.

## 11. Evo contract and release governance

One Evo round proceeds as follows:

1. **Capture:** accept only explicitly identified project/run/version/state/
   artifact evidence, user corrections, or observations. Reject unidentified
   research-project paths and never infer one from the Evo working directory.
2. **Diagnose:** identify one reusable system weakness and a bounded candidate
   change. Create or update evaluation cases from confirmed requirements before
   inspecting reserved outcomes.
3. **Freeze evaluation policy:** identify development, reserved, and regression
   cases; matched runtime/model conditions; required attempts; target metrics;
   regression tolerances; and adoption thresholds before candidate evaluation.
4. **Build candidate:** copy the baseline release into the Evo staging area and
   apply only the bounded change. Generate and verify the candidate release
   manifest before evaluation.
5. **Evaluate:** run deterministic tests plus the applicable behavioral cases for
   baseline and candidate under matched conditions. Record every attempt,
   condition, artifact, failure, and execution label. Unit tests alone cannot
   establish improved model behavior.
6. **Reserved gate:** evaluate the candidate once on reserved cases. A failed
   reserved gate retains the baseline and rejects the candidate. Do not feed
   reserved outcomes into repeated repair attempts for that candidate.
7. **Independent review:** a fresh `qt-evo-reviewer` checks the change,
   comparison evidence, exact release manifests, regression behavior, and
   adoption criteria. Missing review or open blocking findings retain baseline.
8. **Adopt or retain:** adoption publishes the exact tested candidate to the
   release store, synchronizes the canonical source to that same candidate, and
   atomically changes the active pointer. Retention records the reason and all
   evidence. No post-test edits are allowed without a new release ID and full
   reevaluation.
9. **Activate host changes safely:** if host-facing adapters or manifest-managed
   capabilities changed, installation and `/reload` are a required activation
   gate. Do not claim those changes are live before host confirmation.
10. **Monitor and roll back:** later signals retain project/run/release/artifact
    identities. Rollback verifies the target prior release and atomically changes
    the default for new runs only. Existing runs remain pinned; rollback evidence
    and reason are retained.

An adoption journal orders operations so a crash before the active-pointer commit
leaves the baseline active. A crash after the pointer commit is recoverable as a
fully adopted release; partial staging files are ignored or quarantined.

## 12. Test matrix

All deterministic tests use small controlled fixtures and are clearly labeled
`deterministic_fixture`. They do not claim to be actual model/team runs. Live
tests are labeled `live_model`; any saved playback is `recorded_reference` and
cannot satisfy live acceptance.

| Area | Required cases | Expected result |
|---|---|---|
| Numerical invariants | Hand-computed monthly returns; compounding; signal lag; month-end alignment; missing observations; configured costs/slippage; no input mutation | Exact or specified-tolerance results, correct timing, unchanged raw hashes |
| Backtest reproducibility | Same frozen input/code/config/release executed twice; one-byte input/config/code change | Identical first-run numerical hashes; changed candidate or evidence identity as appropriate |
| Robustness gates | Every configured check passes, fails legitimately, is missing, is unexecuted, or references stale outputs | Legitimate negative results remain reportable; missing/stale/unexecuted checks block delivery |
| Manifest gates | Missing strategy, output, report, clean review, required role, or hash; wrong input/config/release/candidate/evidence | Delivery blocked with specific validation error |
| Negative strategy result | Complete evidence and reviews with weak/negative returns | Workflow can complete while financial conclusion remains negative/inconclusive |
| Clean-review rule | Initial clean then second clean; advisory-only reviews; blocking finding; repair; report-only edit; numerical edit | Two clean rounds required; repair or any candidate/evidence edit resets streak to zero |
| Review completeness | Missing child, duplicate child, wrong role, failed specialist, fabricated/mismatched parent-child ID | Full review rejected and no clean count awarded |
| Findings | Objective blocking/advisory classification; repair; rebuttal accepted/rejected by next fresh team | Generator cannot self-clear; history and disposition remain linked |
| Round limits | No-repair two-round success; one repair/three-round success; second repair; exhausted round limit | Correct round accounting; exhaustion is blocked, not completion |
| Time limits | Limit reached before dispatch; long native wait; Python subprocess timeout; resume after exhaustion | No new work after exhaustion; native lateness labeled; subprocess hard-stopped; no false completion |
| Paused time | Pause/resume across a long interval; repeated pauses | Paused interval excluded; accumulated active budget never resets |
| Pause/cancel | Request before dispatch, during wait, after terminal; plain start after terminal | No new dispatch after request; pause resumes; cancel is terminal; terminal outcome returned unchanged |
| New run selection | Plain start with active/terminal run; explicit `new`; linked update | Resume/return terminal deterministically; new run gets new ID and retains old history |
| Stale reports | Wrong request, attempt, revision, round, role, release, input, config, candidate, or evidence | Quarantine with reason; no state advancement or unrelated repair charge |
| Duplicate reports | Same delivery twice; late prior-attempt result after retry | Idempotent recorded outcome or quarantine; exactly one commit and one consumption record |
| Concurrent transitions | Two collect/next calls with same expected revision; competing lease acquisition | Exactly one mutation/dispatch owner; loser receives conflict/current status |
| Concurrent triggers | Same source event/input snapshot delivered twice; different snapshot | One update case for duplicate; distinct case for genuinely new input |
| Interrupted artifact write | Truncated report, missing hash, partial immutable publish, symlink/path escape | Reject/quarantine safely; no state commit or outside-directory write |
| Interrupted state write | Partial temporary state, valid old snapshot, corrupt authoritative snapshot | Ignore partial temp; recover valid committed snapshot; corrupt authority blocks explicitly |
| Interrupted trace write | Missing event tail, event for unknown future revision | Record trace gap or quarantine future trace; valid state remains authoritative |
| Crash at dispatch stages | Before native dispatch, after dispatch ID, after worker artifact, after artifact publish, after state commit | Reconcile actual result once or create new attempt; never double-commit or assume final save |
| Lease recovery | Live lease, expired lease, stale heartbeat, second `/qt:start` | No duplicate live runner; safe recovery only after stale ownership checks |
| Version binding | New run after adoption; old run resume; active pointer change; tampered old release | Old run stays on old verified release; new run uses new release; tampering blocks |
| Adapter compatibility | Matching stable adapter; missing incompatible adapter; validated migration | Old behavior loads or blocks explicitly; never silently substitutes incompatible instructions |
| Release manifest | Added/deleted/modified file; cache file; path traversal; manifest self-reference | Inventory mismatch blocks; caches excluded by policy; unsafe/self-referential manifest rejected |
| Evo capture | Fully identified signal; unidentified project path; correction linked to exact artifact | Valid identities retained; invalid capture rejected; no cwd inference |
| Evo evaluation | Matched baseline/candidate; missing attempts; unit-test-only claim; changed conditions | Valid comparison recorded; insufficient evidence cannot support behavioral improvement |
| Reserved governance | First reserved pass/fail; attempted second tuning iteration | One shot only; failure rejects candidate and retains baseline |
| Evo adoption | Clean gates, missing independent review, blocking review, post-test edit, crash during adoption | Exact tested candidate adopted only when all gates pass; baseline survives failed/partial adoption |
| Old/new run behavior | Role/runtime-only Evo change adopted while old run is paused | Old resume uses old role/runtime; new run uses adopted role/runtime |
| Rollback | Rollback after adoption; tampered rollback target; old run after rollback | Verified target becomes new-run default; tamper blocks; existing run remains pinned |
| Update cases | New information during active/completed run; affected-work mapping | Parent input remains immutable; linked case records invalidation and deduplicated source |
| CLI/schema | Malformed JSON, unknown schema version, missing field, wrong types, nonzero rejection exit | Structured errors; no silent transition or stack-trace-only contract |
| Package verification | Manifest diagnostics, exactly two public commands, all skills/agents present, frozen fixture hashes | Clean package diagnostics and verified identity before installation |

## 13. Live host and qtdemo acceptance

After deterministic tests and package verification pass:

1. Install the tested package with `/plugins install <absolute-plugin-src/qt-path>`.
2. Run `/reload`, then `/plugins info qt`. Confirm the expected plugin name,
   version, managed location, commands, skills, agents, and absence of relevant
   diagnostics.
3. In a controlled host probe, perform one real Generator nested dispatch and one
   real Critic nested dispatch. Capture actual parent/child identities and inspect
   at least one returned artifact and its hash. Record live, failed, or pending
   outcomes exactly.
4. Create the separate `qtdemo` research workspace from the supplied classroom
   inputs. Preserve originals, add `.qt/` to its Git ignore rules, and verify the
   initial data manifest.
5. Run `/qt:start` from qtdemo. Exercise real native nested teams and inspect
   durable state, request/attempt identities, candidate/evidence IDs, executed
   calculations, robustness results, reviews, and final manifest.
6. Verify a numerical artifact independently through the pinned release runtime.
   Confirm that workflow completion is separate from the financial conclusion.
7. Exercise a real safe-boundary pause and resume if the host interaction allows
   it; otherwise keep that live outcome pending and rely only on the explicitly
   labeled deterministic coverage.
8. Run `/qt:evo` only from `~/.kimi-code` with explicitly identified evidence.
   Verify evaluated adoption or retention, old/new run release binding, and
   rollback. Never manufacture a behavioral improvement to complete the demo.
9. Report every remaining failed or pending check directly. No reference
   installation, scripted report, deterministic fake team, or prerecorded output
   counts as student-built source or real model delegation.

## 14. Build sequence and review gates

Each increment ends with its listed tests and a fresh review of the changed
contracts/artifacts. Do not proceed with a red required test or silently reduce
scope.

### Increment 0 — Inputs and host contract

- Complete section 2 preflight and section 3 documentation/host checks.
- Record Python/Kimi versions and actual available Agent result identities.
- Gate: required classroom inputs available and hashed; missing inputs explicitly
  block dependent work.

### Increment 1 — Discoverable minimal plugin

- Create the manifest, two thin commands, two bootstrap skills, stable custom
  agent adapters, and minimal versioned role/dispatch files.
- Implement `agent_api_version` and `bootstrap_api_version` checks.
- Install/reload the minimal probe and verify one nested custom team and artifact.
- Gate: actual host delegation works or the remaining host limitation is reported
  before building the full orchestration around an invalid assumption.

### Increment 2 — Identity, schemas, and durable storage

- Implement canonical JSON, hashes, schema validation, safe paths, immutable
  artifact publishing, atomic state writes, lease handling, and revision checks.
- Add state/request/report/release schemas and deterministic storage tests.
- Gate: concurrency, path-safety, interrupted-write, and hash-tamper tests pass.

### Increment 3 — Research runtime and frozen fixture

- Copy and verify the qtdemo fixture; implement input validation, monthly
  momentum, backtest calculations, configured robustness checks, and numerical
  provenance.
- Add hand-computed invariants, reproducibility, no-lookahead, and no-input-
  mutation tests.
- Gate: numerical tests pass against the actual supplied fixture and no expected
  financial result has been invented.

### Increment 4 — Controller and native team protocol

- Implement run creation/resume/new, request/attempt preparation, dispatch ID
  recording, report collection, Generator integration, fresh Critic rounds,
  findings, repair/rebuttal, and strict candidate/evidence binding.
- Connect the main orchestrator skill to native custom Agent calls.
- Gate: role completeness, stale/duplicate, clean-streak, revision, and round
  tests pass; live nested probe still works with the real report contract.

### Increment 5 — Budgets, control, crash recovery, and updates

- Add active-time accounting, pause/cancel/status, per-task waits, subprocess
  timeouts, recovery reconciliation, verified-work reuse, orphan quarantine, and
  linked update triggers.
- Gate: all pause/recovery, budget, concurrency, late-delivery, interrupted-write,
  terminal-outcome, and deduplication tests pass.

### Increment 6 — Reviewed delivery

- Implement report/evidence binding, final manifest generation and validation,
  workflow/financial conclusion separation, and delivery finalization.
- Gate: missing evidence/check/review/hash cases block; a complete negative
  research result can validly complete.

### Increment 7 — Immutable releases and Evo

- Implement release build/verify/store/resolve, active-pointer transactions,
  adapter compatibility, Evo capture/diagnosis/evaluation/review, exact adoption
  or retention, monitoring identities, migration gates, and rollback.
- Gate: matched-condition, reserved-one-shot, independent-review, exact-tested-
  candidate, old/new run, partial-adoption, and rollback tests pass.

### Increment 8 — Full deterministic regression and package review

- Run the complete standard-library test suite and package verifier.
- Inspect generated files for accidental caches/logs, stale comments, invented
  results, or fixture modifications.
- Review README against actual behavior, especially time guarantees, command
  arguments, release pinning, live/pending labels, and failure reporting.
- Gate: all deterministic tests and package checks pass on the exact release
  candidate.

### Increment 9 — Installed and live acceptance

- Reinstall the exact tested package, reload, confirm managed identity, create the
  separate qtdemo project, and complete section 13.
- Gate: real nested dispatch, actual artifact inspection, and final-manifest
  verification are labeled accurately. Any unavailable live capability remains
  explicitly pending or failed rather than being replaced by a scripted report.

## 15. Standard verification commands and final deliverables

Use the discovered Python 3 executable; assuming it is `python`, the standard
local commands are:

```bash
python plugin-src/qt/scripts/run_tests.py
python plugin-src/qt/scripts/build_release.py plugin-src/qt
python plugin-src/qt/scripts/verify_package.py plugin-src/qt
```

After a release manifest is built, any subsequent source edit requires rebuilding
the release manifest and rerunning all affected tests plus the package verifier.
The exact tested candidate must be the package installed for live acceptance.

Final deliverables:

- Complete `plugin-src/qt/` source, two public commands, skills, custom agent
  profiles, versioned role/dispatch contracts, Python runtime/tools, schemas,
  frozen verified test resources, deterministic tests, release manifest, and a
  short accurate README.
- Separate qtdemo project with unchanged original inputs and Git-ignored `.qt/`
  run state.
- Verified final research manifest linking candidate, configuration, code,
  numerical results, robustness evidence, reviews, and reviewed report.
- Evo release/evaluation history with adopted or retained decision and rollback
  evidence.
- Explicit final record of deterministic, live, recorded-reference, failed, and
  pending outcomes. No unsupported claim of live delegation, improved model
  behavior, or financial performance.
