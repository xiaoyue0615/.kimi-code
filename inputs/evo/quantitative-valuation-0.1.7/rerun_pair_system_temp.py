from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/Lenovo/.kimi-code/inputs/evo/quantitative-valuation-0.1.7")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, payload):
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case-id", required=True)
    args = parser.parse_args()
    request_path = ROOT / "evaluation-development.json"
    request = json.loads(request_path.read_text(encoding="utf-8"))
    preservation = ROOT / "reruns"
    preservation.mkdir(exist_ok=True)
    results = {}
    for side in ("baseline", "candidate"):
        attempt = next(item for item in request["attempts"] if item["side"] == side and item["case_id"] == args.case_id)
        prior_result_path = ROOT / "attempts" / f"{args.case_id}-{side}.json"
        prior = json.loads(prior_result_path.read_text(encoding="utf-8"))
        initial_log = Path(prior["log_path"])
        preserved_log = preservation / f"system-temp-{args.case_id}-{side}-pre-rerun.log"
        preserved_log.write_bytes(initial_log.read_bytes())
        plugin = ROOT / f"{side}-workdir/plugin-src/zxy-research"
        environment = os.environ.copy()
        environment.pop("TMP", None)
        environment.pop("TEMP", None)
        environment.update({
            "PYTHONPATH": str(plugin),
            "ZXY_QUANT_FIXTURE": str(ROOT / "fixtures/supported-valuation.json"),
            "PYTHONDONTWRITEBYTECODE": "1",
        })
        started = dt.datetime.now(dt.timezone.utc)
        process = subprocess.run(
            prior["command"],
            cwd=plugin / "tests",
            env=environment,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=300,
        )
        completed = dt.datetime.now(dt.timezone.utc)
        status = "passed" if process.returncode == 0 else "failed"
        log = preservation / f"system-temp-{args.case_id}-{side}.log"
        log.write_text("COMMAND: " + " ".join(prior["command"]) + "\n" + process.stdout + process.stderr, encoding="utf-8")
        result_path = preservation / f"system-temp-{args.case_id}-{side}.json"
        write(result_path, {
            "case_id": args.case_id,
            "side": side,
            "package_id": prior["package_id"],
            "command": prior["command"],
            "returncode": process.returncode,
            "status": status,
            "configuration": "Python default system temporary directory; sequential matched pair",
            "prior_log": str(preserved_log),
            "log_path": str(log),
            "log_sha256": sha(log),
            "started_at": started.isoformat(),
            "completed_at": completed.isoformat(),
        })
        results[side] = status
        if status != "passed":
            raise RuntimeError(f"System-temp rerun failed for {side}; see {log}")
        attempt["status"] = "passed"
        attempt["checks"] = [{"check_id": check["check_id"], "status": "passed"} for check in attempt["checks"]]
        attempt["artifacts"] = [
            {"artifact_id": f"{args.case_id}-{side}-pre-system-temp-log", "path": str(preserved_log), "sha256": sha(preserved_log)},
            {"artifact_id": f"{args.case_id}-{side}-system-temp-log", "path": str(log), "sha256": sha(log)},
            {"artifact_id": f"{args.case_id}-{side}-system-temp-result", "path": str(result_path), "sha256": sha(result_path)},
        ]
        attempt["started_at"] = started.isoformat()
        attempt["completed_at"] = completed.isoformat()
    write(request_path, request)
    summary_path = ROOT / "deterministic-summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    for side in ("baseline", "candidate"):
        summary[f"{side}_failures"] = [item["case_id"] for item in request["attempts"] if item["side"] == side and item["status"] != "passed"]
    summary["evaluation_request_sha256"] = sha(request_path)
    summary.setdefault("system_temp_matched_reruns", []).append(args.case_id)
    write(summary_path, summary)
    print(json.dumps({"case_id": args.case_id, "results": results}, indent=2))


if __name__ == "__main__":
    main()
