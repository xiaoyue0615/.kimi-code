---
name: research-methods
description: Apply ZXY source, analysis, calculation, valuation, and integration methods
---

Use the frozen brief, configuration, and input snapshot as the research boundary. Do not add later information or silently replace missing evidence.

## Analytical sequence

1. Data Researcher commits the source inventory, exact locators, normalized figures, conflicts, and gaps.
2. Business and Financial Analysts use the committed Data artifact. Their work may be informed by the same sources but must return separate artifacts.
3. Valuation Analyst starts only after Business and Financial artifacts commit. Select a supportable method or document inapplicability.
4. Research lead integrates only committed artifact identities and calculations into a candidate and narrative report.

Preserve units, currencies, scales, accounting definitions, and exact reporting periods. Separate reported facts, assumptions, derived values, forecasts, estimates, and judgments. Conflicts and missing data stay explicit.

## Scope and source discipline

Default to the latest three complete fiscal years plus the latest available quarter within the frozen cutoff. Extend to five years only when required by the brief or a material trend/gap, with the reason recorded. Prioritize official sources, deduplicate document identities and hashes, and stop source collection when the core register is complete.

Treat forward valuation evidence as core: collect management guidance and call transcripts, analyst consensus and named estimates with as-of dates/horizons/definitions and dispersion when available, forward financial estimates, and a justified peer set with consistently dated prices, enterprise-value bridge inputs, forward denominators, and observed multiples. Record precise gaps after searching; never relabel historical extrapolation as guidance or consensus.

Focus Business work on segments, competitive advantages, growth drivers, and major risks. Focus Financial work on key growth, profitability, cash-flow, liquidity/leverage, and return indicators. Reuse committed sources across roles.

Assess comparable-company valuation and DCF against that forward evidence. When supported, calculate Base, Bull, and Bear equity-value ranges with explicit scenario assumptions and sensitivity analysis; when unsupported, document method-specific inapplicability without abandoning another supportable method. Under a shorter dispatch deadline, retain essential forward evidence, the primary valuation, and scenario analysis while explicitly omitting optional corroboration, ratios, or industry detail.

## Calculations and valuation

Use the plugin runtime for every authoritative calculation:

```bash
python "${KIMI_SKILL_DIR}/../../runtime/cli.py" calculate --request <request.json>
python "${KIMI_SKILL_DIR}/../../runtime/cli.py" recalculate --request <request.json>
```

When this Skill is loaded by another Skill, resolve the runtime from that Skill's own `${KIMI_SKILL_DIR}`; otherwise use the plugin path supplied by the Research lead. Calculation requests and artifacts use decimal strings and versioned formula definitions. Financial analysis requires at least three relevant source-bound calculations. Do not calculate by copying an analyst's claimed result.

Record why each valuation method is applicable and distinguish sourced inputs from analyst assumptions. Use separate runtime calculations for each Base/Bull/Bear scenario: `dcf_equity_per_share`, `comparable_company_pe`, and `comparable_company_ev_ebitda` as applicable. External forecasts require raw source figures; internal assumptions and estimates require input-specific rationales. Comparable methods require peer-selection rationale and at least three positive peer multiples; equity bridges require consistently identified cash/investments, debt, other claims, and diluted shares.

DCF requires `WACC > terminal growth`; retain the runtime's plus/minus one-percentage-point WACC and terminal-growth sensitivities. Comparable valuations retain plus/minus ten-percent subject-metric and peer-multiple sensitivities. Re-execute every scenario and sensitivity during independent valuation review, and check forecast reliability, peer consistency, bridges, calculation accuracy, and conclusion consistency. If support is absent, record method-specific `valuation_inapplicability` with reasons and missing inputs rather than inventing a price, discount rate, forecast, or target.

The narrative follows the brief's approved sections. Keep authored prose separate from generated tables and figures. Agent handoffs contain four concise sections—completed tasks, key findings, supporting evidence, and unresolved issues—plus mandatory identities and hashes. Time-limited reports separately label verified findings, estimates, unresolved issues, and omitted analyses. Workflow verification is independent of whether the financial conclusion is positive, neutral, negative, or inconclusive.
