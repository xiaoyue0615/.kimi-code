from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest

from runtime.controller import ANALYST_ROLES, Controller
from runtime.validation import ValidationError
from tests.controller_support import ControllerHarness


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.harness = ControllerHarness(self.root)

    def tearDown(self):
        self.temporary.cleanup()

    def test_prerequisites_native_identities_and_persisted_timestamps(self):
        self.harness.init()
        initial = self.harness.checkpoint()
        self.assertEqual(initial["revision"], 0)
        self.assertEqual(self.harness.controller.next()["next"]["role"], "data-researcher")
        self.harness.clock.advance(minutes=1)
        dispatched = self.harness.dispatch("data-researcher")
        request = dispatched["request"]
        self.assertEqual(request["state_revision"], 0)
        self.assertEqual(request["output_path"], f"attempts/{request['attempt_id']}/artifact.json")
        self.assertGreater(self.harness.checkpoint()["updated_at"], initial["updated_at"])
        with self.assertRaises(ValidationError):
            self.harness.controller.dispatch(self.harness.revision())
        self.harness.submit(dispatched)
        for role in ANALYST_ROLES[1:]:
            action = self.harness.controller.next()["next"]
            self.assertEqual(action["role"], role)
            dispatched = self.harness.dispatch(role)
            if role == "valuation-analyst":
                self.assertEqual(len(dispatched["request"]["dependencies"]), 2)
            self.harness.submit(dispatched)
        self.assertEqual(self.harness.controller.next()["next"]["operation"], "integrate")
        self.assertEqual(len(self.harness.checkpoint()["native_child_ids"]), 4)

    def test_stale_duplicate_and_hash_mismatched_deliveries_are_quarantined(self):
        self.harness.init()
        dispatched = self.harness.dispatch("data-researcher")
        original_revision = dispatched["revision"]
        report_path = self.harness.deliveries / "data.report.json"
        self.harness.submit(dispatched)
        committed_revision = self.harness.revision()
        duplicate = self.harness.controller.submit(original_revision, self.harness.last_report_path)
        self.assertEqual(duplicate["delivery_status"], "quarantined")
        self.assertEqual(duplicate["revision"], committed_revision)
        stale = self.harness.controller.submit(committed_revision, self.harness.last_report_path)
        self.assertEqual(stale["delivery_status"], "quarantined")
        self.assertEqual(self.harness.revision(), committed_revision)
        self.harness.dispatch("business-analyst")
        active_revision = self.harness.revision()
        self.harness.last_artifact_path.write_bytes(b"{}")
        mismatch = self.harness.controller.submit(active_revision, self.harness.last_report_path)
        self.assertEqual(mismatch["delivery_status"], "quarantined")
        self.assertIn("SHA-256", mismatch["reason"])
        self.assertEqual(self.harness.revision(), active_revision)
        self.assertEqual(self.harness.checkpoint()["repair_usage"]["business-analyst"], 0)
        self.assertTrue(list((self.harness.controller.store.root / "quarantine").glob("*.json")))

    def test_worker_identity_mismatches_and_malformed_artifacts_do_not_commit(self):
        self.harness.init()
        dispatched = self.harness.dispatch("data-researcher")
        revision = self.harness.revision()
        mismatches = (
            ("request_id", "request-stale"),
            ("attempt_id", "attempt-stale"),
            ("package_id", "package-stale"),
            ("input_snapshot_id", "snapshot-stale"),
            ("state_revision", 99),
            ("dependencies", ["uncommitted-artifact"]),
        )
        for field, value in mismatches:
            with self.subTest(field=field):
                result = self.harness.submit(
                    dispatched, report_override={field: value}, expected_revision=revision,
                )
                self.assertEqual(result["delivery_status"], "quarantined")
                self.assertEqual(result["revision"], revision)
        artifact_mismatch = self.harness.submit(
            dispatched, artifact_override={"package_id": "package-stale"},
            expected_revision=revision,
        )
        self.assertEqual(artifact_mismatch["delivery_status"], "quarantined")

        def malformed(expected_revision, report_path):
            artifact_path = self.harness.last_artifact_path
            malformed_bytes = b'{"incomplete":'
            artifact_path.write_bytes(malformed_bytes)
            report = json.loads(report_path.read_text())
            report["artifact_sha256"] = hashlib.sha256(malformed_bytes).hexdigest()
            report_path.write_text(json.dumps(report))
            return self.harness.controller.submit(expected_revision, report_path)

        malformed_result = self.harness.submit(
            dispatched, expected_revision=revision, submitter=malformed,
        )
        self.assertEqual(malformed_result["delivery_status"], "quarantined")
        self.assertEqual(self.harness.revision(), revision)
        committed = self.harness.submit(dispatched, expected_revision=revision)
        self.assertEqual(committed["delivery_status"], "committed")

    def test_pause_at_collection_boundary_resume_and_terminal_cancel(self):
        self.harness.init()
        dispatched = self.harness.dispatch("data-researcher")
        paused = self.harness.controller.pause(self.harness.revision())
        self.assertEqual(paused["status"], "PAUSED")
        self.assertIsNotNone(paused["active_request_id"])
        blocked = self.harness.controller.dispatch(self.harness.revision())
        self.assertEqual(blocked["status"], "PAUSED")
        self.assertIsNone(blocked["request"])
        submitted = self.harness.submit(dispatched)
        self.assertEqual(submitted["status"], "PAUSED")
        resumed = self.harness.controller.resume_paused(self.harness.revision())
        self.assertEqual(resumed["status"], "ACTIVE")
        self.assertEqual(resumed["next"]["role"], "business-analyst")
        cancelled = self.harness.controller.cancel(self.harness.revision())
        self.assertEqual(cancelled["status"], "CANCELLED")
        reused = self.harness.controller.resume()
        self.assertEqual(reused["outcome"], cancelled["outcome"])
        self.assertIsNone(reused["next"])

    def test_two_threads_with_same_revision_yield_exactly_one_dispatch(self):
        self.harness.init()
        barrier = threading.Barrier(2)
        outcomes = []
        errors = []

        def dispatch():
            controller = Controller(self.root, self.harness.run_id, clock=self.harness.clock)
            barrier.wait()
            try:
                outcomes.append(controller.dispatch(0))
            except ValidationError as exc:
                errors.append(str(exc))

        threads = [threading.Thread(target=dispatch) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(outcomes), 1)
        self.assertEqual(len(errors), 1)
        checkpoint = self.harness.checkpoint()
        self.assertEqual(checkpoint["revision"], 1)
        self.assertEqual(len(checkpoint["requests"]), 1)

    def test_task_wait_budget_measures_dispatch_to_collection(self):
        self.harness.init()
        dispatched = self.harness.dispatch("data-researcher")
        self.harness.clock.advance(minutes=11)
        result = self.harness.submit(dispatched)
        self.assertEqual(result["status"], "ACTIVE")
        self.assertTrue(result["finalization_required"])
        self.assertIn("Task wait budget", self.harness.checkpoint()["finalization_reason"])
        checkpoint = self.harness.checkpoint()
        self.assertEqual(checkpoint["phase"], "INTEGRATION")
        self.assertEqual(self.harness.controller.next()["next"]["operation"], "finalize")

    def test_unlimited_overall_and_task_budgets_do_not_force_finalization(self):
        config = json.loads(self.harness.config_path.read_text(encoding="utf-8"))
        config["budgets"]["total_elapsed_minutes"] = None
        config["budgets"]["task_wait_minutes"] = None
        self.harness.config_path.write_text(json.dumps(config), encoding="utf-8")
        self.harness.init()
        checkpoint = self.harness.checkpoint()
        self.assertIsNone(checkpoint["budgets"]["total_elapsed_minutes"])
        self.assertIsNone(checkpoint["budgets"]["task_wait_minutes"])
        status = self.harness.controller.status()
        self.assertIsNone(status["deadline_at"])
        self.assertIsNone(status["remaining_seconds"])
        dispatched = self.harness.dispatch("data-researcher")
        self.assertEqual(dispatched["scope"], "full")
        self.assertIsNone(dispatched["effective_task_seconds"])
        self.assertIsNone(dispatched["effective_deadline_at"])
        self.harness.clock.advance(minutes=61)
        result = self.harness.submit(dispatched)
        self.assertFalse(result["finalization_required"])
        self.assertEqual(result["status"], "ACTIVE")
        self.assertEqual(self.harness.checkpoint()["phase"], "ANALYSIS")
        self.assertNotIn("finalization_reason", self.harness.checkpoint())
        self.assertEqual(self.harness.controller.next()["next"]["role"], "business-analyst")
        revision = self.harness.revision()
        enforced = self.harness.controller.enforce_deadline()
        self.assertEqual(enforced["status"], "ACTIVE")
        self.assertEqual(enforced["revision"], revision)

    def test_unlimited_overall_budget_allows_late_package_approval(self):
        config = json.loads(self.harness.config_path.read_text(encoding="utf-8"))
        config["budgets"]["total_elapsed_minutes"] = None
        config["budgets"]["task_wait_minutes"] = None
        self.harness.config_path.write_text(json.dumps(config), encoding="utf-8")
        self.harness.prepare_awaiting_approval()
        manifest = self.harness.write_final_manifest()
        self.harness.clock.advance(minutes=1000)
        verified = self.harness.controller.verify_package(manifest)
        self.assertEqual(verified["package_status"], "verified")
        approved = self.harness.controller.approve(self.harness.revision(), manifest, "reviewer")
        self.assertEqual(approved["status"], "COMPLETED")
        self.assertEqual(approved["outcome"]["workflow_status"], "verified")

    def test_total_elapsed_budget_blocks_late_approval(self):
        self.harness.prepare_awaiting_approval()
        manifest = self.harness.write_final_manifest()
        verified = self.harness.controller.verify_package(manifest)
        self.assertEqual(verified["package_status"], "verified")
        self.harness.clock.advance(minutes=31)
        result = self.harness.controller.approve(self.harness.revision(), manifest, "reviewer")
        self.assertEqual(result["status"], "EXHAUSTED")
        self.assertIsNone(result["approval"])
        self.assertIsNone(result["final_manifest"])
        self.assertEqual(self.harness.checkpoint()["phase"], "AWAITING_HUMAN_APPROVAL")

    def test_final_package_validation_precedes_approval_and_negative_can_complete(self):
        self.harness.prepare_awaiting_approval()
        payload = self.harness.final_manifest()
        payload["executed_checks"] = [
            check for check in payload["executed_checks"] if check["check_id"] != "final-package-validation"
        ]
        invalid = self.harness.write_final_manifest(payload)
        with self.assertRaises(ValidationError):
            self.harness.controller.verify_package(invalid)
        self.assertEqual(self.harness.checkpoint()["status"], "ACTIVE")
        manifest = self.harness.write_final_manifest()
        self.harness.clock.advance(minutes=1)
        approved = self.harness.controller.approve(self.harness.revision(), manifest, "human-reviewer")
        self.assertEqual(approved["status"], "COMPLETED")
        self.assertEqual(approved["outcome"]["workflow_status"], "verified")
        self.assertEqual(approved["outcome"]["financial_conclusion"], "negative")
        checkpoint = self.harness.checkpoint()
        self.assertEqual(checkpoint["phase"], "DELIVERED")
        approved_bytes = self.harness.controller.store.read_artifact(checkpoint["final_manifest"])
        approved_path = self.harness.deliveries / "approved-manifest.json"
        approved_path.write_bytes(approved_bytes)
        verified = self.harness.controller.verify_package(approved_path)
        self.assertEqual(verified["package_status"], "verified")
        self.assertGreater(checkpoint["updated_at"], checkpoint["created_at"])

    def test_final_manifest_identity_review_report_and_approval_gaps_block(self):
        self.harness.prepare_awaiting_approval()
        revision = self.harness.revision()
        base = self.harness.final_manifest()
        mutations = (
            ("calculations", "calculation_artifact_ids", []),
            ("reviews", "review_rounds", []),
            ("report", "report_sha256s", {"narrative": "0" * 64}),
            ("workflow", "workflow_status", "incomplete"),
            ("approval", "human_approval_identity", "premature-reviewer"),
        )
        for name, field, value in mutations:
            with self.subTest(name=name):
                payload = json.loads(json.dumps(base))
                payload[field] = value
                if name == "approval":
                    payload["human_approved_at"] = self.harness.clock().isoformat()
                path = self.harness.write_final_manifest(payload)
                with self.assertRaises(ValidationError):
                    self.harness.controller.verify_package(path)
                self.assertEqual(self.harness.revision(), revision)
                self.assertEqual(self.harness.checkpoint()["status"], "ACTIVE")
        valid = self.harness.write_final_manifest(base)
        self.assertEqual(self.harness.controller.verify_package(valid)["package_status"], "verified")

    def test_default_budgets_are_frozen_at_initialization(self):
        self.harness.init()
        checkpoint = self.harness.checkpoint()
        self.assertEqual(checkpoint["budgets"], {
            "review_rounds": 3,
            "repair_allowance_per_task": 1,
            "task_wait_minutes": 10,
            "total_elapsed_minutes": 30,
        })
        self.assertEqual(checkpoint["repair_usage"], {role: 0 for role in ANALYST_ROLES})

    def test_budget_caps_dynamic_deadlines_and_finalization_reserve(self):
        self.harness.init()
        self.harness.clock.advance(minutes=22)
        dispatched = self.harness.dispatch("data-researcher")
        self.assertEqual(dispatched["scope"], "essential")
        self.assertEqual(dispatched["effective_task_seconds"], 3 * 60)
        self.harness.submit(dispatched)
        self.harness.clock.advance(minutes=3, seconds=1)
        blocked = self.harness.controller.dispatch(self.harness.revision())
        self.assertIsNone(blocked["request"])
        self.assertEqual(blocked["next"]["operation"], "finalize")

    def test_budgets_above_approved_maxima_are_rejected(self):
        maxima = {
            "review_rounds": 3,
            "repair_allowance_per_task": 1,
            "task_wait_minutes": 10,
            "total_elapsed_minutes": 30,
        }
        for name, maximum in maxima.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                harness = ControllerHarness(root)
                config = json.loads(harness.config_path.read_text(encoding="utf-8"))
                config["budgets"][name] = maximum + 1
                config_path = root / "config.json"
                config_path.write_text(json.dumps(config))
                with self.assertRaisesRegex(ValidationError, "approved maximum"):
                    harness.init(config_path=config_path)

    def test_time_limited_finalization_cancels_active_request_and_commits_manifest(self):
        self.harness.prepare_analysts()
        self.harness.clock.advance(minutes=26)
        self.assertEqual(self.harness.controller.next()["next"]["operation"], "finalize")
        report = self.harness.write_time_limited_report()
        finalized = self.harness.controller.finalize(self.harness.revision(), report)
        self.assertEqual(finalized["status"], "COMPLETED")
        self.assertEqual(finalized["outcome"]["workflow_status"], "time_limited")
        self.assertEqual(finalized["outcome"]["verification_status"], "not_verified")
        checkpoint = self.harness.checkpoint()
        manifest = json.loads(self.harness.controller.store.read_artifact(checkpoint["final_manifest"]))
        self.assertEqual(manifest["schema_version"], "zxy.time-limited-delivery/v1")
        self.assertEqual(manifest["financial_conclusion"], "inconclusive")
        self.assertTrue(all(check["status"] == "not_verified" for check in manifest["executed_checks"]))

    def test_finalization_records_active_request_cancellation_and_requires_headings(self):
        self.harness.init()
        self.harness.dispatch_and_submit("data-researcher")
        dispatched = self.harness.dispatch("business-analyst")
        request_id = dispatched["request"]["request_id"]
        invalid = self.harness.deliveries / "invalid-time-limited.md"
        invalid.write_text("# Incomplete report\n", encoding="utf-8")
        revision = self.harness.revision()
        with self.assertRaises(ValidationError):
            self.harness.controller.finalize(revision, invalid)
        self.assertEqual(self.harness.revision(), revision)
        finalized = self.harness.controller.finalize(revision, self.harness.write_time_limited_report())
        self.assertEqual(finalized["outcome"]["workflow_status"], "time_limited")
        checkpoint = self.harness.checkpoint()
        self.assertIsNone(checkpoint["active_request_id"])
        self.assertEqual(checkpoint["requests"][request_id]["status"], "cancelled")
        self.assertEqual(checkpoint["requests"][request_id]["cancelled_at"], self.harness.clock().isoformat())
        late = self.harness.submit(dispatched, expected_revision=revision)
        self.assertEqual(late["delivery_status"], "quarantined")
        manifest = json.loads(self.harness.controller.store.read_artifact(checkpoint["final_manifest"]))
        self.assertEqual(manifest["cancelled_request_id"], request_id)
        self.assertIn("business-analyst", manifest["omitted_analyst_roles"])

    def test_finalization_rejects_paused_or_expired_runs(self):
        self.harness.init()
        paused = self.harness.controller.pause(0)
        with self.assertRaises(ValidationError):
            self.harness.controller.finalize(paused["revision"], self.harness.write_time_limited_report())
        resumed = self.harness.controller.resume_paused(paused["revision"])
        self.harness.clock.advance(minutes=30)
        self.assertEqual(self.harness.controller.next()["next"]["operation"], "enforce-deadline")
        with self.assertRaises(ValidationError):
            self.harness.controller.finalize(resumed["revision"], self.harness.write_time_limited_report())
        exhausted = self.harness.controller.enforce_deadline()
        self.assertEqual(exhausted["status"], "EXHAUSTED")
        self.assertEqual(exhausted["revision"], resumed["revision"] + 1)


if __name__ == "__main__":
    unittest.main()
