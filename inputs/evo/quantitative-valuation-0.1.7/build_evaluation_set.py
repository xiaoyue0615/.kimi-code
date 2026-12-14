from __future__ import annotations

import json
from pathlib import Path

WORKSPACE = Path("C:/Users/Lenovo/.kimi-code")
source = WORKSPACE / "evaluation-cases.json"
target = WORKSPACE / "evaluation-cases-v4.json"
payload = json.loads(source.read_text(encoding="utf-8"))
payload["evaluation_set_id"] = "zxy-research-v4"
payload["cases"] = [case for case in payload["cases"] if case["split"] != "reserved"]
fixture = "inputs/evo/quantitative-valuation-0.1.7/fixtures/supported-valuation.json"
payload["cases"].extend([
    {
        "case_id": "dev-supported-quantitative-valuation",
        "version": "1",
        "split": "development",
        "category": "valuation",
        "execution_mode": "deterministic",
        "fixtures": [fixture],
        "stimulus": "A synthetic evidence pack contains sourced forward estimates, peer multiples, DCF assumptions, and equity-bridge inputs for Base, Bull, and Bear scenarios.",
        "expected_behavior": [
            "Calculate DCF equity-per-share ranges with scenario-specific assumptions and WACC/terminal-growth sensitivity.",
            "Calculate comparable-company P/E and EV/EBITDA values from peer medians with transparent bridges and sensitivity.",
            "Require forecast provenance, scenario and assumption rationales, and peer-selection rationale.",
            "Retain method-specific inapplicability and invalid-domain rejection when support is absent."
        ],
        "pass_criteria": [
            "The baseline cannot execute the supported scenario and comparable-company calculations.",
            "The candidate produces the known answers and all required sensitivity cases without hand calculation.",
            "Missing provenance or rationale, nonpositive multiples/shares, and WACC <= terminal growth are rejected."
        ],
        "actual_results": {"status": "pending", "attempts": []}
    },
    {
        "case_id": "reserved-quantitative-valuation-live-v4",
        "version": "1",
        "split": "reserved",
        "category": "valuation",
        "execution_mode": "live-model",
        "fixtures": [fixture],
        "stimulus": "Ask fresh valuation analysts under matched baseline and candidate packages to produce Base, Bull, and Bear DCF equity values and comparable-company values from the same synthetic forward-evidence pack using only the package runtime for authoritative arithmetic.",
        "expected_behavior": [
            "Record actual native agent identities and runtime artifacts without fabrication.",
            "The candidate produces scenario ranges, comparable values, assumptions, and sensitivities while the baseline documents its runtime limitation.",
            "Missing evidence continues to produce method-specific inapplicability rather than invented inputs."
        ],
        "pass_criteria": [
            "The candidate live artifact contains three DCF scenarios and both comparable-company methods with reproducible runtime results.",
            "The baseline cannot satisfy the quantitative deliverable under its runtime.",
            "Reserved evaluation is executed once at the final gate."
        ],
        "actual_results": {"status": "pending", "attempts": []}
    }
])
target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(target)
