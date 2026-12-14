from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

WORKSPACE = Path("C:/Users/Lenovo/.kimi-code")
ROOT = WORKSPACE / "inputs/evo/quantitative-valuation-0.1.7"
BASELINE = "0.1.6+22c35b3f5a2938740d16264ed956c2d24ae27a6c83cb49d6e2e6589064b85356"
CANDIDATE = "0.1.7+2739b9edf40dbc4f66135c8291f510d607ce1f62d1c5b3fd76ac3463a72bbed8"
SIGNAL = "signal-6bee7c134ec0699832dda806"
PACKAGES = {
    "baseline": WORKSPACE / "zxy-evolution/releases" / BASELINE,
    "candidate": WORKSPACE / "zxy-evolution/candidates" / CANDIDATE,
}
PACKAGE_IDS = {"baseline": BASELINE, "candidate": CANDIDATE}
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
    "dev-unlimited-budgets": [
        "test_controller.ControllerTests.test_unlimited_overall_and_task_budgets_do_not_force_finalization",
        "test_controller.ControllerTests.test_unlimited_overall_budget_allows_late_package_approval",
    ],
    "dev-atomic-candidate-governance": ["test_releases_evo.EvoEvidenceAndCandidateTests.test_atomic_candidate_preserves_diff_whitelist_and_byte_gates"],
    "dev-native-child-collision-recovery": [
        "test_native_child_recovery.NativeChildRecoveryTests.test_reused_native_child_id_commits_distinct_active_requests",
        "test_native_child_recovery.NativeChildRecoveryTests.test_exact_preserved_financial_submission_survives_release_migration",
    ],
    "dev-supported-quantitative-valuation": [
        "test_quantitative_valuation.QuantitativeValuationTests.test_base_bull_bear_dcf_equity_ranges_and_sensitivity",
        "test_quantitative_valuation.QuantitativeValuationTests.test_comparable_company_pe_and_ev_ebitda",
        "test_quantitative_valuation.QuantitativeValuationTests.test_forecast_provenance_and_assumption_rationales_required",
        "test_quantitative_valuation.QuantitativeValuationTests.test_scenario_and_peer_rationale_required",
        "test_quantitative_valuation.QuantitativeValuationTests.test_invalid_domains_and_mixed_unit_provenance_are_rejected",
    ],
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
        "test_releases_evo.EvoEvaluationAndDecisionTests.test_reserved_usage_is_namespaced_and_legacy_record_stays_immutable",
    ],
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def execute(command, plugin, log, fixture):
    environment = os.environ.copy()
    temporary = WORKSPACE / ".evo-evaluation-tmp"
    temporary.mkdir(exist_ok=True)
    environment.update({
        "PYTHONPATH": str(plugin),
        "TMP": str(temporary),
        "TEMP": str(temporary),
        "ZXY_QUANT_FIXTURE": str(fixture),
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    started = dt.datetime.now(dt.timezone.utc)
    result = subprocess.run(
        command,
        cwd=plugin / "tests",
        env=environment,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        timeout=300,
    )
    completed = dt.datetime.now(dt.timezone.utc)
    raw = "COMMAND: " + " ".join(command) + "\n" + result.stdout + result.stderr
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(raw, encoding="utf-8")
    return result, started, completed


def prepare(side):
    root = ROOT / f"{side}-workdir"
    if root.exists():
        raise RuntimeError(f"Evaluation workdir already exists: {root}")
    plugin = root / "plugin-src/zxy-research"
    shutil.copytree(PACKAGES[side], plugin)
    shutil.copytree(WORKSPACE / "plugin-src/zxy-research/tests", plugin / "tests")
    shutil.copy2(ROOT / "test_native_child_recovery.py", plugin / "tests/test_native_child_recovery.py")
    shutil.copy2(ROOT / "test_quantitative_valuation.py", plugin / "tests/test_quantitative_valuation.py")
    shutil.copy2(WORKSPACE / "inputs/evo/native-child-collision-0.1.6/candidate-workdir/plugin-src/zxy-research/tests/test_evaluation_probes.py", plugin / "tests/test_evaluation_probes.py")
    shutil.copy2(WORKSPACE / "plugin-src/zxy-research/README.md", plugin / "README.md")
    shutil.copytree(WORKSPACE / "inputs/synthetic", root / "inputs/synthetic")
    return root, plugin


def main():
    catalog = WORKSPACE / "evaluation-cases-v4.json"
    cases = json.loads(catalog.read_text(encoding="utf-8"))["cases"]
    declared = {case["case_id"] for case in cases if case["split"] != "reserved"}
    if declared != set(CASES):
        raise RuntimeError(f"Case mapping mismatch: missing={declared-set(CASES)}, extra={set(CASES)-declared}")
    fixture = ROOT / "fixtures/supported-valuation.json"
    config = ROOT / "conditions/evaluation-config.json"
    budget = ROOT / "conditions/evaluation-budget.json"
    prompt = ROOT / "conditions/evaluation-prompt.txt"
    conditions = {
        "model": "matched-zxy-v4-protocol; deterministic=python-unittest; reserved=kimi-host-default",
        "input_sha256": hashlib.sha256(catalog.read_bytes() + fixture.read_bytes() + (ROOT / "test_quantitative_valuation.py").read_bytes() + (ROOT / "test_native_child_recovery.py").read_bytes()).hexdigest(),
        "config_sha256": sha(config),
        "budget_sha256": sha(budget),
        "prompt_sha256": sha(prompt),
    }
    attempts = []
    summaries = {}
    for side in ("baseline", "candidate"):
        root, plugin = prepare(side)
        full_log = ROOT / "full-suite" / f"{side}.log"
        full, full_started, full_completed = execute(
            [sys.executable, "-m", "unittest", "discover", "-v"], plugin, full_log, fixture,
        )
        summaries[side] = write(ROOT / "full-suite" / f"{side}.json", {
            "side": side,
            "package_id": PACKAGE_IDS[side],
            "command": [sys.executable, "-m", "unittest", "discover", "-v"],
            "returncode": full.returncode,
            "log_path": str(full_log),
            "log_sha256": sha(full_log),
            "started_at": full_started.isoformat(),
            "completed_at": full_completed.isoformat(),
        })
        print(f"full-suite {side}: returncode={full.returncode}", flush=True)
        for case in cases:
            case_id = case["case_id"]
            if case["split"] == "reserved":
                continue
            nodes = CASES[case_id]
            command = [sys.executable, "-m", "unittest", "-v", *nodes]
            log = ROOT / "attempts" / f"{case_id}-{side}.log"
            result, started, completed = execute(command, plugin, log, fixture)
            status = "passed" if result.returncode == 0 else "failed"
            artifact = write(ROOT / "attempts" / f"{case_id}-{side}.json", {
                "case_id": case_id,
                "side": side,
                "package_id": PACKAGE_IDS[side],
                "command": command,
                "returncode": result.returncode,
                "status": status,
                "log_path": str(log),
                "log_sha256": sha(log),
                "started_at": started.isoformat(),
                "completed_at": completed.isoformat(),
            })
            attempts.append({
                "attempt_id": f"deterministic-v4-{case_id}-{side}",
                "case_id": case_id,
                "side": side,
                "package_id": PACKAGE_IDS[side],
                "status": status,
                "evidence_label": "deterministic",
                "conditions": conditions,
                "checks": [{"check_id": node, "status": status} for node in nodes],
                "artifacts": [
                    {"artifact_id": f"{case_id}-{side}-log", "path": str(log), "sha256": sha(log)},
                    {"artifact_id": f"{case_id}-{side}-result", "path": str(artifact), "sha256": sha(artifact)},
                ],
                "started_at": started.isoformat(),
                "completed_at": completed.isoformat(),
                "execution_mode": "deterministic",
            })
            print(f"{case_id} {side}: {status}", flush=True)
    order = {(case["case_id"], side): index for index, case in enumerate(cases) for side in ("baseline", "candidate")}
    attempts.sort(key=lambda item: order[(item["case_id"], item["side"])])
    request = write(ROOT / "evaluation-development.json", {
        "schema_version": "zxy.evo-evaluation/v1",
        "signal_id": SIGNAL,
        "candidate_package_id": CANDIDATE,
        "baseline_package_id": BASELINE,
        "gate": "development",
        "evaluation_set_id": "zxy-research-v4",
        "attempts": attempts,
    })
    write(ROOT / "deterministic-summary.json", {
        "attempt_count": len(attempts),
        "full_suite": {side: str(path) for side, path in summaries.items()},
        "candidate_failures": [a["case_id"] for a in attempts if a["side"] == "candidate" and a["status"] != "passed"],
        "baseline_failures": [a["case_id"] for a in attempts if a["side"] == "baseline" and a["status"] != "passed"],
        "evaluation_request": str(request),
        "evaluation_request_sha256": sha(request),
    })
    print(f"Recorded {len(attempts)} attempts at {request}")


if __name__ == "__main__":
    main()
