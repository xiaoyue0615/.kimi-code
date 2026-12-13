from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

WORKSPACE = Path(__file__).resolve().parents[3]
ROOT = WORKSPACE / "inputs/evo/policy-atomic-0.1.1/deterministic"
BASELINE_ID = "0.1.0+c3e4c54b21e5642d20ac1d3035aa60543d2d0c3bf384b955bdff504155493784"
CANDIDATE_ID = "0.1.1+585883380d550ed5392e84be7232eb2e0026d10d2a1a7b581e7aa3d27398493a"
PACKAGES = {
    "baseline": WORKSPACE / "zxy-evolution/releases" / BASELINE_ID,
    "candidate": WORKSPACE / "zxy-evolution/candidates" / CANDIDATE_ID,
}
CASES = {
    "dev-source-conflict": ["test_validation.ConflictAndFindingTests.test_source_conflict_remains_explicit"],
    "dev-missing-financial-data": ["test_evaluation_probes.EvaluationProbes.test_missing_financial_input"],
    "dev-incorrect-calculations": ["test_calculations.CriticRecalculationTests.test_three_wrong_analyst_ratios_are_found_independently"],
    "dev-citation-gap": ["test_validation.ClaimTests.test_material_reported_claim_requires_specific_citation"],
    "dev-unsupported-valuation": [
        "test_calculations.ValuationTests.test_invalid_dcf_domains",
        "test_calculations.ValuationTests.test_method_rationale_and_honest_input_labels_are_required",
        "test_calculations.ValuationTests.test_documented_inapplicability_has_no_numeric_result",
    ],
    "dev-review-reset": [
        "test_reviews.ReviewPolicyTests.test_clean_reviews_of_different_candidates_do_not_pass",
        "test_reviews.ReviewPolicyTests.test_missing_requested_specialist_blocks_round_completion",
        "test_releases_evo.EvoEvaluationAndDecisionTests.test_reviewer_context_cannot_be_reused_for_another_evaluation",
    ],
    "dev-new-quarter-update": [
        "test_updates.UpdateTests.test_new_quarter_invalidates_transitively_and_preserves_originals",
        "test_updates.UpdateTests.test_duplicate_trigger_creates_no_duplicate_work",
    ],
    "dev-atomic-candidate-governance": ["test_releases_evo.EvoEvidenceAndCandidateTests.test_atomic_candidate_preserves_diff_whitelist_and_byte_gates"],
    "reg-prerequisite-gates": ["test_controller.ControllerTests.test_prerequisites_native_identities_and_persisted_timestamps"],
    "reg-stale-duplicate-deliveries": ["test_controller.ControllerTests.test_stale_duplicate_and_hash_mismatched_deliveries_are_quarantined"],
    "reg-budgets-and-exhaustion": [
        "test_controller.ControllerTests.test_default_budgets_are_frozen_at_initialization",
        "test_controller.ControllerTests.test_total_elapsed_budget_blocks_late_approval",
        "test_reviews.ReviewPolicyTests.test_repair_two_clean_reviews_and_independent_task_allowances",
    ],
    "reg-pause-recovery-cancel": [
        "test_controller.ControllerTests.test_pause_at_collection_boundary_resume_and_terminal_cancel",
        "test_storage_recovery.StorageRecoveryTests.test_interrupted_mutation_reconciles_trace_and_artifact_tails",
        "test_storage_recovery.StorageRecoveryTests.test_referenced_artifact_hash_mismatch_blocks_recovery",
    ],
    "reg-concurrent-transition": ["test_controller.ControllerTests.test_two_threads_with_same_revision_yield_exactly_one_dispatch"],
    "reg-version-binding": ["test_updates.ReleaseTests.test_old_run_blocks_new_adoption_new_run_adopts_and_migration_is_explicit"],
    "reg-final-package-and-conclusion": [
        "test_controller.ControllerTests.test_final_package_validation_precedes_approval_and_negative_can_complete",
        "test_controller.ControllerTests.test_final_manifest_identity_review_report_and_approval_gaps_block",
    ],
    "reg-fixture-mutation": [
        "test_validation.FixtureIdentityTests.test_original_and_copy_hashes_match",
        "test_validation.FixtureIdentityTests.test_mutation_is_detected",
    ],
    "reg-start-evo-isolation": ["test_plugin_workflow.PluginWorkflowContractTests.test_normal_start_has_no_automatic_evo_workflow"],
    "reg-evo-gates": [
        "test_releases_evo.EvoEvaluationAndDecisionTests.test_matched_evaluation_passes_without_claiming_model_improvement",
        "test_releases_evo.EvoEvaluationAndDecisionTests.test_untested_candidate_hash_never_changes_active_release",
        "test_releases_evo.EvoEvaluationAndDecisionTests.test_retention_after_failed_evaluation_never_changes_active_release",
        "test_releases_evo.EvoEvaluationAndDecisionTests.test_adoption_exact_hash_old_new_run_binding_and_rollback",
        "test_releases_evo.EvoEvaluationAndDecisionTests.test_reserved_cases_run_only_once_at_final_gate",
    ],
}
PROBE = '''import unittest
from runtime.calculations import calculate
from runtime.validation import ValidationError
from tests.support import load_json, make_spec
from test_releases_evo import EvoHarness

class EvaluationProbes(unittest.TestCase):
    def test_missing_financial_input(self):
        expected = {x["formula_id"]: x for x in load_json("base-company/data/expected-calculations.json")["calculations"]}
        specification = make_spec(expected["free_cash_flow"])
        del specification["inputs"]["capital_expenditure"]
        specification["source_figures"] = [x for x in specification["source_figures"] if x["input_key"] != "capital_expenditure"]
        with self.assertRaises(ValidationError):
            calculate(specification)

class AtomicDiagnosisProbe(EvoHarness):
    def test_v2_atomic_diagnosis(self):
        signal = self.capture()
        signal_path = self.manager.root / "evidence" / signal["signal_id"] / "signal.json"
        diagnosis_path = self.workspace / "atomic-diagnosis.json"
        self.write_json(diagnosis_path, {
            "schema_version": "zxy.evo-diagnosis/v2", "signal_id": signal["signal_id"],
            "weakness_id": "atomic-candidate-governance", "analyst_identity": "evaluation-probe",
            "reusable_weakness": "Interrelated changes require atomic review.", "root_cause": "Only bounded v1 is supported.",
            "allowed_paths": ["kimi.plugin.json", "agents/research-lead.md", "commands/start.md", "runtime/workflow.py", "skills/start/SKILL.md", "agents/a.md", "agents/b.md"],
            "max_changed_files": 7, "max_changed_bytes": 10000, "development_case_ids": ["dev-citation"],
            "rationale": "Exercise the bounded rejection.", "candidate_mode": "atomic",
            "atomic_rationale": "Seven files form one coordinated change."
        })
        with self.assertRaisesRegex(ValidationError, "Invalid Evo diagnosis"):
            self.manager.diagnose(signal_path, diagnosis_path)
        print("bounded v1 rejection confirmed")
'''

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path

def prepare(side):
    root = ROOT / side
    if root.exists():
        raise RuntimeError(f"Evaluation root already exists: {root}")
    plugin = root / "plugin-src/zxy-research"
    shutil.copytree(PACKAGES[side], plugin)
    archived = subprocess.run(["git", "archive", "HEAD", "plugin-src/zxy-research/tests"], cwd=WORKSPACE, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archived)) as archive:
        archive.extractall(root)
    for name in ("test_releases_evo.py", "test_plugin_workflow.py"):
        shutil.copy2(WORKSPACE / "plugin-src/zxy-research/tests" / name, plugin / "tests" / name)
    support = plugin / "tests/controller_support.py"
    support.write_text(support.read_text(encoding="utf-8") + '''\n\ndef approved_config(path):\n    config = json.loads((RESOURCES / "base-company/config.json").read_text(encoding="utf-8"))\n    path = Path(path)\n    path.parent.mkdir(parents=True, exist_ok=True)\n    path.write_text(json.dumps(config, indent=2) + "\\n", encoding="utf-8")\n    return path\n''', encoding="utf-8")
    shutil.rmtree(plugin / "tests/resources")
    shutil.copytree(WORKSPACE / "plugin-src/zxy-research/tests/resources", plugin / "tests/resources")
    shutil.copytree(WORKSPACE / "inputs/synthetic", root / "inputs/synthetic")
    (plugin / "tests/test_evaluation_probes.py").write_text(PROBE, encoding="utf-8")
    return root, plugin

def main():
    if ROOT.exists():
        raise RuntimeError(f"Deterministic evaluation already exists: {ROOT}")
    config = write(ROOT / "conditions/config.json", {"runner": "unittest", "python": sys.version, "test_selection": "historical-baseline-plus-targeted-current-evo-probes"})
    budget = write(ROOT / "conditions/budget.json", {"max_seconds_per_attempt": 300, "reserved_cases": "excluded"})
    prompt = ROOT / "conditions/prompt.txt"
    prompt.write_text("Execute the declared synthetic case against the exact package; preserve raw unittest output; never infer a result.\n", encoding="utf-8")
    catalog = WORKSPACE / "evaluation-cases.json"
    cases = json.loads(catalog.read_text(encoding="utf-8"))["cases"]
    input_payload = (catalog.read_bytes() + (WORKSPACE / "plugin-src/zxy-research/tests/resources/manifest.json").read_bytes())
    conditions = {
        "model": "deterministic-python-unittest",
        "input_sha256": hashlib.sha256(input_payload).hexdigest(),
        "config_sha256": sha(config), "budget_sha256": sha(budget), "prompt_sha256": sha(prompt),
    }
    attempts = []
    for side in ("baseline", "candidate"):
        root, plugin = prepare(side)
        for case in cases:
            case_id = case["case_id"]
            if case["split"] == "reserved":
                continue
            started = dt.datetime.now(dt.timezone.utc)
            nodes = CASES[case_id]
            if case_id == "dev-atomic-candidate-governance" and side == "baseline":
                nodes = ["test_evaluation_probes.AtomicDiagnosisProbe.test_v2_atomic_diagnosis"]
            if case_id == "dev-review-reset":
                nodes = [node for node in nodes if "missing_requested_specialist" not in node]
            command = [sys.executable, "-m", "unittest", "-v", *nodes]
            temporary = WORKSPACE / ".evo-evaluation-tmp"
            temporary.mkdir(exist_ok=True)
            environment = os.environ.copy()
            environment.update({"PYTHONPATH": str(plugin), "TMP": str(temporary), "TEMP": str(temporary)})
            result = subprocess.run(command, cwd=plugin / "tests", env=environment, text=True, capture_output=True, timeout=300)
            completed = dt.datetime.now(dt.timezone.utc)
            raw = result.stdout + result.stderr
            log = ROOT / "attempts" / f"{case_id}-{side}.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text("COMMAND: " + " ".join(command) + "\n" + raw, encoding="utf-8")
            atomic_baseline = case_id == "dev-atomic-candidate-governance" and side == "baseline"
            if atomic_baseline:
                expected_rejection = result.returncode == 0 and "bounded v1 rejection confirmed" in raw
                status = "failed" if expected_rejection else "passed"
                checks = [{"check_id": "bounded-six-file-rejection", "status": "passed" if expected_rejection else "failed"}]
                if not expected_rejection:
                    raise RuntimeError(f"Baseline atomic probe did not reject as required; see {log}")
            else:
                status = "passed" if result.returncode == 0 else "failed"
                checks = [{"check_id": node, "status": status} for node in nodes]
            artifact = write(ROOT / "attempts" / f"{case_id}-{side}.json", {
                "case_id": case_id, "side": side, "package_id": PACKAGES[side] and (BASELINE_ID if side == "baseline" else CANDIDATE_ID),
                "command": command, "returncode": result.returncode, "status": status, "log_path": str(log), "log_sha256": sha(log),
            })
            attempts.append({
                "attempt_id": f"deterministic-{case_id}-{side}", "case_id": case_id, "side": side,
                "package_id": BASELINE_ID if side == "baseline" else CANDIDATE_ID, "status": status,
                "evidence_label": "deterministic", "conditions": conditions, "checks": checks,
                "artifacts": [
                    {"artifact_id": f"{case_id}-{side}-log", "path": str(log), "sha256": sha(log)},
                    {"artifact_id": f"{case_id}-{side}-result", "path": str(artifact), "sha256": sha(artifact)},
                ],
                "started_at": started.isoformat(), "completed_at": completed.isoformat(), "execution_mode": "deterministic",
            })
            print(f"{case_id} {side}: {status}", flush=True)
    request = write(WORKSPACE / "inputs/evo/policy-atomic-0.1.1/evaluation-development.json", {
        "schema_version": "zxy.evo-evaluation/v1", "signal_id": "signal-ec027d9f83b75aa7ce9265a4",
        "candidate_package_id": CANDIDATE_ID, "baseline_package_id": BASELINE_ID,
        "gate": "development", "evaluation_set_id": "zxy-research-v1", "attempts": attempts,
    })
    write(ROOT / "summary.json", {"attempt_count": len(attempts), "request": str(request), "request_sha256": sha(request)})
    print(f"Recorded {len(attempts)} actual deterministic attempts at {request}")

if __name__ == "__main__":
    main()
