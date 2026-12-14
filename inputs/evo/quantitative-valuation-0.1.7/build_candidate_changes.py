from __future__ import annotations

import hashlib
import json
from pathlib import Path

WORKSPACE = Path("C:/Users/Lenovo/.kimi-code")
BASELINE = WORKSPACE / "zxy-evolution/releases/0.1.6+22c35b3f5a2938740d16264ed956c2d24ae27a6c83cb49d6e2e6589064b85356"
CANDIDATE = WORKSPACE / "evo-work/quantitative-valuation-0.1.7/staging-package"
OUTPUT = WORKSPACE / "inputs/evo/quantitative-valuation-0.1.7/candidate-changes.json"
REASONS = {
    "agents/data-researcher.md": "Require traceable management guidance, analyst forecasts, forward estimates, peer valuation data, and explicit valuation gaps within the frozen cutoff.",
    "agents/valuation-analyst.md": "Require supported Base/Bull/Bear DCF and comparable-company equity ranges with runtime calculations, transparent assumptions, and method-specific inapplicability.",
    "agents/valuation-critic.md": "Require independent forecast-reliability, peer, bridge, scenario, sensitivity, calculation, and conclusion-consistency checks.",
    "agents/critic-lead.md": "Require direct consolidated valuation checks and targeted valuation-critic review only under the existing material-concern policy without adding automatic Agent calls.",
    "runtime/calculations.py": "Add scenario DCF equity-per-share and comparable P/E and EV/EBITDA formulas with mixed-unit provenance, rationale, domain, bridge, and sensitivity validation while preserving legacy formulas.",
    "skills/research-methods/SKILL.md": "Document the generalized forward-evidence, scenario-valuation, sensitivity, and independent-review method.",
    "kimi.plugin.json": "Increment the candidate package version from 0.1.6 to 0.1.7.",
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

baseline_files = {path.relative_to(BASELINE).as_posix(): sha(path) for path in BASELINE.rglob("*") if path.is_file() and "__pycache__" not in path.parts and path.suffix not in {".pyc", ".pyo"}}
candidate_files = {path.relative_to(CANDIDATE).as_posix(): sha(path) for path in CANDIDATE.rglob("*") if path.is_file() and "__pycache__" not in path.parts and path.suffix not in {".pyc", ".pyo"}}
changed = {path for path in baseline_files.keys() | candidate_files.keys() if baseline_files.get(path) != candidate_files.get(path)}
if changed != set(REASONS):
    raise RuntimeError(f"Unexpected package diff: {sorted(changed)}")
payload = {
    "schema_version": "zxy.evo-candidate-change/v1",
    "signal_id": "signal-6bee7c134ec0699832dda806",
    "diagnosis_id": "diagnosis-2a89ddb120f26961f469cece",
    "baseline_package_id": "0.1.6+22c35b3f5a2938740d16264ed956c2d24ae27a6c83cb49d6e2e6589064b85356",
    "changes": [
        {
            "path": path,
            "reason": REASONS[path],
            "before_sha256": baseline_files.get(path),
            "after_sha256": candidate_files.get(path),
        }
        for path in sorted(REASONS)
    ],
}
OUTPUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"changed_files": len(changed), "changed_bytes": sum((CANDIDATE / path).stat().st_size for path in changed), "output": str(OUTPUT)}, indent=2))
