from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from runtime.dependencies import UpdateManager
from runtime.inputs import INPUT_MANIFEST_SCHEMA, SOURCE_SNAPSHOT_SCHEMA, load_input_snapshot
from runtime.validation import ValidationError
from tests.controller_support import ControllerHarness
from tests.support import RESOURCES


class InputManifestTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def make_manifest(self, source_directory: Path, destination: Path):
        input_root = destination / "input"
        shutil.copytree(source_directory, input_root)
        snapshot = json.loads((input_root / "source-snapshot.json").read_text(encoding="utf-8"))
        source_refs = []
        file_entries = []
        for source in snapshot["sources"]:
            reference = dict(source)
            local_path = reference["url_or_path"]
            reference["local_path"] = local_path
            source_refs.append(reference)
        for relative, role in (
            ("brief.md", "research_brief"),
            ("config.json", "frozen_config"),
            *( (source["local_path"], "original_source") for source in source_refs ),
        ):
            if not (input_root / relative).is_file():
                continue
            content = (input_root / relative).read_bytes()
            file_entries.append({
                "path": relative,
                "role": role,
                "byte_length": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
                "is_synthetic": True,
            })
        manifest = {
            "schema_version": INPUT_MANIFEST_SCHEMA,
            "input_id": snapshot["snapshot_id"],
            "input_version": "synthetic-input-manifest-v1",
            "retrieval_cutoff": "2026-01-15T00:00:00Z",
            "is_synthetic": True,
            "notice": "FICTIONAL DATA — NOT A REAL COMPANY OR FILING",
            "source_refs": source_refs,
            "files": file_entries,
        }
        path = input_root / "manifest.json"
        path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return path, manifest

    def test_normalizes_manifest_and_controller_binds_original_bytes(self):
        manifest_path, manifest = self.make_manifest(RESOURCES / "base-company", self.root)
        snapshot, raw = load_input_snapshot(manifest_path)
        self.assertEqual(snapshot["schema_version"], SOURCE_SNAPSHOT_SCHEMA)
        self.assertEqual(snapshot["snapshot_id"], manifest["input_id"])
        self.assertEqual(snapshot["sources"][0]["schema_version"], "zxy.source-ref/v1")
        self.assertEqual(snapshot["sources"][0]["local_path"], "sources/fictional-filing.json")
        harness = ControllerHarness(self.root / "project", run_id="manifest-run")
        initialized = harness.init(input_path=manifest_path)
        checkpoint = harness.checkpoint()
        self.assertEqual(initialized["status"], "ACTIVE")
        self.assertEqual(checkpoint["input_snapshot_id"], manifest["input_id"])
        self.assertEqual(checkpoint["input_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(raw, manifest_path.read_bytes())

    def test_update_accepts_original_and_new_input_manifests(self):
        original_path, _ = self.make_manifest(RESOURCES / "base-company", self.root / "original")
        new_path, _ = self.make_manifest(RESOURCES / "new-quarter", self.root / "updated")
        trigger_path = new_path.parent / "trigger.json"
        trigger_path.write_text(json.dumps({
            "schema_version": "zxy.update-trigger/v1",
            "trigger_id": "manifest-update-v1",
            "original_case_id": "synthetic-alder-fy2025",
            "trigger_kind": "new_quarterly_filing",
            "new_snapshot_path": "manifest.json",
            "is_synthetic": True,
        }), encoding="utf-8")
        manager = UpdateManager(self.root / "project")
        created = manager.create_or_resume(
            trigger_path,
            previous_outputs_path=RESOURCES / "base-company/previous-outputs.json",
            original_snapshot_path=original_path,
            original_run_id="original-manifest-run",
        )
        self.assertTrue(created["created"])
        self.assertEqual(created["case"]["invalidated_artifact_ids"], [
            "financial-base", "valuation-base", "candidate-base", "review-base",
        ])
        self.assertEqual(created["case"]["new_snapshot_sha256"], hashlib.sha256(new_path.read_bytes()).hexdigest())
        existing = manager.create_or_resume(
            trigger_path,
            previous_outputs_path=RESOURCES / "base-company/previous-outputs.json",
            original_snapshot_path=original_path,
            original_run_id="original-manifest-run",
        )
        self.assertFalse(existing["created"])

    def test_rejects_source_mutation_and_unknown_schema(self):
        manifest_path, manifest = self.make_manifest(RESOURCES / "base-company", self.root)
        source_path = manifest_path.parent / "sources/fictional-filing.json"
        source_path.write_text(source_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "SHA-256 mismatch"):
            load_input_snapshot(manifest_path)
        source_path.write_bytes((RESOURCES / "base-company/sources/fictional-filing.json").read_bytes())
        manifest["schema_version"] = "zxy.unknown/v1"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValidationError, "Unsupported input schema_version"):
            load_input_snapshot(manifest_path)


if __name__ == "__main__":
    unittest.main()
