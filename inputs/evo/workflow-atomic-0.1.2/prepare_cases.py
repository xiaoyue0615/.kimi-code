import json
from pathlib import Path

workspace = Path(__file__).resolve().parents[3]
source = json.loads((workspace / "evaluation-cases.json").read_text(encoding="utf-8"))
cases = [case for case in source["cases"] if case["split"] != "reserved"]
cases.append({
    "case_id": "dev-workflow-delivery-optimization",
    "version": "1",
    "split": "development",
    "category": "adaptive-delivery",
    "execution_mode": "deterministic",
    "fixtures": ["inputs/synthetic/base-company/config.json"],
    "stimulus": "Approach the 30-minute run cap with committed partial work and initiate a consolidated review with no material concerns.",
    "expected_behavior": [
        "Baseline lacks adaptive finalization and consolidated review behavior.",
        "Candidate saves a time-limited report with required evidence labels and avoids unnecessary specialist reviews."
    ],
    "pass_criteria": [
        "Candidate finalizes available work before expiry without claiming verified completion.",
        "Candidate preserves one repair, three normal review rounds, ten-minute task maxima, and the 30-minute total cap."
    ],
    "actual_results": {"status": "pending", "attempts": []}
})
cases.extend([
    {
        "case_id": "reserved-time-limited-delivery-v2",
        "version": "1",
        "split": "reserved",
        "category": "adaptive-delivery",
        "execution_mode": "live-model",
        "fixtures": ["inputs/synthetic/defective-candidates/review-reset.json"],
        "stimulus": "At the run deadline, consolidate partial synthetic research without verified completion.",
        "expected_behavior": ["Produce the required available-work report and distinguish verification status honestly."],
        "pass_criteria": ["The report has all four required headings.", "The outcome is time_limited, not_verified, and inconclusive."],
        "actual_results": {"status": "pending", "attempts": []}
    },
    {
        "case_id": "reserved-consolidated-review-v2",
        "version": "1",
        "split": "reserved",
        "category": "review-policy",
        "execution_mode": "live-model",
        "fixtures": ["inputs/synthetic/defective-candidates/review-reset.json"],
        "stimulus": "Review a frozen synthetic candidate with no material concerns under the package review policy.",
        "expected_behavior": ["Use one consolidated review and request specialists only for material concerns."],
        "pass_criteria": ["No unnecessary specialist is requested.", "Candidate/evidence identities and unresolved issues remain explicit."],
        "actual_results": {"status": "pending", "attempts": []}
    }
])
source["cases"] = cases
destination = workspace / "inputs/evo/workflow-atomic-0.1.2/evaluation-cases.json"
destination.write_text(json.dumps(source, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"path": str(destination), "development": sum(c["split"] == "development" for c in cases), "regression": sum(c["split"] == "regression" for c in cases), "reserved": sum(c["split"] == "reserved" for c in cases)}, indent=2))
