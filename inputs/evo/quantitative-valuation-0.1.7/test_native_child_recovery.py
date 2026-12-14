from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from runtime.controller import Controller
from runtime.packaging import build_package
from tests.controller_support import ControllerHarness
from tests.support import PLUGIN_ROOT


SOURCE_PROJECT = Path("C:/Users/Lenovo/ZXY-Research/researchdemo")
RUN_ID = "msft-fy2026-continuation-20261214-01"
SOURCE_RUN = SOURCE_PROJECT / ".research/runs" / RUN_ID
PRESERVED = SOURCE_RUN / "deliveries/preservation-attempt-0007-financial-analyst-v1"
CANDIDATE_ID = "0.1.6+22c35b3f5a2938740d16264ed956c2d24ae27a6c83cb49d6e2e6589064b85356"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def restore_pre_financial_state(target_run):
    checkpoint_path = target_run / "checkpoint.json"
    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    data_id = "attempt-0001-data-researcher-artifact"
    business_id = "attempt-0003-business-analyst-artifact"
    financial_request = "request-0007-financial-analyst"
    checkpoint["artifact_index"] = {key: checkpoint["artifact_index"][key] for key in (data_id, business_id)}
    checkpoint["committed_tasks"] = {key: checkpoint["committed_tasks"][key] for key in ("data-researcher", "business-analyst")}
    checkpoint["requests"] = {
        key: checkpoint["requests"][key]
        for key in ("request-0001-data-researcher", "request-0003-business-analyst", financial_request)
    }
    checkpoint["requests"][financial_request]["submissions"] = []
    for key in ("candidate_history", "findings", "finding_tasks", "finding_critic_roles", "resolutions", "reviews", "repair_queue", "migrations"):
        checkpoint[key] = [] if isinstance(checkpoint[key], list) else {}
    for key in ("candidate", "final_manifest", "human_approval", "last_clean_pair", "outcome", "review_in_progress", "review_parent_agent_id", "finalization_reason"):
        checkpoint[key] = None
    checkpoint["active_request_id"] = financial_request
    checkpoint["clean_review_streak"] = 0
    checkpoint["completed_review_rounds"] = 0
    checkpoint["current_review_round"] = 0
    checkpoint["native_child_ids"] = ["agent-1", "agent-27"]
    checkpoint["phase"] = "ANALYSIS"
    checkpoint["status"] = "ACTIVE"
    checkpoint["revision"] = 7
    checkpoint["updated_at"] = checkpoint["requests"][financial_request]["dispatched_at"]
    baseline = "0.1.5+bc8c62f79db7d5b00c9ba54b4e2fc13c428e1190e4556ada41860e8af786d3a4"
    baseline_root = Path("C:/Users/Lenovo/.kimi-code/zxy-evolution/releases") / baseline
    checkpoint["package_id"] = baseline
    checkpoint["package_root"] = str(baseline_root)
    checkpoint["package_sha256"] = baseline.split("+", 1)[1]
    checkpoint["package_release"] = json.loads((baseline_root / "release.json").read_text(encoding="utf-8"))
    raw = (json.dumps(checkpoint, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    checkpoint_path.write_bytes(raw)
    events = [json.loads(line) for line in (target_run / "events.jsonl").read_text(encoding="utf-8").splitlines()[:8]]
    events[-1]["checkpoint_sha256"] = hashlib.sha256(raw).hexdigest()
    (target_run / "events.jsonl").write_text("".join(json.dumps(event, sort_keys=True, ensure_ascii=False) + "\n" for event in events), encoding="utf-8")


class NativeChildRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def test_reused_native_child_id_commits_distinct_active_requests(self):
        harness = ControllerHarness(self.root / "synthetic")
        harness.init()
        data = harness.dispatch("data-researcher")
        committed = harness.submit(data, report_override={"child_agent_id": "agent-1"})
        self.assertEqual(committed["delivery_status"], "committed")
        business = harness.dispatch("business-analyst")
        committed = harness.submit(business, report_override={"child_agent_id": "agent-1"})
        self.assertEqual(committed["delivery_status"], "committed")
        checkpoint = harness.checkpoint()
        self.assertEqual(checkpoint["native_child_ids"], ["agent-1", "agent-1"])
        self.assertEqual(set(checkpoint["committed_tasks"]), {"data-researcher", "business-analyst"})
        self.assertEqual(checkpoint["repair_usage"]["business-analyst"], 0)
        self.assertEqual(harness.controller.next()["next"]["role"], "financial-analyst")

    def test_exact_preserved_financial_submission_survives_release_migration(self):
        project = self.root / "copied-project"
        target_run = project / ".research/runs" / RUN_ID
        target_run.parent.mkdir(parents=True)
        shutil.copytree(SOURCE_RUN, target_run)
        restore_pre_financial_state(target_run)
        original_artifact = PRESERVED / "artifact-rejected.json"
        original_report = PRESERVED / "worker-report-current.json"
        artifact_hash = sha256(original_artifact)
        report_hash = sha256(original_report)
        request = json.loads((PRESERVED / "request-0007-financial-analyst.json").read_text(encoding="utf-8"))
        artifact_path = target_run / request["output_path"]
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original_artifact, artifact_path)
        report = json.loads(original_report.read_text(encoding="utf-8"))
        report["artifact_path"] = str(artifact_path)
        report_path = project / "deliveries/worker-report.json"
        report_path.parent.mkdir(parents=True)
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        checkpoint = json.loads((target_run / "checkpoint.json").read_text(encoding="utf-8"))
        migration = {
            "schema_version": "zxy.release-migration/v1",
            "run_id": RUN_ID,
            "from_package_id": checkpoint["package_id"],
            "to_package_id": build_package(PLUGIN_ROOT)["package_id"],
            "input_sha256": checkpoint["input_sha256"],
            "config_sha256": checkpoint["config_sha256"],
            "status": "validated",
            "checks": [
                {"check_id": "matched-full-unit-suite", "status": "passed"},
                {"check_id": "preserved-artifact-sha256", "status": "passed"},
            ],
            "approved_by": "evo-development-evaluation",
        }
        migration_path = project / "migration.json"
        migration_path.write_text(json.dumps(migration, indent=2) + "\n", encoding="utf-8")
        controller = Controller(project, RUN_ID)
        migrated = controller.migrate(checkpoint["revision"], PLUGIN_ROOT, migration_path)
        self.assertEqual(migrated["revision"], checkpoint["revision"] + 1)
        shutil.copy2(original_artifact, artifact_path)
        for field, value, reason in (
            ("package_id", CANDIDATE_ID, "package_id"),
            ("parent_agent_id", "fabricated-parent", "parent_agent_id"),
        ):
            invalid = dict(report)
            invalid[field] = value
            invalid_path = project / f"deliveries/invalid-{field}.json"
            invalid_path.write_text(json.dumps(invalid, indent=2) + "\n", encoding="utf-8")
            shutil.copy2(original_artifact, artifact_path)
            rejected = controller.submit(migrated["revision"], invalid_path)
            self.assertEqual(rejected["delivery_status"], "quarantined")
            self.assertIn(reason, rejected["reason"])
            self.assertEqual(rejected["revision"], migrated["revision"])
        shutil.copy2(original_artifact, artifact_path)
        result = controller.submit(migrated["revision"], report_path)
        self.assertEqual(result["delivery_status"], "committed", result)
        committed = controller.store.read_checkpoint()
        self.assertEqual(committed["committed_tasks"]["financial-analyst"]["artifact_sha256"], artifact_hash)
        self.assertEqual(committed["native_child_ids"], ["agent-1", "agent-27", "agent-1"])
        self.assertEqual(len(committed["artifact_index"]), 39)
        self.assertEqual(committed["repair_usage"]["financial-analyst"], 0)
        self.assertEqual(committed["requests"][request["request_id"]]["submissions"][0]["package_id"], request["package_id"])
        self.assertEqual(controller.next()["next"]["role"], "valuation-analyst")
        duplicate = controller.submit(committed["revision"], report_path)
        self.assertEqual(duplicate["delivery_status"], "quarantined")
        self.assertEqual(controller.store.read_checkpoint()["revision"], committed["revision"])
        self.assertEqual(sha256(original_artifact), artifact_hash)
        self.assertEqual(sha256(original_report), report_hash)
        preservation = json.loads((PRESERVED / "preservation-manifest.json").read_text(encoding="utf-8"))
        for item in preservation["files"]:
            self.assertEqual(sha256(item["preserved_path"]), item["sha256"])


if __name__ == "__main__":
    unittest.main()
