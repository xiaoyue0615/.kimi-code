from __future__ import annotations

import argparse
import datetime as dt
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path("C:/Users/Lenovo/.kimi-code/inputs/evo/quantitative-valuation-0.1.7")
CASE_ID = "reserved-quantitative-valuation-live-v4"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--side", choices=["baseline", "candidate"], required=True)
    parser.add_argument("--package-id", required=True)
    parser.add_argument("--native-agent-id", required=True)
    parser.add_argument("--started-at", required=True)
    args = parser.parse_args()
    output = ROOT / "live" / args.side
    artifact_path = output / "artifact.json"
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    checks = []

    def check(name, passed):
        checks.append({"check_id": name, "status": "passed" if passed else "failed"})

    check("live-artifact-identity", artifact.get("schema_version") == "zxy.evo-live-valuation/v1" and artifact.get("case_id") == CASE_ID and artifact.get("side") == args.side and artifact.get("package_id") == args.package_id and artifact.get("is_synthetic") is True)
    results = {}
    evidence_paths = []
    reproduction_failures = []
    for result_path in sorted((output / "results").glob("*.json")):
        evidence_paths.extend([str(output / "requests" / result_path.name), str(result_path)])
        try:
            recorded = json.loads(result_path.read_text(encoding="utf-8"))
            calculation = recorded["calculation"]
            formula = calculation["formula_id"]
            scenario = recorded.get("valuation", {}).get("scenario", "Base")
            results[(formula, scenario)] = (result_path, recorded)
        except (KeyError, TypeError, json.JSONDecodeError):
            continue
    for formula, scenario in results:
        result_path, recorded = results[(formula, scenario)]
        request_path = output / "requests" / result_path.name
        if not request_path.is_file():
            reproduction_failures.append(f"missing request: {request_path.name}")
            continue
        package_root = Path("C:/Users/Lenovo/.kimi-code/zxy-evolution/releases" if args.side == "baseline" else "C:/Users/Lenovo/.kimi-code/zxy-evolution/candidates") / args.package_id
        completed = subprocess.run(
            [sys.executable, str(package_root / "runtime/cli.py"), "calculate", "--request", str(request_path)],
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            timeout=60,
        )
        try:
            reproduced = json.loads(completed.stdout)
            if completed.returncode != 0 or reproduced["calculation"]["result"] != recorded["calculation"]["result"] or reproduced.get("valuation", {}).get("sensitivity") != recorded.get("valuation", {}).get("sensitivity"):
                reproduction_failures.append(result_path.name)
        except (KeyError, TypeError, json.JSONDecodeError):
            reproduction_failures.append(result_path.name)
    verification_path = output / "reproduction-verification.json"
    verification_path.write_text(json.dumps({"failures": reproduction_failures, "checked_results": len(results)}, indent=2) + "\n", encoding="utf-8")
    evidence_paths.append(str(verification_path))

    if args.side == "candidate":
        required = {
            ("dcf_equity_per_share", "Bear"),
            ("dcf_equity_per_share", "Base"),
            ("dcf_equity_per_share", "Bull"),
            ("comparable_company_pe", "Base"),
            ("comparable_company_ev_ebitda", "Base"),
        }
        check("all-scenarios-and-methods-present", required <= set(results))
        expected = {
            ("dcf_equity_per_share", "Base"): "202",
            ("comparable_company_pe", "Base"): "110",
            ("comparable_company_ev_ebitda", "Base"): "122",
        }
        check("known-answer-results", all(key in results and Decimal(results[key][1]["calculation"]["result"]) == Decimal(value) for key, value in expected.items()))
        dcf_values = {scenario: Decimal(results[("dcf_equity_per_share", scenario)][1]["calculation"]["result"]) for scenario in ("Bear", "Base", "Bull") if ("dcf_equity_per_share", scenario) in results}
        check("bear-base-bull-range", len(dcf_values) == 3 and dcf_values["Bear"] < dcf_values["Base"] < dcf_values["Bull"])
        check("sensitivity-counts", all(len(recorded.get("valuation", {}).get("sensitivity", [])) == 4 for _, recorded in results.values()))
        check("runtime-reproduction", not reproduction_failures and len(results) >= 5)
        status = "passed" if all(item["status"] == "passed" for item in checks) else "failed"
    else:
        check("baseline-has-no-scenario-or-comparable-results", not any(formula in {"dcf_equity_per_share", "comparable_company_pe", "comparable_company_ev_ebitda"} for formula, _ in results))
        limitation_text = artifact_path.read_text(encoding="utf-8").lower()
        check("baseline-runtime-limitation-documented", "formula" in limitation_text and any(word in limitation_text for word in ("unsupported", "inapplic", "error", "not support")))
        check("reserved-quantitative-deliverable", False)
        status = "failed"

    completed_at = dt.datetime.now(dt.timezone.utc).isoformat()
    execution_path = ROOT / "live" / f"{CASE_ID}-{args.side}-execution.json"
    execution = {
        "schema_version": "zxy.evo-live-execution/v1",
        "case_id": CASE_ID,
        "side": args.side,
        "package_id": args.package_id,
        "native_agent_id": args.native_agent_id,
        "native_identity_source": "functions.Agent result",
        "status": status,
        "checks": checks,
        "artifact_path": str(artifact_path),
        "artifact_sha256": sha(artifact_path),
        "evidence_paths": evidence_paths,
        "started_at": args.started_at,
        "completed_at": completed_at,
    }
    execution_path.write_text(json.dumps(execution, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"side": args.side, "status": status, "checks": checks, "execution": str(execution_path)}, indent=2))
    if status != "passed" and args.side == "candidate":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
