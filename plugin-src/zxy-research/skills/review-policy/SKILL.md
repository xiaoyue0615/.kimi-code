---
name: review-policy
description: Apply ZXY independent review, repair, clean-streak, adaptive finalization, and approval gates
---

Every normal review round uses a newly dispatched `critic-lead`; never resume or reuse a previous Critic context. The lead first commits one consolidated review over the identical frozen `candidate_sha256` and `evidence_snapshot_id`. It records evidence-bound material concerns and requests only the necessary `source-critic`, `calculation-critic`, `valuation-critic`, or `analytical-critic`. Specialists are optional when no material concern requires them. Within the same round, the lead coordinates only requested specialists and any required prior-finding verifications.

Findings identify the issue, evidence references, severity, delivery-blocking status, and required correction. Critical and major findings block verified delivery. Minor findings require a resolution or an explicit `accepted_minor` disposition. Critics do not repair their own candidate. A targeted specialist owns its formal findings and verifies their later resolutions.

When triggered, the Calculation Critic independently uses runtime `recalculate` with raw source figures and at least three distinct, relevant ratio specifications. Formula, period, accounting definition, units, source figures, and analyst-result mismatches must be checked. Fewer than three recalculations cannot produce a clean calculation review.

Blocking findings are routed to the responsible analyst role. A repair creates a new attempt and candidate; it does not edit the old artifact. Any repair or candidate/evidence change resets the consecutive clean-review streak but not the completed-round count or another task's repair usage. At most one repair per task and three normal review rounds are allowed.

Verified delivery requires two consecutive clean consolidated rounds of the same frozen candidate and evidence, including every triggered specialist report. Under default budgets, the minimum verified repair path is findings in round 1, one repair, then clean rounds 2 and 3.

When remaining time is insufficient for another full review sequence, use the available consolidated review as the streamlined final review and finalize a `time_limited`, `not_verified` report before the run deadline. Do not require a second clean round for this delivery mode. Identify completed and omitted reviews, unresolved findings, estimates, and omitted analyses. Streamlined review, budget exhaustion, missing identities, and missing evidence never count as verified delivery.

After the normal clean-review gate, construct the complete final manifest from committed state and run `verify-package`. Obtain separate explicit human approval and record the supplied identity through `approve`. Package verification alone is not approval. A time-limited finalization uses the Controller's separate `finalize` operation and does not bypass these verified-delivery requirements.
