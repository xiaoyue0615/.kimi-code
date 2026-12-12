---
name: evo
description: Guard explicit ZXY Research evolution evidence and independent review
---

This Step 6 command defines the Evo interface; it does not implement evaluation, adoption, retention, rollback, or model improvement. Do not claim those operations ran.

Require `/zxy:evo <evidence-manifest-path> [user correction or observation]`. Run only when the actual working directory is the development workspace `$HOME/.kimi-code`; otherwise reject and ask the user to change directory. Never infer a research project from the current directory.

Require the evidence manifest path explicitly and verify that it exists. Read only the supplied evidence and referenced paths. The evidence must identify the project, run, case, package, state, and artifacts with hashes, plus source kind, timestamp, and observation/correction. Missing identities or hashes are a validation failure, not an implicit signal.

When evidence is complete, a fresh `evo-reviewer` may independently inspect the exact candidate diff, matched baseline/candidate records, split usage, and release hash. Give it only explicit paths. It is read-only and has no adoption authority.

Until the Step 7 runtime exists, return `blocked` with the validated evidence path and state that evaluation/adoption is not implemented. Do not write release pointers, install a candidate, edit project research state, or create evaluation results. Deterministic tests and review comments are not proof of improved model behavior; unexecuted comparisons remain `pending`.
