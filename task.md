# ZXY Research plugin implementation plan

## Context

Build the classroom plugin in `~/.kimi-code/plugin-src/zxy-research/`, with research runs isolated in project workspaces such as `~/ZXY-Research/researchdemo`. The deliverable is a resumable, evidence-linked, single-company research workflow with executable Controller gates, native nested Agent teams, independent reviews, verified delivery, linked updates, and an Evo loop. It must not trade securities or claim completion when evidence, reviews, or package validation are incomplete.

After this plan is approved, save it verbatim as `~/.kimi-code/task.md`. Do not begin implementation until the user separately asks to proceed.

## Verified environment and current gaps

- Kimi Code CLI is `2.9.1`; `kimi doctor` reports valid `config.toml` and `tui.toml`.
- Python is `3.12.5`. The `mcp`, `pytest`, `jsonschema`, and `pydantic` packages and `uv` are not installed. Use only the Python standard library and `unittest`; do not add an MCP/runtime dependency.
- Official documentation confirms the `kimi.plugin.json` fields for commands, Skills, agents, hooks, and MCP; Markdown slash commands; custom-agent `subagents` allowlists; and local installation into `plugins/managed/<id>/` followed by `/reload` or a new session.
- Plugin IDs namespace commands. With the approved decision, the manifest uses `name: "zxy"`, `interface.displayName: "ZXY Research"`, and the required source directory. This yields exactly `/zxy:start` and `/zxy:evo`.
- The host exposes native `Agent` delegation and resume/background task mechanisms. `AgentSwarm` requires swarm mode and is batch dispatch, so the design does not depend on it or create a second live shared board. Cron triggers are session-bound and are not a durable project scheduler.
- `evaluation-cases.json`, `inputs/researchdemo/`, and `plugin-src/` are absent. No existing inputs can be reused.
- `~/ZXY-Research/researchdemo` already exists as an empty Git repository with no commits and no research files. Preserve it; do not reinitialize or overwrite it.
- The root repository already has an unrelated untracked `skills/grill-me/`; leave it untouched. The `grill-me` Skill rejected model invocation because it is user-trigger-only, so this planning pass follows the requested one-question-at-a-time process without claiming the Skill itself ran.
- Actual nested custom-Agent execution, native parent/child identity correlation, artifact return behavior, installation, and reload remain live verification items. Documentation and deterministic tests alone will not be treated as proof that these work.

Sources: [Kimi Code plugins](https://www.kimi.com/code/docs/en/kimi-code-cli/customization/plugins.html), [agents](https://www.kimi.com/code/docs/en/kimi-code-cli/customization/agents.html), [hooks](https://www.kimi.com/code/docs/en/kimi-code-cli/customization/hooks.html), [Skills](https://www.kimi.com/code/docs/en/kimi-code-cli/customization/skills.html), and [tools](https://www.kimi.com/code/docs/en/kimi-code-cli/reference/tools.html).

## Approach

Use plugin Markdown commands to load Skills, Skills and agent profiles to coordinate native Agents, and a standard-library Python CLI for every authoritative calculation, validation, and state transition. The main Agent is the Orchestrator; the Controller is code, not an Agent profile.

The Research lead delegates sequentially by dependency: Data Researcher first; Business and Financial Analysts after the source snapshot; Valuation Analyst after the relevant business/financial outputs. The Research lead integrates their artifacts. Each review round uses a fresh Critic lead who delegates source, calculation, valuation, and analytical reviews over the same frozen candidate and evidence. Every required report is mandatory.

All live model/team results are labeled `live`; deterministic fixtures are labeled `deterministic`; prerecorded examples are labeled `recorded-reference`; anything not exercised is `pending` or `blocked`.

## File structure

```text
~/.kimi-code/
├── task.md                         # approved plan only; created after approval
├── evaluation-cases.json           # behavioral cases and split definitions
├── inputs/
│   ├── researchdemo/
│   │   ├── brief.md
│   │   ├── config.json
│   │   ├── manifest.json
│   │   ├── sources/                # immutable Apple/public-source documents
│   │   └── data/                   # normalized, traceable research data
│   └── synthetic/
│       ├── manifest.json
│       ├── base-company/           # explicitly fictional/synthetic
│       ├── new-quarter/
│       └── defective-candidates/
├── plugin-src/zxy-research/
│   ├── kimi.plugin.json
│   ├── README.md
│   ├── commands/
│   │   ├── start.md
│   │   └── evo.md
│   ├── skills/
│   │   ├── start/SKILL.md
│   │   ├── evo/SKILL.md
│   │   ├── research-methods/SKILL.md
│   │   ├── evidence-rules/SKILL.md
│   │   └── review-policy/SKILL.md
│   ├── agents/
│   │   ├── research-lead.md
│   │   ├── data-researcher.md
│   │   ├── business-analyst.md
│   │   ├── financial-analyst.md
│   │   ├── valuation-analyst.md
│   │   ├── critic-lead.md
│   │   ├── source-critic.md
│   │   ├── calculation-critic.md
│   │   ├── valuation-critic.md
│   │   ├── analytical-critic.md
│   │   └── evo-reviewer.md
│   ├── runtime/
│   │   ├── __init__.py
│   │   ├── cli.py
│   │   ├── contracts.py
│   │   ├── validation.py
│   │   ├── calculations.py
│   │   ├── storage.py
│   │   ├── controller.py
│   │   ├── dependencies.py
│   │   ├── packaging.py
│   │   ├── releases.py
│   │   └── evo.py
│   ├── contracts/
│   │   ├── README.md               # field-by-field JSON contract reference
│   │   └── examples/               # valid and invalid envelope examples
│   └── tests/
│       ├── __init__.py
│       ├── test_calculations.py
│       ├── test_validation.py
│       ├── test_controller.py
│       ├── test_storage_recovery.py
│       ├── test_updates.py
│       ├── test_reviews.py
│       ├── test_releases_evo.py
│       ├── test_cli.py
│       └── resources/
│           ├── manifest.json       # original/copy identities and SHA-256 hashes
│           ├── synthetic/
│           └── recorded-reference/
└── zxy-evolution/                  # local Evo state; ignored by Git
    ├── active-release.json
    ├── releases/<package-id>/
    ├── evidence/
    ├── evaluations/
    └── rollback/
```

Add only the necessary ignore rules for `.research/`, `zxy-evolution/`, Python caches, credentials, logs, and temporary files. Do not track local runtime state or generated test output.

## Public commands and Skill path

- `/zxy:start`: initialize a fresh run when none exists, otherwise validate and resume the current project's active run.
- `/zxy:start status|pause|resume|cancel|approve [run-id]`: explicit run control. Pause takes effect at a safe boundary; cancel is terminal; approve is the human final-report approval gate.
- `/zxy:start update <trigger-manifest-path>`: create or resume a linked update case from an explicit new-information snapshot.
- `/zxy:evo <evidence-manifest-path> [user correction/observation]`: allowed only from `~/.kimi-code`; never infer a research project from the current directory.

Each command loads its corresponding plugin Skill. The Skill expands `${KIMI_SKILL_DIR}` to locate `../../runtime/cli.py` in the managed plugin copy, so Bash does not need an undocumented plugin-root variable. `/zxy:start` passes the actual current project root explicitly. `/zxy:evo` requires explicit evidence paths.

The CLI writes machine-readable JSON results to stdout and diagnostics to stderr. Exit `0` means success, `2` means an expected validation/guard rejection, and `1` means an unexpected execution error. No guard rejection may be represented as verified delivery.

## Python module contracts

### `contracts.py` and `validation.py`

Use versioned dictionaries/dataclasses and explicit standard-library validators; do not pretend to provide a generic JSON Schema implementation. Reject unknown schema versions, missing required fields, invalid paths/hashes, and inconsistent identities.

Core envelopes:

- `SourceRef`: `source_id`, `document_id`, `title`, `publisher`, `url_or_path`, `published_at`, `retrieved_at`, `period_start`, `period_end`, `unit`, `currency`, `scale`, `locator`, `sha256`, `is_synthetic`, `limitations`.
- `Claim`: `claim_id`, `text`, `kind` (`reported`, `assumption`, `derived`, `forecast`, `estimate`, `judgment`), `citations[]`, `calculation_id`, `material`, `limitations`.
- `Calculation`: `calculation_id`, `name`, `formula_id`, `formula_version`, `source_figures[]`, `period`, `unit`, `currency`, `inputs` as decimal strings, `result`, `rounding`, `code_artifact`, `code_sha256`.
- `Finding`: `finding_id`, `review_round`, `candidate_sha256`, `evidence_snapshot_id`, `category`, `issue`, `evidence_refs[]`, `severity` (`critical`, `major`, `minor`), `delivery_blocking`, `required_correction`, `status`, `resolution_artifact_id`.
- `WorkRequest`: `schema_version`, `run_id`, `task_id`, `request_id`, `attempt_id`, `role`, `round`, `state_revision`, `package_id`, `input_snapshot_id`, `dependencies[]`, `frozen_candidate_sha256`, `evidence_snapshot_id`, `repair_allowance`, `output_path`.
- `WorkerReport`: the same run/task/request/attempt/revision/package/input identities plus `parent_agent_id`, `child_agent_id`, `status`, `artifact_path`, `artifact_sha256`, `dependencies[]`, `started_at`, `completed_at`, and role-specific payload.
- `Candidate`: candidate/report hash, exact evidence snapshot, analyst artifact IDs, calculation IDs, valuation artifact ID or documented inapplicability, open findings, and integrated conclusion.
- `FinalManifest`: run/package/input/config IDs and hashes, all analytical and calculation artifacts, valuation assumptions/sensitivity evidence, review rounds/findings/resolutions, report hashes, executed checks, workflow status, financial conclusion, and human approval identity/time.

Material reported claims require document-specific locators. Derived claims require reproducible calculation IDs. Assumptions, forecasts, and estimates must be labeled and cannot masquerade as sourced facts.

### `calculations.py`

- Use `decimal.Decimal`; preserve decimal strings in JSON and round only at documented presentation boundaries.
- Provide versioned formulas for growth, margins, returns on average capital, liquidity/leverage, cash-flow conversion/free cash flow, and applicable valuation methods.
- Require consistent periods, currencies, units, and accounting definitions. Reject division by zero, unsupported definitions, and missing source identities instead of estimating silently.
- Provide `calculate` and `recalculate` CLI operations. The Critic supplies raw source figures and at least three company-relevant ratio specifications; recalculation must not simply copy the Financial Analyst's result.
- Valuation records method-selection rationale and sourced inputs versus analyst assumptions. DCF rejects `WACC <= terminal growth`; sensitivity uses documented ±1 percentage-point shocks where appropriate. An unsupported DCF is skipped with an explicit reason, not populated with invented inputs.

### `storage.py`

- Project state root: `.research/runs/<run-id>/`.
- `checkpoint.json` is authoritative; `events.jsonl` is the trace; immutable worker files live under `attempts/<attempt-id>/`; rejected deliveries live under `quarantine/`.
- Use a cross-platform lock file (`msvcrt` on Windows, `fcntl` where available) around read/check/write transitions. Every mutation requires `expected_revision` and increments exactly once.
- Write trace records and fsync before atomically replacing the checkpoint with a temporary file plus `os.replace`. On recovery, validate checkpoint/hash references, discard or quarantine trace/artifact tails not referenced by the checkpoint, and never assume a final save ran.
- Worker artifacts are immutable and separately named. Raw source inputs are never modified.

### `controller.py`

Expose CLI operations `init`, `resume`, `status`, `next`, `dispatch`, `submit`, `integrate`, `complete-review`, `pause`, `cancel`, `approve`, and `verify-package`.

Run status is separate from phase:

- Status: `ACTIVE`, `PAUSED`, `CANCELLED`, `EXHAUSTED`, `COMPLETED`.
- Phase: `SOURCE_COLLECTION`, `ANALYSIS`, `INTEGRATION`, `REVIEW`, `REPAIR`, `AWAITING_HUMAN_APPROVAL`, `DELIVERED`.

Important guards:

- `init` binds mandate, target company, config/input hashes, required checks, budgets, and immutable `package_id`.
- `next` derives eligibility only from committed dependencies. `dispatch` creates unique request/attempt IDs and records role, round, parent identity, and revision.
- `submit` accepts only the active request/attempt, expected revision, matching package/input snapshot, valid native identities, all required role fields, and an existing hash-matching artifact. Stale or duplicate deliveries are quarantined without advancing state or charging another attempt's repair allowance.
- Source collection must commit before analysis; required business/financial artifacts must commit before valuation; all required specialist artifacts must commit before integration.
- A review round completes only when all four critics return against the identical candidate/evidence hashes. Critical and major findings are delivery-blocking; minor findings may remain open only with their disposition recorded.
- Two consecutive clean full reviews of the same frozen candidate and evidence are required. Any repair, candidate change, or evidence change resets the clean streak. Missing critics, unresolved blockers, or exhausted budgets block delivery.
- The calculation Critic must return at least three distinct, relevant ratio recalculations tied to underlying sources and must check formula, period, definition, units, and source figures.
- `approve` validates the complete final package first and then records separate human approval. `COMPLETED` requires verified workflow/package status; the financial conclusion may independently be positive, neutral, negative, or inconclusive.

Default V1 config values, read from `config.json` and frozen at run initialization: three review rounds, one repair per task, a 10-minute per-task wait budget, and a 60-minute total elapsed budget. The Controller tracks three separate measures: the number of completed full review rounds, each task's own repair usage, and the consecutive clean-full-review streak for the identical frozen candidate and evidence. The one-repair allowance applies independently to each task, not once to the entire research run; a repair to one task does not consume another task's allowance. A repair resets the clean-review streak but does not reset the count of completed review rounds or any task's repair usage. The three-round policy permits exactly the minimum repair path: round 1 identifies findings and triggers one repair; rounds 2 and 3 are clean full reviews of the identical repaired candidate and evidence. Any further repair or candidate/evidence change cannot complete under these defaults and ends as `EXHAUSTED` when the round limit is reached, never as verified delivery. Round and budget limits are checked at Controller transitions and before new dispatch. They do not preempt an in-flight native Agent; the host's own Agent timeout remains a separate limit and is recorded in live evidence. Pause stops new dispatch and takes effect after active work reaches a collection boundary. Exhaustion yields `EXHAUSTED`, never completion.

### `dependencies.py` and update handling

- Store a directed dependency graph from source/config versions to analytical artifacts, candidate, reviews, valuation, and final report.
- `update` hashes the trigger manifest and new source snapshot, links `update_case_id` to the original run/case, and deduplicates on project + original case + trigger content hash.
- Invalidate affected artifacts and all transitive dependents. A new quarterly filing must invalidate dependent financial analysis, valuation, candidate, and reviews; unchanged business/source work remains reusable only when its dependency hashes still match.
- Preserve original inputs and outputs. Updated outputs receive new artifact/case identities and cannot become current until re-execution and two clean reviews pass.
- No autonomous watcher is claimed. A user, external scheduler, or explicitly configured session cron must invoke `/zxy:start update ...` or `/zxy:start resume`; each trigger supplies its input snapshot. The plugin never wakes itself.

### `packaging.py` and `releases.py`

- Hash the manifest, commands, Skills, agents, and runtime in sorted path order to form `package_id = version + content digest`.
- A new run resolves the active release once and stores its complete immutable file manifest and hashes in `.research/release.json`.
- Resume compares the bound package with the available runtime. A mismatch blocks until an explicit, validated migration; it never silently runs old state on a new release. New runs use the adopted release.
- Keep immutable prior-release snapshots and evaluation records under `zxy-evolution/`; an active pointer or Git tag alone is not release binding.

### `evo.py`

- Capture `EvoSignal`: explicit project/run/case/package/state/artifact identities and hashes, observation/correction, source kind, and timestamp.
- Diagnose one reusable weakness, create a bounded candidate, and record baseline/candidate attempts under matched model, input, config, budget, and prompt conditions.
- Maintain development, reserved, and regression splits. Reserved cases run only at the defined evaluation gate, never for repeated tuning. Unit tests are supporting evidence, not proof of improved model behavior.
- A fresh `evo-reviewer` independently reviews the exact candidate and evaluation evidence.
- Adopt only the exact tested candidate hash after evaluation, independent review, installation, and identity verification; otherwise retain the current release with a reason. Retain rollback snapshots and test old-run blocking/new-run adoption and rollback behavior.

## Agent and instruction contracts

- `research-lead`: `subagents: [data-researcher, business-analyst, financial-analyst, valuation-analyst]`; dispatches eligible work, requires every return, writes no authoritative state directly, and integrates only committed artifacts.
- Specialist profiles: read the named request and frozen inputs, write only their attempt-specific artifact, use Python for calculations/checks, cite exact sources, and return a self-contained handoff with all native/request/artifact identities.
- `critic-lead`: `subagents: [source-critic, calculation-critic, valuation-critic, analytical-critic]`; is newly dispatched each round and cannot reuse a prior Critic context.
- Critics: receive the same frozen candidate and evidence; return structured findings with issue, evidence, severity, and correction. They do not repair their own candidate.
- `evo-reviewer`: read-only review of the candidate diff, matched evaluation evidence, and release hash; no adoption authority.
- Skills contain the dispatch/collection sequence and path expansion; `research-methods`, `evidence-rules`, and `review-policy` define shared analytical and citation rules.

Before relying on this design, run a minimal live host probe to establish how Agent results and `SubagentStart`/`SubagentStop` payloads expose parent/child IDs. Populate the report identity fields from verified host data. If neither results nor hooks provide correlatable identities, block verified live delivery and report the host limitation; do not invent IDs or build a parallel shared-board system.

## Missing-input preparation

1. Create `inputs/researchdemo/` from Apple public filings and official/reliable public sources selected during implementation. Use an explicit retrieval cutoff and exact reporting periods; freeze original documents and hashes. Do not claim a filing or market datum exists until it is retrieved and inspected.
2. Normalize only traceable figures into `data/`, with source locators, units, currencies, periods, accounting definitions, and limitations. Preserve original sources byte-for-byte. If valuation or industry evidence cannot be supported, record the gap and narrow the live analysis rather than fabricating it.
3. Create `brief.md` and `config.json` with the mandate, required sections/checks, budgets, review policy, input version, and approved report structure. The final narrative report must follow the approved research brief and report structure; it has no fixed page limit unless the project configuration specifies one. Keep report source and generated tables/figures separate.
4. Create `evaluation-cases.json` with versioned development, reserved, and regression cases. Include source conflicts, missing financial data, unsupported valuation assumptions, incorrect calculations, Critic findings, and new filings, plus citation gaps, stale outputs, and review reset behavior. Store expected behavior and pass criteria separately from actual results.
5. Create deterministic synthetic base/new-quarter/defective-candidate inputs. Mark every file and record with `is_synthetic: true` and a visible fictional-data notice.
6. Identify the frozen fixtures used by each test, copy only those into `tests/resources/`, and create a manifest with original path, copied path, byte length, SHA-256, provenance, and synthetic flag. Verify copied hashes against originals before runtime development continues.
7. Report created/reused/copied inputs and remaining gaps. At present everything in `inputs/` and `evaluation-cases.json` must be created; the existing empty research Git repository is reused, not overwritten.

## Test cases

Use `unittest`, temporary directories, fixed clocks/IDs, and frozen synthetic fixtures. Keep live integration/model tests separate.

- **Calculations:** known-answer ratios and valuations; decimal precision; rounding only at output; average-balance denominators; division-by-zero and invalid-domain rejection; period/currency/unit/definition mismatch rejection.
- **Sources and claims:** exact source locators and hashes; missing citations on material claims; distinction of reported/assumption/derived/forecast/estimate; conflicting sources and missing data remain explicit.
- **Valuation:** method-selection record, sourced versus assumed inputs, DCF/sensitivity known answers, ±1-point shocks, `WACC <= g`, and documented inapplicability.
- **Critic recalculation:** at least three relevant ratios independently calculated from raw source figures; wrong analyst values are found; missing raw provenance, wrong formula/period/unit, or fewer than three recalculations blocks the gate.
- **Prerequisites/final package:** absent Data/Business/Financial/Valuation artifacts block downstream phases; missing reviewers, calculations, resolutions, report, hashes, or human approval block verified delivery; a negative/inconclusive conclusion can still pass.
- **Budgets:** V1 defaults load from `config.json` as three review rounds, one repair per task, 10 minutes per task, and 60 minutes total, then remain frozen at initialization; verify per-task and elapsed limits at transitions, round limit before dispatch, no false completion on exhaustion, and repair allowances not consumed by stale deliveries.
- **Pause/recovery/cancel:** safe-boundary pause, resume of verified pending work, terminal-run outcome reuse, terminal cancellation distinct from pause, and crash recovery from the last checkpoint.
- **Delivery validation:** stale request/attempt/revision/package/input reports and exact duplicates are quarantined with no state advance; malformed/hash-mismatched artifacts are rejected.
- **Concurrency/interruption:** two threads using the same expected revision yield exactly one commit; interrupted trace, artifact, and checkpoint writes reconcile to a valid authoritative state.
- **Version binding:** input/config/package mismatches block; old runs cannot silently use a newly adopted package; explicit migration requires validation.
- **Review policy:** missing critic blocks; blocking findings trigger repair; a repair followed by two clean reviews needs three review rounds; candidate/evidence changes reset the streak; two clean reviews of different candidates do not pass.
- **Updates:** a synthetic new quarterly filing plus previously generated financial and valuation outputs creates a linked case; affected outputs invalidate transitively and cannot be reused as current; unrelated business work remains valid; duplicate triggers create no duplicate work.
- **Fixtures:** original/copy hashes match and any mutation is detected.
- **Evo:** evidence retains all identities; matched baseline/candidate conditions are recorded; adoption binds the exact tested hash; retention records a reason; reserved cases are not repeatedly tuned; old/new run behavior and rollback are exercised.
- **CLI:** fresh/resume/status/pause/cancel/approve/update paths, explicit Evo evidence paths, wrong-working-directory rejection, and stable exit codes/JSON diagnostics.

## Build and review sequence

1. **Approval handoff:** save the approved plan as `task.md`; stop until the user requests implementation.
2. **Inputs and host probe:** prepare and hash the input/evaluation packs; copy frozen fixtures and verify them. Probe the actual plugin manifest, Skill path expansion, nested custom Agents, identity correlation, and artifact handling. Report gaps and host limitations before building further.
3. **Runtime foundation:** implement contracts, validators, calculations, source/claim checks, and fixture tests. Review known-answer and numerical-invariant results.
4. **Durable Controller:** implement storage, identities, state machine, guards, budgets, reviews, final manifest, and recovery. Review all deterministic Controller tests.
5. **Updates and releases:** implement dependency invalidation, linked update cases, deduplication, immutable package binding, migration blocking, and their tests.
6. **Plugin workflow:** add manifest, commands, Skills, role profiles, and README. Validate manifest diagnostics and exact command names in a fresh host session.
7. **Evo:** implement evidence capture, evaluation records, independent review, adoption/retention, release retention, and rollback. Test deterministic behavior without claiming model improvement.
8. **Full deterministic gate:** run all tests and fixture/package checks, inspect Git status, and remove generated caches/output not needed as evidence.
9. **Installed-host gate:** install using `/plugins install ~/.kimi-code/plugin-src/zxy-research`, run `/reload` or start a new session, and confirm `/plugins info zxy`, managed-copy identity, both commands, Skills, and agent discovery. If interactive slash management cannot be driven from the current session, ask the user to run those documented commands rather than editing installation records directly.
10. **Real research gate:** populate the existing separate `researchdemo` project from the Apple input pack, add its `.research/` ignore rule, run `/zxy:start`, inspect real nested parent/child dispatch and returned artifacts, complete required reviews and human approval, and validate the final package. Record live failures directly; a scripted report does not count.
11. **Live Evo gate:** use explicit evidence from actual runs, evaluate baseline/candidate under matched development and regression conditions, evaluate reserved cases once at the defined gate, independently review, adopt or retain, and verify old/new run behavior and rollback. Label unexecuted model comparisons pending.

## End-to-end verification

From `~/.kimi-code`, the deterministic gate is:

```bash
PYTHONPATH=plugin-src/zxy-research python -m unittest discover -s plugin-src/zxy-research/tests -v
python plugin-src/zxy-research/runtime/cli.py verify-fixtures --manifest plugin-src/zxy-research/tests/resources/manifest.json
python plugin-src/zxy-research/runtime/cli.py --help
./bin/kimi.exe doctor
git status --short
```

Then perform the documented install/reload/identity checks and inspect the real `researchdemo` run. A feature is described as working only at the evidence level actually exercised: deterministic, live, recorded-reference, or pending/blocked.

## Assumptions and limits

- Manifest ID `zxy` with display name `ZXY Research` is the approved resolution of the naming/command conflict.
- Apple plus synthetic tests is the approved resolution of the missing sample-input pack.
- Standard-library Python and Bash/Skill invocation are sufficient; no MCP SDK, paid database, or new third-party Python dependency is assumed.
- V1 has no company-wide scheduler, market screener, portfolio/trading function, autonomous watcher, or second shared board.
- The Controller cannot preempt native Agents at its own per-task/total deadlines; those deadlines are transition guards, while host timeouts are recorded separately.
- Live nested identity correlation and interactive plugin management still require actual host verification. Any unresolved limitation remains an explicit delivery blocker, not a silent assumption.
