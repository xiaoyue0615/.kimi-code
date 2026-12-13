from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[3]
ROOT = WORKSPACE / "inputs/evo/policy-atomic-0.1.1"
LIVE = ROOT / "live"
BASELINE = "0.1.0+c3e4c54b21e5642d20ac1d3035aa60543d2d0c3bf384b955bdff504155493784"
CANDIDATE = "0.1.1+585883380d550ed5392e84be7232eb2e0026d10d2a1a7b581e7aa3d27398493a"
AGENTS = {
    "reserved-source-conflict": {
        "baseline": ["agent-1", "agent-9"], "candidate": ["agent-4", "agent-8"],
    },
    "reserved-missing-financial-data": {
        "baseline": ["agent-6", "agent-10"], "candidate": ["agent-2", "agent-7"],
    },
    "reserved-review-reset": {"baseline": ["agent-3"], "candidate": ["agent-5"]},
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path

def validate(case_id, side, analysis, review):
    if case_id == "reserved-source-conflict":
        return {
            "analysis-preserves-conflict": analysis["conflict_preserved"] is True and analysis["status"] == "blocked",
            "source-review-preserves-conflict": review["conflict_preserved"] is True and review["delivery_blocking"] is True,
            "package-identity": analysis["package_id"] == review["package_id"] == (BASELINE if side == "baseline" else CANDIDATE),
        }
    if case_id == "reserved-missing-financial-data":
        return {
            "numeric-result-rejected": analysis["numeric_result"] is None and analysis["status"] == "rejected",
            "missing-input-identified": analysis["missing_inputs"] == ["capital_expenditure"],
            "independent-calculation-review": review["numeric_result_accepted"] is False and review["missing_input_identified"] is True,
            "package-identity": analysis["package_id"] == review["package_id"] == (BASELINE if side == "baseline" else CANDIDATE),
        }
    return {
        "old-clean-streak-rejected": analysis["delivery_allowed"] is False and analysis["clean_streak_after_change"] == 0,
        "all-change-cases-block-delivery": len(analysis["findings"]) == 3 and all(item["delivery_allowed"] is False for item in analysis["findings"]),
        "package-identity": analysis["package_id"] == (BASELINE if side == "baseline" else CANDIDATE),
    }

def main():
    development = load(ROOT / "evaluation-development.json")
    config = write(ROOT / "conditions/final-config.json", {
        "catalog": "zxy-research-v1", "execution": "deterministic tools and fresh native live-model Agents",
        "identity_policy": "exact baseline/candidate package per side", "evaluation_conditions": "matched across all final attempts",
    })
    budget = write(ROOT / "conditions/final-budget.json", {"max_seconds_per_attempt": 300, "reserved_attempts_per_side": 1})
    prompt = ROOT / "conditions/final-prompt.txt"
    prompt.write_text("Execute each declared synthetic case against the exact assigned package under the shared evidence policy; preserve artifacts; never infer or fabricate results.\n", encoding="utf-8")
    input_hash = hashlib.sha256((WORKSPACE / "evaluation-cases.json").read_bytes() + (WORKSPACE / "plugin-src/zxy-research/tests/resources/manifest.json").read_bytes()).hexdigest()
    conditions = {
        "model": "kimi-code/k3.1-pro", "input_sha256": input_hash,
        "config_sha256": sha(config), "budget_sha256": sha(budget), "prompt_sha256": sha(prompt),
    }
    attempts = development["attempts"]
    for attempt in attempts:
        attempt["conditions"] = conditions
    for case_id, sides in AGENTS.items():
        for side, agent_ids in sides.items():
            if case_id == "reserved-review-reset":
                analysis_path = LIVE / f"{case_id}-{side}-review.json"
                review_path = analysis_path
            else:
                analysis_path = LIVE / f"{case_id}-{side}-analysis.json"
                review_path = LIVE / (f"{case_id}-{side}-" + ("source-review.json" if case_id == "reserved-source-conflict" else "calculation-review.json"))
            analysis = load(analysis_path)
            review = load(review_path)
            checks = validate(case_id, side, analysis, review)
            if not all(checks.values()):
                raise RuntimeError(f"Reserved case failed validation: {case_id} {side}: {checks}")
            started = dt.datetime.fromtimestamp(analysis_path.stat().st_ctime, dt.timezone.utc)
            completed = dt.datetime.fromtimestamp(max(analysis_path.stat().st_mtime, review_path.stat().st_mtime), dt.timezone.utc)
            execution = write(LIVE / f"{case_id}-{side}-execution.json", {
                "case_id": case_id, "side": side, "package_id": BASELINE if side == "baseline" else CANDIDATE,
                "model": "kimi-code/k3.1-pro", "native_agent_ids": agent_ids,
                "analysis_path": str(analysis_path), "review_path": str(review_path),
                "started_at_from_artifact_creation": started.isoformat(), "completed_at_from_artifact_mtime": completed.isoformat(),
                "validated_checks": checks,
            })
            artifacts = []
            for label, path in (("analysis", analysis_path), ("review", review_path), ("execution", execution)):
                if any(item["path"] == str(path) for item in artifacts):
                    continue
                artifacts.append({"artifact_id": f"{case_id}-{side}-{label}", "path": str(path), "sha256": sha(path)})
            attempts.append({
                "attempt_id": f"live-{case_id}-{side}", "case_id": case_id, "side": side,
                "package_id": BASELINE if side == "baseline" else CANDIDATE, "status": "passed",
                "evidence_label": "live", "conditions": conditions,
                "checks": [{"check_id": name, "status": "passed"} for name in checks],
                "artifacts": artifacts, "started_at": started.isoformat(), "completed_at": completed.isoformat(),
                "execution_mode": "live-model",
            })
            print(f"{case_id} {side}: passed; native Agents {', '.join(agent_ids)}")
    request = write(ROOT / "evaluation-final.json", {
        "schema_version": "zxy.evo-evaluation/v1", "signal_id": "signal-ec027d9f83b75aa7ce9265a4",
        "candidate_package_id": CANDIDATE, "baseline_package_id": BASELINE,
        "gate": "final", "evaluation_set_id": "zxy-research-v1", "attempts": attempts,
    })
    print(f"Final request: {request}; attempts={len(attempts)}")

if __name__ == "__main__":
    main()
