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

Focus Business work on segments, competitive advantages, growth drivers, and major risks. Focus Financial work on key growth, profitability, cash-flow, liquidity/leverage, and return indicators. Reuse committed sources across roles.

Use comparable-company valuation by default when reliable peer, market, multiple, and available consensus evidence supports it. Use DCF only when necessary and adequately supported. Under a shorter dispatch deadline, retain essential evidence and the primary analysis while explicitly omitting optional corroboration, ratios, industry detail, or sensitivity analysis.

## Calculations and valuation

Use the plugin runtime for every authoritative calculation:

```bash
python "${KIMI_SKILL_DIR}/../../runtime/cli.py" calculate --request <request.json>
python "${KIMI_SKILL_DIR}/../../runtime/cli.py" recalculate --request <request.json>
```

When this Skill is loaded by another Skill, resolve the runtime from that Skill's own `${KIMI_SKILL_DIR}`; otherwise use the plugin path supplied by the Research lead. Calculation requests and artifacts use decimal strings and versioned formula definitions. Financial analysis requires at least three relevant source-bound calculations. Do not calculate by copying an analyst's claimed result.

Record why each valuation method is applicable and distinguish sourced inputs from analyst assumptions. DCF requires `WACC > terminal growth`; use documented plus/minus one-percentage-point sensitivity shocks where appropriate. If support is absent, record `valuation_inapplicability` with its reason and missing inputs rather than inventing a price, discount rate, forecast, or target.

The narrative follows the brief's approved sections. Keep authored prose separate from generated tables and figures. Agent handoffs contain four concise sections—completed tasks, key findings, supporting evidence, and unresolved issues—plus mandatory identities and hashes. Time-limited reports separately label verified findings, estimates, unresolved issues, and omitted analyses. Workflow verification is independent of whether the financial conclusion is positive, neutral, negative, or inconclusive.
