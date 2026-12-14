from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from runtime.controller import Controller
from runtime.evo import EvoManager
from runtime.packaging import build_package, verify_package
from runtime.storage import sha256_bytes, sha256_file
from runtime.validation import ValidationError
from tests.controller_support import FixedClock, approved_config
from tests.support import CLI, RESOURCES


class EvoHarness(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.baseline_source = self.root / "baseline-source"
        self.make_package(self.baseline_source)
        self.manager = EvoManager(self.workspace, cwd=self.workspace, clock=FixedClock())
        self.baseline = self.manager.releases.adopt(self.baseline_source)
        self.evaluation_cases = self.workspace / "evaluation-cases.json"
        self.write_evaluation_cases()
        self.project = self.root / "research-project"
        self.state = self.project / ".research/runs/run-evidence/checkpoint.json"
        self.state.parent.mkdir(parents=True)
        self.state.write_text('{"state":"deterministic"}\n', encoding="utf-8")
        self.research_artifact = self.project / ".research/runs/run-evidence/attempts/attempt-1/artifact.json"
        self.research_artifact.parent.mkdir(parents=True)
        self.research_artifact.write_text('{"finding":"citation gap"}\n', encoding="utf-8")
        self.evidence_path = self.workspace / "evidence.json"
        self.write_json(self.evidence_path, {
            "schema_version": "zxy.evo-evidence/v1",
            "evidence_id": "evidence-citation-gap",
            "project_id": "synthetic-project",
            "project_root": str(self.project),
            "run_id": "run-evidence",
            "case_id": "synthetic-alder-fy2025",
            "package_id": self.baseline["release"]["package_id"],
            "state": {
                "state_id": "checkpoint-run-evidence",
                "path": ".research/runs/run-evidence/checkpoint.json",
                "sha256": sha256_file(self.state),
            },
            "artifacts": [{
                "artifact_id": "finding-artifact",
                "path": ".research/runs/run-evidence/attempts/attempt-1/artifact.json",
                "sha256": sha256_file(self.research_artifact),
            }],
            "observation": "A material citation was omitted.",
            "correction": "",
            "source_kind": "user_correction",
            "timestamp": "2026-01-15T00:00:00+00:00",
            "evidence_label": "deterministic",
        })

    def tearDown(self):
        self.temporary.cleanup()

    @staticmethod
    def write_json(path: Path, payload):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return path

    @staticmethod
    def make_package(root: Path, marker="baseline", version="0.1.0"):
        files = {
            "kimi.plugin.json": json.dumps({"name": "zxy", "version": version}),
            "agents/research-lead.md": marker,
            "commands/start.md": marker,
            "runtime/workflow.py": f"MARKER = {marker!r}\n",
            "skills/start/SKILL.md": marker,
        }
        for relative, content in files.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    def write_evaluation_cases(self, execution_mode="deterministic"):
        cases = []
        for case_id, split in (("dev-citation", "development"), ("reg-delivery", "regression"), ("reserved-citation", "reserved")):
            cases.append({
                "case_id": case_id,
                "version": "1",
                "split": split,
                "category": "evo-test",
                "execution_mode": execution_mode,
                "fixtures": [],
                "expected_behavior": ["Exercise the deterministic Evo contract."],
                "pass_criteria": ["Record the matched result."],
                "actual_results": {"status": "pending", "attempts": []},
            })
        self.write_json(self.evaluation_cases, {
            "schema_version": "zxy.evaluation-cases/v1",
            "evaluation_set_id": "evo-synthetic-v1",
            "split_policy": {},
            "actual_results_policy": "Synthetic deterministic contract checks only.",
            "cases": cases,
        })

    def capture(self):
        return self.manager.capture(self.evidence_path, "Correct the reusable citation gap.")

    def diagnose(self):
        signal = self.capture()
        signal_path = Path(self.manager.root) / "evidence" / signal["signal_id"] / "signal.json"
        diagnosis_path = self.workspace / "diagnosis.json"
        self.write_json(diagnosis_path, {
            "schema_version": "zxy.evo-diagnosis/v1",
            "signal_id": signal["signal_id"],
            "weakness_id": "material-citation-enforcement",
            "analyst_identity": "diagnosis-analyst",
            "reusable_weakness": "Material reported claims can omit exact citations.",
            "root_cause": "The source review prompt does not emphasize the citation gate.",
            "allowed_paths": ["kimi.plugin.json", "runtime/workflow.py"],
            "max_changed_files": 2,
            "max_changed_bytes": 10000,
            "development_case_ids": ["dev-citation"],
            "rationale": "A bounded prompt change can be compared on the same synthetic cases.",
        })
        diagnosis = self.manager.diagnose(signal_path, diagnosis_path)
        diagnosis_path = signal_path.parent / "diagnosis.json"
        return signal, signal_path, diagnosis, diagnosis_path

    def candidate(self):
        signal, signal_path, diagnosis, diagnosis_path = self.diagnose()
        staged = self.root / "candidate-source"
        shutil.copytree(self.baseline_source, staged)
        manifest_path = staged / "kimi.plugin.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["version"] = "0.1.1"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        (staged / "runtime/workflow.py").write_text("MARKER = 'candidate'\n", encoding="utf-8")
        baseline_files = {item["path"]: item for item in self.baseline["release"]["files"]}
        candidate_release = build_package(staged)
        candidate_files = {item["path"]: item for item in candidate_release["files"]}
        changes = []
        for path in ("kimi.plugin.json", "runtime/workflow.py"):
            changes.append({
                "path": path,
                "reason": "Bounded Evo candidate change",
                "before_sha256": baseline_files[path]["sha256"],
                "after_sha256": candidate_files[path]["sha256"],
            })
        changes_path = self.workspace / "changes.json"
        self.write_json(changes_path, {
            "schema_version": "zxy.evo-candidate-change/v1",
            "signal_id": signal["signal_id"],
            "diagnosis_id": diagnosis["diagnosis_id"],
            "baseline_package_id": self.baseline["release"]["package_id"],
            "changes": changes,
        })
        candidate = self.manager.create_candidate(
            signal_path, diagnosis_path, self.baseline_source, staged, changes_path,
        )
        return candidate, staged

    def atomic_candidate(self, file_count=7, allowed_paths=None, max_changed_bytes=10000, variation=""):
        signal = self.manager.capture(self.evidence_path, variation)
        signal_path = Path(self.manager.root) / "evidence" / signal["signal_id"] / "signal.json"
        paths = ["kimi.plugin.json", "agents/research-lead.md", "commands/start.md", "runtime/workflow.py", "skills/start/SKILL.md"]
        paths.extend(f"agents/atomic-{index}.md" for index in range(file_count - 5))
        diagnosis_path = self.workspace / "atomic-diagnosis.json"
        self.write_json(diagnosis_path, {
            "schema_version": "zxy.evo-diagnosis/v2",
            "signal_id": signal["signal_id"],
            "weakness_id": "atomic-candidate-governance",
            "analyst_identity": "diagnosis-analyst",
            "reusable_weakness": "Interrelated changes cannot be reviewed as one atomic candidate.",
            "root_cause": "The bounded candidate policy has no atomic multi-file mode.",
            "allowed_paths": allowed_paths or paths,
            "max_changed_files": file_count,
            "max_changed_bytes": max_changed_bytes,
            "development_case_ids": ["dev-citation"],
            "rationale": "Exercise an atomic candidate without weakening existing gates.",
            "candidate_mode": "atomic",
            "atomic_rationale": "All declared files implement and document one coordinated governance change.",
        })
        diagnosis = self.manager.diagnose(signal_path, diagnosis_path)
        staged = self.root / "atomic-candidate-source"
        if staged.exists():
            shutil.rmtree(staged)
        shutil.copytree(self.baseline_source, staged)
        for relative in paths:
            path = staged / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            if relative == "kimi.plugin.json":
                manifest = json.loads(path.read_text(encoding="utf-8"))
                manifest["version"] = "0.1.1"
                path.write_text(json.dumps(manifest), encoding="utf-8")
            else:
                path.write_text("atomic coordinated change\n", encoding="utf-8")
        baseline_files = {item["path"]: item for item in self.baseline["release"]["files"]}
        candidate_files = {item["path"]: item for item in build_package(staged)["files"]}
        changes = [{
            "path": path,
            "reason": "One coordinated atomic governance change",
            "before_sha256": baseline_files[path]["sha256"] if path in baseline_files else None,
            "after_sha256": candidate_files[path]["sha256"],
        } for path in paths]
        changes_path = self.workspace / "atomic-changes.json"
        self.write_json(changes_path, {
            "schema_version": "zxy.evo-candidate-change/v1",
            "signal_id": signal["signal_id"],
            "diagnosis_id": diagnosis["diagnosis_id"],
            "baseline_package_id": self.baseline["release"]["package_id"],
            "changes": changes,
        })
        candidate = self.manager.create_candidate(
            signal_path, signal_path.parent / "diagnosis.json", self.baseline_source, staged, changes_path,
        )
        return candidate, staged

    def evaluation(self, candidate=None, gate="final", candidate_pass=True, improve=True):
        candidate = candidate or self.candidate()[0]
        conditions = {
            "model": "deterministic-synthetic-runner",
            "input_sha256": "1" * 64,
            "config_sha256": "2" * 64,
            "budget_sha256": "3" * 64,
            "prompt_sha256": "4" * 64,
        }
        attempts = []
        for case_id in ("dev-citation", "reg-delivery", "reserved-citation"):
            if gate == "development" and case_id == "reserved-citation":
                continue
            for side in ("baseline", "candidate"):
                passed = side == "candidate" and candidate_pass
                if side == "baseline" and case_id == "reg-delivery":
                    passed = True
                if side == "baseline" and not improve:
                    passed = True
                artifact = self.workspace / "attempt-artifacts" / f"{case_id}-{side}.json"
                self.write_json(artifact, {"case_id": case_id, "side": side, "passed": passed})
                attempts.append({
                    "attempt_id": f"attempt-{case_id}-{side}",
                    "case_id": case_id,
                    "side": side,
                    "package_id": candidate["baseline_package_id"] if side == "baseline" else candidate["candidate_package_id"],
                    "status": "passed" if passed else "failed",
                    "evidence_label": "deterministic",
                    "conditions": conditions,
                    "checks": [{"check_id": "behavioral-pass-criteria", "status": "passed" if passed else "failed"}],
                    "artifacts": [{"artifact_id": f"{case_id}-{side}-result", "path": str(artifact), "sha256": sha256_file(artifact)}],
                    "started_at": "2026-01-15T00:00:00+00:00",
                    "completed_at": "2026-01-15T00:01:00+00:00",
                    "execution_mode": "deterministic",
                })
        path = self.workspace / f"evaluation-{gate}.json"
        self.write_json(path, {
            "schema_version": "zxy.evo-evaluation/v1",
            "signal_id": candidate["signal_id"],
            "candidate_package_id": candidate["candidate_package_id"],
            "baseline_package_id": candidate["baseline_package_id"],
            "gate": gate,
            "evaluation_set_id": "evo-synthetic-v1",
            "attempts": attempts,
        })
        return candidate, path

    def review(self, evaluation, status="approved"):
        review_path = self.workspace / "review.json"
        self.write_json(review_path, {
            "schema_version": "zxy.evo-review/v1",
            "evaluation_id": evaluation["evaluation_id"],
            "candidate_package_id": evaluation["candidate_package_id"],
            "evaluation_sha256": sha256_file(Path(evaluation["evaluation_path"])),
            "changes_sha256": evaluation["changes_sha256"],
            "reviewer_identity": "independent-evo-reviewer",
            "reviewer_agent_id": "deterministic-reviewer-agent",
            "reviewer_context_id": f"fresh-context-{evaluation['evaluation_id']}",
            "status": status,
            "findings": [],
            "evidence_label": "deterministic",
            "reviewed_at": "2026-01-15T00:02:00+00:00",
        })
        return review_path

    def initialize_run(self, project: Path, run_id: str, adopted):
        return Controller.init(
            project, run_id,
            RESOURCES / "base-company/brief.md",
            approved_config(project / "test-config.json"),
            RESOURCES / "base-company/source-snapshot.json",
            adopted["package_root"], adopted["release"]["package_id"], clock=FixedClock(),
        )


class EvoEvidenceAndCandidateTests(EvoHarness):
    def test_capture_retains_identities_deduplicates_and_detects_mutation(self):
        signal = self.capture()
        self.assertEqual(signal["evidence"]["run_id"], "run-evidence")
        self.assertEqual(signal["evidence"]["state"]["sha256"], sha256_file(self.state))
        self.assertEqual(signal["evidence"]["artifacts"][0]["sha256"], sha256_file(self.research_artifact))
        self.assertEqual(signal["command_observation"], "Correct the reusable citation gap.")
        self.assertEqual(self.capture(), signal)
        self.research_artifact.write_text("tampered", encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "hash-mismatched"):
            self.capture()

    def test_diagnosis_bounds_candidate_diff_and_version(self):
        candidate, staged = self.candidate()
        self.assertEqual(candidate["changed_paths"], ["kimi.plugin.json", "runtime/workflow.py"])
        self.assertEqual(candidate["release"]["version"], "0.1.1")
        verify_package(Path(candidate["candidate_root"]), candidate["release"])
        candidate_file = Path(candidate["candidate_root"]) / "candidate.json"
        self.assertEqual(json.loads(candidate_file.read_text(encoding="utf-8"))["candidate_package_id"], candidate["candidate_package_id"])
        manifest = json.loads((staged / "kimi.plugin.json").read_text(encoding="utf-8"))
        manifest["version"] = "0.1.0"
        (staged / "kimi.plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "version must be greater"):
            signal, signal_path, diagnosis, diagnosis_path = self.diagnose()
            self.manager.create_candidate(
                signal_path, diagnosis_path, self.baseline_source, staged,
                self.workspace / "changes.json",
            )

    def test_undeclared_candidate_change_blocks(self):
        candidate, staged = self.candidate()
        (staged / "skills/start/SKILL.md").write_text("undeclared", encoding="utf-8")
        signal_path = Path(self.manager.root) / "evidence" / candidate["signal_id"] / "signal.json"
        with self.assertRaisesRegex(ValidationError, "Declared Evo changes differ"):
            self.manager.create_candidate(
                signal_path, signal_path.parent / "diagnosis.json", self.baseline_source,
                staged, self.workspace / "changes.json",
            )
    def test_atomic_candidate_preserves_diff_whitelist_and_byte_gates(self):
        candidate, _ = self.atomic_candidate()
        self.assertEqual(candidate["candidate_mode"], "atomic")
        self.assertEqual(len(candidate["changed_paths"]), 7)
        verify_package(Path(candidate["candidate_root"]), candidate["release"])
        with self.assertRaisesRegex(ValidationError, "exactly match"):
            self.atomic_candidate(allowed_paths=[
                "kimi.plugin.json", "agents/research-lead.md", "commands/start.md", "runtime/workflow.py",
                "skills/start/SKILL.md", "agents/atomic-0.md", "agents/atomic-1.md", "agents/unused.md",
            ], variation="whitelist")
        with self.assertRaisesRegex(ValidationError, "max_changed_bytes"):
            self.atomic_candidate(max_changed_bytes=1, variation="bytes")
        with self.assertRaisesRegex(ValidationError, "max_changed_files"):
            self.atomic_candidate(file_count=25, variation="files")

    def test_atomic_diagnosis_requires_rationale_and_bounded_v2_retains_six_files(self):
        signal = self.capture()
        signal_path = Path(self.manager.root) / "evidence" / signal["signal_id"] / "signal.json"
        diagnosis_path = self.workspace / "invalid-atomic-diagnosis.json"
        payload = {
            "schema_version": "zxy.evo-diagnosis/v2",
            "signal_id": signal["signal_id"],
            "weakness_id": "atomic-candidate-governance",
            "analyst_identity": "diagnosis-analyst",
            "reusable_weakness": "Interrelated changes cannot be reviewed atomically.",
            "root_cause": "No atomic mode exists.",
            "allowed_paths": ["kimi.plugin.json"],
            "max_changed_files": 7,
            "max_changed_bytes": 10000,
            "development_case_ids": ["dev-citation"],
            "rationale": "Test diagnosis validation.",
            "candidate_mode": "atomic",
            "atomic_rationale": "",
        }
        self.write_json(diagnosis_path, payload)
        with self.assertRaisesRegex(ValidationError, "atomic_rationale"):
            self.manager.diagnose(signal_path, diagnosis_path)
        payload["candidate_mode"] = "bounded"
        payload["atomic_rationale"] = "Not used for bounded mode"
        self.write_json(diagnosis_path, payload)
        with self.assertRaisesRegex(ValidationError, "between 1 and 6"):
            self.manager.diagnose(signal_path, diagnosis_path)


class EvoEvaluationAndDecisionTests(EvoHarness):
    def test_matched_evaluation_passes_without_claiming_model_improvement(self):
        candidate, request = self.evaluation()
        result = self.manager.evaluate(Path(candidate["candidate_root"]), request)
        self.assertEqual(result["evaluation_status"], "passed")
        self.assertEqual(result["improved_case_ids"], ["dev-citation", "reserved-citation"])
        self.assertEqual(result["regression_case_ids"], [])
        self.assertEqual(result["model_improvement_status"], "pending")
        self.assertEqual(len(result["attempts"]), 6)
        self.assertEqual(self.manager.evaluate(Path(candidate["candidate_root"]), request), result)

    def test_condition_mismatch_and_failed_candidate_block_evaluation_pass(self):
        candidate, request = self.evaluation()
        payload = json.loads(request.read_text(encoding="utf-8"))
        payload["attempts"][-1]["conditions"]["prompt_sha256"] = "5" * 64
        self.write_json(request, payload)
        with self.assertRaisesRegex(ValidationError, "conditions are not matched"):
            self.manager.evaluate(Path(candidate["candidate_root"]), request)
        candidate_two, request_two = self.evaluation(candidate=candidate, candidate_pass=False)
        result = self.manager.evaluate(Path(candidate_two["candidate_root"]), request_two)
        self.assertEqual(result["evaluation_status"], "failed")
        self.assertEqual(result["candidate_failure_case_ids"], ["dev-citation", "reg-delivery", "reserved-citation"])

    def test_reserved_cases_run_only_once_at_final_gate(self):
        candidate, development_request = self.evaluation(gate="development")
        development = self.manager.evaluate(Path(candidate["candidate_root"]), development_request)
        self.assertNotIn("reserved-citation", development["attempts"][-1]["case_id"])
        candidate, final_request = self.evaluation(candidate=candidate)
        final = self.manager.evaluate(Path(candidate["candidate_root"]), final_request)
        self.assertEqual(final["gate"], "final")
        payload = json.loads(final_request.read_text(encoding="utf-8"))
        payload["attempts"][0]["attempt_id"] = "different-reserved-tuning-attempt"
        repeated = self.workspace / "repeated-final.json"
        self.write_json(repeated, payload)
        with self.assertRaisesRegex(ValidationError, "already been consumed"):
            self.manager.evaluate(Path(candidate["candidate_root"]), repeated)

    def test_reserved_usage_is_namespaced_and_legacy_record_stays_immutable(self):
        legacy_path = self.manager.root / "evaluations" / "reserved-usage.json"
        legacy = {
            "schema_version": "zxy.evo-reserved-usage/v1",
            "evaluation_set_id": "evo-synthetic-v1",
            "cases": {"reserved-citation": {"evaluation_id": "evaluation-old", "recorded_at": "2026-01-15T00:00:00+00:00"}},
        }
        self.write_json(legacy_path, legacy)
        original = legacy_path.read_bytes()
        v1_path, v1 = self.manager._reserved_usage("evo-synthetic-v1")
        self.assertEqual(v1, legacy)
        self.assertEqual(v1_path.name, "evo-synthetic-v1.json")
        self.assertNotEqual(v1_path, legacy_path)
        v2_path, v2 = self.manager._reserved_usage("evo-synthetic-v2")
        self.assertEqual(v2["cases"], {})
        self.assertEqual(v2_path.name, "evo-synthetic-v2.json")
        with self.assertRaisesRegex(ValidationError, "safe identifier"):
            self.manager._reserved_usage("../outside")
        self.assertEqual(legacy_path.read_bytes(), original)

    def test_live_model_case_rejects_deterministic_evidence(self):
        self.write_evaluation_cases(execution_mode="live-model")
        candidate, request = self.evaluation()
        payload = json.loads(request.read_text(encoding="utf-8"))
        for attempt in payload["attempts"]:
            attempt["execution_mode"] = "live-model"
        self.write_json(request, payload)
        with self.assertRaisesRegex(ValidationError, "Live-model cases require live"):
            self.manager.evaluate(Path(candidate["candidate_root"]), request)

    def test_review_binds_exact_evaluation_diff_and_independence(self):
        candidate, request = self.evaluation()
        evaluation = self.manager.evaluate(Path(candidate["candidate_root"]), request)
        review_path = self.review(evaluation)
        review = self.manager.record_review(evaluation["evaluation_path"], review_path)
        self.assertEqual(review["status"], "approved")
        payload = json.loads(review_path.read_text(encoding="utf-8"))
        payload["evaluation_sha256"] = "0" * 64
        self.write_json(review_path, payload)
        with self.assertRaisesRegex(ValidationError, "exact evaluation and candidate diff"):
            self.manager.record_review(evaluation["evaluation_path"], review_path)
        payload["evaluation_sha256"] = sha256_file(Path(evaluation["evaluation_path"]))
        payload["reviewer_identity"] = "diagnosis-analyst"
        self.write_json(review_path, payload)
        with self.assertRaisesRegex(ValidationError, "independent"):
            self.manager.record_review(evaluation["evaluation_path"], review_path)

    def test_reviewer_context_cannot_be_reused_for_another_evaluation(self):
        candidate, first_request = self.evaluation(gate="development")
        first = self.manager.evaluate(Path(candidate["candidate_root"]), first_request)
        self.manager.record_review(first["evaluation_path"], self.review(first))
        candidate, second_request = self.evaluation(candidate=candidate, gate="development")
        payload = json.loads(second_request.read_text(encoding="utf-8"))
        for attempt in payload["attempts"]:
            attempt["attempt_id"] += "-second"
        second_request = self.workspace / "evaluation-development-second.json"
        self.write_json(second_request, payload)
        second = self.manager.evaluate(Path(candidate["candidate_root"]), second_request)
        review_path = self.review(second)
        review = json.loads(review_path.read_text(encoding="utf-8"))
        review["reviewer_context_id"] = f"fresh-context-{first['evaluation_id']}"
        self.write_json(review_path, review)
        with self.assertRaisesRegex(ValidationError, "context must be fresh"):
            self.manager.record_review(second["evaluation_path"], review_path)

    def test_development_evaluation_cannot_be_adopted_before_final_gate(self):
        candidate, request = self.evaluation(gate="development")
        evaluation = self.manager.evaluate(Path(candidate["candidate_root"]), request)
        self.manager.record_review(evaluation["evaluation_path"], self.review(evaluation))
        with self.assertRaisesRegex(ValidationError, "passing final evaluation"):
            self.manager.decide(
                evaluation["evaluation_path"], Path(evaluation["evaluation_path"]).parent / "review.json",
                candidate["candidate_root"], "adopt", "Attempt adoption before the reserved final gate.",
                self.baseline["release"]["package_id"],
            )
        self.assertEqual(self.manager.releases.active()["release"]["package_id"], self.baseline["release"]["package_id"])

    def test_adoption_exact_hash_old_new_run_binding_and_rollback(self):
        adopted_baseline = self.manager.releases.active()
        old_project = self.root / "old-project"
        self.initialize_run(old_project, "old-run", adopted_baseline)
        old = Controller(old_project, "old-run", clock=FixedClock())
        candidate, request = self.evaluation()
        evaluation = self.manager.evaluate(Path(candidate["candidate_root"]), request)
        review_path = self.review(evaluation)
        self.manager.record_review(evaluation["evaluation_path"], review_path)
        recorded_review = Path(evaluation["evaluation_path"]).parent / "review.json"
        decision = self.manager.decide(
            evaluation["evaluation_path"], recorded_review, candidate["candidate_root"], "adopt",
            "Adopt the deterministic synthetic candidate; model improvement remains pending.",
            self.baseline["release"]["package_id"],
        )
        self.assertEqual(decision["active_package_id"], candidate["candidate_package_id"])
        self.assertEqual(decision["model_improvement_status"], "pending")
        self.assertEqual(self.manager.releases.active()["release"]["package_id"], candidate["candidate_package_id"])
        with self.assertRaisesRegex(ValidationError, "explicit validated migration"):
            old.resume()
        new_project = self.root / "new-project"
        adopted_candidate = self.manager.releases.active()
        self.initialize_run(new_project, "candidate-run", adopted_candidate)
        candidate_run = Controller(new_project, "candidate-run", clock=FixedClock())
        self.assertEqual(candidate_run.resume()["recovery"], "validated")
        rollback = self.manager.rollback(
            decision["rollback_path"], "Deterministic rollback verification.", candidate["candidate_package_id"],
        )
        self.assertEqual(rollback["active_package_id"], self.baseline["release"]["package_id"])
        self.assertEqual(old.resume()["recovery"], "validated")
        with self.assertRaisesRegex(ValidationError, "explicit validated migration"):
            candidate_run.resume()

    def test_retention_after_failed_evaluation_never_changes_active_release(self):
        candidate, request = self.evaluation(candidate_pass=False)
        evaluation = self.manager.evaluate(Path(candidate["candidate_root"]), request)
        review_path = self.review(evaluation, status="rejected")
        self.manager.record_review(evaluation["evaluation_path"], review_path)
        recorded_review = Path(evaluation["evaluation_path"]).parent / "review.json"
        retained = self.manager.decide(
            evaluation["evaluation_path"], recorded_review, candidate["candidate_root"], "retain",
            "Candidate failed matched behavioral pass criteria.", self.baseline["release"]["package_id"],
        )
        self.assertEqual(retained["decision"], "retain")
        self.assertEqual(self.manager.releases.active()["release"]["package_id"], self.baseline["release"]["package_id"])
        with self.assertRaisesRegex(ValidationError, "passed matched evaluation"):
            self.manager.decide(
                evaluation["evaluation_path"], recorded_review, candidate["candidate_root"], "adopt",
                "Attempt to adopt a failed candidate.", self.baseline["release"]["package_id"],
            )

    def test_atomic_candidate_requires_the_same_evaluation_review_and_adoption_gates(self):
        candidate, request = self.evaluation(candidate=self.atomic_candidate()[0], gate="development")
        development = self.manager.evaluate(Path(candidate["candidate_root"]), request)
        self.assertEqual(development["evaluation_status"], "passed")
        with self.assertRaisesRegex(ValidationError, "passing final evaluation"):
            self.manager.decide(
                development["evaluation_path"], self.review(development), candidate["candidate_root"],
                "adopt", "Attempt atomic adoption before final evaluation.", self.baseline["release"]["package_id"],
            )
        candidate, final_request = self.evaluation(candidate=candidate)
        final = self.manager.evaluate(Path(candidate["candidate_root"]), final_request)
        self.manager.record_review(final["evaluation_path"], self.review(final))
        decision = self.manager.decide(
            final["evaluation_path"], Path(final["evaluation_path"]).parent / "review.json",
            candidate["candidate_root"], "adopt", "Verify atomic gates in an isolated synthetic release store.",
            self.baseline["release"]["package_id"],
        )
        self.assertEqual(decision["active_package_id"], candidate["candidate_package_id"])

    def test_untested_candidate_hash_never_changes_active_release(self):
        candidate, passing_request = self.evaluation()
        passing = self.manager.evaluate(Path(candidate["candidate_root"]), passing_request)
        passing_review = self.review(passing)
        self.manager.record_review(passing["evaluation_path"], passing_review)
        (Path(candidate["candidate_root"]) / "runtime/workflow.py").write_text("untested", encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "exact tested and reviewed hash"):
            self.manager.decide(
                passing["evaluation_path"], Path(passing["evaluation_path"]).parent / "review.json",
                candidate["candidate_root"], "adopt", "Attempt an untested hash.",
                self.baseline["release"]["package_id"],
            )
        self.assertEqual(self.manager.releases.active()["release"]["package_id"], self.baseline["release"]["package_id"])


class EvoCliTests(EvoHarness):
    def run_cli(self, cwd, *arguments):
        return subprocess.run(
            ["python", str(CLI), *arguments], cwd=cwd, text=True, capture_output=True,
        )

    def test_capture_requires_explicit_evidence_and_development_working_directory(self):
        result = self.run_cli(
            self.workspace, "evo-capture", "--workspace-root", str(self.workspace),
            "--evidence", str(self.evidence_path), "--observation", "CLI observation",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["operation"], "evo-capture")
        self.assertEqual(payload["command_observation"], "CLI observation")
        rejected = self.run_cli(
            self.root, "evo-capture", "--workspace-root", str(self.workspace),
            "--evidence", str(self.evidence_path),
        )
        self.assertEqual(rejected.returncode, 2)
        self.assertIn("development workspace", json.loads(rejected.stderr)["error"])


if __name__ == "__main__":
    unittest.main()
