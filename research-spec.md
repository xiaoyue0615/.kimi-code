# ZXY Research: a Long-Running Company Research Plugin

Build a Kimi Code plugin named `zxy-research`. Work from `~/.kimi-code`; put the plugin package in `plugin-src/zxy-research/`. The goal is an AI-native company research system. This classroom implementation packages reusable company research workflows in a coding-agent plugin. Research runs belong to separate project workspaces such as `ZXY-Research/researchdemo`.

Use the same overall engineering approach as the QT reference project, adapting its research roles, workflow, outputs, and evaluation criteria to listed-company research. Verify the actual Kimi Code plugin format and host capabilities before claiming that any feature works.

Inputs prepared in the development workspace:
- `evaluation-cases.json` contains behavioral evaluation templates and cases for company research workflows.
- `classroom-inputs/researchdemo/` contains the sample research brief, configuration, and company research data.

Before implementation, inspect the development workspace for `evaluation-cases.json` and `classroom-inputs/researchdemo/`.
- If these inputs already exist, inspect and validate them. Do not overwrite existing files without approval.
- If any required inputs are missing, propose and prepare them based on the confirmed project requirements.
- Clearly label all synthetic data and never present it as actual company disclosures or historical market data.
- Ensure that `evaluation-cases.json` covers the required behavioral evaluation scenarios.
- Identify the frozen fixtures required for plugin tests. Copy them into the plugin's test resources and preserve a data manifest containing file identities and hashes.
- Verify the copied files against the original hashes.
- Report which inputs were reused, created, or copied, and identify any remaining gaps before proceeding to implementation.

## Deliverable and scope

Provide `kimi.plugin.json`, two public commands (`/zxy:start`, `/zxy:evo`), skills, agent profiles, Python runtime and tools, tests, and a short README.

Use the current Kimi Code plugin format and verify the actual host tools before claiming they work. Use Python for executable financial calculations, data checks, and state transitions; use Markdown and configuration for instructions and role contracts.

The bundled example performs structured research on one publicly listed company using the supplied research brief, configuration, and company data. It produces a company research report covering business operations, industry and competitive position, financial performance, valuation where appropriate, and key risks. It must include reproducible financial calculations, traceable supporting evidence, required independent reviews, and a final research package.

The system does not place orders or execute investment transactions. A positive, neutral, negative, or inconclusive research conclusion can represent successful research if the evidence and required reviews are complete.

The first version focuses on completing research for one company in a project workspace. It does not require market-wide screening, portfolio management, automated trading, or a company-wide research intake and scheduling service.

Use public company filings, exchange disclosures, official announcements, reliable public information, and user-provided materials. Do not assume access to paid financial databases. Clearly identify unavailable data, synthetic inputs, and unsupported assumptions. Never fabricate company information, financial figures, sources, or test results.

## Team and control

The main Orchestrator coordinates eligible research work.

The Research lead delegates to data, business, financial, and valuation specialists, then integrates their artifacts. A fresh Critic lead delegates source, financial calculation, valuation, and analytical reviews. Critics receive the same frozen research candidate and evidence and return structured findings.

The research team includes:

- **Data Researcher:** Collects company filings, financial statements, announcements, industry information, and user-provided materials. Records source identity, reporting period, units, and data limitations.
- **Business Analyst:** Analyzes the company's business model, revenue drivers, industry environment, competitive position, and business outlook.
- **Financial Analyst:** Analyzes financial statements, profitability, cash flow, operating efficiency, financial quality, and relevant financial ratios.
- **Valuation Analyst:** Selects appropriate valuation methods, documents assumptions, performs valuation calculations, and provides sensitivity analysis.
- **Critic:** Independently reviews source reliability, financial calculations, valuation assumptions, analytical claims, and material omissions.
- **Controller code:** Owns the authoritative project state and advances it only after validation.

Human researchers retain final approval of the research report and investment decisions.

Use native custom Agent delegation for these nested teams. Validate real parent/child task identities and returned artifacts. Every required specialist must return; missing reports block advancement. Native AgentSwarm is batch dispatch and does not itself implement shared task claiming. Do not build a second live shared-board implementation unless the actual host requires it.

Distinct contexts do not guarantee independent errors or filesystem isolation. Validate actual delegation behavior and artifact handling.

The Controller is executable workflow code, not another research Agent. It owns authoritative state, validates worker outputs, and controls state transitions.

The Critic must independently recalculate at least three relevant financial ratios from underlying source data to verify the Financial Analyst's calculations. Select ratios appropriate to the company's business model and financial characteristics rather than imposing the same fixed ratios on every company. The Critic must check formulas, reporting periods, accounting definitions, units, and source figures.

The Critic must flag material claims that lack specific, traceable citations to supporting source documents. It must also identify unsupported assumptions, inconsistencies, and material analytical omissions. Findings must be structured and include the issue, supporting evidence, severity, and required correction.

## Project execution

`/zxy:start` operates in the current research project.

A fresh run records the research mandate, target company, input and configuration versions, required checks, budgets, and package identity. Preserved work is validated before resuming. Both fresh and resumed runs enter the same loop:

Read state, select eligible work, dispatch, collect, validate, and commit.

Use explicit states, events, guards, and transitions. Record role, round, request and attempt identities, current state revision, artifacts, open findings, pending work, and budget consumption.

Workers write separate outputs; the Controller validates them before committing them to the authoritative project state. Store raw local run state under `.research/`, ignored by Git. Preserve original research inputs.

Keep reusable plugin source code separate from company-specific research workspaces. Store research materials and reports in the designated project workspace. Exclude credentials, secrets, machine-specific configuration, caches, logs, and temporary runtime state from Git.

Validate every report against the active request, research task, and input version. Quarantine stale or duplicate deliveries without advancing state or charging an unrelated current worker's repair allowance.

Serialize Controller transitions and check the expected revision. Identify the authoritative checkpoint and reconcile incomplete trace and artifact writes after a crash.

Track the source-data versions used by each analysis task. Record the dependencies between source inputs and relevant analytical outputs so the Controller can determine which work is affected when new information arrives.

Bound iterations, per-task waits, and total elapsed time. State explicitly whether a limit is checked at Controller transitions or preempts a process.

The reference policy requires two clean full reviews of the same frozen research candidate and evidence. A repair followed by two clean reviews needs at least three rounds and sufficient time. Further repairs may require more. Exhaustion is not completion.

## Research analysis and outputs

The integrated research report should cover:

- Company overview and business model.
- Industry environment and competitive position.
- Historical financial performance and financial quality.
- Valuation analysis, where appropriate.
- Key business, financial, and operational risks.
- Integrated research conclusions and supporting evidence.

All material financial figures and factual claims must be traceable to specific source documents or reproducible calculations. Record source references, reporting periods, units, currencies, and relevant assumptions.

Clearly distinguish:
- Reported facts from company filings or other sources.
- Analyst assumptions.
- Derived calculations.
- Forecasts and model-generated estimates.

### Financial analysis

Financial calculations must be reproducible. Use consistent accounting definitions, reporting periods, currencies, and units. Identify differences in accounting treatment or data definitions when comparing companies or periods.

The Financial Analyst should calculate and interpret relevant financial ratios and explain material changes in the company's financial performance. Do not infer unavailable figures or silently substitute estimates for reported data.

### Valuation

The Valuation Analyst must select methods appropriate to the company's business model and available information. Do not force a DCF valuation when the method is unsuitable or key inputs cannot be reasonably supported.

Explicitly document all key valuation assumptions, including their values, calculation methods, sources, and rationale. Relevant assumptions may include WACC, terminal growth rate, revenue growth, and operating margins.

Provide sensitivity analysis showing how changes in key assumptions affect the valuation output. For example, show the effect of changing WACC or terminal growth by one percentage point where appropriate.

Clearly distinguish sourced inputs, analyst assumptions, and model-generated estimates. Do not fabricate missing inputs or present unsupported assumptions as established facts.

### Independent review

The Critic must independently verify important calculations and analytical claims against the underlying evidence. When material issues are identified, the relevant Analyst must correct the work and submit it for review again. The Critic must verify that required findings have been resolved.

The reference policy requires two clean full reviews of the same frozen candidate and evidence before delivery. A clean review must not contain unresolved findings that block delivery.

## Pause, recovery, and updates

Support a resumable pause at a safe boundary, distinct from terminal user cancellation.

After an unexpected process exit, use the last durable record; do not assume a final save ran. Reconcile actual artifacts, current worker status, and recorded versions before resuming. Reuse verified work and continue pending work. A terminal run returns its recorded outcome.

A project-level timer or new-information watcher must explicitly invoke the runner; a plugin does not wake itself. Identify triggers and input snapshots.

New information after completion can create a linked update case with affected work invalidated. For company research, triggers may include a new quarterly or annual filing, a material company announcement, or new user-provided research evidence.

The Controller must identify which research tasks depend on the changed inputs and invalidate affected work. For example, a new quarterly filing may invalidate financial analysis based on older financial statements and valuation outputs that depend on that analysis. Unrelated work may remain valid if its underlying evidence has not changed.

Re-execute affected work and required reviews before using updated outputs in the final report. Preserve the original research inputs and completed research outputs, and maintain the relationship between the original run and its linked update case. Make updated results distinguishable from previous results.

Duplicate triggers must not create duplicate work. No company-wide intake, prioritization, or scheduling service is required here.

## Verified delivery

Completion requires reproducible financial calculations, executed required checks, and evidence-linked reviews resolving the findings required for delivery.

The final manifest links the exact research inputs and configuration, relevant analytical outputs, financial calculations, valuation assumptions and sensitivity evidence where applicable, review findings, and final report.

Validate that package before marking delivery complete.

Keep workflow status separate from the financial conclusion. A negative, neutral, or inconclusive research conclusion can be successful if the evidence and required reviews are complete. An incomplete workflow, unsupported conclusion, or unresolved material finding cannot be marked as verified delivery.

Do not include unrelated materials or unsupported analysis in the claimed research output.

## Evo

Run `/zxy:evo` from `~/.kimi-code`. Accept explicitly identified evidence from research projects such as `~/ZXY-Research/researchdemo`, and user corrections and observations. Retain project, run, version, state, and artifact identities with each signal. Do not infer that the current working directory is the research project.

One round captures evidence, diagnoses a reusable system weakness, and proposes a bounded change. Evaluate and independently review the change, then adopt and version the exact tested candidate or retain the current version with a reason.

Keep monitoring later runs and user feedback; verify rollback when warranted. Targets may include instructions, procedures, tools, code, Agent roles, and coordination.

Create evaluation cases from confirmed issues and requirements. Compare the baseline and candidate under matched conditions using development, reserved, and regression cases. Record all relevant attempts and conditions. Unit tests alone do not establish improved model behavior. Never fabricate comparison results or tune repeatedly on reserved cases until a pass appears.

Each new research run resolves the active release once and records an immutable package identity covering code, role profiles, and dispatch instructions. Recovery loads that version or blocks until migration is explicitly validated. Adoption changes the default for new runs. Retain a prior release and evaluation evidence; a Git tag or active pointer alone does not implement version binding.

## Required checks and build sequence

Before implementation, propose a file layout, exact contracts, test cases, and build sequence. Ask about material ambiguities one at a time. Save the approved plan in `task.md` and build it in reviewed increments.

Demonstrate meaningful tests for:

- Financial calculation accuracy and numerical invariants.
- Source references, reporting periods, units, and data consistency.
- Valuation assumptions and sensitivity calculations.
- Independent Critic recalculation of financial ratios.
- Prerequisite and final manifest gates.
- Time and round limits.
- Pause and recovery.
- Stale and duplicate report handling.
- Concurrent transition attempts and interrupted writes.
- Input and package version mismatch.
- New information creating a linked update case.
- Affected work invalidation, reuse of unaffected work, and duplicate update-trigger handling.
- Required review gates and resolution of findings.
- Evo evidence capture, evaluated adoption or retention, behavior of old and new runs, and rollback.

For update tests, use a new quarterly filing and previously generated financial analysis and valuation outputs. Verify that affected outputs are invalidated and cannot be used as current results without revalidation, while unrelated work remains reusable when its evidence is unchanged.

Prepare evaluation cases covering representative company research behaviors, including source conflicts, missing financial data, unsupported valuation assumptions, incorrect financial calculations, Critic findings, and new filings that trigger updates.

Copy the required frozen fixtures into the plugin's test resources and preserve the data manifest and hashes. Use deterministic fixtures for Controller and calculation checks and clearly distinguish them from actual model and team runs.

Unit tests and deterministic fixtures do not establish that real Agent delegation or model behavior works. Record actual test results and do not claim that a feature works solely because its instructions or test cases exist.

Install the tested package, reload Kimi, and confirm the installed identity. Then create the separate `researchdemo` project and inspect real nested dispatch and an actual research artifact. Keep live, recorded-reference, and pending outcomes labeled.

No reference installation or scripted report counts as student-built source or real model delegation. Report remaining failures directly.