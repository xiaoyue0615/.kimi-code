# QT: a long-running research plugin

Build a Kimi Code plugin named `qt`. Work from `~/.kimi-code`; put the package
in `plugin-src/qt/`. The goal is an AI-native quant research company. This
classroom implementation packages its reusable workflows in a coding-agent
plugin. Research runs belong to separate project workspaces such as `qtdemo`.

Inputs prepared in the development workspace: `evaluation-cases.json` contains
public behavioral templates; `classroom-inputs/qtdemo/` contains the project
brief, configuration, and synthetic data. Copy the required frozen fixture into
the plugin's test resources and preserve the data manifest and hash.

## Deliverable and scope

Provide `kimi.plugin.json`, two public commands (`/qt:start`, `/qt:evo`), skills,
agent profiles, Python runtime and tools, tests, and a short README. Use the current
Kimi plugin format and verify the actual host tools before claiming they work.
Use Python for executable calculations, checks, and state transitions; use
Markdown and configuration for instructions and role contracts.

The bundled example evaluates monthly momentum using the supplied synthetic
bars and configuration. It produces strategy code or an executable code
reference, a reproducible backtest, executed robustness checks, and a reviewed
report. It does not place orders. A negative strategy result can be successful
research if the evidence and required reviews are complete.

## Team and control

The main Orchestrator coordinates eligible work. Controller code owns the
authoritative project state and advances it after validation. The Generator lead delegates to data, features, and
backtest specialists, then integrates their artifacts. A fresh Critic lead
delegates point-in-time, robustness, and execution reviews. Critics receive the
same frozen candidate and evidence and return structured findings. Distinct
contexts do not guarantee independent errors or filesystem isolation.

Use native custom Agent delegation for these nested teams. Validate real
parent/child task identities and returned artifacts. Every required specialist
must return; missing reports block advancement. Native AgentSwarm is batch
dispatch and does not itself implement shared task claiming. The shared-board
alternative discussed in class is not a required second live implementation.

## Project execution

`/qt:start` operates in the current research project. A fresh run records the
mandate, input and configuration versions, required checks, budgets, and package
identity. Preserved work is validated before resuming. Both enter the same loop:
read state, select eligible work, dispatch, collect, validate, and commit.

Use explicit states, events, guards, and transitions. Record role, round,
request and attempt identities, current state revision, artifacts, open findings,
pending work, and budget consumption. Workers write separate outputs; the
controller validates them. Store raw local run state under `.qt/`, ignored by
Git. Preserve original inputs.

Validate every report against the active request, candidate, and input version.
Quarantine stale or duplicate delivery without advancing state or charging the
unrelated current worker's repair allowance. Serialize controller transitions
and check the expected revision. Identify the authoritative checkpoint and
reconcile incomplete trace and artifact writes after a crash.

Bound iterations, per-task waits, and total elapsed time. State explicitly
whether a limit is checked at controller transitions or preempts a process.
The reference policy requires two clean full reviews of the same candidate;
one repair followed by two clean reviews needs at least three rounds and
sufficient time. Further repairs may require more. Exhaustion is not completion.

## Pause, recovery, and updates

Support a resumable pause at a safe boundary, distinct from terminal user
cancellation. After an unexpected process exit, use the last durable record;
do not assume a final save ran. Reconcile actual artifacts, current worker
status, and recorded versions before resuming. Reuse verified work and continue
pending work. A terminal run returns its recorded outcome.

A project-level timer or new-information watcher must explicitly invoke the
runner; a plugin does not wake itself. Identify triggers and input snapshots.
New information after completion can create a linked update case with affected
work invalidated. Duplicate triggers must not create duplicate work. No
company-wide intake, prioritization, or scheduling service is required here.

## Verified delivery

Completion requires reproducible calculations, executed required
robustness checks, and evidence-linked review resolving the findings required
for delivery. The final manifest links the exact candidate and configuration,
strategy code, numerical outputs, robustness evidence, and reviewed report.
Validate that package before marking delivery complete. Keep workflow status
separate from the financial conclusion. Do not append an unrelated sizing or
trade-sheet fixture to the claimed research output.

## Evo

Run `/qt:evo` from `~/.kimi-code`. Accept explicitly identified evidence from
research projects such as `~/aic/qtdemo`, and user corrections and observations.
Retain project, run, version, state, and artifact identities with each signal.
Do not infer that the current working directory is the research project.

One round captures evidence, diagnoses a reusable system weakness, and proposes
a bounded change. Evaluate and independently review the change, then adopt and
version the exact tested candidate or retain the current version with a reason.
Keep monitoring later runs and user feedback; verify rollback when warranted.
Targets may include instructions, procedures, tools and code, and coordination.

Create evaluation cases from confirmed issues and requirements. Compare the
baseline and candidate under matched conditions using development, reserved,
and regression cases. Record all relevant attempts and conditions. Unit tests
alone do not establish improved model behavior. Never fabricate comparison
results or tune repeatedly on reserved cases until a pass appears.

Each new run resolves the active release once and records an immutable package
identity covering code, role profiles, and dispatch instructions. Recovery
loads that version or blocks until migration is explicitly validated. Adoption
changes the default for new runs. Retain a prior release and evaluation evidence;
a Git tag or active pointer alone does not implement version binding.

## Required checks and build sequence

Before implementation, propose a file layout, exact contracts, test cases, and
build sequence. Ask about material ambiguities one at a time. Save the approved
plan in `task.md` and build it in reviewed increments.

Demonstrate meaningful tests for numerical invariants, prerequisite and manifest
gates, time and round limits, pause/recovery, stale and duplicate reports,
concurrent transition attempts, interrupted writes, and version mismatch.
Test Evo capture, evaluated adoption or retention, behavior of old and new runs, and rollback.
Use deterministic fixtures for controller checks and clearly distinguish them
from actual model and team runs.

Install the tested package, reload Kimi, and confirm the installed identity.
Then create the separate `qtdemo` project and inspect real nested dispatch and
an actual artifact. Keep live, recorded-reference, and pending outcomes labeled.
No reference installation or scripted report counts as student-built source or
real model delegation. Report remaining failures directly.
