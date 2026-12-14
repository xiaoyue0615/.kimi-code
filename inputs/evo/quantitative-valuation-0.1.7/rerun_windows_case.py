from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/Lenovo/.kimi-code/inputs/evo/quantitative-valuation-0.1.7")
WORKSPACE = Path("C:/Users/Lenovo/.kimi-code")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, payload):
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--side", choices=["baseline", "candidate"], required=True)
    parser.add_argument("--case-id", required=True)
    args = parser.parse_args()
    request_path = ROOT / "evaluation-development.json"
    request = json.loads(request_path.read_text(encoding="utf-8"))
    attempt = next(item for item in request["attempts"] if item["side"] == args.side and item["case_id"] == args.case_id)
    if attempt["status"] == "passed":
        raise RuntimeError("Attempt already passes; rerun is not justified")
    prior_result_path = ROOT / "attempts" / f"{args.case_id}-{args.side}.json"
    prior_result = json.loads(prior_result_path.read_text(encoding="utf-8"))
    prior_log = Path(prior_result["log_path"])
    if "WinError 5" not in prior_log.read_text(encoding="utf-8"):
        raise RuntimeError("Rerun is restricted to an observed transient Windows WinError 5")
    preservation = ROOT / "reruns"
    preservation.mkdir(exist_ok=True)
    backup = preservation / f"evaluation-development-before-{args.case_id}-{args.side}.json"
    if not backup.exists():
        backup.write_bytes(request_path.read_bytes())
    prior_log_copy = preservation / f"{args.case_id}-{args.side}-initial.log"
    prior_log_copy.write_bytes(prior_log.read_bytes())
    prior_result_copy = preservation / f"{args.case_id}-{args.side}-initial.json"
    prior_result_copy.write_bytes(prior_result_path.read_bytes())

    plugin = ROOT / f"{args.side}-workdir/plugin-src/zxy-research"
    fixture = ROOT / "fixtures/supported-valuation.json"
    environment = os.environ.copy()
    environment.update({
        "PYTHONPATH": str(plugin),
        "TMP": str(WORKSPACE / ".evo-evaluation-tmp"),
        "TEMP": str(WORKSPACE / ".evo-evaluation-tmp"),
        "ZXY_QUANT_FIXTURE": str(fixture),
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    started = dt.datetime.now(dt.timezone.utc)
    completed_process = subprocess.run(
        prior_result["command"],
        cwd=plugin / "tests",
        env=environment,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=300,
    )
    completed = dt.datetime.now(dt.timezone.utc)
    status = "passed" if completed_process.returncode == 0 else "failed"
    log = preservation / f"{args.case_id}-{args.side}-rerun.log"
    log.write_text("COMMAND: " + " ".join(prior_result["command"]) + "\n" + completed_process.stdout + completed_process.stderr, encoding="utf-8")
    result_path = preservation / f"{args.case_id}-{args.side}-rerun.json"
    write(result_path, {
        "case_id": args.case_id,
        "side": args.side,
        "package_id": prior_result["package_id"],
        "command": prior_result["command"],
        "returncode": completed_process.returncode,
        "status": status,
        "reason_for_rerun": "Initial attempt contained Windows WinError 5 during temporary pending-release rename",
        "initial_log": str(prior_log_copy),
        "log_path": str(log),
        "log_sha256": sha(log),
        "started_at": started.isoformat(),
        "completed_at": completed.isoformat(),
    })
    if status != "passed":
        raise RuntimeError(f"Rerun did not pass; see {log}")
    attempt["status"] = "passed"
    attempt["checks"] = [{"check_id": check["check_id"], "status": "passed"} for check in attempt["checks"]]
    attempt["artifacts"] = [
        {"artifact_id": f"{args.case_id}-{args.side}-initial-log", "path": str(prior_log_copy), "sha256": sha(prior_log_copy)},
        {"artifact_id": f"{args.case_id}-{args.side}-rerun-log", "path": str(log), "sha256": sha(log)},
        {"artifact_id": f"{args.case_id}-{args.side}-rerun-result", "path": str(result_path), "sha256": sha(result_path)},
    ]
    attempt["started_at"] = started.isoformat()
    attempt["completed_at"] = completed.isoformat()
    write(request_path, request)
    summary_path = ROOT / "deterministic-summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    for side in ("baseline", "candidate"):
        summary[f"{side}_failures"] = [item["case_id"] for item in request["attempts"] if item["side"] == side and item["status"] != "passed"]
    summary["evaluation_request_sha256"] = sha(request_path)
    summary.setdefault("windows_reruns", []).append(str(result_path))
    write(summary_path, summary)
    print(json.dumps({"case_id": args.case_id, "side": args.side, "initial": "failed-WinError-5", "rerun": status, "result": str(result_path)}, indent=2))


if __name__ == "__main__":
    main()
