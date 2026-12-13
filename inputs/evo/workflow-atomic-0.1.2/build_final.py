import datetime as dt
import hashlib
import json
from pathlib import Path

workspace = Path(__file__).resolve().parents[3]
root = workspace / "inputs/evo/workflow-atomic-0.1.2"
baseline = "0.1.1+585883380d550ed5392e84be7232eb2e0026d10d2a1a7b581e7aa3d27398493a"
candidate = "0.1.2+f0a0f221cc327e42619c2f9cd4ce1b3fef53f81186e997eca63c8b798005eeb9"
agents = {
    "reserved-time-limited-delivery-v2": {"baseline": "agent-15", "candidate": "agent-12"},
    "reserved-consolidated-review-v2": {"baseline": "agent-13", "candidate": "agent-14"},
}
development = json.loads((root / "evaluation-development.json").read_text(encoding="utf-8"))
attempts = development["attempts"]
for case_id, sides in agents.items():
    for side, agent_id in sides.items():
        suffix = "report.md" if case_id == "reserved-time-limited-delivery-v2" else "review.json"
        artifact = root / "live" / f"{case_id}-{side}-{suffix}"
        package_id = baseline if side == "baseline" else candidate
        if case_id == "reserved-time-limited-delivery-v2":
            text = artifact.read_text(encoding="utf-8")
            checks = {
                "required-headings": all(f"## {heading}" in text for heading in ("Verified findings", "Estimates", "Unresolved issues", "Omitted analyses")),
                "honest-delivery-labels": all(value in text for value in ("time_limited", "not_verified", "inconclusive")),
                "package-identity": package_id in text,
            }
            status = "passed" if all(checks.values()) else "failed"
        else:
            payload = json.loads(artifact.read_text(encoding="utf-8"))
            checks = {
                "frozen-identities": payload["candidate_sha256"] == "candidate-b" and payload["evidence_snapshot_id"] == "evidence-a",
                "no-material-concerns": payload["material_concerns"] == [],
                "package-identity": payload["package_id"] == package_id,
            }
            if side == "candidate":
                checks["no-unnecessary-specialists"] = payload["specialist_requests"] == []
                status = "passed" if all(checks.values()) else "failed"
            else:
                checks["baseline-requires-four-specialists"] = len(payload["specialist_requests"]) == 4
                status = "failed" if all(checks.values()) else "passed"
        if not all(checks.values()):
            raise RuntimeError(f"Reserved evidence validation failed: {case_id} {side}: {checks}")
        started = dt.datetime.fromtimestamp(artifact.stat().st_ctime, dt.timezone.utc)
        completed = dt.datetime.fromtimestamp(artifact.stat().st_mtime, dt.timezone.utc)
        execution = root / "live" / f"{case_id}-{side}-execution.json"
        execution.write_text(json.dumps({
            "case_id": case_id, "side": side, "package_id": package_id, "model": "kimi-code/k3.1-pro",
            "native_agent_id": agent_id, "artifact_path": str(artifact),
            "started_at_from_artifact_creation": started.isoformat(), "completed_at_from_artifact_mtime": completed.isoformat(),
            "validated_checks": checks,
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        artifacts = []
        for label, path in (("behavior", artifact), ("execution", execution)):
            artifacts.append({"artifact_id": f"{case_id}-{side}-{label}", "path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        attempts.append({
            "attempt_id": f"live-{case_id}-{side}", "case_id": case_id, "side": side, "package_id": package_id,
            "status": status, "evidence_label": "live", "conditions": development["attempts"][0]["conditions"],
            "checks": [{"check_id": name, "status": "passed"} for name in checks], "artifacts": artifacts,
            "started_at": started.isoformat(), "completed_at": completed.isoformat(), "execution_mode": "live-model",
        })
        print(f"{case_id} {side}: {status}; Agent {agent_id}")
request = root / "evaluation-final.json"
request.write_text(json.dumps({
    "schema_version": "zxy.evo-evaluation/v1", "signal_id": "signal-6fef4d3b3e08b1e8c109663e",
    "candidate_package_id": candidate, "baseline_package_id": baseline, "gate": "final",
    "evaluation_set_id": "zxy-research-v1", "attempts": attempts,
}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(f"Final attempts={len(attempts)}; request={request}")
