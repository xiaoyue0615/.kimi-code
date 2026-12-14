from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path("C:/Users/Lenovo/.kimi-code/inputs/evo/quantitative-valuation-0.1.7")
WORKSPACE = Path("C:/Users/Lenovo/.kimi-code")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--side", choices=["baseline", "candidate"], required=True)
    args = parser.parse_args()
    summary_path = ROOT / "full-suite" / f"{args.side}.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    initial_log = Path(summary["log_path"])
    if summary["returncode"] == 0 or "WinError 5" not in initial_log.read_text(encoding="utf-8"):
        raise RuntimeError("Full-suite rerun requires an initial WinError 5 failure")
    preservation = ROOT / "reruns"
    preservation.mkdir(exist_ok=True)
    initial_copy = preservation / f"full-suite-{args.side}-initial.log"
    initial_copy.write_bytes(initial_log.read_bytes())
    initial_summary = preservation / f"full-suite-{args.side}-initial.json"
    initial_summary.write_bytes(summary_path.read_bytes())
    plugin = ROOT / f"{args.side}-workdir/plugin-src/zxy-research"
    environment = os.environ.copy()
    environment.pop("TMP", None)
    environment.pop("TEMP", None)
    environment.update({
        "PYTHONPATH": str(plugin),
        "ZXY_QUANT_FIXTURE": str(ROOT / "fixtures/supported-valuation.json"),
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    started = dt.datetime.now(dt.timezone.utc)
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-v"],
        cwd=plugin / "tests",
        env=environment,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=300,
    )
    completed = dt.datetime.now(dt.timezone.utc)
    log = preservation / f"full-suite-{args.side}-rerun.log"
    log.write_text("COMMAND: " + sys.executable + " -m unittest discover -v\n" + result.stdout + result.stderr, encoding="utf-8")
    updated = {
        **summary,
        "returncode": result.returncode,
        "log_path": str(log),
        "log_sha256": sha(log),
        "started_at": started.isoformat(),
        "completed_at": completed.isoformat(),
        "initial_log_path": str(initial_copy),
        "initial_summary_path": str(initial_summary),
        "rerun_reason": "Initial full suite contained Windows WinError 5 during a temporary release rename",
    }
    summary_path.write_text(json.dumps(updated, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"side": args.side, "returncode": result.returncode, "summary": str(summary_path), "log": str(log)}, indent=2))
    if result.returncode:
        raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
