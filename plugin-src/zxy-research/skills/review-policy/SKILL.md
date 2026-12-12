---
name: review-policy
description: Apply ZXY independent review, repair, clean-streak, and approval gates
---

Every review round uses a newly dispatched `critic-lead`; never resume or reuse a previous Critic context. That lead dispatches `source-critic`, `calculation-critic`, `valuation-critic`, and `analytical-critic` over the identical frozen `candidate_sha256` and `evidence_snapshot_id`. All four reports are mandatory.

Findings identify the issue, evidence references, severity, delivery-blocking status, and required correction. Critical and major findings block delivery. Minor findings require a resolution or an explicit `accepted_minor` disposition. Critics do not repair their own candidate.

The Calculation Critic independently uses the runtime `recalculate` operation with raw source figures and at least three distinct, relevant ratio specifications. Formula, period, accounting definition, units, source figures, and analyst-result mismatches must be checked. Fewer than three recalculations cannot produce a clean full review.

Blocking findings are routed to the responsible analyst role. A repair creates a new attempt and candidate; it does not edit the old artifact. The same specialist Critic role verifies each prior finding against its committed resolution in a later round. Any repair or candidate/evidence change resets the consecutive clean-review streak but not the completed-round count or another task's repair usage.

Delivery requires two consecutive clean full reviews of the same frozen candidate and evidence. Under default budgets, the minimum repair path is findings in round 1, one repair, then clean rounds 2 and 3. Exhausted review, repair, task, or elapsed budgets produce `EXHAUSTED`, never verified delivery.

After the clean-review gate, construct the complete final manifest from committed state and run `verify-package`. Obtain separate explicit human approval and record the supplied identity through `approve`. Package verification alone is not approval, and an inconclusive or negative financial conclusion can still have a verified workflow.
