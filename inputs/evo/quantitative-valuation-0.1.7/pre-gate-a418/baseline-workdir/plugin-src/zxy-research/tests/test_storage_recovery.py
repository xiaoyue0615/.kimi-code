from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from runtime.storage import RunStore, canonical_json, sha256_bytes
from runtime.validation import ValidationError


class StorageRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.store = RunStore(self.root, "recovery-test")

    def tearDown(self):
        self.temporary.cleanup()

    def checkpoint(self):
        return {
            "schema_version": "zxy.run-checkpoint/v1",
            "run_id": "recovery-test",
            "revision": 0,
            "artifact_index": {},
        }

    def initialize(self):
        return self.store.initialize(self.checkpoint(), {"test": "deterministic"})

    def test_initialization_trace_is_durable_before_checkpoint(self):
        with mock.patch.object(self.store, "_replace_checkpoint", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.initialize()
        self.assertFalse(self.store.checkpoint_path.exists())
        events = self.store.events_path.read_text().splitlines()
        self.assertEqual(len(events), 1)
        self.assertEqual(json.loads(events[0])["revision"], 0)

    def test_missing_initialization_trace_is_not_accepted(self):
        self.initialize()
        self.store.events_path.unlink()
        with self.assertRaisesRegex(ValidationError, "trace is missing"):
            self.store.recover()

    def test_unreferenced_trace_and_artifact_tails_are_quarantined(self):
        self.initialize()
        artifact = {"path": "attempts/attempt-1/artifact.json", "sha256": sha256_bytes(b'{"ok": true}\n')}
        checkpoint, _ = self.store.mutate(
            0,
            "test-commit",
            {},
            lambda candidate: candidate["artifact_index"].update({"artifact-1": artifact}),
            artifacts=[(artifact["path"], b'{"ok": true}\n')],
        )
        self.assertEqual(checkpoint["revision"], 1)
        with self.store.events_path.open("ab") as handle:
            handle.write(b'{"revision": 1, "incomplete":')
        orphan = self.store.root / "integrated/orphan/candidate.json"
        orphan.parent.mkdir(parents=True)
        orphan.write_text("orphan")
        result = self.store.recover()
        self.assertEqual(result["revision"], 1)
        self.assertIn("truncated_unreferenced_trace_tail", result["actions"])
        self.assertIn("quarantined:integrated/orphan/candidate.json", result["actions"])
        self.assertFalse(orphan.exists())
        self.assertEqual(len(self.store.events_path.read_text().splitlines()), 2)
        self.assertEqual(self.store.read_artifact(artifact), b'{"ok": true}\n')
        self.assertGreaterEqual(len(list((self.store.root / "quarantine").glob("*.json"))), 2)

    def test_interrupted_mutation_reconciles_trace_and_artifact_tails(self):
        self.initialize()
        artifact = {"path": "attempts/interrupted/artifact.json", "sha256": sha256_bytes(b"artifact")}
        with mock.patch.object(self.store, "_replace_checkpoint", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.store.mutate(
                    0,
                    "interrupted-commit",
                    {},
                    lambda candidate: candidate["artifact_index"].update({"artifact-1": artifact}),
                    artifacts=[(artifact["path"], b"artifact")],
                )
        self.assertTrue((self.store.root / artifact["path"]).exists())
        recovered = self.store.recover()
        self.assertEqual(recovered["revision"], 0)
        self.assertFalse((self.store.root / artifact["path"]).exists())
        self.assertEqual(len(self.store.events_path.read_text().splitlines()), 1)
        self.assertIn("truncated_unreferenced_trace_tail", recovered["actions"])
        self.assertIn(f"quarantined:{artifact['path']}", recovered["actions"])

    def test_interrupted_checkpoint_temporary_file_is_quarantined(self):
        self.initialize()
        temporary = self.store.root / "checkpoint-interrupted.tmp"
        temporary.write_text("partial")
        result = self.store.recover()
        self.assertFalse(temporary.exists())
        self.assertIn("quarantined:checkpoint-interrupted.tmp", result["actions"])
        self.assertEqual(self.store.read_checkpoint()["revision"], 0)

    def test_referenced_artifact_hash_mismatch_blocks_recovery(self):
        self.initialize()
        artifact = {"path": "attempts/attempt-1/artifact.json", "sha256": sha256_bytes(b"original")}
        self.store.mutate(
            0, "test-commit", {},
            lambda candidate: candidate["artifact_index"].update({"artifact-1": artifact}),
            artifacts=[(artifact["path"], b"original")],
        )
        (self.store.root / artifact["path"]).write_bytes(b"changed")
        with self.assertRaisesRegex(ValidationError, "missing or hash-mismatched"):
            self.store.recover()

    def test_stale_revision_does_not_mutate_checkpoint_or_trace(self):
        self.initialize()
        before = self.store.checkpoint_path.read_bytes()
        events_before = self.store.events_path.read_bytes()
        with self.assertRaisesRegex(ValidationError, "Stale expected_revision"):
            self.store.mutate(1, "stale", {}, lambda candidate: None)
        self.assertEqual(self.store.checkpoint_path.read_bytes(), before)
        self.assertEqual(self.store.events_path.read_bytes(), events_before)

    def test_immutable_artifacts_reuse_identical_bytes_and_reject_differences(self):
        self.initialize()
        first = self.store.write_immutable("final/manifest.json", b"manifest")
        second = self.store.write_immutable("final/manifest.json", b"manifest")
        self.assertEqual(first, second)
        with self.assertRaisesRegex(ValidationError, "already differs"):
            self.store.write_immutable("final/manifest.json", b"different")
        self.assertEqual(self.store.read_artifact(first), b"manifest")
        self.assertEqual(first["sha256"], sha256_bytes(b"manifest"))

    def test_event_hash_matches_canonical_authoritative_checkpoint(self):
        initial = self.initialize()
        event = json.loads(self.store.events_path.read_text().splitlines()[0])
        self.assertEqual(event["checkpoint_sha256"], sha256_bytes(canonical_json(initial)))
        checkpoint, _ = self.store.mutate(0, "test-commit", {"value": 1}, lambda candidate: None)
        events = [json.loads(line) for line in self.store.events_path.read_text().splitlines()]
        self.assertEqual(events[-1]["checkpoint_sha256"], sha256_bytes(canonical_json(checkpoint)))
        self.assertEqual(checkpoint["revision"], 1)


if __name__ == "__main__":
    unittest.main()
