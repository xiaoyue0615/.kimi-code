from __future__ import annotations

from dataclasses import asdict
import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any, Callable

try:
    from .calculations import recalculate
    from .contracts import Candidate, FinalManifest, Finding, WorkerReport, WorkRequest
    from .inputs import load_input_snapshot
    from .packaging import active_pointer_for, bind_release, build_package, load_release, verify_package as verify_release_files
    from .storage import RunStore, canonical_json, require_id, sha256_bytes, sha256_file
    from .validation import (
        ValidationError, candidate_from_dict, calculation_from_dict, final_manifest_from_dict,
        finding_from_dict, require_dict, require_hash, require_nonnegative_int, require_text,
        work_request_from_dict, worker_report_from_dict,
    )
except ImportError:
    from calculations import recalculate
    from contracts import Candidate, FinalManifest, Finding, WorkerReport, WorkRequest
    from inputs import load_input_snapshot
    from packaging import active_pointer_for, bind_release, build_package, load_release, verify_package as verify_release_files
    from storage import RunStore, canonical_json, require_id, sha256_bytes, sha256_file
    from validation import (
        ValidationError, candidate_from_dict, calculation_from_dict, final_manifest_from_dict,
        finding_from_dict, require_dict, require_hash, require_nonnegative_int, require_text,
        work_request_from_dict, worker_report_from_dict,
    )


ANALYST_ROLES = ("data-researcher", "business-analyst", "financial-analyst", "valuation-analyst")
CONSOLIDATED_CRITIC_ROLE = "critic-lead"
SPECIALIST_CRITIC_ROLES = ("source-critic", "calculation-critic", "valuation-critic", "analytical-critic")
CRITIC_ROLES = (CONSOLIDATED_CRITIC_ROLE, *SPECIALIST_CRITIC_ROLES)
DEFAULT_BUDGETS = {
    "review_rounds": 3,
    "repair_allowance_per_task": 1,
    "task_wait_minutes": 10,
    "total_elapsed_minutes": 30,
}
MAX_BUDGETS = dict(DEFAULT_BUDGETS)
FINALIZATION_RESERVE_SECONDS = 5 * 60
DEFAULT_REQUIRED_CHECKS = (
    "source-locators-and-hashes",
    "reported-assumption-derived-separation",
    "targeted-calculation-recalculations",
    "period-currency-unit-definition-consistency",
    "valuation-method-selection-and-assumptions",
    "consolidated-review-with-targeted-specialists",
    "two-clean-reviews-identical-candidate-and-evidence",
    "final-package-validation",
    "human-approval",
)
DEFAULT_REVIEW_POLICY = {
    "required_critics": [CONSOLIDATED_CRITIC_ROLE],
    "minimum_independent_ratio_recalculations": 3,
    "consecutive_clean_full_reviews": 2,
    "blocking_severities": ["critical", "major"],
}
REPAIR_ROLE_FOR_CRITIC = {
    "source-critic": "data-researcher",
    "calculation-critic": "financial-analyst",
    "valuation-critic": "valuation-analyst",
    "analytical-critic": "business-analyst",
}


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _timestamp(value: dt.datetime) -> str:
    if value.tzinfo is None:
        raise ValidationError("Controller clock must return an aware datetime")
    return value.isoformat()


def _parse_time(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def candidate_digest(candidate: Candidate | dict[str, Any]) -> str:
    payload = asdict(candidate) if isinstance(candidate, Candidate) else dict(candidate)
    payload.pop("candidate_sha256", None)
    return sha256_bytes(canonical_json(payload))


def evidence_identity(candidate: Candidate | dict[str, Any]) -> str:
    payload = asdict(candidate) if isinstance(candidate, Candidate) else dict(candidate)
    material = {
        "analyst_artifact_ids": sorted(payload["analyst_artifact_ids"]),
        "calculation_ids": sorted(payload["calculation_ids"]),
        "valuation_artifact_id": payload["valuation_artifact_id"],
        "valuation_inapplicability_reason": payload["valuation_inapplicability_reason"],
    }
    return "evidence-" + sha256_bytes(canonical_json(material))


class Controller:
    def __init__(self, project_root: str | Path, run_id: str, clock: Callable[[], dt.datetime] | None = None):
        self.store = RunStore(project_root, run_id)
        self.run_id = self.store.run_id
        self.clock = clock or utc_now

    @classmethod
    def init(
        cls,
        project_root: str | Path,
        run_id: str,
        brief_path: str | Path,
        config_path: str | Path,
        input_path: str | Path,
        package_path: str | Path,
        package_id: str,
        clock: Callable[[], dt.datetime] | None = None,
    ) -> dict[str, Any]:
        brief_bytes = Path(brief_path).read_bytes()
        config_bytes = Path(config_path).read_bytes()
        snapshot, input_bytes = load_input_snapshot(input_path)
        package_location = Path(package_path).resolve()
        if package_location.is_dir():
            package_root = package_location
            package_release = build_package(package_root)
        elif package_location.name == "kimi.plugin.json":
            package_root = package_location.parent
            package_release = build_package(package_root)
        else:
            package_root = package_location.parent
            package_release = load_release(package_location)
            verify_release_files(package_root, package_release)
        if package_id != package_release["package_id"]:
            raise ValidationError("Explicit package_id does not match the complete package content digest")
        active_release_path = active_pointer_for(package_root)
        if active_release_path:
            try:
                from .releases import ReleaseStore
            except ImportError:
                from releases import ReleaseStore
            active = ReleaseStore(Path(active_release_path).parent).active()
            if active["release"]["package_id"] != package_release["package_id"]:
                raise ValidationError("New runs must use the current adopted release")
        config = require_dict(json.loads(config_bytes), "config")
        if config.get("schema_version") != "zxy.research-config/v1":
            raise ValidationError("Unsupported config schema_version")
        budgets = require_dict(config.get("budgets", {}), "budgets")
        frozen_budgets = {name: budgets.get(name, default) for name, default in DEFAULT_BUDGETS.items()}
        for name, value in frozen_budgets.items():
            if value is None and name in {"task_wait_minutes", "total_elapsed_minutes"}:
                continue
            require_nonnegative_int(value, name)
            if value < 1:
                raise ValidationError(f"{name} must be positive")
            if value > MAX_BUDGETS[name]:
                raise ValidationError(f"{name} exceeds the approved maximum of {MAX_BUDGETS[name]}")
        review_policy = dict(DEFAULT_REVIEW_POLICY)
        review_policy.update(require_dict(config.get("review_policy", {}), "review_policy"))
        if review_policy.get("required_critics") != [CONSOLIDATED_CRITIC_ROLE]:
            raise ValidationError("V1 requires a consolidated critic-lead review with targeted specialists")
        if review_policy.get("minimum_independent_ratio_recalculations") != 3:
            raise ValidationError("V1 requires three independent ratio recalculations")
        if review_policy.get("consecutive_clean_full_reviews") != 2:
            raise ValidationError("V1 requires two consecutive clean full reviews")
        if review_policy.get("blocking_severities") != ["critical", "major"]:
            raise ValidationError("V1 blocking severities are critical and major")
        required_checks = config.get("required_checks", list(DEFAULT_REQUIRED_CHECKS))
        if not isinstance(required_checks, list) or not required_checks or not all(isinstance(item, str) and item for item in required_checks):
            raise ValidationError("required_checks must be a non-empty string list")
        if "human-approval" not in required_checks:
            required_checks.append("human-approval")
        required_checks = list(dict.fromkeys(required_checks))
        now = _timestamp((clock or utc_now)())
        checkpoint = {
            "schema_version": "zxy.run-checkpoint/v1",
            "run_id": require_id(run_id, "run_id"),
            "revision": 0,
            "status": "ACTIVE",
            "phase": "SOURCE_COLLECTION",
            "created_at": now,
            "updated_at": now,
            "package_id": package_release["package_id"],
            "package_sha256": package_release["content_digest"],
            "package_release": package_release,
            "package_root": str(package_root),
            "active_release_path": active_release_path,
            "migrations": [],
            "input_snapshot_id": require_text(snapshot.get("snapshot_id"), "snapshot_id"),
            "input_sha256": sha256_bytes(input_bytes),
            "config_id": require_text(config.get("case_id"), "config.case_id"),
            "config_sha256": sha256_bytes(config_bytes),
            "mandate_sha256": sha256_bytes(brief_bytes),
            "target_company": config.get("target_company"),
            "required_checks": required_checks,
            "budgets": frozen_budgets,
            "review_policy": review_policy,
            "report_contract": config.get("report", {}),
            "artifact_index": {},
            "requests": {},
            "active_request_id": None,
            "committed_tasks": {},
            "native_child_ids": [],
            "candidate": None,
            "candidate_history": [],
            "current_review_round": 0,
            "review_in_progress": None,
            "review_parent_agent_id": None,
            "reviews": [],
            "findings": {},
            "finding_tasks": {},
            "finding_critic_roles": {},
            "resolutions": [],
            "repair_usage": {role: 0 for role in ANALYST_ROLES},
            "repair_queue": [],
            "completed_review_rounds": 0,
            "clean_review_streak": 0,
            "last_clean_pair": None,
            "final_manifest": None,
            "human_approval": None,
            "outcome": None,
        }
        store = RunStore(project_root, run_id)
        result = store.initialize(checkpoint, {"package_id": package_release["package_id"], "input_snapshot_id": snapshot["snapshot_id"]})
        bind_release(project_root, package_root, package_release)
        return cls._response(result, "init", package_id=package_release["package_id"])

    @staticmethod
    def _response(checkpoint: dict[str, Any], operation: str, **extra: Any) -> dict[str, Any]:
        result = {
            "operation": operation,
            "status": checkpoint["status"],
            "evidence_label": "deterministic",
            "run_id": checkpoint["run_id"],
            "revision": checkpoint["revision"],
            "phase": checkpoint["phase"],
        }
        result.update(extra)
        return result

    def _checkpoint(self) -> dict[str, Any]:
        return self.store.read_checkpoint()

    def _verify_release(
        self, checkpoint: dict[str, Any], available_package_root: str | Path | None = None,
    ) -> None:
        active_path = checkpoint.get("active_release_path")
        if active_path:
            try:
                from .releases import ReleaseStore
            except ImportError:
                from releases import ReleaseStore
            active = ReleaseStore(Path(active_path).parent).active()
            if active["release"]["package_id"] != checkpoint["package_id"]:
                raise ValidationError(
                    f"Run is bound to {checkpoint['package_id']}, but active release is "
                    f"{active['release']['package_id']}; explicit validated migration is required"
                )
        if available_package_root is not None:
            verify_release_files(available_package_root, checkpoint["package_release"])
        elif not active_path:
            verify_release_files(checkpoint["package_root"], checkpoint["package_release"])

    def resume(self, available_package_root: str | Path | None = None) -> dict[str, Any]:
        checkpoint = self._checkpoint()
        self._verify_release(checkpoint, available_package_root)
        return self._response(
            checkpoint, "resume", next=self._next_action(checkpoint),
            outcome=checkpoint.get("outcome"), recovery="validated",
        )

    def status(self) -> dict[str, Any]:
        checkpoint = self._checkpoint()
        return self._response(
            checkpoint, "status", active_request_id=checkpoint["active_request_id"],
            completed_review_rounds=checkpoint["completed_review_rounds"],
            clean_review_streak=checkpoint["clean_review_streak"],
            repair_usage=checkpoint["repair_usage"], outcome=checkpoint["outcome"],
            package_id=checkpoint["package_id"], input_snapshot_id=checkpoint["input_snapshot_id"],
            deadline_at=self._deadline_at(checkpoint), remaining_seconds=self._remaining_seconds(checkpoint),
        )

    def _artifact_id(self, checkpoint: dict[str, Any], role: str) -> str:
        committed = checkpoint["committed_tasks"].get(role)
        if not committed:
            raise ValidationError(f"Required committed artifact is missing: {role}")
        return committed["artifact_id"]

    def _dependencies(self, checkpoint: dict[str, Any], role: str, kind: str) -> list[str]:
        if kind == "repair":
            return [checkpoint["candidate"]["artifact_id"]]
        if role == "data-researcher":
            return []
        if role in {"business-analyst", "financial-analyst"}:
            return [self._artifact_id(checkpoint, "data-researcher")]
        if role == "valuation-analyst":
            return [self._artifact_id(checkpoint, "business-analyst"), self._artifact_id(checkpoint, "financial-analyst")]
        if role in CRITIC_ROLES:
            return [checkpoint["candidate"]["artifact_id"]]
        raise ValidationError(f"Unsupported role: {role}")

    def _next_action(self, checkpoint: dict[str, Any]) -> dict[str, Any] | None:
        remaining = self._remaining_seconds(checkpoint)
        if remaining is not None and remaining <= 0 and checkpoint["status"] in {"ACTIVE", "PAUSED"}:
            return {"operation": "enforce-deadline"}
        if checkpoint["active_request_id"]:
            request = checkpoint["requests"][checkpoint["active_request_id"]]
            if (
                checkpoint["status"] == "ACTIVE"
                and remaining is not None
                and remaining <= FINALIZATION_RESERVE_SECONDS
                and checkpoint["phase"] != "AWAITING_HUMAN_APPROVAL"
            ):
                return {
                    "operation": "finalize", "time_limited": True,
                    "active_request_id": checkpoint["active_request_id"],
                    "remaining_seconds": remaining,
                }
            return {"operation": "submit", "request": request["request"], "parent_agent_id": request["parent_agent_id"]}
        if checkpoint["status"] != "ACTIVE":
            return None
        if checkpoint.get("finalization_reason"):
            return {
                "operation": "finalize", "time_limited": True,
                "reason": checkpoint["finalization_reason"], "remaining_seconds": remaining,
            }
        if remaining is not None and remaining <= FINALIZATION_RESERVE_SECONDS and checkpoint["phase"] != "AWAITING_HUMAN_APPROVAL":
            return {"operation": "finalize", "time_limited": True, "remaining_seconds": remaining}
        phase = checkpoint["phase"]
        if phase == "SOURCE_COLLECTION":
            if "data-researcher" not in checkpoint["committed_tasks"]:
                return {"operation": "dispatch", "role": "data-researcher", "task_id": "data-researcher", "kind": "worker"}
            return None
        if phase == "ANALYSIS":
            for role in ANALYST_ROLES[1:]:
                if role not in checkpoint["committed_tasks"]:
                    return {"operation": "dispatch", "role": role, "task_id": role, "kind": "worker"}
            return None
        if phase == "INTEGRATION":
            return {"operation": "integrate", "candidate_id": None}
        if phase == "REVIEW":
            review = checkpoint.get("review_in_progress")
            if review:
                if CONSOLIDATED_CRITIC_ROLE not in review["reports"]:
                    return {
                        "operation": "dispatch", "role": CONSOLIDATED_CRITIC_ROLE,
                        "task_id": f"{CONSOLIDATED_CRITIC_ROLE}-round-{review['round']}", "kind": "critic",
                    }
                for role in review["specialist_requests"]:
                    if role not in review["reports"]:
                        return {"operation": "dispatch", "role": role, "task_id": f"{role}-round-{review['round']}", "kind": "critic"}
                return {"operation": "complete-review", "round": review["round"]}
            return None
        if phase == "REPAIR":
            for task_id in checkpoint["repair_queue"]:
                role = task_id
                if checkpoint["repair_usage"].get(role, 0) < checkpoint["budgets"]["repair_allowance_per_task"]:
                    return {"operation": "dispatch", "role": role, "task_id": role, "kind": "repair"}
            return None
        if phase == "AWAITING_HUMAN_APPROVAL":
            return {"operation": "approve"}
        return None

    def next(self) -> dict[str, Any]:
        checkpoint = self._checkpoint()
        return self._response(
            checkpoint, "next", next=self._next_action(checkpoint), outcome=checkpoint.get("outcome"),
            deadline_at=self._deadline_at(checkpoint), remaining_seconds=self._remaining_seconds(checkpoint),
        )

    def enforce_deadline(self) -> dict[str, Any]:
        current = self._checkpoint()
        remaining = self._remaining_seconds(current)
        if remaining is None or remaining > 0 or current["status"] not in {"ACTIVE", "PAUSED"}:
            return self._response(current, "enforce-deadline", next=self._next_action(current), outcome=current.get("outcome"))

        def transition(checkpoint: dict[str, Any]) -> None:
            self._touch(checkpoint)
            remaining = self._remaining_seconds(checkpoint)
            if remaining is not None and remaining <= 0 and checkpoint["status"] in {"ACTIVE", "PAUSED"}:
                self._exhausted(checkpoint, "Total elapsed budget reached before a final report was committed")

        checkpoint, _ = self.store.mutate(current["revision"], "deadline-enforced", {}, transition)
        return self._response(checkpoint, "enforce-deadline", next=self._next_action(checkpoint), outcome=checkpoint.get("outcome"))

    def _exhausted(self, checkpoint: dict[str, Any], reason: str) -> None:
        checkpoint["status"] = "EXHAUSTED"
        checkpoint["outcome"] = {"status": "EXHAUSTED", "reason": reason}

    def _touch(self, checkpoint: dict[str, Any]) -> None:
        checkpoint["updated_at"] = _timestamp(self.clock())

    def _deadline(self, checkpoint: dict[str, Any]) -> dt.datetime | None:
        total_minutes = checkpoint["budgets"]["total_elapsed_minutes"]
        if total_minutes is None:
            return None
        return _parse_time(checkpoint["created_at"]) + dt.timedelta(minutes=total_minutes)

    def _deadline_at(self, checkpoint: dict[str, Any]) -> str | None:
        deadline = self._deadline(checkpoint)
        return _timestamp(deadline) if deadline is not None else None

    def _remaining_seconds(self, checkpoint: dict[str, Any]) -> int | None:
        deadline = self._deadline(checkpoint)
        if deadline is None:
            return None
        return max(0, int((deadline - self.clock()).total_seconds()))

    def _scope(self, checkpoint: dict[str, Any]) -> str:
        remaining = self._remaining_seconds(checkpoint)
        if remaining is None or remaining > 20 * 60:
            return "full"
        if remaining > 10 * 60:
            return "reduced"
        return "essential"

    def _elapsed_guard(self, checkpoint: dict[str, Any]) -> bool:
        remaining = self._remaining_seconds(checkpoint)
        if remaining is not None and remaining <= 0:
            self._exhausted(checkpoint, "Total elapsed budget reached before a final report was committed")
            return True
        return False

    def dispatch(self, expected_revision: int) -> dict[str, Any]:
        self._verify_release(self._checkpoint())
        def transition(checkpoint: dict[str, Any]) -> dict[str, Any]:
            self._touch(checkpoint)
            if checkpoint["status"] != "ACTIVE":
                return {"request": None, "outcome": checkpoint.get("outcome")}
            if checkpoint["active_request_id"]:
                raise ValidationError("An active request must reach a collection boundary before another dispatch")
            if self._elapsed_guard(checkpoint):
                return {"request": None, "outcome": checkpoint["outcome"]}
            remaining = self._remaining_seconds(checkpoint)
            if remaining is not None and remaining <= FINALIZATION_RESERVE_SECONDS:
                return {"request": None, "outcome": None, "next": self._next_action(checkpoint)}
            action = self._next_action(checkpoint)
            if not action or action["operation"] != "dispatch":
                raise ValidationError("No work is eligible for dispatch in the committed state")
            if checkpoint["completed_review_rounds"] >= checkpoint["budgets"]["review_rounds"] and action["kind"] in {"critic", "repair"}:
                self._exhausted(checkpoint, "Review round budget exhausted before dispatch")
                return {"request": None, "outcome": checkpoint["outcome"]}
            role = action["role"]
            task_id = action["task_id"]
            kind = action["kind"]
            serial = checkpoint["revision"] + 1
            request_id = require_id(f"request-{serial:04d}-{task_id}", "request_id")
            attempt_id = require_id(f"attempt-{serial:04d}-{task_id}", "attempt_id")
            if request_id in checkpoint["requests"]:
                raise ValidationError("Request identity collision")
            if kind == "critic":
                review = checkpoint["review_in_progress"]
                round_number = review["round"]
                parent_agent_id = checkpoint["review_parent_agent_id"]
                frozen_hash = checkpoint["candidate"]["candidate_sha256"]
                evidence_id = checkpoint["candidate"]["evidence_snapshot_id"]
            elif kind == "repair":
                round_number = checkpoint["completed_review_rounds"]
                parent_agent_id = f"research-lead-{self.run_id}"
                frozen_hash = checkpoint["candidate"]["candidate_sha256"]
                evidence_id = checkpoint["candidate"]["evidence_snapshot_id"]
                checkpoint["repair_usage"][role] = checkpoint["repair_usage"].get(role, 0) + 1
            else:
                round_number = 0
                parent_agent_id = f"research-lead-{self.run_id}"
                frozen_hash = None
                evidence_id = checkpoint["input_snapshot_id"]
            request = WorkRequest(
                schema_version="zxy.work-request/v1", run_id=self.run_id, task_id=task_id,
                request_id=request_id, attempt_id=attempt_id, role=role, round=round_number,
                state_revision=checkpoint["revision"], package_id=checkpoint["package_id"],
                input_snapshot_id=checkpoint["input_snapshot_id"],
                dependencies=self._dependencies(checkpoint, role, kind),
                frozen_candidate_sha256=frozen_hash, evidence_snapshot_id=evidence_id,
                repair_allowance=checkpoint["repair_usage"].get(role, 0),
                output_path=f"attempts/{attempt_id}/artifact.json",
            )
            remaining = self._remaining_seconds(checkpoint)
            task_wait_minutes = checkpoint["budgets"]["task_wait_minutes"]
            if remaining is None:
                effective_task_seconds = task_wait_minutes * 60 if task_wait_minutes is not None else None
            elif task_wait_minutes is None:
                effective_task_seconds = max(0, remaining - FINALIZATION_RESERVE_SECONDS)
            else:
                effective_task_seconds = min(
                    task_wait_minutes * 60,
                    max(0, remaining - FINALIZATION_RESERVE_SECONDS),
                )
            effective_deadline = (
                _timestamp(self.clock() + dt.timedelta(seconds=effective_task_seconds))
                if effective_task_seconds is not None else None
            )
            checkpoint["requests"][request_id] = {
                "request": asdict(request), "kind": kind, "parent_agent_id": parent_agent_id,
                "dispatched_at": _timestamp(self.clock()), "submissions": [],
                "effective_deadline_at": effective_deadline, "scope": self._scope(checkpoint),
            }
            checkpoint["active_request_id"] = request_id
            return {
                "request": asdict(request), "parent_agent_id": parent_agent_id, "outcome": None,
                "deadline_at": self._deadline_at(checkpoint), "remaining_seconds": remaining,
                "effective_task_seconds": effective_task_seconds, "effective_deadline_at": effective_deadline,
                "scope": self._scope(checkpoint),
            }

        checkpoint, result = self.store.mutate(expected_revision, "dispatch", {}, transition)
        return self._response(checkpoint, "dispatch", **result)

    def _reject_delivery(self, reason: str, report_bytes: bytes, artifact_bytes: bytes | None) -> dict[str, Any]:
        records = [self.store.quarantine("rejected-report", report_bytes)]
        if artifact_bytes is not None:
            records.append(self.store.quarantine("rejected-artifact", artifact_bytes))
        checkpoint = self._checkpoint()
        return self._response(checkpoint, "submit", delivery_status="quarantined", reason=reason, quarantine=records)

    @staticmethod
    def _validate_submission(
        checkpoint: dict[str, Any], report: WorkerReport, artifact: dict[str, Any], expected_revision: int,
    ) -> dict[str, Any]:
        if checkpoint["status"] not in {"ACTIVE", "PAUSED"}:
            raise ValidationError("Terminal runs do not accept deliveries")
        if checkpoint["revision"] != expected_revision:
            raise ValidationError("Delivery expected_revision is stale")
        request_id = checkpoint.get("active_request_id")
        if not request_id or report.request_id != request_id:
            raise ValidationError("Delivery is stale, duplicate, or not the active request")
        record = checkpoint["requests"][request_id]
        request = work_request_from_dict(record["request"])
        expected_fields = {
            "run_id": checkpoint["run_id"], "task_id": request.task_id, "attempt_id": request.attempt_id,
            "role": request.role, "round": request.round, "state_revision": request.state_revision,
            "package_id": checkpoint["package_id"], "input_snapshot_id": checkpoint["input_snapshot_id"],
            "dependencies": request.dependencies,
        }
        for name, expected in expected_fields.items():
            if getattr(report, name) != expected:
                raise ValidationError(f"Worker report {name} does not match the active request")
        if report.parent_agent_id != record["parent_agent_id"]:
            raise ValidationError("Native parent_agent_id does not match dispatch")
        if report.child_agent_id in checkpoint["native_child_ids"]:
            raise ValidationError("Native child_agent_id has already been consumed")
        required_artifact_fields = {
            "run_id": report.run_id, "task_id": report.task_id, "request_id": report.request_id,
            "attempt_id": report.attempt_id, "role": report.role, "package_id": report.package_id,
            "input_snapshot_id": report.input_snapshot_id,
        }
        for name, expected in required_artifact_fields.items():
            if artifact.get(name) != expected:
                raise ValidationError(f"Worker artifact {name} does not match the active request")
        if record["kind"] == "critic":
            if artifact.get("critic_role") != request.role or artifact.get("review_round") != request.round:
                raise ValidationError("Critic role or review round mismatch")
            if artifact.get("candidate_sha256") != request.frozen_candidate_sha256 or artifact.get("evidence_snapshot_id") != request.evidence_snapshot_id:
                raise ValidationError("Critic did not review the frozen candidate and evidence")
        return record

    @staticmethod
    def _findings(artifact: dict[str, Any], request: WorkRequest) -> list[Finding]:
        raw_findings = artifact.get("findings")
        if not isinstance(raw_findings, list):
            raise ValidationError("Critic artifact findings must be a list")
        findings = [finding_from_dict(item) for item in raw_findings]
        identifiers = [item.finding_id for item in findings]
        if len(set(identifiers)) != len(identifiers):
            raise ValidationError("Finding IDs must be distinct within a critic artifact")
        for finding in findings:
            if finding.review_round != request.round or finding.candidate_sha256 != request.frozen_candidate_sha256 or finding.evidence_snapshot_id != request.evidence_snapshot_id:
                raise ValidationError("Finding review, candidate, or evidence identity mismatch")
        return findings

    def _apply_finding_verifications(
        self, checkpoint: dict[str, Any], artifact: dict[str, Any], request: WorkRequest,
    ) -> None:
        verifications = artifact.get("finding_verifications", [])
        if not isinstance(verifications, list):
            raise ValidationError("finding_verifications must be a list")
        for item in verifications:
            verification = require_dict(item, "finding verification")
            if set(verification) != {"finding_id", "status", "resolution_artifact_id"}:
                raise ValidationError("Finding verification fields must be finding_id, status, and resolution_artifact_id")
            finding_id = require_text(verification["finding_id"], "finding_id")
            if verification["status"] not in {"resolved", "open"}:
                raise ValidationError("Finding verification status must be resolved or open")
            finding = checkpoint["findings"].get(finding_id)
            if finding is None or finding["review_round"] >= request.round:
                raise ValidationError("Critic can only verify a finding from an earlier review round")
            if checkpoint["finding_critic_roles"].get(finding_id) != request.role:
                raise ValidationError("Finding must be verified by the same specialist Critic role")
            resolution_id = finding.get("resolution_artifact_id")
            if finding["status"] != "open" or resolution_id is None or verification["resolution_artifact_id"] != resolution_id:
                raise ValidationError("Finding verification does not match the pending repair artifact")
            resolution = next(
                (item for item in reversed(checkpoint["resolutions"]) if item["finding_id"] == finding_id),
                None,
            )
            if resolution is None or resolution["resolution_artifact_id"] != resolution_id:
                raise ValidationError("Finding verification lacks a committed resolution record")
            verification_artifact_id = f"{request.attempt_id}-artifact"
            resolution["verification_artifact_id"] = verification_artifact_id
            resolution["verification_review_round"] = request.round
            if verification["status"] == "resolved":
                finding["status"] = "resolved"
                resolution["verification_status"] = "verified"
            else:
                resolution["verification_status"] = "rejected"

    @staticmethod
    def _validate_consolidated_critic(artifact: dict[str, Any]) -> None:
        requested = artifact.get("specialist_requests")
        concerns = artifact.get("material_concerns")
        if not isinstance(requested, list) or not all(isinstance(item, str) for item in requested):
            raise ValidationError("Consolidated review specialist_requests must be a string list")
        if len(set(requested)) != len(requested) or not set(requested) <= set(SPECIALIST_CRITIC_ROLES):
            raise ValidationError("Consolidated review requested an invalid or duplicate specialist")
        if not isinstance(concerns, list):
            raise ValidationError("Consolidated review material_concerns must be a list")
        concern_roles = set()
        for concern in concerns:
            concern = require_dict(concern, "material concern")
            role = require_text(concern.get("critic_role"), "material concern critic_role")
            require_text(concern.get("issue"), "material concern issue")
            refs = concern.get("evidence_refs")
            if not isinstance(refs, list) or not refs or not all(isinstance(item, str) and item for item in refs):
                raise ValidationError("Material concerns require evidence references")
            concern_roles.add(role)
        if concern_roles != set(requested):
            raise ValidationError("Material concerns and specialist requests must identify the same roles")

    @staticmethod
    def _validate_calculation_critic(artifact: dict[str, Any], checkpoint: dict[str, Any], findings: list[Finding]) -> None:
        request = artifact.get("recalculation_request")
        returned = artifact.get("recalculation_result")
        expected = recalculate(request)
        if returned != expected:
            raise ValidationError("Calculation Critic result does not match independent recalculation")
        if expected["recalculation_count"] < 3 or expected["distinct_ratio_count"] < 3:
            raise ValidationError("Calculation Critic requires three distinct ratios")
        candidate_ids = set(checkpoint["candidate"]["calculation_ids"])
        specification_ids = {item["calculation_id"] for item in request["specifications"]}
        analyst_ids = {item["calculation_id"] for item in request["analyst_calculations"]}
        if specification_ids != analyst_ids or not specification_ids <= candidate_ids:
            raise ValidationError("Recalculations must match candidate calculation identities")
        if expected["mismatch_count"] and not any(item.delivery_blocking and item.category == "calculation" for item in findings):
            raise ValidationError("Calculation mismatches require a delivery-blocking calculation finding")

    def submit(self, expected_revision: int, report_path: str | Path) -> dict[str, Any]:
        report_file = Path(report_path)
        try:
            report_bytes = report_file.read_bytes()
        except OSError:
            raise
        artifact_bytes = None
        try:
            report = worker_report_from_dict(json.loads(report_bytes))
            artifact_file = Path(report.artifact_path)
            if not artifact_file.is_absolute():
                artifact_file = report_file.parent / artifact_file
            artifact_bytes = artifact_file.read_bytes()
            if sha256_bytes(artifact_bytes) != report.artifact_sha256:
                raise ValidationError("Worker artifact SHA-256 mismatch")
            artifact = require_dict(json.loads(artifact_bytes), "worker artifact")
            checkpoint = self._checkpoint()
            self._validate_submission(checkpoint, report, artifact, expected_revision)
            request_record = checkpoint["requests"][report.request_id]
            request = work_request_from_dict(request_record["request"])
            findings = self._findings(artifact, request) if request_record["kind"] == "critic" else []
            calculations = artifact.get("calculations", [])
            if not isinstance(calculations, list):
                raise ValidationError("calculations must be a list")
            parsed_calculations = [calculation_from_dict(item) for item in calculations]
            if request_record["kind"] == "worker" and request.role == "financial-analyst" and len(parsed_calculations) < 3:
                raise ValidationError("Financial analysis requires at least three source-bound calculations")
            if request_record["kind"] == "critic" and request.role == CONSOLIDATED_CRITIC_ROLE:
                self._validate_consolidated_critic(artifact)
            if request_record["kind"] == "critic" and request.role == "calculation-critic":
                self._validate_calculation_critic(artifact, checkpoint, findings)
            reference = {"path": request.output_path, "sha256": report.artifact_sha256}
        except (ValidationError, json.JSONDecodeError, KeyError, OSError) as exc:
            return self._reject_delivery(str(exc), report_bytes, artifact_bytes)

        def transition(checkpoint: dict[str, Any]) -> dict[str, Any]:
            self._touch(checkpoint)
            record = self._validate_submission(checkpoint, report, artifact, expected_revision)
            request = work_request_from_dict(record["request"])
            artifact_id = f"{request.attempt_id}-artifact"
            if artifact_id in checkpoint["artifact_index"]:
                raise ValidationError("Worker artifact identity is not unique")
            checkpoint["artifact_index"][artifact_id] = {
                **reference, "kind": record["kind"], "role": request.role, "task_id": request.task_id,
                "request_id": request.request_id, "attempt_id": request.attempt_id,
            }
            for calculation in parsed_calculations:
                if calculation.calculation_id in checkpoint["artifact_index"]:
                    raise ValidationError(f"Duplicate calculation identity: {calculation.calculation_id}")
                checkpoint["artifact_index"][calculation.calculation_id] = {
                    **reference, "kind": "calculation", "role": request.role,
                    "parent_artifact_id": artifact_id,
                }
            report_record = asdict(report)
            report_record["artifact_path"] = reference["path"]
            record["submissions"].append(report_record)
            checkpoint["native_child_ids"].append(report.child_agent_id)
            checkpoint["active_request_id"] = None
            if record["kind"] == "critic":
                review = checkpoint["review_in_progress"]
                review["reports"][request.role] = {
                    "artifact_id": artifact_id, "artifact_sha256": reference["sha256"],
                    "request_id": request.request_id, "attempt_id": request.attempt_id,
                    "parent_agent_id": report.parent_agent_id, "child_agent_id": report.child_agent_id,
                }
                if request.role == CONSOLIDATED_CRITIC_ROLE:
                    review["specialist_requests"] = list(artifact["specialist_requests"])
                finding_tasks = artifact.get("finding_tasks", {})
                if not isinstance(finding_tasks, dict):
                    raise ValidationError("finding_tasks must be an object")
                for finding in findings:
                    if finding.finding_id in checkpoint["findings"]:
                        raise ValidationError(f"Duplicate finding identity: {finding.finding_id}")
                    checkpoint["findings"][finding.finding_id] = asdict(finding)
                    checkpoint["finding_critic_roles"][finding.finding_id] = request.role
                    target = finding_tasks.get(finding.finding_id)
                    if target is None and request.role == CONSOLIDATED_CRITIC_ROLE:
                        raise ValidationError("Consolidated findings require an explicit analyst repair target")
                    if target is None:
                        target = REPAIR_ROLE_FOR_CRITIC[request.role]
                    if target not in ANALYST_ROLES:
                        raise ValidationError("Repair target must be an analyst role")
                    checkpoint["finding_tasks"][finding.finding_id] = target
                self._apply_finding_verifications(checkpoint, artifact, request)
            else:
                checkpoint["committed_tasks"][request.role] = {
                    "artifact_id": artifact_id, "artifact_sha256": reference["sha256"],
                    "request_id": request.request_id, "attempt_id": request.attempt_id,
                    "kind": record["kind"], "round": request.round,
                }
                if record["kind"] == "repair":
                    for finding_id, finding in checkpoint["findings"].items():
                        if finding_id in checkpoint["repair_queue_findings"].get(request.role, []) and finding["status"] == "open":
                            finding["resolution_artifact_id"] = artifact_id
                            checkpoint["resolutions"].append({
                                "finding_id": finding_id, "resolution_artifact_id": artifact_id,
                                "task_id": request.role, "review_round": finding["review_round"],
                                "verification_status": "pending",
                            })
                    checkpoint["repair_queue"] = [item for item in checkpoint["repair_queue"] if item != request.role]
                    checkpoint["clean_review_streak"] = 0
                    checkpoint["last_clean_pair"] = None
                    checkpoint["phase"] = "INTEGRATION" if not checkpoint["repair_queue"] else "REPAIR"
                elif request.role == "data-researcher":
                    checkpoint["phase"] = "ANALYSIS"
                elif request.role == "valuation-analyst":
                    checkpoint["phase"] = "INTEGRATION"
            elapsed_task = self.clock() - _parse_time(record["dispatched_at"])
            finalization_required = False
            task_wait_minutes = checkpoint["budgets"]["task_wait_minutes"]
            if task_wait_minutes is not None and elapsed_task.total_seconds() > task_wait_minutes * 60:
                checkpoint["phase"] = "INTEGRATION"
                checkpoint["finalization_reason"] = f"Task wait budget exceeded at collection boundary: {request.task_id}"
                finalization_required = True
            else:
                remaining = self._remaining_seconds(checkpoint)
                if remaining is not None and remaining <= 0:
                    self._exhausted(checkpoint, "Total elapsed budget reached before a final report was committed")
            return {
                "artifact_id": artifact_id, "artifact_sha256": reference["sha256"],
                "finding_count": len(findings), "finalization_required": finalization_required,
            }

        try:
            checkpoint, result = self.store.mutate(
                expected_revision,
                "submit",
                {"request_id": report.request_id, "attempt_id": report.attempt_id},
                transition,
                artifacts=[(request.output_path, artifact_bytes)],
            )
        except ValidationError as exc:
            return self._reject_delivery(str(exc), report_bytes, artifact_bytes)
        return self._response(
            checkpoint, "submit", delivery_status="committed", outcome=checkpoint.get("outcome"), **result,
        )

    def integrate(self, expected_revision: int, candidate_path: str | Path, report_path: str | Path) -> dict[str, Any]:
        candidate_bytes = Path(candidate_path).read_bytes()
        report_bytes = Path(report_path).read_bytes()
        candidate = candidate_from_dict(json.loads(candidate_bytes))
        if candidate.candidate_sha256 != candidate_digest(candidate):
            raise ValidationError("candidate_sha256 must hash the canonical candidate excluding that field")
        require_id(candidate.candidate_id, "candidate_id")
        if candidate.report_sha256 != sha256_bytes(report_bytes):
            raise ValidationError("Candidate report SHA-256 mismatch")
        if candidate.open_findings:
            raise ValidationError("Integrated candidate cannot retain open findings")

        def validate(checkpoint: dict[str, Any]) -> None:
            if checkpoint["status"] != "ACTIVE" or checkpoint["phase"] != "INTEGRATION" or checkpoint["active_request_id"]:
                raise ValidationError("Candidate integration is not eligible in the current state")
            required = {self._artifact_id(checkpoint, role) for role in ANALYST_ROLES[:3]}
            if not required <= set(candidate.analyst_artifact_ids):
                raise ValidationError("Candidate omits required Data, Business, or Financial artifacts")
            valuation_id = self._artifact_id(checkpoint, "valuation-analyst")
            if candidate.valuation_artifact_id is not None and candidate.valuation_artifact_id != valuation_id:
                raise ValidationError("Candidate valuation artifact does not match committed Valuation")
            if candidate.valuation_inapplicability_reason is not None:
                valuation_artifact = json.loads(self.store.read_artifact(checkpoint["artifact_index"][valuation_id]))
                if valuation_artifact.get("valuation_inapplicability", {}).get("reason") != candidate.valuation_inapplicability_reason:
                    raise ValidationError("Candidate inapplicability reason lacks committed Valuation evidence")
            known_calculations = {
                identifier for identifier, reference in checkpoint["artifact_index"].items()
                if reference.get("kind") == "calculation"
            }
            if not set(candidate.calculation_ids) <= known_calculations:
                raise ValidationError("Candidate references an uncommitted calculation")
            if candidate.evidence_snapshot_id != evidence_identity(candidate):
                raise ValidationError("Candidate evidence snapshot identity mismatch")

        checkpoint = self._checkpoint()
        validate(checkpoint)
        remaining = self._remaining_seconds(checkpoint)
        if remaining is not None and remaining <= 0:
            def exhaust(checkpoint: dict[str, Any]) -> None:
                self._touch(checkpoint)
                self._elapsed_guard(checkpoint)
            checkpoint, _ = self.store.mutate(expected_revision, "budget-exhausted", {}, exhaust)
            return self._response(checkpoint, "integrate", outcome=checkpoint["outcome"])
        candidate_reference = {
            "path": f"integrated/{candidate.candidate_id}/candidate.json",
            "sha256": sha256_bytes(candidate_bytes),
        }
        report_reference = {
            "path": f"integrated/{candidate.candidate_id}/report.md",
            "sha256": sha256_bytes(report_bytes),
        }
        evidence = {
            "evidence_snapshot_id": candidate.evidence_snapshot_id,
            "candidate_sha256": candidate.candidate_sha256,
            "artifacts": {identifier: checkpoint["artifact_index"][identifier] for identifier in candidate.analyst_artifact_ids},
            "calculation_ids": candidate.calculation_ids,
        }
        evidence_bytes = canonical_json(evidence)
        evidence_reference = {
            "path": f"integrated/{candidate.candidate_id}/evidence.json",
            "sha256": sha256_bytes(evidence_bytes),
        }

        def transition(checkpoint: dict[str, Any]) -> dict[str, Any]:
            self._touch(checkpoint)
            validate(checkpoint)
            if self._elapsed_guard(checkpoint):
                return {"candidate_id": candidate.candidate_id, "outcome": checkpoint["outcome"]}
            if candidate.candidate_id in checkpoint["artifact_index"]:
                raise ValidationError("Candidate identity is not unique")
            for identifier, reference, kind in (
                (candidate.candidate_id, candidate_reference, "candidate"),
                (f"{candidate.candidate_id}-report", report_reference, "report"),
                (candidate.evidence_snapshot_id, evidence_reference, "evidence"),
            ):
                if identifier in checkpoint["artifact_index"]:
                    raise ValidationError(f"Integrated artifact identity is not unique: {identifier}")
                checkpoint["artifact_index"][identifier] = {**reference, "kind": kind}
            candidate_record = asdict(candidate)
            candidate_record["artifact_id"] = candidate.candidate_id
            candidate_record["report_artifact_id"] = f"{candidate.candidate_id}-report"
            checkpoint["candidate"] = candidate_record
            checkpoint["candidate_history"].append(candidate_record)
            checkpoint["phase"] = "REVIEW"
            checkpoint["current_review_round"] = checkpoint["completed_review_rounds"] + 1
            round_number = checkpoint["current_review_round"]
            checkpoint["review_in_progress"] = {
                "round": round_number, "candidate_sha256": candidate.candidate_sha256,
                "evidence_snapshot_id": candidate.evidence_snapshot_id, "reports": {}, "specialist_requests": [],
            }
            checkpoint["review_parent_agent_id"] = f"critic-lead-r{round_number}-{candidate.candidate_sha256[:12]}-{checkpoint['revision'] + 1}"
            checkpoint["clean_review_streak"] = 0
            checkpoint["last_clean_pair"] = None
            return {"candidate_id": candidate.candidate_id, "candidate_sha256": candidate.candidate_sha256, "evidence_snapshot_id": candidate.evidence_snapshot_id}

        checkpoint, result = self.store.mutate(
            expected_revision,
            "integrate",
            {"candidate_id": candidate.candidate_id},
            transition,
            artifacts=[
                (candidate_reference["path"], candidate_bytes),
                (report_reference["path"], report_bytes),
                (evidence_reference["path"], evidence_bytes),
            ],
        )
        return self._response(checkpoint, "integrate", **result)

    def complete_review(self, expected_revision: int) -> dict[str, Any]:
        def transition(checkpoint: dict[str, Any]) -> dict[str, Any]:
            self._touch(checkpoint)
            if checkpoint["status"] != "ACTIVE" or checkpoint["phase"] != "REVIEW" or checkpoint["active_request_id"]:
                raise ValidationError("Review completion is not eligible in the current state")
            if self._elapsed_guard(checkpoint):
                return {"review_status": "exhausted"}
            review = checkpoint.get("review_in_progress")
            required_roles = {CONSOLIDATED_CRITIC_ROLE, *review["specialist_requests"]} if review else set()
            if not review or set(review["reports"]) != required_roles:
                raise ValidationError("The consolidated Critic and all requested specialists must commit against the same candidate and evidence")
            candidate = checkpoint["candidate"]
            if review["candidate_sha256"] != candidate["candidate_sha256"] or review["evidence_snapshot_id"] != candidate["evidence_snapshot_id"]:
                raise ValidationError("Review candidate or evidence is not identical to the frozen candidate")
            round_number = review["round"]
            findings = [finding for finding in checkpoint["findings"].values() if finding["review_round"] == round_number]
            undispositioned = [finding["finding_id"] for finding in findings if finding["severity"] == "minor" and finding["status"] == "open"]
            if undispositioned:
                raise ValidationError("Minor findings require a recorded resolution or accepted_minor disposition")
            blockers = [
                finding for finding in checkpoint["findings"].values()
                if finding["severity"] in {"critical", "major"} and finding["status"] == "open"
            ]
            clean = not blockers
            review_record = {
                "round": round_number, "candidate_sha256": candidate["candidate_sha256"],
                "evidence_snapshot_id": candidate["evidence_snapshot_id"],
                "critic_reports": review["reports"], "finding_ids": sorted(finding["finding_id"] for finding in findings),
                "status": "clean" if clean else "blocking-findings",
            }
            checkpoint["reviews"].append(review_record)
            checkpoint["completed_review_rounds"] += 1
            checkpoint["review_in_progress"] = None
            if blockers:
                checkpoint["clean_review_streak"] = 0
                checkpoint["last_clean_pair"] = None
                queue = [
                    role for role in ANALYST_ROLES
                    if any(checkpoint["finding_tasks"][finding["finding_id"]] == role for finding in blockers)
                ]
                checkpoint["repair_queue"] = queue
                checkpoint["repair_queue_findings"] = {
                    target: [finding["finding_id"] for finding in blockers if checkpoint["finding_tasks"][finding["finding_id"]] == target]
                    for target in queue
                }
                checkpoint["phase"] = "REPAIR"
                unaffordable = [target for target in queue if checkpoint["repair_usage"].get(target, 0) >= checkpoint["budgets"]["repair_allowance_per_task"]]
                if unaffordable or checkpoint["completed_review_rounds"] >= checkpoint["budgets"]["review_rounds"]:
                    self._exhausted(checkpoint, "Required repair exceeds the per-task or review-round budget")
                return {"review_status": "blocking-findings", "repair_queue": queue}
            pair = {"candidate_sha256": candidate["candidate_sha256"], "evidence_snapshot_id": candidate["evidence_snapshot_id"]}
            checkpoint["clean_review_streak"] = checkpoint["clean_review_streak"] + 1 if checkpoint["last_clean_pair"] == pair else 1
            checkpoint["last_clean_pair"] = pair
            if checkpoint["clean_review_streak"] >= 2:
                checkpoint["phase"] = "AWAITING_HUMAN_APPROVAL"
                checkpoint["review_parent_agent_id"] = None
                return {"review_status": "clean", "clean_review_streak": checkpoint["clean_review_streak"]}
            if checkpoint["completed_review_rounds"] >= checkpoint["budgets"]["review_rounds"]:
                self._exhausted(checkpoint, "Review rounds ended without two identical consecutive clean reviews")
                return {"review_status": "exhausted"}
            checkpoint["current_review_round"] = round_number + 1
            checkpoint["review_in_progress"] = {
                "round": round_number + 1, "candidate_sha256": candidate["candidate_sha256"],
                "evidence_snapshot_id": candidate["evidence_snapshot_id"], "reports": {},
            }
            checkpoint["review_parent_agent_id"] = f"critic-lead-r{round_number + 1}-{candidate['candidate_sha256'][:12]}-{checkpoint['revision'] + 1}"
            return {"review_status": "clean", "clean_review_streak": checkpoint["clean_review_streak"]}

        checkpoint, result = self.store.mutate(expected_revision, "complete-review", {}, transition)
        return self._response(checkpoint, "complete-review", **result)

    def finalize(self, expected_revision: int, report_path: str | Path) -> dict[str, Any]:
        report_bytes = Path(report_path).read_bytes()
        report_text = report_bytes.decode("utf-8")
        headings = {"Verified findings", "Estimates", "Unresolved issues", "Omitted analyses"}
        report_headings = {line[3:] for line in report_text.splitlines() if line.startswith("## ")}
        if not headings <= report_headings:
            raise ValidationError("Time-limited report requires Verified findings, Estimates, Unresolved issues, and Omitted analyses headings")

        def validate(checkpoint: dict[str, Any]) -> None:
            if checkpoint["status"] != "ACTIVE":
                raise ValidationError("Time-limited finalization requires an active, unpaused run")
            if checkpoint["phase"] == "AWAITING_HUMAN_APPROVAL":
                raise ValidationError("Verified package approval must use the normal approval path")
            remaining = self._remaining_seconds(checkpoint)
            if remaining is not None and remaining <= 0:
                raise ValidationError("Total elapsed budget reached before the final report was committed")

        checkpoint = self._checkpoint()
        validate(checkpoint)
        finalized_at = _timestamp(self.clock())
        cancelled_request_id = checkpoint["active_request_id"]
        report_reference = {"path": "final/time-limited-report.md", "sha256": sha256_bytes(report_bytes)}
        manifest = {
            "schema_version": "zxy.time-limited-delivery/v1",
            "run_id": checkpoint["run_id"],
            "package_id": checkpoint["package_id"],
            "input_snapshot_id": checkpoint["input_snapshot_id"],
            "config_id": checkpoint["config_id"],
            "package_sha256": checkpoint["package_sha256"],
            "input_sha256": checkpoint["input_sha256"],
            "config_sha256": checkpoint["config_sha256"],
            "workflow_status": "time_limited",
            "verification_status": "not_verified",
            "financial_conclusion": "inconclusive",
            "report_sha256": report_reference["sha256"],
            "available_artifact_ids": sorted(
                task["artifact_id"] for task in checkpoint["committed_tasks"].values()
            ),
            "calculation_artifact_ids": sorted(
                identifier for identifier, reference in checkpoint["artifact_index"].items()
                if reference.get("kind") == "calculation"
            ),
            "completed_reviews": checkpoint["reviews"],
            "streamlined_review": checkpoint["review_in_progress"],
            "findings": [checkpoint["findings"][key] for key in sorted(checkpoint["findings"])],
            "resolutions": checkpoint["resolutions"],
            "open_findings": [
                checkpoint["findings"][key] for key in sorted(checkpoint["findings"])
                if checkpoint["findings"][key]["status"] == "open"
            ],
            "omitted_analyst_roles": [
                role for role in ANALYST_ROLES if role not in checkpoint["committed_tasks"]
            ],
            "executed_checks": [
                {"check_id": check_id, "status": "not_verified"}
                for check_id in checkpoint["required_checks"]
            ],
            "deadline_at": self._deadline_at(checkpoint),
            "finalized_at": finalized_at,
            "finalization_reason": checkpoint.get("finalization_reason") or "Run time reserved for available-work delivery",
            "cancelled_request_id": cancelled_request_id,
        }
        manifest_bytes = canonical_json(manifest)
        manifest_reference = {"path": "final/manifest.json", "sha256": sha256_bytes(manifest_bytes)}

        def transition(checkpoint: dict[str, Any]) -> dict[str, Any]:
            self._touch(checkpoint)
            validate(checkpoint)
            if cancelled_request_id:
                request = checkpoint["requests"][cancelled_request_id]
                request["status"] = "cancelled"
                request["cancelled_at"] = finalized_at
                request["cancellation_reason"] = "Host task stopped for time-limited finalization"
                checkpoint["active_request_id"] = None
            checkpoint["artifact_index"]["time-limited-report"] = {**report_reference, "kind": "time-limited-report"}
            checkpoint["artifact_index"]["time-limited-final-manifest"] = {**manifest_reference, "kind": "time-limited-manifest"}
            checkpoint["final_manifest"] = manifest_reference
            checkpoint["phase"] = "DELIVERED"
            checkpoint["status"] = "COMPLETED"
            checkpoint["outcome"] = {
                "status": "COMPLETED", "workflow_status": "time_limited",
                "verification_status": "not_verified", "financial_conclusion": "inconclusive",
            }
            return {"report": report_reference, "final_manifest": manifest_reference}

        checkpoint, result = self.store.mutate(
            expected_revision,
            "time-limited-finalization",
            {"cancelled_request_id": cancelled_request_id, "finalized_at": finalized_at},
            transition,
            artifacts=[
                (report_reference["path"], report_bytes),
                (manifest_reference["path"], manifest_bytes),
            ],
        )
        return self._response(checkpoint, "finalize", outcome=checkpoint["outcome"], **result)

    def migrate(
        self,
        expected_revision: int,
        package_root: str | Path,
        migration_path: str | Path,
    ) -> dict[str, Any]:
        root = Path(package_root).resolve()
        release = build_package(root)
        migration_bytes = Path(migration_path).read_bytes()
        migration = require_dict(json.loads(migration_bytes), "release migration")
        expected_fields = {
            "schema_version", "run_id", "from_package_id", "to_package_id",
            "input_sha256", "config_sha256", "status", "checks", "approved_by",
        }
        if set(migration) != expected_fields or migration.get("schema_version") != "zxy.release-migration/v1":
            raise ValidationError("Invalid release migration schema or fields")
        if migration["status"] != "validated":
            raise ValidationError("Release migration must be explicitly validated")
        require_text(migration["approved_by"], "migration approved_by")
        checks = migration["checks"]
        if not isinstance(checks, list) or not checks:
            raise ValidationError("Release migration requires executed validation checks")
        for check in checks:
            check = require_dict(check, "migration check")
            require_text(check.get("check_id"), "migration check_id")
            if check.get("status") != "passed":
                raise ValidationError("All release migration checks must pass")
        checkpoint = self._checkpoint()
        for actual, expected, name in (
            (migration["run_id"], checkpoint["run_id"], "run_id"),
            (migration["from_package_id"], checkpoint["package_id"], "from_package_id"),
            (migration["to_package_id"], release["package_id"], "to_package_id"),
            (migration["input_sha256"], checkpoint["input_sha256"], "input_sha256"),
            (migration["config_sha256"], checkpoint["config_sha256"], "config_sha256"),
        ):
            if actual != expected:
                raise ValidationError(f"Release migration {name} mismatch")

        def transition(candidate: dict[str, Any]) -> None:
            self._touch(candidate)
            if candidate["status"] not in {"ACTIVE", "PAUSED"}:
                raise ValidationError("Terminal runs cannot migrate releases")
            if candidate["package_id"] != migration["from_package_id"]:
                raise ValidationError("Release migration source no longer matches the bound package")
            candidate["package_id"] = release["package_id"]
            candidate["package_sha256"] = release["content_digest"]
            candidate["package_release"] = release
            candidate["package_root"] = str(root)
            candidate["active_release_path"] = active_pointer_for(root)
            candidate["migrations"].append({
                **migration,
                "migration_sha256": sha256_bytes(migration_bytes),
                "migrated_at": _timestamp(self.clock()),
            })

        checkpoint, _ = self.store.mutate(
            expected_revision, "release-migration", {"to_package_id": release["package_id"]}, transition,
        )
        bind_release(self.store.project_root, root, release)
        return self._response(checkpoint, "migrate", package_id=checkpoint["package_id"])

    def pause(self, expected_revision: int) -> dict[str, Any]:
        current = self._checkpoint()
        if current["status"] != "ACTIVE":
            return self._response(current, "pause", outcome=current.get("outcome"))
        def transition(checkpoint: dict[str, Any]) -> None:
            self._touch(checkpoint)
            if not self._elapsed_guard(checkpoint) and checkpoint["status"] == "ACTIVE":
                checkpoint["status"] = "PAUSED"
        checkpoint, _ = self.store.mutate(expected_revision, "pause", {}, transition)
        return self._response(checkpoint, "pause", active_request_id=checkpoint["active_request_id"])

    def resume_paused(
        self, expected_revision: int, available_package_root: str | Path | None = None,
    ) -> dict[str, Any]:
        current = self._checkpoint()
        self._verify_release(current, available_package_root)
        if current["status"] != "PAUSED":
            return self._response(current, "resume", outcome=current.get("outcome"), next=self._next_action(current))
        def transition(checkpoint: dict[str, Any]) -> None:
            self._touch(checkpoint)
            if not self._elapsed_guard(checkpoint) and checkpoint["status"] == "PAUSED":
                checkpoint["status"] = "ACTIVE"
        checkpoint, _ = self.store.mutate(expected_revision, "resume", {}, transition)
        return self._response(checkpoint, "resume", next=self._next_action(checkpoint))

    def cancel(self, expected_revision: int) -> dict[str, Any]:
        current = self._checkpoint()
        if current["status"] in {"CANCELLED", "EXHAUSTED", "COMPLETED"}:
            return self._response(current, "cancel", outcome=current.get("outcome"))
        def transition(checkpoint: dict[str, Any]) -> None:
            self._touch(checkpoint)
            checkpoint["status"] = "CANCELLED"
            checkpoint["outcome"] = {"status": "CANCELLED", "reason": "Cancelled by explicit Controller operation"}
        checkpoint, _ = self.store.mutate(expected_revision, "cancel", {}, transition)
        return self._response(checkpoint, "cancel", outcome=checkpoint["outcome"])

    def _validate_final_manifest(self, checkpoint: dict[str, Any], manifest: FinalManifest, for_approval: bool) -> None:
        if checkpoint["status"] != "ACTIVE" or checkpoint["phase"] != "AWAITING_HUMAN_APPROVAL":
            raise ValidationError("Run is not awaiting human approval")
        if checkpoint["clean_review_streak"] < 2 or not checkpoint["reviews"]:
            raise ValidationError("Two consecutive clean full reviews are required")
        for actual, expected, name in (
            (manifest.run_id, checkpoint["run_id"], "run_id"),
            (manifest.package_id, checkpoint["package_id"], "package_id"),
            (manifest.input_snapshot_id, checkpoint["input_snapshot_id"], "input_snapshot_id"),
            (manifest.config_id, checkpoint["config_id"], "config_id"),
            (manifest.package_sha256, checkpoint["package_sha256"], "package_sha256"),
            (manifest.input_sha256, checkpoint["input_sha256"], "input_sha256"),
            (manifest.config_sha256, checkpoint["config_sha256"], "config_sha256"),
        ):
            if actual != expected:
                raise ValidationError(f"Final manifest {name} mismatch")
        candidate = checkpoint["candidate"]
        required_analysts = {self._artifact_id(checkpoint, role) for role in ANALYST_ROLES[:3]}
        if not required_analysts <= set(manifest.analytical_artifact_ids) or not set(manifest.analytical_artifact_ids) <= set(candidate["analyst_artifact_ids"]):
            raise ValidationError("Final manifest analytical artifacts are incomplete or uncommitted")
        if set(manifest.calculation_artifact_ids) != set(candidate["calculation_ids"]):
            raise ValidationError("Final manifest calculations differ from the reviewed candidate")
        if candidate["valuation_artifact_id"] is None:
            if manifest.valuation_assumptions_artifact_id is not None or manifest.valuation_sensitivity_artifact_id is not None:
                raise ValidationError("Inapplicable valuation cannot include valuation artifacts")
        else:
            for identifier in (manifest.valuation_assumptions_artifact_id, manifest.valuation_sensitivity_artifact_id):
                if identifier not in checkpoint["artifact_index"]:
                    raise ValidationError("Final manifest valuation artifact is missing or uncommitted")
        if manifest.review_rounds != checkpoint["reviews"]:
            raise ValidationError("Final manifest review rounds differ from committed full reviews")
        expected_findings = [checkpoint["findings"][key] for key in sorted(checkpoint["findings"])]
        actual_findings = [asdict(finding) for finding in sorted(manifest.findings, key=lambda item: item.finding_id)]
        if actual_findings != expected_findings:
            raise ValidationError("Final manifest findings differ from committed findings and dispositions")
        if manifest.resolutions != checkpoint["resolutions"]:
            raise ValidationError("Final manifest resolutions differ from committed repairs")
        report_id = candidate["report_artifact_id"]
        if manifest.report_sha256s.get("narrative") != checkpoint["artifact_index"][report_id]["sha256"]:
            raise ValidationError("Final manifest narrative report is missing or hash-mismatched")
        known_hashes = {reference["sha256"] for reference in checkpoint["artifact_index"].values()}
        if not set(manifest.report_sha256s.values()) <= known_hashes:
            raise ValidationError("Final manifest contains an uncommitted report")
        checks = {item.get("check_id"): item.get("status") for item in manifest.executed_checks}
        for check_id in checkpoint["required_checks"]:
            if check_id == "human-approval":
                continue
            if checks.get(check_id) != "passed":
                raise ValidationError(f"Required final check is missing or not passed: {check_id}")
        if checks.get("human-approval") not in {None, "pending", "passed"}:
            raise ValidationError("Invalid human-approval check status")
        if manifest.financial_conclusion != candidate["integrated_conclusion"]:
            raise ValidationError("Financial conclusion differs from the reviewed candidate")
        if for_approval and (manifest.human_approval_identity is not None or manifest.human_approved_at is not None):
            raise ValidationError("Human identity and time are recorded only after package validation")

    def verify_package(self, manifest_path: str | Path) -> dict[str, Any]:
        manifest = final_manifest_from_dict(json.loads(Path(manifest_path).read_text(encoding="utf-8")))
        checkpoint = self._checkpoint()
        if checkpoint["status"] == "COMPLETED":
            if manifest.human_approval_identity != checkpoint["human_approval"]["identity"] or manifest.human_approved_at != checkpoint["human_approval"]["approved_at"]:
                raise ValidationError("Approved manifest human identity or timestamp mismatch")
            approved = json.loads(self.store.read_artifact(checkpoint["final_manifest"]))
            if asdict(manifest) != approved:
                raise ValidationError("Manifest differs from the approved final package")
            return self._response(checkpoint, "verify-package", package_status="verified", financial_conclusion=manifest.financial_conclusion)
        self._validate_final_manifest(checkpoint, manifest, for_approval=True)
        remaining = self._remaining_seconds(checkpoint)
        if remaining is not None and remaining <= 0:
            self.enforce_deadline()
            checkpoint = self._checkpoint()
            raise ValidationError("Total elapsed budget reached before final package approval")
        return self._response(checkpoint, "verify-package", package_status="verified", financial_conclusion=manifest.financial_conclusion)

    def approve(self, expected_revision: int, manifest_path: str | Path, identity: str) -> dict[str, Any]:
        require_text(identity, "human approval identity")
        manifest = final_manifest_from_dict(json.loads(Path(manifest_path).read_text(encoding="utf-8")))
        checkpoint = self._checkpoint()
        if checkpoint["status"] == "COMPLETED":
            return self._response(checkpoint, "approve", outcome=checkpoint.get("outcome"), approval=checkpoint["human_approval"])
        self._validate_final_manifest(checkpoint, manifest, for_approval=True)
        remaining = self._remaining_seconds(checkpoint)
        if remaining is not None and remaining <= 0:
            def exhaust(checkpoint: dict[str, Any]) -> None:
                self._touch(checkpoint)
                self._elapsed_guard(checkpoint)
            checkpoint, _ = self.store.mutate(expected_revision, "budget-exhausted", {}, exhaust)
            return self._response(checkpoint, "approve", outcome=checkpoint["outcome"], approval=None, final_manifest=None)
        approved_at = _timestamp(self.clock())
        approved_payload = asdict(manifest)
        approved_payload["human_approval_identity"] = identity
        approved_payload["human_approved_at"] = approved_at
        for check in approved_payload["executed_checks"]:
            if check.get("check_id") == "human-approval":
                check["status"] = "passed"
                check["approved_at"] = approved_at
        if not any(check.get("check_id") == "human-approval" for check in approved_payload["executed_checks"]):
            approved_payload["executed_checks"].append({"check_id": "human-approval", "status": "passed", "approved_at": approved_at})
        approved_bytes = canonical_json(approved_payload)
        reference = {"path": "final/manifest.json", "sha256": sha256_bytes(approved_bytes)}

        def transition(checkpoint: dict[str, Any]) -> None:
            self._touch(checkpoint)
            self._validate_final_manifest(checkpoint, manifest, for_approval=True)
            if self._elapsed_guard(checkpoint):
                return
            checkpoint["artifact_index"]["approved-final-manifest"] = {**reference, "kind": "final-manifest"}
            checkpoint["final_manifest"] = reference
            checkpoint["human_approval"] = {"identity": identity, "approved_at": approved_at}
            checkpoint["status"] = "COMPLETED"
            checkpoint["phase"] = "DELIVERED"
            checkpoint["outcome"] = {
                "status": "COMPLETED", "workflow_status": "verified",
                "financial_conclusion": manifest.financial_conclusion,
            }

        checkpoint, _ = self.store.mutate(
            expected_revision,
            "approve",
            {"identity": identity, "approved_at": approved_at},
            transition,
            artifacts=[(reference["path"], approved_bytes)],
        )
        return self._response(
            checkpoint, "approve", outcome=checkpoint["outcome"], approval=checkpoint["human_approval"],
            final_manifest=checkpoint["final_manifest"],
        )
