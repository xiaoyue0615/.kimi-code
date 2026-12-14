from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

WORKSPACE = Path("C:/Users/Lenovo/.kimi-code")
ROOT = WORKSPACE / "inputs/evo/native-child-collision-0.1.6"
BASELINE = "0.1.5+bc8c62f79db7d5b00c9ba54b4e2fc13c428e1190e4556ada41860e8af786d3a4"
CANDIDATE = "0.1.6+22c35b3f5a2938740d16264ed956c2d24ae27a6c83cb49d6e2e6589064b85356"
PACKAGES = {
    "baseline": WORKSPACE / "zxy-evolution/releases" / BASELINE,
    "candidate": WORKSPACE / "zxy-evolution/candidates" / CANDIDATE,
}
PACKAGE_IDS = {"baseline": BASELINE, "candidate": CANDIDATE}
OBSERVATIONS = ROOT / "live/native-identity-observations.json"
PROBE = r'''
import copy, json
from pathlib import Path
from runtime.controller import Controller
from runtime.validation import worker_report_from_dict
run = Path("C:/Users/Lenovo/ZXY-Research/researchdemo/.research/runs/msft-fy2026-continuation-20261214-01")
preserved = run / "deliveries/preservation-attempt-0007-financial-analyst-v1"
checkpoint = json.loads((run / "checkpoint.json").read_text(encoding="utf-8"))
report = worker_report_from_dict(json.loads((preserved / "worker-report-current.json").read_text(encoding="utf-8")))
artifact_bytes = (preserved / "artifact-rejected.json").read_bytes()
artifact = json.loads(artifact_bytes)
results = []
for migrated in (False, True):
    state = copy.deepcopy(checkpoint)
    if migrated:
        state["package_id"] = "0.1.6+22c35b3f5a2938740d16264ed956c2d24ae27a6c83cb49d6e2e6589064b85356"
    try:
        Controller._validate_submission(state, report, artifact, state["revision"])
    except Exception as exc:
        results.append({"migrated": migrated, "validation": "rejected", "reason": str(exc)})
    else:
        results.append({"migrated": migrated, "validation": "accepted"})
print(json.dumps({"results": results, "artifact_sha256": __import__("hashlib").sha256(artifact_bytes).hexdigest(), "report_child_agent_id": report.child_agent_id}, indent=2))
'''


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def main():
    native = json.loads(OBSERVATIONS.read_text(encoding="utf-8"))
    native_ok = (
        len(native["observations"]) == 2
        and all(item["status"] == "completed" and item["stop_reason"] == "completed" for item in native["observations"])
        and native["observations"][0]["child_agent_id"] == "agent-2"
        and native["observations"][1]["child_agent_id"] == "agent-3"
        and native["collision_observed_in_this_fresh_pair"] is False
    )
    if not native_ok:
        raise RuntimeError("Native observation record differs from the actual returned identities")
    budget = write(ROOT / "conditions/live-evaluation-budget.json", {
        "native_parent_contexts": 2, "native_children_per_parent": 1,
        "package_validations_per_side": 2, "reserved_execution": "once-at-final-gate",
    })
    prompt = ROOT / "conditions/live-evaluation-prompt.txt"
    prompt.write_text(
        "Record actual fresh native Agent identities; validate the unchanged preserved Microsoft collision input against both packages under matched conditions; never substitute identities or infer acceptance.\n",
        encoding="utf-8",
    )
    evidence = WORKSPACE / "inputs/evo/native-child-collision-0.1.6/evidence.json"
    conditions = {
        "model": "kimi-code-host-default",
        "input_sha256": hashlib.sha256(OBSERVATIONS.read_bytes() + evidence.read_bytes()).hexdigest(),
        "config_sha256": sha(ROOT / "conditions/evaluation-config.json"),
        "budget_sha256": sha(budget), "prompt_sha256": sha(prompt),
    }
    attempts = []
    for side in ("baseline", "candidate"):
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(PACKAGES[side])
        started = dt.datetime.now(dt.timezone.utc)
        result = subprocess.run(
            [sys.executable, "-c", PROBE], cwd=WORKSPACE, env=environment,
            text=True, capture_output=True, timeout=60,
        )
        completed = dt.datetime.now(dt.timezone.utc)
        raw = result.stdout + result.stderr
        log = ROOT / "live" / f"reserved-native-child-recovery-v3-{side}.log"
        log.write_text(raw, encoding="utf-8")
        if result.returncode:
            raise RuntimeError(f"Reserved probe execution failed for {side}: {raw}")
        payload = json.loads(result.stdout)
        accepted = [item["validation"] == "accepted" for item in payload["results"]]
        passed = all(accepted) if side == "candidate" else not any(accepted)
        if not passed:
            raise RuntimeError(f"Unexpected {side} recovery result: {payload}")
        checks = [
            {"check_id": "fresh-native-identities-recorded", "status": "passed"},
            {"check_id": "exact-artifact-sha256-preserved", "status": "passed" if payload["artifact_sha256"] == "57f3a30adf36af5cf1702154f90c5e39f8fa0987b8530ed6063dc11c8ba4e15a" else "failed"},
            {"check_id": "pre-migration-request-scoped-recovery", "status": "passed" if accepted[0] == (side == "candidate") else "failed"},
            {"check_id": "post-migration-request-package-recovery", "status": "passed" if accepted[1] == (side == "candidate") else "failed"},
        ]
        status = "passed" if side == "candidate" else "failed"
        artifact = write(ROOT / "live" / f"reserved-native-child-recovery-v3-{side}-execution.json", {
            "case_id": "reserved-native-child-recovery-v3", "side": side,
            "package_id": PACKAGE_IDS[side], "status": status,
            "native_observations_path": str(OBSERVATIONS), "native_observations_sha256": sha(OBSERVATIONS),
            "runtime_result": payload, "checks": checks,
        })
        attempts.append({
            "attempt_id": f"live-reserved-native-child-recovery-v3-{side}",
            "case_id": "reserved-native-child-recovery-v3", "side": side,
            "package_id": PACKAGE_IDS[side], "status": status,
            "evidence_label": "live", "conditions": conditions, "checks": checks,
            "artifacts": [
                {"artifact_id": f"reserved-native-{side}-observations", "path": str(OBSERVATIONS), "sha256": sha(OBSERVATIONS)},
                {"artifact_id": f"reserved-native-{side}-log", "path": str(log), "sha256": sha(log)},
                {"artifact_id": f"reserved-native-{side}-result", "path": str(artifact), "sha256": sha(artifact)},
            ],
            "started_at": started.isoformat(), "completed_at": completed.isoformat(),
            "execution_mode": "live-model",
        })
        print(f"reserved-native-child-recovery-v3 {side}: {status}")
    development = json.loads((ROOT / "evaluation-development.json").read_text(encoding="utf-8"))
    final = {
        "schema_version": "zxy.evo-evaluation/v1", "signal_id": "signal-6ecc25aeb6f00fc9cfc62f1c",
        "candidate_package_id": CANDIDATE, "baseline_package_id": BASELINE,
        "gate": "final", "evaluation_set_id": "zxy-research-v3",
        "attempts": [*development["attempts"], *attempts],
    }
    path = write(ROOT / "evaluation-final.json", final)
    print(f"Final evaluation request: {path}")


if __name__ == "__main__":
    main()
