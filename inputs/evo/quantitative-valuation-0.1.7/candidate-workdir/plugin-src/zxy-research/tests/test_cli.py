from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tests.support import CLI, PLUGIN_ROOT, RESOURCES, WORKSPACE, load_json, make_spec, write_json
from tests.controller_support import ControllerHarness


class FoundationCliTests(unittest.TestCase):
    def run_cli(self, *arguments):
        return subprocess.run(["python", str(CLI), *arguments], cwd=WORKSPACE, text=True, capture_output=True)

    def test_calculate_operation(self):
        expected = load_json("base-company/data/expected-calculations.json")["calculations"][1]
        with tempfile.TemporaryDirectory() as temporary:
            request = write_json(Path(temporary) / "request.json", {
                "schema_version": "zxy.calculation-request/v1",
                "calculation": make_spec(expected),
            })
            result = self.run_cli("calculate", "--request", str(request))
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["operation"], "calculate")
        self.assertEqual(payload["calculation"]["result"], "0.43")

    def test_recalculate_operation_reports_wrong_analyst_values(self):
        expected_items = load_json("base-company/data/expected-calculations.json")["calculations"]
        expected = {item["formula_id"]: item for item in expected_items}
        defective = load_json("defective-candidates/wrong-calculations.json")["calculations"]
        defective = {item["formula_id"]: item for item in defective}
        specifications = [make_spec(expected[name]) for name in ("growth", "gross_margin", "current_ratio")]
        analysts = []
        for specification in specifications:
            analyst = dict(specification)
            analyst["result"] = defective[specification["formula_id"]]["claimed_result"]
            analysts.append(analyst)
        with tempfile.TemporaryDirectory() as temporary:
            request = write_json(Path(temporary) / "request.json", {
                "schema_version": "zxy.recalculation-request/v1",
                "analyst_calculations": analysts,
                "specifications": specifications,
            })
            result = self.run_cli("recalculate", "--request", str(request))
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["status"], "findings")
        self.assertEqual(payload["mismatch_count"], 3)

    def test_expected_validation_rejection_is_json_exit_two(self):
        with tempfile.TemporaryDirectory() as temporary:
            request = write_json(Path(temporary) / "request.json", {"schema_version": "unknown"})
            result = self.run_cli("calculate", "--request", str(request))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)["status"], "rejected")


class ControllerCliTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.harness = ControllerHarness(self.root, run_id="cli-run")

    def tearDown(self):
        self.temporary.cleanup()

    def run_cli(self, *arguments, expected=0):
        result = subprocess.run(
            ["python", str(CLI), *arguments], cwd=WORKSPACE, text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        return json.loads(result.stdout if expected == 0 else result.stderr)

    def common(self, operation, *arguments, expected=0):
        return self.run_cli(
            operation, "--project-root", str(self.root), "--run-id", self.harness.run_id,
            *arguments, expected=expected,
        )

    def initialize(self, adopted=None):
        return self.common(
            "init",
            "--brief", str(RESOURCES / "base-company/brief.md"),
            "--config", str(self.harness.config_path),
            "--input", str(RESOURCES / "base-company/source-snapshot.json"),
            "--package", str(adopted["package_root"] if adopted else PLUGIN_ROOT / "kimi.plugin.json"),
            "--package-id", adopted["release"]["package_id"] if adopted else self.harness.package_id,
        )

    def dispatch(self):
        return self.common("dispatch", "--expected-revision", str(self.harness.revision()))

    def submit(self, dispatched):
        return self.harness.submit(
            dispatched,
            submitter=lambda revision, report: self.common(
                "submit", "--expected-revision", str(revision), "--report", str(report),
            ),
        )

    def test_init_status_pause_resume_cancel_and_stable_rejection(self):
        initialized = self.initialize()
        self.assertEqual(initialized["status"], "ACTIVE")
        self.assertEqual(initialized["revision"], 0)
        self.assertEqual(self.common("status")["phase"], "SOURCE_COLLECTION")
        self.assertEqual(self.common("next")["next"]["role"], "data-researcher")
        rejected = self.common("dispatch", "--expected-revision", "9", expected=2)
        self.assertEqual(rejected["status"], "rejected")
        dispatched = self.dispatch()
        self.assertEqual(dispatched["revision"], 1)
        paused = self.common("pause", "--expected-revision", "1")
        self.assertEqual(paused["status"], "PAUSED")
        resumed = self.common("resume", "--expected-revision", "2")
        self.assertEqual(resumed["status"], "ACTIVE")
        cancelled = self.common("cancel", "--expected-revision", "3")
        self.assertEqual(cancelled["status"], "CANCELLED")
        terminal = self.common("resume")
        self.assertEqual(terminal["outcome"], cancelled["outcome"])

    def test_update_command_deduplicates_trigger(self):
        arguments = (
            "update", "--project-root", str(self.root),
            "--trigger", str(RESOURCES / "new-quarter/trigger-manifest.json"),
            "--previous-outputs", str(RESOURCES / "base-company/previous-outputs.json"),
            "--original-snapshot", str(RESOURCES / "base-company/source-snapshot.json"),
            "--original-run-id", "original-cli-run",
        )
        created = self.run_cli(*arguments)
        self.assertTrue(created["created"])
        self.assertEqual(created["case"]["invalidated_artifact_ids"], [
            "financial-base", "valuation-base", "candidate-base", "review-base",
        ])
        existing = self.run_cli(*arguments)
        self.assertFalse(existing["created"])
        self.assertEqual(existing["case"], created["case"])

    def test_release_adoption_and_migration_through_cli(self):
        release_root = self.root / "evolution"
        adopted_one = self.run_cli(
            "adopt-release", "--release-root", str(release_root), "--package-root", str(PLUGIN_ROOT),
        )
        active = self.run_cli("active-release", "--release-root", str(release_root))
        self.assertEqual(active["release"], adopted_one["release"])
        self.initialize(adopted_one)
        source_two = self.root / "package-two"
        shutil.copytree(
            PLUGIN_ROOT, source_two,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "tests", "resources"),
        )
        (source_two / "runtime/release-marker.txt").write_text("release-two")
        adopted_two = self.run_cli(
            "adopt-release", "--release-root", str(release_root), "--package-root", str(source_two),
        )
        self.assertNotEqual(adopted_two["release"]["package_id"], adopted_one["release"]["package_id"])
        rejected = self.common("resume", expected=2)
        self.assertIn("explicit validated migration", rejected["error"])
        checkpoint = self.harness.checkpoint()
        migration = {
            "schema_version": "zxy.release-migration/v1",
            "run_id": self.harness.run_id,
            "from_package_id": adopted_one["release"]["package_id"],
            "to_package_id": adopted_two["release"]["package_id"],
            "input_sha256": checkpoint["input_sha256"],
            "config_sha256": checkpoint["config_sha256"],
            "status": "validated",
            "checks": [{"check_id": "cli-regression", "status": "passed"}],
            "approved_by": "cli-release-reviewer",
        }
        migration_path = self.root / "migration.json"
        migration_path.write_text(json.dumps(migration))
        migrated = self.common(
            "migrate", "--expected-revision", "0",
            "--package-root", adopted_two["package_root"], "--migration", str(migration_path),
        )
        self.assertEqual(migrated["package_id"], adopted_two["release"]["package_id"])
        self.assertEqual(self.common("resume")["recovery"], "validated")

    def test_full_controller_workflow_through_cli(self):
        self.initialize()
        for role in ("data-researcher", "business-analyst", "financial-analyst", "valuation-analyst"):
            dispatched = self.dispatch()
            self.assertEqual(dispatched["request"]["role"], role)
            submitted = self.submit(dispatched)
            self.assertEqual(submitted["delivery_status"], "committed")
        integrated = self.harness.integrate(
            submitter=lambda revision, candidate, report: self.common(
                "integrate", "--expected-revision", str(revision),
                "--candidate", str(candidate), "--report", str(report),
            )
        )
        self.assertEqual(integrated["phase"], "REVIEW")
        for expected_round in (1, 2):
            dispatched = self.dispatch()
            self.assertEqual(dispatched["request"]["role"], "critic-lead")
            self.assertEqual(dispatched["request"]["round"], expected_round)
            self.submit(dispatched)
            review = self.common(
                "complete-review", "--expected-revision", str(self.harness.revision()),
            )
            self.assertEqual(review["review_status"], "clean")
        self.assertEqual(self.harness.checkpoint()["phase"], "AWAITING_HUMAN_APPROVAL")
        manifest = self.harness.write_final_manifest()
        verified = self.common("verify-package", "--manifest", str(manifest))
        self.assertEqual(verified["package_status"], "verified")
        approved = self.common(
            "approve", "--expected-revision", str(self.harness.revision()),
            "--manifest", str(manifest), "--identity", "cli-human-reviewer",
        )
        self.assertEqual(approved["status"], "COMPLETED")
        self.assertEqual(approved["outcome"]["financial_conclusion"], "negative")
        self.assertEqual(approved["approval"]["identity"], "cli-human-reviewer")

    def test_time_limited_finalize_and_deadline_operations_through_cli(self):
        self.initialize()
        dispatched = self.dispatch()
        self.assertIn("effective_deadline_at", dispatched)
        report = self.harness.write_time_limited_report()
        finalized = self.common(
            "finalize", "--expected-revision", str(self.harness.revision()), "--report", str(report),
        )
        self.assertEqual(finalized["status"], "COMPLETED")
        self.assertEqual(finalized["outcome"]["workflow_status"], "time_limited")
        terminal = self.common("enforce-deadline")
        self.assertEqual(terminal["status"], "COMPLETED")
        self.assertIsNone(terminal["next"])


if __name__ == "__main__":
    unittest.main()
