from __future__ import annotations

import json
from pathlib import Path
import shutil
import tempfile
import unittest

from runtime.controller import Controller
from runtime.dependencies import DependencyGraph, UpdateManager
from runtime.packaging import build_package, verify_package
from runtime.releases import ReleaseStore
from runtime.storage import sha256_bytes
from runtime.validation import ValidationError
from tests.controller_support import ControllerHarness, FixedClock, approved_config
from tests.support import RESOURCES


TRIGGER = RESOURCES / "new-quarter/trigger-manifest.json"
NEW_SNAPSHOT = RESOURCES / "new-quarter/source-snapshot.json"
ORIGINAL_SNAPSHOT = RESOURCES / "base-company/source-snapshot.json"
PREVIOUS_OUTPUTS = RESOURCES / "base-company/previous-outputs.json"
BRIEF = RESOURCES / "base-company/brief.md"
CONFIG = RESOURCES / "base-company/config.json"


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.manager = UpdateManager(self.root, clock=FixedClock())

    def tearDown(self):
        self.temporary.cleanup()

    def create(self, **kwargs):
        return self.manager.create_or_resume(
            TRIGGER,
            previous_outputs_path=PREVIOUS_OUTPUTS,
            original_snapshot_path=ORIGINAL_SNAPSHOT,
            original_run_id="original-run",
            **kwargs,
        )

    def test_new_quarter_invalidates_transitively_and_preserves_originals(self):
        original_trigger = TRIGGER.read_bytes()
        original_outputs = PREVIOUS_OUTPUTS.read_bytes()
        original_snapshot = ORIGINAL_SNAPSHOT.read_bytes()
        result = self.create()
        self.assertTrue(result["created"])
        case = result["case"]
        self.assertEqual(case["invalidated_artifact_ids"], [
            "financial-base", "valuation-base", "candidate-base", "review-base",
        ])
        self.assertEqual(case["reusable_artifact_ids"], ["business-base"])
        self.assertEqual(case["status"], "PENDING_REEXECUTION")
        self.assertFalse(case["current"])
        self.assertEqual(case["required_clean_full_reviews"], 2)
        self.assertEqual(case["trigger_sha256"], sha256_bytes(original_trigger))
        self.assertEqual(case["previous_outputs_sha256"], sha256_bytes(original_outputs))
        self.assertEqual(case["original_snapshot_sha256"], sha256_bytes(original_snapshot))
        self.assertEqual(TRIGGER.read_bytes(), original_trigger)
        self.assertEqual(PREVIOUS_OUTPUTS.read_bytes(), original_outputs)
        self.assertEqual(ORIGINAL_SNAPSHOT.read_bytes(), original_snapshot)

    def test_duplicate_trigger_creates_no_duplicate_work(self):
        first = self.create()
        second = self.create()
        self.assertFalse(second["created"])
        self.assertEqual(second["status"], "existing")
        self.assertEqual(second["case"], first["case"])
        cases = list((self.root / ".research/updates").glob("*/case.json"))
        self.assertEqual(len(cases), 1)

    def test_same_trigger_with_different_snapshot_is_rejected(self):
        self.create()
        trigger_copy = self.root / "trigger/trigger-manifest.json"
        trigger_copy.parent.mkdir(parents=True)
        trigger_copy.write_bytes(TRIGGER.read_bytes())
        snapshot_copy = trigger_copy.parent / "source-snapshot.json"
        shutil.copytree(NEW_SNAPSHOT.parent / "sources", trigger_copy.parent / "sources")
        payload = json.loads(NEW_SNAPSHOT.read_text(encoding="utf-8"))
        payload["snapshot_id"] = "mutated-snapshot"
        snapshot_copy.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValidationError, "different new snapshot"):
            self.manager.create_or_resume(
                trigger_copy,
                previous_outputs_path=PREVIOUS_OUTPUTS,
                original_snapshot_path=ORIGINAL_SNAPSHOT,
                original_run_id="original-run",
            )

    def test_live_checkpoint_graph_invalidates_financial_and_downstream_only(self):
        harness = ControllerHarness(self.root, run_id="original-live-run")
        harness.prepare_first_review()
        checkpoint = harness.checkpoint()
        result = self.manager.create_or_resume(
            TRIGGER,
            original_snapshot_path=ORIGINAL_SNAPSHOT,
            original_run_id=harness.run_id,
            checkpoint=checkpoint,
        )
        case = result["case"]
        roles = {
            node["artifact_id"]: node["role"]
            for node in DependencyGraph.from_checkpoint(checkpoint).nodes.values()
        }
        invalidated_roles = {roles[artifact_id] for artifact_id in case["invalidated_artifact_ids"]}
        reusable_roles = {roles[artifact_id] for artifact_id in case["reusable_artifact_ids"]}
        self.assertIn("financial-analyst", invalidated_roles)
        self.assertIn("valuation-analyst", invalidated_roles)
        self.assertIn("research-lead", invalidated_roles)
        self.assertIn("business-analyst", reusable_roles)

    def test_update_cannot_become_current_until_new_run_is_verified(self):
        case = self.create()["case"]
        updated = ControllerHarness(self.root, run_id="updated-run")
        updated.prepare_awaiting_approval(NEW_SNAPSHOT)
        with self.assertRaisesRegex(ValidationError, "verified delivery"):
            self.manager.activate(case["update_case_id"], updated.run_id, 0)
        manifest = updated.write_final_manifest()
        updated.controller.approve(updated.revision(), manifest, "human-reviewer")
        activated = self.manager.activate(case["update_case_id"], updated.run_id, 0)
        self.assertEqual(activated["status"], "CURRENT")
        self.assertTrue(activated["case"]["current"])
        self.assertEqual(activated["case"]["updated_run_id"], updated.run_id)
        self.assertEqual(activated["case"]["revision"], 1)
        reused = self.manager.activate(case["update_case_id"], updated.run_id, 1)
        self.assertEqual(reused["case"], activated["case"])


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "package-source"
        self.evolution = self.root / "evolution"
        self.make_package(self.source)
        self.store = ReleaseStore(self.evolution)
        self.config = approved_config(self.root / "test-config.json")

    def tearDown(self):
        self.temporary.cleanup()

    @staticmethod
    def make_package(root: Path, marker="release-one"):
        files = {
            "kimi.plugin.json": json.dumps({"name": "zxy", "version": "0.1.0"}),
            "agents/research-lead.md": marker,
            "commands/start.md": marker,
            "runtime/workflow.py": f"MARKER = {marker!r}\n",
            "skills/start/SKILL.md": marker,
        }
        for relative, content in files.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

    def initialize_run(self, project: Path, run_id: str, adopted):
        return Controller.init(
            project,
            run_id,
            BRIEF,
            self.config,
            ORIGINAL_SNAPSHOT,
            adopted["package_root"],
            adopted["release"]["package_id"],
            clock=FixedClock(),
        )

    def test_sorted_complete_manifest_and_immutable_snapshots(self):
        descriptor = build_package(self.source)
        paths = [item["path"] for item in descriptor["files"]]
        self.assertEqual(paths, sorted(paths))
        self.assertEqual(set(paths), {
            "agents/research-lead.md", "commands/start.md", "kimi.plugin.json",
            "runtime/workflow.py", "skills/start/SKILL.md",
        })
        adopted_one = self.store.adopt(self.source)
        snapshot_one = Path(adopted_one["package_root"])
        original_snapshot_bytes = (snapshot_one / "runtime/workflow.py").read_bytes()
        self.assertEqual(self.store.active()["release"], descriptor)
        self.make_package(self.source, marker="release-two")
        descriptor_two = build_package(self.source)
        self.assertNotEqual(descriptor_two["package_id"], descriptor["package_id"])
        adopted_two = self.store.adopt(self.source)
        self.assertEqual(self.store.active()["release"], descriptor_two)
        self.assertEqual((snapshot_one / "runtime/workflow.py").read_bytes(), original_snapshot_bytes)
        self.assertEqual(self.store.adopt(self.source), adopted_two)
        (snapshot_one / "runtime/workflow.py").write_text("tampered")
        with self.assertRaisesRegex(ValidationError, "do not match"):
            verify_package(snapshot_one, descriptor)

    def test_old_run_blocks_new_adoption_new_run_adopts_and_migration_is_explicit(self):
        adopted_one = self.store.adopt(self.source)
        old_project = self.root / "old-project"
        initialized = self.initialize_run(old_project, "old-run", adopted_one)
        old = Controller(old_project, "old-run", clock=FixedClock())
        checkpoint = old.store.read_checkpoint()
        self.assertEqual(initialized["package_id"], adopted_one["release"]["package_id"])
        bound = json.loads((old_project / ".research/release.json").read_text())
        self.assertEqual(bound["release"], adopted_one["release"])
        self.assertEqual(checkpoint["package_release"]["files"], adopted_one["release"]["files"])
        self.make_package(self.source, marker="release-two")
        adopted_two = self.store.adopt(self.source)
        with self.assertRaisesRegex(ValidationError, "explicit validated migration"):
            old.resume()
        with self.assertRaisesRegex(ValidationError, "explicit validated migration"):
            old.resume(adopted_one["package_root"])
        with self.assertRaisesRegex(ValidationError, "explicit validated migration"):
            old.dispatch(0)
        with self.assertRaisesRegex(ValidationError, "current adopted release"):
            self.initialize_run(self.root / "stale-project", "stale-run", adopted_one)
        new_project = self.root / "new-project"
        new_run = self.initialize_run(new_project, "new-run", adopted_two)
        self.assertEqual(new_run["package_id"], adopted_two["release"]["package_id"])
        migration_path = self.root / "migration.json"
        migration = {
            "schema_version": "zxy.release-migration/v1",
            "run_id": "old-run",
            "from_package_id": adopted_one["release"]["package_id"],
            "to_package_id": adopted_two["release"]["package_id"],
            "input_sha256": checkpoint["input_sha256"],
            "config_sha256": checkpoint["config_sha256"],
            "status": "validated",
            "checks": [],
            "approved_by": "release-reviewer",
        }
        migration_path.write_text(json.dumps(migration))
        with self.assertRaisesRegex(ValidationError, "requires executed validation checks"):
            old.migrate(0, adopted_two["package_root"], migration_path)
        self.assertEqual(old.store.read_checkpoint()["revision"], 0)
        migration["checks"] = [{"check_id": "deterministic-regression", "status": "passed"}]
        migration_path.write_text(json.dumps(migration))
        migrated = old.migrate(0, adopted_two["package_root"], migration_path)
        self.assertEqual(migrated["package_id"], adopted_two["release"]["package_id"])
        self.assertEqual(migrated["revision"], 1)
        self.assertEqual(old.resume()["recovery"], "validated")
        self.assertEqual(old.store.read_checkpoint()["migrations"][0]["approved_by"], "release-reviewer")

    def test_bound_source_mutation_and_wrong_explicit_identity_block(self):
        descriptor = build_package(self.source)
        project = self.root / "source-project"
        Controller.init(
            project, "source-run", BRIEF, self.config, ORIGINAL_SNAPSHOT,
            self.source / "kimi.plugin.json", descriptor["package_id"], clock=FixedClock(),
        )
        controller = Controller(project, "source-run", clock=FixedClock())
        (self.source / "runtime/workflow.py").write_text("changed")
        with self.assertRaisesRegex(ValidationError, "do not match"):
            controller.resume()
        with self.assertRaisesRegex(ValidationError, "Explicit package_id"):
            Controller.init(
                self.root / "wrong-project", "wrong-run", BRIEF, self.config, ORIGINAL_SNAPSHOT,
                self.source, "wrong-package", clock=FixedClock(),
            )


if __name__ == "__main__":
    unittest.main()
