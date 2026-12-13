from __future__ import annotations

from copy import deepcopy
import datetime as dt
import hashlib
import json
from pathlib import Path

from runtime.calculations import calculate, recalculate
from runtime.controller import (
    ANALYST_ROLES, CONSOLIDATED_CRITIC_ROLE, CRITIC_ROLES, Controller,
    candidate_digest, evidence_identity,
)
from runtime.packaging import build_package
from tests.support import PLUGIN_ROOT, RESOURCES, load_json, make_spec


VALUATION_INAPPLICABILITY = "No supportable discount rate or terminal growth evidence is available."


def approved_config(path: str | Path):
    config = json.loads((RESOURCES / "base-company/config.json").read_text(encoding="utf-8"))
    config["budgets"]["total_elapsed_minutes"] = 30
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return path


class FixedClock:
    def __init__(self):
        self.now = dt.datetime(2026, 1, 15, tzinfo=dt.timezone.utc)

    def __call__(self):
        return self.now

    def advance(self, minutes=0, seconds=0):
        self.now += dt.timedelta(minutes=minutes, seconds=seconds)


class ControllerHarness:
    def __init__(self, project_root: str | Path, run_id="run-test"):
        self.project_root = Path(project_root)
        self.run_id = run_id
        self.clock = FixedClock()
        self.package_id = build_package(PLUGIN_ROOT)["package_id"]
        self.controller = Controller(self.project_root, self.run_id, clock=self.clock)
        self.deliveries = self.project_root / "deliveries"
        self.deliveries.mkdir(parents=True, exist_ok=True)
        self.config_path = approved_config(self.deliveries / "test-config.json")
        self.candidate_serial = 0
        self.last_request = None
        self.last_report_path = None
        self.last_artifact_path = None
        self.calculation_specs = []
        self.calculation_ids = []
        self.candidate = None
        self.candidate_path = None
        self.report_path = None
        expected = {
            item["formula_id"]: item
            for item in load_json("base-company/data/expected-calculations.json")["calculations"]
        }
        for formula_id in ("growth", "gross_margin", "current_ratio"):
            calculated = calculate(make_spec(expected[formula_id]))["calculation"]
            self.calculation_specs.append(calculated)
            self.calculation_ids.append(calculated["calculation_id"])

    def init(self, input_path=None, config_path=None):
        return Controller.init(
            self.project_root,
            self.run_id,
            RESOURCES / "base-company/brief.md",
            config_path or self.config_path,
            input_path or RESOURCES / "base-company/source-snapshot.json",
            PLUGIN_ROOT / "kimi.plugin.json",
            self.package_id,
            clock=self.clock,
        )

    def checkpoint(self):
        return self.controller.store.read_checkpoint()

    def revision(self):
        return self.checkpoint()["revision"]

    def dispatch(self, role=None, kind=None):
        checkpoint = self.checkpoint()
        action = self.controller.next()["next"]
        if role is not None:
            assert action["role"] == role, action
        if kind is not None:
            assert action["kind"] == kind, action
        result = self.controller.dispatch(checkpoint["revision"])
        self.last_request_result = result
        self.last_request = result["request"]
        return result

    def _artifact(self, request, findings, finding_tasks, finding_verifications, artifact_override):
        artifact = {
            "schema_version": "zxy.worker-artifact/v1",
            "run_id": request["run_id"],
            "task_id": request["task_id"],
            "request_id": request["request_id"],
            "attempt_id": request["attempt_id"],
            "role": request["role"],
            "package_id": request["package_id"],
            "input_snapshot_id": request["input_snapshot_id"],
            "is_synthetic": True,
            "calculations": [],
        }
        if request["role"] == "financial-analyst":
            calculations = deepcopy(self.calculation_specs)
            if request["repair_allowance"]:
                for calculation in calculations:
                    calculation["calculation_id"] = f"{calculation['calculation_id']}-repair-{request['repair_allowance']}"
                self.calculation_specs = deepcopy(calculations)
                self.calculation_ids = [item["calculation_id"] for item in calculations]
            artifact["calculations"] = calculations
        if request["role"] == "valuation-analyst":
            artifact["valuation_inapplicability"] = {
                "reason": VALUATION_INAPPLICABILITY,
                "missing_inputs": ["wacc", "terminal_growth"],
            }
        if request["role"] in CRITIC_ROLES:
            candidate = self.checkpoint()["candidate"]
            artifact.update({
                "critic_role": request["role"],
                "review_round": request["round"],
                "candidate_sha256": candidate["candidate_sha256"],
                "evidence_snapshot_id": candidate["evidence_snapshot_id"],
                "findings": findings or [],
                "finding_tasks": finding_tasks or {},
                "finding_verifications": finding_verifications or [],
                **({"material_concerns": [], "specialist_requests": []} if request["role"] == CONSOLIDATED_CRITIC_ROLE else {}),
            })
            if request["role"] == "calculation-critic":
                request_payload = {
                    "schema_version": "zxy.recalculation-request/v1",
                    "analyst_calculations": deepcopy(self.calculation_specs),
                    "specifications": deepcopy(self.calculation_specs),
                }
                artifact["recalculation_request"] = request_payload
                artifact["recalculation_result"] = recalculate(request_payload)
        if artifact_override:
            artifact.update(artifact_override)
        return artifact

    def submit(
        self,
        request_result=None,
        *,
        findings=None,
        finding_tasks=None,
        finding_verifications=None,
        artifact_override=None,
        report_override=None,
        expected_revision=None,
        submitter=None,
    ):
        request_result = request_result or self.last_request_result
        request = request_result["request"]
        self.last_request = request
        artifact = self._artifact(
            request, findings, finding_tasks, finding_verifications, artifact_override,
        )
        artifact_path = self.deliveries / f"{request['attempt_id']}.artifact.json"
        artifact_bytes = (json.dumps(artifact, indent=2, sort_keys=True) + "\n").encode()
        artifact_path.write_bytes(artifact_bytes)
        now = self.clock().isoformat()
        report = {
            "schema_version": "zxy.worker-report/v1",
            "run_id": request["run_id"],
            "task_id": request["task_id"],
            "request_id": request["request_id"],
            "attempt_id": request["attempt_id"],
            "role": request["role"],
            "round": request["round"],
            "state_revision": request["state_revision"],
            "package_id": request["package_id"],
            "input_snapshot_id": request["input_snapshot_id"],
            "parent_agent_id": request_result["parent_agent_id"],
            "child_agent_id": f"child-{request['attempt_id']}",
            "status": "submitted",
            "artifact_path": str(artifact_path),
            "artifact_sha256": hashlib.sha256(artifact_bytes).hexdigest(),
            "dependencies": request["dependencies"],
            "started_at": now,
            "completed_at": now,
            "payload": {"evidence_label": "deterministic"},
        }
        if report_override:
            report.update(report_override)
        report_path = self.deliveries / f"{request['attempt_id']}.report.json"
        report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        self.last_report_path = report_path
        self.last_artifact_path = artifact_path
        revision = self.revision() if expected_revision is None else expected_revision
        if submitter is not None:
            return submitter(revision, report_path)
        return self.controller.submit(revision, report_path)

    def dispatch_and_submit(self, role, **kwargs):
        dispatched = self.dispatch(role)
        self.last_request_result = dispatched
        result = self.submit(dispatched, **kwargs)
        assert result["delivery_status"] == "committed", result
        return result

    def prepare_analysts(self, input_path=None):
        self.init(input_path)
        for role in ANALYST_ROLES:
            self.dispatch_and_submit(role)

    def integrate(self, submitter=None):
        checkpoint = self.checkpoint()
        self.candidate_serial += 1
        candidate_id = f"candidate-{self.candidate_serial}"
        candidate = {
            "schema_version": "zxy.candidate/v1",
            "candidate_id": candidate_id,
            "candidate_sha256": "0" * 64,
            "report_sha256": "",
            "evidence_snapshot_id": "",
            "analyst_artifact_ids": [
                checkpoint["committed_tasks"][role]["artifact_id"]
                for role in ANALYST_ROLES[:3]
            ],
            "calculation_ids": list(self.calculation_ids),
            "valuation_artifact_id": None,
            "valuation_inapplicability_reason": VALUATION_INAPPLICABILITY,
            "open_findings": [],
            "integrated_conclusion": "negative",
        }
        report_bytes = (
            f"# Fictional research candidate {self.candidate_serial}\n\n"
            "is_synthetic: true\n\nNegative deterministic test conclusion.\n"
        ).encode()
        candidate["report_sha256"] = hashlib.sha256(report_bytes).hexdigest()
        candidate["evidence_snapshot_id"] = evidence_identity(candidate)
        candidate["candidate_sha256"] = candidate_digest(candidate)
        candidate_path = self.deliveries / f"{candidate_id}.json"
        report_path = self.deliveries / f"{candidate_id}.md"
        candidate_path.write_text(json.dumps(candidate, indent=2, sort_keys=True) + "\n")
        report_path.write_bytes(report_bytes)
        if submitter is not None:
            result = submitter(self.revision(), candidate_path, report_path)
        else:
            result = self.controller.integrate(self.revision(), candidate_path, report_path)
        self.candidate = candidate
        self.candidate_path = candidate_path
        self.report_path = report_path
        return result

    def prepare_first_review(self, input_path=None):
        self.prepare_analysts(input_path)
        self.integrate()

    def finding(
        self,
        finding_id="finding-1",
        *,
        severity="major",
        status="open",
        resolution_artifact_id=None,
        category="source",
    ):
        candidate = self.checkpoint()["candidate"]
        round_number = self.checkpoint()["review_in_progress"]["round"]
        return {
            "schema_version": "zxy.finding/v1",
            "finding_id": finding_id,
            "review_round": round_number,
            "candidate_sha256": candidate["candidate_sha256"],
            "evidence_snapshot_id": candidate["evidence_snapshot_id"],
            "category": category,
            "issue": "Deterministic test finding",
            "evidence_refs": ["synthetic-evidence"],
            "severity": severity,
            "delivery_blocking": severity in {"critical", "major"},
            "required_correction": "Commit a corrected artifact and obtain Critic verification.",
            "status": status,
            "resolution_artifact_id": resolution_artifact_id,
        }

    def review_round(self, findings_by_role=None, verifications_by_role=None, specialist_requests=None, finding_tasks_by_role=None):
        findings_by_role = findings_by_role or {}
        verifications_by_role = verifications_by_role or {}
        finding_tasks_by_role = finding_tasks_by_role or {}
        specialist_requests = specialist_requests or []
        dispatched = self.dispatch(CONSOLIDATED_CRITIC_ROLE, kind="critic")
        concerns = [
            {
                "critic_role": role,
                "issue": "Deterministic material concern requiring specialist review",
                "evidence_refs": ["synthetic-evidence"],
            }
            for role in specialist_requests
        ]
        self.submit(
            dispatched,
            findings=findings_by_role.get(CONSOLIDATED_CRITIC_ROLE),
            finding_tasks=finding_tasks_by_role.get(CONSOLIDATED_CRITIC_ROLE),
            finding_verifications=verifications_by_role.get(CONSOLIDATED_CRITIC_ROLE),
            artifact_override={"material_concerns": concerns, "specialist_requests": specialist_requests},
        )
        for role in specialist_requests:
            dispatched = self.dispatch(role, kind="critic")
            self.submit(
                dispatched,
                findings=findings_by_role.get(role),
                finding_tasks=finding_tasks_by_role.get(role),
                finding_verifications=verifications_by_role.get(role),
            )
        return self.controller.complete_review(self.revision())

    def write_time_limited_report(self):
        path = self.deliveries / "time-limited-report.md"
        path.write_text(
            "# Time-limited research report\n\n"
            "## Verified findings\n\nCommitted deterministic artifacts only.\n\n"
            "## Estimates\n\nNone.\n\n"
            "## Unresolved issues\n\nFull independent review is incomplete.\n\n"
            "## Omitted analyses\n\nOutstanding analyses are identified in the delivery manifest.\n",
            encoding="utf-8",
        )
        return path

    def prepare_awaiting_approval(self, input_path=None):
        self.prepare_first_review(input_path)
        self.review_round()
        self.review_round()

    def final_manifest(self):
        checkpoint = self.checkpoint()
        candidate = checkpoint["candidate"]
        checks = [
            {"check_id": check_id, "status": "pending" if check_id == "human-approval" else "passed"}
            for check_id in checkpoint["required_checks"]
        ]
        return {
            "schema_version": "zxy.final-manifest/v1",
            "run_id": checkpoint["run_id"],
            "package_id": checkpoint["package_id"],
            "input_snapshot_id": checkpoint["input_snapshot_id"],
            "config_id": checkpoint["config_id"],
            "package_sha256": checkpoint["package_sha256"],
            "input_sha256": checkpoint["input_sha256"],
            "config_sha256": checkpoint["config_sha256"],
            "analytical_artifact_ids": list(candidate["analyst_artifact_ids"]),
            "calculation_artifact_ids": list(candidate["calculation_ids"]),
            "valuation_assumptions_artifact_id": None,
            "valuation_sensitivity_artifact_id": None,
            "review_rounds": deepcopy(checkpoint["reviews"]),
            "findings": [deepcopy(checkpoint["findings"][key]) for key in sorted(checkpoint["findings"])],
            "resolutions": deepcopy(checkpoint["resolutions"]),
            "report_sha256s": {
                "narrative": checkpoint["artifact_index"][candidate["report_artifact_id"]]["sha256"],
            },
            "executed_checks": checks,
            "workflow_status": "verified",
            "financial_conclusion": candidate["integrated_conclusion"],
            "human_approval_identity": None,
            "human_approved_at": None,
        }

    def write_final_manifest(self, payload=None):
        manifest_path = self.deliveries / "final-manifest.json"
        manifest_path.write_text(json.dumps(payload or self.final_manifest(), indent=2, sort_keys=True) + "\n")
        return manifest_path
