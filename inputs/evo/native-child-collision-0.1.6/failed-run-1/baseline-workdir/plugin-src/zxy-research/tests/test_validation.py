from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from runtime.validation import (
    ValidationError, claim_from_dict, conflicting_observations, finding_from_dict,
    source_ref_from_dict,
)
from tests.support import CLI, RESOURCES, WORKSPACE


class SourceRefTests(unittest.TestCase):
    def setUp(self):
        snapshot = json.loads((RESOURCES / "base-company" / "source-snapshot.json").read_text(encoding="utf-8"))
        self.source = {key: value for key, value in snapshot["sources"][0].items() if key != "notice"}
        self.source["schema_version"] = "zxy.source-ref/v1"

    def test_exact_source_identity_locator_and_hash(self):
        source = source_ref_from_dict(self.source)
        self.assertEqual(source.document_id, "fiction-alder-fy2025-001")
        self.assertEqual(source.locator, "fictional statement rows")
        self.assertEqual(len(source.sha256), 64)

    def test_unknown_schema_missing_fields_hash_and_path_rejection(self):
        cases = []
        unknown = deepcopy(self.source)
        unknown["schema_version"] = "v99"
        cases.append(unknown)
        missing = deepcopy(self.source)
        del missing["locator"]
        cases.append(missing)
        bad_hash = deepcopy(self.source)
        bad_hash["sha256"] = "abc"
        cases.append(bad_hash)
        bad_path = deepcopy(self.source)
        bad_path["url_or_path"] = "../secret.json"
        cases.append(bad_path)
        for source in cases:
            with self.subTest(source=source["schema_version"]):
                with self.assertRaises(ValidationError):
                    source_ref_from_dict(source)


class ClaimTests(unittest.TestCase):
    def claim(self, kind="reported"):
        return {
            "schema_version": "zxy.claim/v1",
            "claim_id": "claim-1",
            "text": "A synthetic statement",
            "kind": kind,
            "citations": [],
            "calculation_id": None,
            "material": True,
            "limitations": "Wholly fictional test claim",
        }

    def citation(self):
        return {"source_id": "source-1", "document_id": "doc-1", "locator": "Fictional filing page 1 row 2", "sha256": "a" * 64}

    def test_material_reported_claim_requires_specific_citation(self):
        with self.assertRaisesRegex(ValidationError, "document-specific"):
            claim_from_dict(self.claim())
        claim = self.claim()
        claim["citations"] = [self.citation()]
        self.assertEqual(claim_from_dict(claim).citations[0].document_id, "doc-1")

    def test_derived_claim_requires_calculation(self):
        with self.assertRaisesRegex(ValidationError, "calculation_id"):
            claim_from_dict(self.claim("derived"))
        claim = self.claim("derived")
        claim["calculation_id"] = "calc-1"
        self.assertEqual(claim_from_dict(claim).kind, "derived")

    def test_assumptions_forecasts_estimates_and_judgments_remain_labeled(self):
        for kind in ("assumption", "forecast", "estimate", "judgment"):
            with self.subTest(kind=kind):
                self.assertEqual(claim_from_dict(self.claim(kind)).kind, kind)

    def test_citation_hash_is_mandatory(self):
        claim = self.claim()
        claim["citations"] = [self.citation()]
        claim["citations"][0]["sha256"] = "invalid"
        with self.assertRaises(ValidationError):
            claim_from_dict(claim)


class ConflictAndFindingTests(unittest.TestCase):
    def test_source_conflict_remains_explicit(self):
        fixture = json.loads((RESOURCES / "defective-candidates" / "source-conflict.json").read_text(encoding="utf-8"))
        conflicts = conflicting_observations(fixture["observations"])
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["status"], "unresolved")
        self.assertEqual({item["value"] for item in conflicts[0]["observations"]}, {"1200", "1210"})

    def test_blocking_severity_and_minor_disposition(self):
        finding = {
            "schema_version": "zxy.finding/v1", "finding_id": "finding-1", "review_round": 1,
            "candidate_sha256": "b" * 64, "evidence_snapshot_id": "evidence-1", "category": "source",
            "issue": "Synthetic issue", "evidence_refs": ["source-1"], "severity": "major",
            "delivery_blocking": False, "required_correction": "Correct it", "status": "open",
            "resolution_artifact_id": None,
        }
        with self.assertRaisesRegex(ValidationError, "must block"):
            finding_from_dict(finding)
        finding.update({"severity": "minor", "status": "accepted_minor"})
        with self.assertRaisesRegex(ValidationError, "resolution_artifact_id"):
            finding_from_dict(finding)
        finding["resolution_artifact_id"] = "disposition-1"
        self.assertEqual(finding_from_dict(finding).status, "accepted_minor")


class FixtureIdentityTests(unittest.TestCase):
    def test_original_and_copy_hashes_match(self):
        result = subprocess.run(
            ["python", str(CLI), "verify-fixtures", "--manifest", str(WORKSPACE / "plugin-src/zxy-research/tests/resources/manifest.json")],
            cwd=WORKSPACE, text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["fixture_count"], 16)
        self.assertEqual(payload["failure_count"], 0)

    def test_mutation_is_detected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "inputs").mkdir()
            resource_root = root / "plugin-src/zxy-research/tests/resources"
            resource_root.mkdir(parents=True)
            shutil.copytree(WORKSPACE / "inputs/synthetic", root / "inputs/synthetic")
            shutil.copytree(RESOURCES, resource_root / "synthetic")
            manifest = resource_root / "manifest.json"
            shutil.copy2(WORKSPACE / "plugin-src/zxy-research/tests/resources/manifest.json", manifest)
            target = resource_root / "synthetic/base-company/config.json"
            target.write_bytes(target.read_bytes() + b"\n")
            result = subprocess.run(
                ["python", str(CLI), "verify-fixtures", "--manifest", str(manifest)],
                cwd=root, text=True, capture_output=True,
            )
            self.assertEqual(result.returncode, 2, result.stderr)
            payload = json.loads(result.stderr)
            self.assertEqual(payload["failure_count"], 1)
            self.assertIn("config.json", next(item["error"] + item["copied_path"] for item in payload["results"] if item["status"] == "failed"))


if __name__ == "__main__":
    unittest.main()
