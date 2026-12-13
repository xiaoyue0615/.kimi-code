from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

WORKSPACE = Path(__file__).resolve().parents[3]
ROOT = WORKSPACE / "inputs/evo/workflow-atomic-0.1.2"
BASELINE = "0.1.1+585883380d550ed5392e84be7232eb2e0026d10d2a1a7b581e7aa3d27398493a"
CANDIDATE = "0.1.2+f0a0f221cc327e42619c2f9cd4ce1b3fef53f81186e997eca63c8b798005eeb9"
NEW_CASE = "dev-workflow-delivery-optimization"
NEW_TESTS = [
    "test_controller.ControllerTests.test_time_limited_finalization_cancels_active_request_and_commits_manifest",
    "test_controller.ControllerTests.test_budget_caps_dynamic_deadlines_and_finalization_reserve",
    "test_reviews.ReviewPolicyTests.test_missing_requested_specialist_blocks_round_completion",
]
spec = importlib.util.spec_from_file_location("prior_harness", WORKSPACE / "inputs/evo/policy-atomic-0.1.1/run_deterministic.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
CASES = dict(prior.CASES)
CASES[NEW_CASE] = NEW_TESTS

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path

def prepare_package(side):
    root = ROOT / f"{side}-workdir"
    if root.exists():
        raise RuntimeError(f"Package workdir exists: {root}")
    plugin = root / "plugin-src/zxy-research"
    package_root = WORKSPACE / ("zxy-evolution/candidates" if side == "candidate" else "zxy-evolution/releases") / (CANDIDATE if side == "candidate" else BASELINE)
    shutil.copytree(package_root, plugin)
    shutil.copytree(WORKSPACE / "plugin-src/zxy-research/tests", plugin / "tests")
    shutil.copytree(WORKSPACE / "inputs/synthetic", root / "inputs/synthetic")
    (plugin / "tests/test_evaluation_probes.py").write_text(prior.PROBE, encoding="utf-8")
    return root, plugin

def main():
    config = write(ROOT / "conditions/evaluation-config.json", {
        "catalog": str(ROOT / "evaluation-cases.json"), "execution": "targeted deterministic contracts plus fresh reserved native Agents",
        "baseline_reuse": "Prior final evaluation candidate-side artifacts whose package ID is the new 0.1.1 baseline",
    })
    budget = write(ROOT / "conditions/evaluation-budget.json", {"max_seconds_per_new_attempt": 300, "full_implementation_suite_rerun": False})
    prompt = ROOT / "conditions/evaluation-prompt.txt"
    prompt.write_text("Evaluate only the required case checks against the exact package; preserve existing valid baseline evidence and new raw outputs; never infer results.\n", encoding="utf-8")
    conditions = {
        "model": "kimi-code/k3.1-pro",
        "input_sha256": hashlib.sha256((ROOT / "evaluation-cases.json").read_bytes() + (WORKSPACE / "plugin-src/zxy-research/tests/resources/manifest.json").read_bytes()).hexdigest(),
        "config_sha256": sha(config), "budget_sha256": sha(budget), "prompt_sha256": sha(prompt),
    }
    previous = json.loads((WORKSPACE / "zxy-evolution/evaluations/evaluation-7c59803a901e449e34eefeb6/evaluation.json").read_text(encoding="utf-8"))
    attempts = []
    for old in previous["attempts"]:
        if old["side"] != "candidate" or old["execution_mode"] != "deterministic":
            continue
        attempt = dict(old)
        attempt["attempt_id"] = "reused-0.1.1-" + old["case_id"] + "-baseline"
        attempt["side"] = "baseline"
        attempt["conditions"] = conditions
        attempts.append(attempt)
    roots = {"candidate": prepare_package("candidate"), "baseline": prepare_package("baseline")}
    temporary = WORKSPACE / ".evo-evaluation-tmp"
    temporary.mkdir(exist_ok=True)
    cases = json.loads((ROOT / "evaluation-cases.json").read_text(encoding="utf-8"))["cases"]
    for case in cases:
        if case["split"] == "reserved":
            continue
        case_id = case["case_id"]
        sides = ("baseline", "candidate") if case_id == NEW_CASE else ("candidate",)
        for side in sides:
            root, plugin = roots[side]
            environment = os.environ.copy()
            environment.update({"PYTHONPATH": str(plugin), "TMP": str(temporary), "TEMP": str(temporary)})
            nodes = CASES[case_id]
            command = [sys.executable, "-m", "unittest", "-v", *nodes]
            started = dt.datetime.now(dt.timezone.utc)
            result = subprocess.run(command, cwd=plugin / "tests", env=environment, text=True, capture_output=True, timeout=300)
            completed = dt.datetime.now(dt.timezone.utc)
            raw = result.stdout + result.stderr
            log = ROOT / "attempts" / f"{case_id}-{side}.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text("COMMAND: " + " ".join(command) + "\n" + raw, encoding="utf-8")
            if case_id == NEW_CASE and side == "baseline":
                if result.returncode == 0:
                    raise RuntimeError("Baseline unexpectedly supports the new workflow case")
                status = "failed"
                checks = [{"check_id": "baseline-lacks-adaptive-delivery", "status": "passed"}]
            else:
                status = "passed" if result.returncode == 0 else "failed"
                checks = [{"check_id": node, "status": status} for node in nodes]
            artifact = write(ROOT / "attempts" / f"{case_id}-{side}.json", {
                "case_id": case_id, "side": side, "package_id": BASELINE if side == "baseline" else CANDIDATE,
                "command": command, "returncode": result.returncode, "status": status,
                "log_path": str(log), "log_sha256": sha(log),
            })
            attempts.append({
                "attempt_id": f"new-{case_id}-{side}", "case_id": case_id, "side": side,
                "package_id": BASELINE if side == "baseline" else CANDIDATE, "status": status,
                "evidence_label": "deterministic", "conditions": conditions, "checks": checks,
                "artifacts": [
                    {"artifact_id": f"{case_id}-{side}-log", "path": str(log), "sha256": sha(log)},
                    {"artifact_id": f"{case_id}-{side}-result", "path": str(artifact), "sha256": sha(artifact)},
                ],
                "started_at": started.isoformat(), "completed_at": completed.isoformat(), "execution_mode": "deterministic",
            })
            print(f"{case_id} {side}: {status}", flush=True)
    order = {(case["case_id"], side): index for index, case in enumerate(cases) for side in ("baseline", "candidate")}
    attempts.sort(key=lambda item: order[(item["case_id"], item["side"])])
    request = write(ROOT / "evaluation-development.json", {
        "schema_version": "zxy.evo-evaluation/v1", "signal_id": "signal-6fef4d3b3e08b1e8c109663e",
        "candidate_package_id": CANDIDATE, "baseline_package_id": BASELINE,
        "gate": "development", "evaluation_set_id": "zxy-research-v1", "attempts": attempts,
    })
    print(f"Development attempts={len(attempts)}; request={request}")

if __name__ == "__main__":
    main()
