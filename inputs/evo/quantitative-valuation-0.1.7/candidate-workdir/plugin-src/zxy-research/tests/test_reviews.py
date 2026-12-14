from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from runtime.validation import ValidationError
from tests.controller_support import ControllerHarness


class ReviewPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.harness = ControllerHarness(Path(self.temporary.name))

    def tearDown(self):
        self.temporary.cleanup()

    def test_missing_requested_specialist_blocks_round_completion(self):
        self.harness.prepare_first_review()
        dispatched = self.harness.dispatch("critic-lead")
        self.harness.submit(dispatched, artifact_override={
            "material_concerns": [{
                "critic_role": "source-critic",
                "issue": "Source evidence needs targeted review",
                "evidence_refs": ["synthetic-evidence"],
            }],
            "specialist_requests": ["source-critic"],
        })
        revision = self.harness.revision()
        with self.assertRaises(ValidationError):
            self.harness.controller.complete_review(revision)
        self.assertEqual(self.harness.revision(), revision)
        self.assertEqual(self.harness.checkpoint()["completed_review_rounds"], 0)

    def test_critic_candidate_identity_mismatch_is_quarantined(self):
        self.harness.prepare_first_review()
        dispatched = self.harness.dispatch("critic-lead")
        revision = self.harness.revision()
        result = self.harness.submit(
            dispatched,
            artifact_override={"candidate_sha256": "0" * 64},
        )
        self.assertEqual(result["delivery_status"], "quarantined")
        self.assertEqual(result["revision"], revision)
        self.assertEqual(self.harness.checkpoint()["review_in_progress"]["reports"], {})

    def test_repair_two_clean_reviews_and_independent_task_allowances(self):
        self.harness.prepare_first_review()
        findings = {
            "source-critic": [self.harness.finding("source-finding")],
            "calculation-critic": [self.harness.finding("calculation-finding", category="calculation")],
        }
        first = self.harness.review_round(
            findings, specialist_requests=["source-critic", "calculation-critic"],
        )
        self.assertEqual(first["review_status"], "blocking-findings")
        self.assertEqual(first["repair_queue"], ["data-researcher", "financial-analyst"])
        self.assertEqual(self.harness.checkpoint()["completed_review_rounds"], 1)
        for role in ("data-researcher", "financial-analyst"):
            dispatched = self.harness.dispatch(role, kind="repair")
            self.assertEqual(dispatched["request"]["repair_allowance"], 1)
            self.harness.submit(dispatched)
        checkpoint = self.harness.checkpoint()
        self.assertEqual(checkpoint["repair_usage"]["data-researcher"], 1)
        self.assertEqual(checkpoint["repair_usage"]["financial-analyst"], 1)
        for finding_id in ("source-finding", "calculation-finding"):
            self.assertEqual(checkpoint["findings"][finding_id]["status"], "open")
        self.harness.integrate()
        checkpoint = self.harness.checkpoint()
        verifications = {}
        for finding_id, role in (
            ("source-finding", "source-critic"),
            ("calculation-finding", "calculation-critic"),
        ):
            verifications[role] = [{
                "finding_id": finding_id,
                "status": "resolved",
                "resolution_artifact_id": checkpoint["findings"][finding_id]["resolution_artifact_id"],
            }]
        second = self.harness.review_round(
            verifications_by_role=verifications,
            specialist_requests=["source-critic", "calculation-critic"],
        )
        self.assertEqual(second["review_status"], "clean")
        self.assertEqual(second["clean_review_streak"], 1)
        self.assertEqual(self.harness.checkpoint()["completed_review_rounds"], 2)
        third = self.harness.review_round()
        self.assertEqual(third["clean_review_streak"], 2)
        checkpoint = self.harness.checkpoint()
        self.assertEqual(checkpoint["phase"], "AWAITING_HUMAN_APPROVAL")
        self.assertEqual(checkpoint["completed_review_rounds"], 3)
        self.assertEqual(checkpoint["findings"]["source-finding"]["status"], "resolved")
        self.assertTrue(all(item["verification_status"] == "verified" for item in checkpoint["resolutions"]))
        manifest = self.harness.write_final_manifest()
        approved = self.harness.controller.approve(self.harness.revision(), manifest, "human-reviewer")
        self.assertEqual(approved["status"], "COMPLETED")

    def test_unverified_repair_cannot_become_clean_or_delivered(self):
        self.harness.prepare_first_review()
        finding = self.harness.finding("source-finding")
        self.harness.review_round(
            {"critic-lead": [finding]},
            finding_tasks_by_role={"critic-lead": {"source-finding": "data-researcher"}},
        )
        self.harness.dispatch_and_submit("data-researcher")
        self.harness.integrate()
        result = self.harness.review_round()
        self.assertEqual(result["status"], "EXHAUSTED")
        self.assertEqual(self.harness.checkpoint()["clean_review_streak"], 0)
        self.assertEqual(self.harness.checkpoint()["findings"]["source-finding"]["status"], "open")
        self.assertNotEqual(result["status"], "COMPLETED")

    def test_only_originating_specialist_critic_can_verify_repair(self):
        self.harness.prepare_first_review()
        self.harness.review_round(
            {"source-critic": [self.harness.finding("source-finding")]},
            specialist_requests=["source-critic"],
        )
        self.harness.dispatch_and_submit("data-researcher")
        self.harness.integrate()
        resolution_id = self.harness.checkpoint()["findings"]["source-finding"]["resolution_artifact_id"]
        verification = [{
            "finding_id": "source-finding",
            "status": "resolved",
            "resolution_artifact_id": resolution_id,
        }]
        lead = self.harness.dispatch("critic-lead")
        self.harness.submit(lead, artifact_override={
            "material_concerns": [{
                "critic_role": "valuation-critic",
                "issue": "Targeted review requested for the repair",
                "evidence_refs": ["synthetic-evidence"],
            }],
            "specialist_requests": ["valuation-critic"],
        })
        dispatched = self.harness.dispatch("valuation-critic")
        revision = self.harness.revision()
        rejected = self.harness.submit(dispatched, finding_verifications=verification)
        self.assertEqual(rejected["delivery_status"], "quarantined")
        self.assertIn("same specialist Critic role", rejected["reason"])
        self.assertEqual(rejected["revision"], revision)

    def test_open_minor_finding_blocks_review_until_dispositioned(self):
        self.harness.prepare_first_review()
        finding = self.harness.finding("minor-finding", severity="minor")
        dispatched = self.harness.dispatch("critic-lead")
        self.harness.submit(
            dispatched, findings=[finding], finding_tasks={"minor-finding": "business-analyst"},
        )
        with self.assertRaises(ValidationError):
            self.harness.controller.complete_review(self.harness.revision())
        self.assertEqual(self.harness.checkpoint()["completed_review_rounds"], 0)

    def test_accepted_minor_finding_can_remain_in_verified_package(self):
        self.harness.prepare_first_review()
        finding = self.harness.finding(
            "minor-finding", severity="minor", status="accepted_minor",
            resolution_artifact_id="documented-disposition",
        )
        first = self.harness.review_round(
            {"analytical-critic": [finding]}, specialist_requests=["analytical-critic"],
        )
        self.assertEqual(first["review_status"], "clean")
        second = self.harness.review_round()
        self.assertEqual(second["clean_review_streak"], 2)
        checkpoint = self.harness.checkpoint()
        self.assertEqual(checkpoint["findings"]["minor-finding"]["status"], "accepted_minor")
        manifest = self.harness.write_final_manifest()
        self.assertEqual(self.harness.controller.verify_package(manifest)["package_status"], "verified")

    def test_clean_reviews_of_different_candidates_do_not_pass(self):
        self.harness.prepare_first_review()
        first = self.harness.review_round()
        self.assertEqual(first["clean_review_streak"], 1)
        finding = self.harness.finding("late-finding")
        self.harness.review_round(
            {"critic-lead": [finding]},
            finding_tasks_by_role={"critic-lead": {"late-finding": "data-researcher"}},
        )
        self.harness.dispatch_and_submit("data-researcher")
        self.harness.integrate()
        checkpoint = self.harness.checkpoint()
        verification = [{
            "finding_id": "late-finding",
            "status": "resolved",
            "resolution_artifact_id": checkpoint["findings"]["late-finding"]["resolution_artifact_id"],
        }]
        third = self.harness.review_round(verifications_by_role={"critic-lead": verification})
        self.assertEqual(third["status"], "EXHAUSTED")
        self.assertEqual(self.harness.checkpoint()["completed_review_rounds"], 3)
        self.assertEqual(self.harness.checkpoint()["clean_review_streak"], 1)
        self.assertNotEqual(third["status"], "COMPLETED")


if __name__ == "__main__":
    unittest.main()
