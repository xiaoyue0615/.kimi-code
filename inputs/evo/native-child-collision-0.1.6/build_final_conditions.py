from pathlib import Path
import hashlib
import json

ROOT = Path("C:/Users/Lenovo/.kimi-code/inputs/evo/native-child-collision-0.1.6")
WORKSPACE = ROOT.parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


config = write(ROOT / "conditions/final-evaluation-config.json", {
    "runner": "matched deterministic unittest and native Agent live evidence",
    "development_gate": "evaluation-5329884679dbead04269745a",
    "package_execution": "exact immutable baseline and candidate snapshots",
})
budget = write(ROOT / "conditions/final-evaluation-budget.json", {
    "max_seconds_per_deterministic_attempt": 300,
    "max_seconds_per_native_probe": 60,
    "native_parent_contexts": 2,
    "native_children_per_parent": 1,
    "reserved_cases": "once-at-final-gate",
})
prompt = ROOT / "conditions/final-evaluation-prompt.txt"
prompt.write_text(
    "Execute each declared deterministic or live-native case against the exact package under matched conditions; preserve actual identities and raw outputs; never infer a result.\n",
    encoding="utf-8",
)
input_identity = hashlib.sha256(
    (WORKSPACE / "evaluation-cases.json").read_bytes()
    + (ROOT / "test_native_child_recovery.py").read_bytes()
    + (ROOT / "live/native-identity-observations.json").read_bytes()
    + (ROOT / "evidence.json").read_bytes()
).hexdigest()
conditions = {
    "model": "kimi-code-host-default",
    "input_sha256": input_identity,
    "config_sha256": sha(config),
    "budget_sha256": sha(budget),
    "prompt_sha256": sha(prompt),
}
path = ROOT / "evaluation-final.json"
evaluation = json.loads(path.read_text(encoding="utf-8"))
for attempt in evaluation["attempts"]:
    attempt["conditions"] = conditions
write(path, evaluation)
print(json.dumps({"evaluation_final": str(path), "sha256": sha(path), "attempt_count": len(evaluation["attempts"]), "conditions": conditions}, indent=2))
