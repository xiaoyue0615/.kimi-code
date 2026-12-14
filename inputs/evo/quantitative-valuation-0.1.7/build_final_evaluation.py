from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/Lenovo/.kimi-code/inputs/evo/quantitative-valuation-0.1.7")
DEVELOPMENT = json.loads((ROOT / "evaluation-development.json").read_text(encoding="utf-8"))
CASE_ID = "reserved-quantitative-valuation-live-v4"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def artifact(path, identity):
    return {"artifact_id": identity, "path": str(path), "sha256": sha(path)}

attempts = list(DEVELOPMENT["attempts"])
for side in ("baseline", "candidate"):
    execution_path = ROOT / "live" / f"{CASE_ID}-{side}-execution.json"
    execution = json.loads(execution_path.read_text(encoding="utf-8"))
    paths = [Path(execution["artifact_path"]), execution_path]
    paths.extend(Path(path) for path in execution.get("evidence_paths", []))
    attempts.append({
        "attempt_id": f"live-v4-{CASE_ID}-{side}",
        "case_id": CASE_ID,
        "side": side,
        "package_id": execution["package_id"],
        "status": execution["status"],
        "evidence_label": "live",
        "conditions": DEVELOPMENT["attempts"][0]["conditions"],
        "checks": execution["checks"],
        "artifacts": [artifact(path, f"{CASE_ID}-{side}-evidence-{index}") for index, path in enumerate(paths, 1)],
        "started_at": execution["started_at"],
        "completed_at": execution["completed_at"],
        "execution_mode": "live-model",
    })

payload = {
    "schema_version": "zxy.evo-evaluation/v1",
    "signal_id": DEVELOPMENT["signal_id"],
    "candidate_package_id": DEVELOPMENT["candidate_package_id"],
    "baseline_package_id": DEVELOPMENT["baseline_package_id"],
    "gate": "final",
    "evaluation_set_id": "zxy-research-v4",
    "attempts": attempts,
}
target = ROOT / "evaluation-final.json"
target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"attempt_count": len(attempts), "evaluation_request": str(target), "sha256": sha(target)}, indent=2))
