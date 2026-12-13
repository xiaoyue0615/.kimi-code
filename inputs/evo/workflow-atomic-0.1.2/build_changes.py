import hashlib
import json
from pathlib import Path

workspace = Path(__file__).resolve().parents[3]
baseline_id = "0.1.1+585883380d550ed5392e84be7232eb2e0026d10d2a1a7b581e7aa3d27398493a"
baseline = workspace / "zxy-evolution/releases" / baseline_id
candidate = workspace / "plugin-staging/zxy-workflow-0.1.2"
allowed = json.loads((workspace / "inputs/evo/workflow-atomic-0.1.2/diagnosis.json").read_text(encoding="utf-8"))["allowed_paths"]
reasons = {
    "agents/data-researcher.md": "Bound collection periods, prioritize official sources, deduplicate evidence, and stop when core data is complete.",
    "agents/business-analyst.md": "Focus business analysis on segments, advantages, growth drivers, and risks while reusing collected evidence.",
    "agents/financial-analyst.md": "Focus key indicators and require runtime-backed calculations.",
    "agents/valuation-analyst.md": "Default to comparable-company valuation and restrict DCF to supported necessary cases.",
    "agents/research-lead.md": "Read the mandate once, delegate only requested work, and consolidate concise evidence-bound outputs and adaptive final reports.",
    "agents/critic-lead.md": "Begin with one consolidated review and request specialists only for material concerns.",
    "runtime/cli.py": "Expose adaptive finalization and deadline enforcement operations through the existing Controller CLI.",
    "runtime/controller.py": "Enforce approved budgets, dynamic deadlines and scope, consolidated reviews, and time-limited final report commits without changing the core state architecture.",
    "skills/research-methods/SKILL.md": "Document bounded source reuse, focused analysis, runtime calculations, and comparable-first valuation.",
    "skills/review-policy/SKILL.md": "Document consolidated review and streamlined time-limited review without weakening verified-delivery gates.",
    "skills/start/SKILL.md": "Document dynamic task scope, adaptive finalization, report labels, and host cancellation limitations.",
    "kimi.plugin.json": "Advance the package version to 0.1.2.",
}
for role in ("analytical-critic", "calculation-critic", "source-critic", "valuation-critic"):
    reasons[f"agents/{role}.md"] = "Keep specialist review concise, evidence-bound, and limited to assigned material concerns or finding verification."
changes = []
for relative in allowed:
    before = baseline / relative
    after = candidate / relative
    changes.append({
        "path": relative,
        "reason": reasons[relative],
        "before_sha256": hashlib.sha256(before.read_bytes()).hexdigest() if before.exists() else None,
        "after_sha256": hashlib.sha256(after.read_bytes()).hexdigest() if after.exists() else None,
    })
payload = {
    "schema_version": "zxy.evo-candidate-change/v1",
    "signal_id": "signal-6fef4d3b3e08b1e8c109663e",
    "diagnosis_id": "diagnosis-d4147b8f7ce8958b952740b6",
    "baseline_package_id": baseline_id,
    "changes": changes,
}
path = workspace / "inputs/evo/workflow-atomic-0.1.2/changes.json"
path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(path)
