from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
from typing import Any, Callable

try:
    from .packaging import atomic_write_json, build_package, verify_package
    from .releases import ReleaseStore
    from .storage import canonical_json, require_id, sha256_bytes, sha256_file
    from .validation import (
        ValidationError, require_bool, require_dict, require_hash, require_iso,
        require_relative_path, require_text,
    )
except ImportError:
    from packaging import atomic_write_json, build_package, verify_package
    from releases import ReleaseStore
    from storage import canonical_json, require_id, sha256_bytes, sha256_file
    from validation import (
        ValidationError, require_bool, require_dict, require_hash, require_iso,
        require_relative_path, require_text,
    )


EVIDENCE_SCHEMA = "zxy.evo-evidence/v1"
SIGNAL_SCHEMA = "zxy.evo-signal/v1"
DIAGNOSIS_SCHEMA = "zxy.evo-diagnosis/v1"
ATOMIC_DIAGNOSIS_SCHEMA = "zxy.evo-diagnosis/v2"
CHANGE_SCHEMA = "zxy.evo-candidate-change/v1"
EVALUATION_SCHEMA = "zxy.evo-evaluation/v1"
EVALUATION_RESULT_SCHEMA = "zxy.evo-evaluation-result/v1"
REVIEW_SCHEMA = "zxy.evo-review/v1"
DECISION_SCHEMA = "zxy.evo-decision/v1"
ROLLBACK_SCHEMA = "zxy.evo-rollback/v1"
MAX_CHANGED_FILES = 6
MAX_ATOMIC_CHANGED_FILES = 24
MAX_CHANGED_BYTES = 262144
_PACKAGE_ID = re.compile(r"^([^+]+)\+([0-9a-f]{64})$")


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _timestamp(value: dt.datetime) -> str:
    if value.tzinfo is None:
        raise ValidationError("Evo clock must return an aware datetime")
    return value.isoformat()


def _read_json(path: str | Path) -> tuple[dict[str, Any], bytes]:
    content = Path(path).read_bytes()
    return require_dict(json.loads(content), str(path)), content


def _identifier(prefix: str, payload: Any) -> str:
    content = payload if isinstance(payload, bytes) else canonical_json(payload)
    return f"{prefix}-" + sha256_bytes(content)[:24]


def _package_id(value: Any, name: str) -> str:
    text = require_text(value, name)
    if not _PACKAGE_ID.fullmatch(text):
        raise ValidationError(f"{name} must be version+content-digest")
    return text


def _version(value: str) -> tuple[int, int, int]:
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", value):
        raise ValidationError("Evo package versions must use numeric major.minor.patch")
    return tuple(int(part) for part in value.split("."))


def _write_record(path: Path, payload: dict[str, Any]) -> None:
    if path.exists():
        existing, _ = _read_json(path)
        if existing != payload:
            raise ValidationError(f"Immutable Evo record identity differs: {path}")
        return
    atomic_write_json(path, payload)


def _copy_package(source: Path, descriptor: dict[str, Any], destination: Path, metadata_name: str, metadata: dict[str, Any]) -> None:
    if destination.exists():
        existing, _ = _read_json(destination / metadata_name)
        if existing != metadata:
            raise ValidationError("Immutable Evo candidate identity differs")
        verify_package(destination, descriptor)
        return
    temporary = destination.parent / f".pending-{destination.name}"
    if temporary.exists():
        shutil.rmtree(temporary)
    try:
        for reference in descriptor["files"]:
            target = temporary / reference["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            content = (source / reference["path"]).read_bytes()
            with target.open("xb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
        atomic_write_json(temporary / metadata_name, metadata)
        destination.parent.mkdir(parents=True, exist_ok=True)
        os.replace(temporary, destination)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)


def _within(root: Path, value: Any, name: str) -> Path:
    text = require_text(value, name)
    path = Path(text)
    path = path.resolve() if path.is_absolute() else (root / path).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise ValidationError(f"{name} escapes the project root") from exc
    return path


def _verified_artifacts(items: Any, base: Path, project_root: Path | None = None) -> list[dict[str, Any]]:
    if not isinstance(items, list) or not items:
        raise ValidationError("Evo artifacts must be a non-empty list")
    result = []
    seen = set()
    for item in items:
        artifact = require_dict(item, "Evo artifact")
        if set(artifact) != {"artifact_id", "path", "sha256"}:
            raise ValidationError("Evo artifact fields must be artifact_id, path, and sha256")
        artifact_id = require_text(artifact["artifact_id"], "artifact_id")
        if artifact_id in seen:
            raise ValidationError(f"Duplicate Evo artifact_id: {artifact_id}")
        seen.add(artifact_id)
        path = _within(project_root, artifact["path"], "artifact.path") if project_root is not None else Path(artifact["path"])
        if not path.is_absolute():
            path = base / path
        path = path.resolve()
        require_hash(artifact["sha256"], f"{artifact_id}.sha256")
        if not path.is_file() or sha256_file(path) != artifact["sha256"]:
            raise ValidationError(f"Evo artifact is missing or hash-mismatched: {artifact_id}")
        result.append({"artifact_id": artifact_id, "path": str(path), "sha256": artifact["sha256"]})
    return result


def _evaluation_cases(path: str | Path) -> tuple[dict[str, Any], bytes, dict[str, dict[str, Any]]]:
    payload, raw = _read_json(path)
    if payload.get("schema_version") != "zxy.evaluation-cases/v1":
        raise ValidationError("Unsupported evaluation cases schema_version")
    require_text(payload.get("evaluation_set_id"), "evaluation_set_id")
    cases = payload.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValidationError("Evaluation cases must be a non-empty list")
    result = {}
    for case in cases:
        case = require_dict(case, "evaluation case")
        case_id = require_text(case.get("case_id"), "case_id")
        if case_id in result:
            raise ValidationError(f"Duplicate evaluation case: {case_id}")
        if case.get("split") not in {"development", "reserved", "regression"}:
            raise ValidationError(f"Unsupported evaluation split: {case_id}")
        if case.get("execution_mode") not in {"deterministic", "live-model"}:
            raise ValidationError(f"Unsupported evaluation execution_mode: {case_id}")
        result[case_id] = case
    return payload, raw, result


class EvoManager:
    def __init__(
        self,
        workspace_root: str | Path,
        release_root: str | Path | None = None,
        cwd: str | Path | None = None,
        clock: Callable[[], dt.datetime] | None = None,
    ):
        self.workspace = Path(workspace_root).resolve()
        if Path(cwd or Path.cwd()).resolve() != self.workspace:
            raise ValidationError("Evo operations require the development workspace as the current directory")
        self.root = Path(release_root).resolve() if release_root else self.workspace / "zxy-evolution"
        self.releases = ReleaseStore(self.root)
        self.clock = clock or utc_now

    def capture(self, evidence_path: str | Path, command_observation: str | None = None) -> dict[str, Any]:
        evidence_file = Path(evidence_path).resolve()
        evidence, raw = _read_json(evidence_file)
        required = {
            "schema_version", "evidence_id", "project_id", "project_root", "run_id", "case_id",
            "package_id", "state", "artifacts", "observation", "correction", "source_kind",
            "timestamp", "evidence_label",
        }
        if set(evidence) != required or evidence["schema_version"] != EVIDENCE_SCHEMA:
            raise ValidationError("Invalid Evo evidence schema or fields")
        for name in ("evidence_id", "project_id", "run_id", "case_id", "source_kind"):
            require_text(evidence[name], name)
        if evidence["source_kind"] not in {"user_correction", "run_observation", "evaluation_failure", "reviewer_finding"}:
            raise ValidationError("Unsupported Evo evidence source_kind")
        observation = evidence["observation"]
        correction = evidence["correction"]
        if not isinstance(observation, str) or not isinstance(correction, str) or not (observation.strip() or correction.strip()):
            raise ValidationError("Evo evidence requires an observation or correction")
        if evidence["evidence_label"] not in {"deterministic", "live", "recorded-reference"}:
            raise ValidationError("Unsupported Evo evidence_label")
        require_iso(evidence["timestamp"], "timestamp")
        _package_id(evidence["package_id"], "package_id")
        project_root = Path(require_text(evidence["project_root"], "project_root"))
        if not project_root.is_absolute():
            raise ValidationError("Evo evidence project_root must be absolute")
        project_root = project_root.resolve()
        state = require_dict(evidence["state"], "state")
        if set(state) != {"state_id", "path", "sha256"}:
            raise ValidationError("Evo state fields must be state_id, path, and sha256")
        require_text(state["state_id"], "state_id")
        require_hash(state["sha256"], "state.sha256")
        state_path = _within(project_root, state["path"], "state.path")
        if not state_path.is_file() or sha256_file(state_path) != state["sha256"]:
            raise ValidationError("Evo state file is missing or hash-mismatched")
        artifacts = _verified_artifacts(evidence["artifacts"], evidence_file.parent, project_root)
        normalized = {
            **{key: value for key, value in evidence.items() if key not in {"state", "artifacts"}},
            "project_root": str(project_root),
            "state": {"state_id": state["state_id"], "path": str(state_path), "sha256": state["sha256"]},
            "artifacts": artifacts,
        }
        signal_id = _identifier("signal", {
            "evidence_sha256": sha256_bytes(raw), "command_observation": command_observation or "",
        })
        path = self.root / "evidence" / signal_id / "signal.json"
        signal = {
            "schema_version": SIGNAL_SCHEMA,
            "signal_id": signal_id,
            "signal_path": str(path),
            "evidence_path": str(evidence_file),
            "evidence_sha256": sha256_bytes(raw),
            "command_observation": command_observation or "",
            "captured_at": _timestamp(self.clock()),
            "evidence": normalized,
        }
        _write_record(path, signal)
        return signal

    def diagnose(
        self,
        signal_path: str | Path,
        diagnosis_path: str | Path,
        evaluation_cases_path: str | Path | None = None,
    ) -> dict[str, Any]:
        signal, _ = _read_json(signal_path)
        if signal.get("schema_version") != SIGNAL_SCHEMA:
            raise ValidationError("Unsupported Evo signal schema_version")
        diagnosis, raw = _read_json(diagnosis_path)
        base_required = {
            "schema_version", "signal_id", "weakness_id", "analyst_identity", "reusable_weakness",
            "root_cause", "allowed_paths", "max_changed_files", "max_changed_bytes",
            "development_case_ids", "rationale",
        }
        schema = diagnosis.get("schema_version")
        required = base_required | {"candidate_mode", "atomic_rationale"} if schema == ATOMIC_DIAGNOSIS_SCHEMA else base_required
        if set(diagnosis) != required or schema not in {DIAGNOSIS_SCHEMA, ATOMIC_DIAGNOSIS_SCHEMA}:
            raise ValidationError("Invalid Evo diagnosis schema or fields")
        candidate_mode = diagnosis.get("candidate_mode", "bounded")
        if candidate_mode not in {"bounded", "atomic"}:
            raise ValidationError("Evo diagnosis candidate_mode must be bounded or atomic")
        if candidate_mode == "atomic" and not require_text(diagnosis["atomic_rationale"], "atomic_rationale"):
            raise ValidationError("Atomic Evo diagnosis requires an atomic rationale")
        if diagnosis["signal_id"] != signal["signal_id"]:
            raise ValidationError("Evo diagnosis signal_id mismatch")
        for name in ("weakness_id", "analyst_identity", "reusable_weakness", "root_cause", "rationale"):
            require_text(diagnosis[name], name)
        paths = diagnosis["allowed_paths"]
        if not isinstance(paths, list) or not paths or len(set(paths)) != len(paths):
            raise ValidationError("Evo diagnosis allowed_paths must be distinct and non-empty")
        for value in paths:
            relative = require_relative_path(value, "allowed_path")
            if relative != "kimi.plugin.json" and not relative.startswith(("agents/", "commands/", "runtime/", "skills/")):
                raise ValidationError(f"Evo change path is outside bounded workflow scope: {relative}")
        file_limit = MAX_ATOMIC_CHANGED_FILES if candidate_mode == "atomic" else MAX_CHANGED_FILES
        for name, limit in (("max_changed_files", file_limit), ("max_changed_bytes", MAX_CHANGED_BYTES)):
            value = diagnosis[name]
            minimum = 7 if name == "max_changed_files" and candidate_mode == "atomic" else 1
            if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= limit:
                raise ValidationError(f"{name} must be between {minimum} and {limit}")
        cases_path = Path(evaluation_cases_path).resolve() if evaluation_cases_path else self.workspace / "evaluation-cases.json"
        cases_payload, cases_raw, cases = _evaluation_cases(cases_path)
        case_ids = diagnosis["development_case_ids"]
        if not isinstance(case_ids, list) or not case_ids or len(set(case_ids)) != len(case_ids):
            raise ValidationError("Evo diagnosis development_case_ids must be distinct and non-empty")
        for case_id in case_ids:
            if case_id not in cases or cases[case_id]["split"] != "development":
                raise ValidationError("Evo diagnosis may target only known development cases")
        diagnosis_id = _identifier("diagnosis", raw)
        path = Path(signal_path).resolve().parent / "diagnosis.json"
        record = {
            **diagnosis,
            "diagnosis_id": diagnosis_id,
            "diagnosis_path": str(path),
            "diagnosis_sha256": sha256_bytes(raw),
            "evaluation_set_id": cases_payload["evaluation_set_id"],
            "evaluation_cases_path": str(cases_path),
            "evaluation_cases_sha256": sha256_bytes(cases_raw),
            "diagnosed_at": _timestamp(self.clock()),
        }
        _write_record(path, record)
        return record

    def create_candidate(
        self,
        signal_path: str | Path,
        diagnosis_path: str | Path,
        baseline_package_root: str | Path,
        candidate_package_root: str | Path,
        changes_path: str | Path,
    ) -> dict[str, Any]:
        signal, _ = _read_json(signal_path)
        diagnosis, _ = _read_json(diagnosis_path)
        if signal.get("schema_version") != SIGNAL_SCHEMA or diagnosis.get("schema_version") not in {DIAGNOSIS_SCHEMA, ATOMIC_DIAGNOSIS_SCHEMA} or "diagnosis_id" not in diagnosis:
            raise ValidationError("Evo candidate requires recorded signal and diagnosis records")
        candidate_mode = diagnosis.get("candidate_mode", "bounded")
        if candidate_mode not in {"bounded", "atomic"}:
            raise ValidationError("Evo diagnosis candidate_mode must be bounded or atomic")
        changes, raw_changes = _read_json(changes_path)
        required = {"schema_version", "signal_id", "diagnosis_id", "baseline_package_id", "changes"}
        if set(changes) != required or changes["schema_version"] != CHANGE_SCHEMA:
            raise ValidationError("Invalid Evo candidate change schema or fields")
        if changes["signal_id"] != signal["signal_id"] or changes["diagnosis_id"] != diagnosis["diagnosis_id"]:
            raise ValidationError("Evo candidate change signal or diagnosis mismatch")
        baseline_root = Path(baseline_package_root).resolve()
        candidate_root = Path(candidate_package_root).resolve()
        baseline = build_package(baseline_root)
        candidate = build_package(candidate_root)
        if changes["baseline_package_id"] != baseline["package_id"] or signal["evidence"]["package_id"] != baseline["package_id"]:
            raise ValidationError("Evo candidate baseline does not match the signal and change manifest")
        if _version(candidate["version"]) <= _version(baseline["version"]):
            raise ValidationError("Evo candidate version must be greater than the baseline version")
        before = {item["path"]: item for item in baseline["files"]}
        after = {item["path"]: item for item in candidate["files"]}
        changed_paths = {
            path for path in before.keys() | after.keys()
            if path not in before or path not in after or before[path]["sha256"] != after[path]["sha256"]
        }
        entries = changes["changes"]
        if not isinstance(entries, list) or not entries:
            raise ValidationError("Evo candidate changes must be a non-empty list")
        declared = {}
        for entry in entries:
            entry = require_dict(entry, "candidate change")
            if set(entry) != {"path", "reason", "before_sha256", "after_sha256"}:
                raise ValidationError("Invalid candidate change fields")
            path = require_relative_path(entry["path"], "change.path")
            if path in declared:
                raise ValidationError(f"Duplicate candidate change path: {path}")
            require_text(entry["reason"], f"{path}.reason")
            declared[path] = entry
        if set(declared) != changed_paths:
            raise ValidationError("Declared Evo changes differ from the actual complete package diff")
        if not changed_paths <= set(diagnosis["allowed_paths"]):
            raise ValidationError("Evo candidate contains a change outside the diagnosed allowed paths")
        if candidate_mode == "atomic" and changed_paths != set(diagnosis["allowed_paths"]):
            raise ValidationError("Atomic Evo candidate diff must exactly match its diagnosed path whitelist")
        file_limit = MAX_ATOMIC_CHANGED_FILES if candidate_mode == "atomic" else MAX_CHANGED_FILES
        if diagnosis["max_changed_files"] > file_limit or len(changed_paths) > diagnosis["max_changed_files"]:
            raise ValidationError("Evo candidate exceeds max_changed_files")
        if candidate_mode == "atomic" and len(changed_paths) < 7:
            raise ValidationError("Atomic Evo candidates require at least seven changed files")
        changed_bytes = sum(after[path]["byte_length"] for path in changed_paths if path in after)
        if changed_bytes > diagnosis["max_changed_bytes"]:
            raise ValidationError("Evo candidate exceeds max_changed_bytes")
        for path, entry in declared.items():
            expected_before = before[path]["sha256"] if path in before else None
            expected_after = after[path]["sha256"] if path in after else None
            if entry["before_sha256"] != expected_before or entry["after_sha256"] != expected_after:
                raise ValidationError(f"Evo candidate change hash mismatch: {path}")
        record = {
            "schema_version": "zxy.evo-candidate/v1",
            "signal_id": signal["signal_id"],
            "diagnosis_id": diagnosis["diagnosis_id"],
            "candidate_mode": candidate_mode,
            "baseline_package_id": baseline["package_id"],
            "candidate_package_id": candidate["package_id"],
            "candidate_root": "",
            "changes_sha256": sha256_bytes(raw_changes),
            "changes": changes,
            "changed_paths": sorted(changed_paths),
            "changed_bytes": changed_bytes,
            "release": candidate,
            "created_at": _timestamp(self.clock()),
        }
        destination = self.root / "candidates" / candidate["package_id"]
        record["candidate_root"] = str(destination)
        _copy_package(candidate_root, candidate, destination, "candidate.json", record)
        return record

    def _reserved_usage(self, evaluation_set_id: str) -> tuple[Path, dict[str, Any]]:
        evaluation_set_id = require_id(evaluation_set_id, "evaluation_set_id")
        usage_path = self.root / "evaluations" / "reserved-usage" / f"{evaluation_set_id}.json"
        usage = {"schema_version": "zxy.evo-reserved-usage/v1", "evaluation_set_id": evaluation_set_id, "cases": {}}
        if usage_path.exists():
            usage, _ = _read_json(usage_path)
            if usage.get("evaluation_set_id") != evaluation_set_id:
                raise ValidationError("Reserved evaluation usage belongs to another evaluation set")
            return usage_path, usage
        legacy_path = self.root / "evaluations" / "reserved-usage.json"
        if legacy_path.exists():
            legacy, _ = _read_json(legacy_path)
            if legacy.get("evaluation_set_id") == evaluation_set_id:
                usage = legacy
        return usage_path, usage

    def evaluate(
        self,
        candidate_root: str | Path,
        evaluation_path: str | Path,
        evaluation_cases_path: str | Path | None = None,
    ) -> dict[str, Any]:
        candidate_file = Path(candidate_root).resolve()
        if candidate_file.is_dir():
            candidate_file = candidate_file / "candidate.json"
        candidate, _ = _read_json(candidate_file)
        if candidate.get("schema_version") != "zxy.evo-candidate/v1":
            raise ValidationError("Unsupported Evo candidate schema_version")
        candidate_path = Path(candidate["candidate_root"])
        verify_package(candidate_path, candidate["release"])
        evaluation_file = Path(evaluation_path).resolve()
        evaluation, raw = _read_json(evaluation_file)
        required = {
            "schema_version", "signal_id", "candidate_package_id", "baseline_package_id", "gate",
            "evaluation_set_id", "attempts",
        }
        if set(evaluation) != required or evaluation["schema_version"] != EVALUATION_SCHEMA:
            raise ValidationError("Invalid Evo evaluation schema or fields")
        if evaluation["signal_id"] != candidate["signal_id"] or evaluation["candidate_package_id"] != candidate["candidate_package_id"] or evaluation["baseline_package_id"] != candidate["baseline_package_id"]:
            raise ValidationError("Evo evaluation candidate, baseline, or signal identity mismatch")
        if evaluation["gate"] not in {"development", "final"}:
            raise ValidationError("Evo evaluation gate must be development or final")
        diagnosis, _ = _read_json(self.root / "evidence" / candidate["signal_id"] / "diagnosis.json")
        cases_path = Path(evaluation_cases_path).resolve() if evaluation_cases_path else Path(diagnosis["evaluation_cases_path"])
        cases_payload, cases_raw, cases = _evaluation_cases(cases_path)
        if evaluation["evaluation_set_id"] != cases_payload["evaluation_set_id"] or diagnosis["evaluation_cases_sha256"] != sha256_bytes(cases_raw):
            raise ValidationError("Evo evaluation set identity or hash differs from diagnosis")
        attempts = evaluation["attempts"]
        if not isinstance(attempts, list) or not attempts:
            raise ValidationError("Evo evaluation requires matched baseline/candidate attempts")
        by_case: dict[str, dict[str, dict[str, Any]]] = {}
        attempt_ids = set()
        common_conditions = None
        evidence_labels = set()
        for item in attempts:
            attempt = dict(require_dict(item, "evaluation attempt"))
            fields = {
                "attempt_id", "case_id", "side", "package_id", "status", "evidence_label", "conditions",
                "checks", "artifacts", "started_at", "completed_at", "execution_mode",
            }
            if set(attempt) != fields:
                raise ValidationError("Invalid Evo evaluation attempt fields")
            attempt_id = require_text(attempt["attempt_id"], "attempt_id")
            if attempt_id in attempt_ids:
                raise ValidationError(f"Duplicate evaluation attempt_id: {attempt_id}")
            attempt_ids.add(attempt_id)
            case_id = attempt["case_id"]
            if case_id not in cases:
                raise ValidationError(f"Unknown evaluation case: {case_id}")
            if attempt["side"] not in {"baseline", "candidate"}:
                raise ValidationError("Evaluation attempt side must be baseline or candidate")
            expected_package = candidate["baseline_package_id"] if attempt["side"] == "baseline" else candidate["candidate_package_id"]
            if attempt["package_id"] != expected_package:
                raise ValidationError("Evaluation attempt package_id does not match its side")
            if attempt["status"] not in {"passed", "failed"}:
                raise ValidationError("Evaluation attempt status must be passed or failed")
            if attempt["evidence_label"] not in {"deterministic", "live"}:
                raise ValidationError("Evaluation evidence_label must be deterministic or live")
            evidence_labels.add(attempt["evidence_label"])
            if attempt["execution_mode"] != cases[case_id]["execution_mode"]:
                raise ValidationError(f"Evaluation execution_mode does not match case: {case_id}")
            if cases[case_id]["execution_mode"] == "live-model" and attempt["evidence_label"] != "live":
                raise ValidationError("Live-model cases require live evaluation evidence")
            require_iso(attempt["started_at"], "started_at")
            require_iso(attempt["completed_at"], "completed_at")
            conditions = require_dict(attempt["conditions"], "conditions")
            if set(conditions) != {"model", "input_sha256", "config_sha256", "budget_sha256", "prompt_sha256"}:
                raise ValidationError("Evaluation conditions must contain model, input, config, budget, and prompt identities")
            require_text(conditions["model"], "conditions.model")
            for name in ("input_sha256", "config_sha256", "budget_sha256", "prompt_sha256"):
                require_hash(conditions[name], f"conditions.{name}")
            if common_conditions is None:
                common_conditions = conditions
            elif conditions != common_conditions:
                raise ValidationError("Baseline and candidate evaluation conditions are not matched")
            checks = attempt["checks"]
            if not isinstance(checks, list) or not checks:
                raise ValidationError("Evaluation attempts require executed checks")
            for check in checks:
                check = require_dict(check, "evaluation check")
                if set(check) != {"check_id", "status"} or check["status"] not in {"passed", "failed"}:
                    raise ValidationError("Invalid evaluation check")
                require_text(check["check_id"], "check_id")
            if attempt["status"] == "passed" and any(check["status"] != "passed" for check in checks):
                raise ValidationError("A passed evaluation attempt cannot contain failed checks")
            attempt["artifacts"] = _verified_artifacts(attempt["artifacts"], evaluation_file.parent)
            by_case.setdefault(case_id, {})
            if attempt["side"] in by_case[case_id]:
                raise ValidationError(f"Duplicate {attempt['side']} attempt for {case_id}")
            by_case[case_id][attempt["side"]] = attempt
        required_cases = {
            case_id for case_id, case in cases.items()
            if case["split"] in {"development", "regression"} or evaluation["gate"] == "final"
        }
        if set(by_case) != required_cases:
            raise ValidationError("Evaluation must cover all development/regression cases and reserved cases only at the final gate")
        for case_id, pair in by_case.items():
            if set(pair) != {"baseline", "candidate"}:
                raise ValidationError(f"Matched baseline/candidate attempts are missing for {case_id}")
        reserved_cases = sorted(case_id for case_id in by_case if cases[case_id]["split"] == "reserved")
        if evaluation["gate"] == "development" and reserved_cases:
            raise ValidationError("Reserved cases cannot run at the development gate")
        evaluation_id = _identifier("evaluation", raw)
        destination = self.root / "evaluations" / evaluation_id
        result_path = destination / "evaluation.json"
        if result_path.exists():
            existing, _ = _read_json(result_path)
            return existing
        usage_path, usage = self._reserved_usage(cases_payload["evaluation_set_id"])
        for case_id in reserved_cases:
            if case_id in usage["cases"] and usage["cases"][case_id]["evaluation_id"] != evaluation_id:
                raise ValidationError(f"Reserved case has already been consumed at a final gate: {case_id}")
        improved = sorted(case_id for case_id, pair in by_case.items() if pair["baseline"]["status"] == "failed" and pair["candidate"]["status"] == "passed")
        regressions = sorted(case_id for case_id, pair in by_case.items() if pair["baseline"]["status"] == "passed" and pair["candidate"]["status"] == "failed")
        candidate_failures = sorted(case_id for case_id, pair in by_case.items() if pair["candidate"]["status"] != "passed")
        passed = bool(improved) and not regressions and not candidate_failures
        result = {
            "schema_version": EVALUATION_RESULT_SCHEMA,
            "evaluation_id": evaluation_id,
            "evaluation_path": str(result_path),
            "evaluation_request_path": str(evaluation_file),
            "evaluation_request_sha256": sha256_bytes(raw),
            "evaluation_set_id": cases_payload["evaluation_set_id"],
            "evaluation_cases_path": str(cases_path),
            "evaluation_cases_sha256": sha256_bytes(cases_raw),
            "gate": evaluation["gate"],
            "signal_id": candidate["signal_id"],
            "diagnosis_id": candidate["diagnosis_id"],
            "baseline_package_id": candidate["baseline_package_id"],
            "candidate_package_id": candidate["candidate_package_id"],
            "candidate_root": candidate["candidate_root"],
            "changes_sha256": candidate["changes_sha256"],
            "conditions": common_conditions,
            "attempts": attempts,
            "improved_case_ids": improved,
            "regression_case_ids": regressions,
            "candidate_failure_case_ids": candidate_failures,
            "evaluation_status": "passed" if passed else "failed",
            "evidence_label": "live" if evidence_labels == {"live"} else "deterministic",
            "model_improvement_status": "live-evaluated" if evidence_labels == {"live"} else "pending",
            "recorded_at": _timestamp(self.clock()),
        }
        _write_record(destination / "request.json", evaluation)
        _write_record(result_path, result)
        for case_id in reserved_cases:
            usage["cases"][case_id] = {"evaluation_id": evaluation_id, "recorded_at": result["recorded_at"]}
        atomic_write_json(usage_path, usage)
        return result

    def record_review(self, evaluation_path: str | Path, review_path: str | Path) -> dict[str, Any]:
        evaluation_file = Path(evaluation_path).resolve()
        evaluation, evaluation_raw = _read_json(evaluation_file)
        if evaluation.get("schema_version") != EVALUATION_RESULT_SCHEMA:
            raise ValidationError("Evo review requires a recorded evaluation result")
        review, _ = _read_json(review_path)
        required = {
            "schema_version", "evaluation_id", "candidate_package_id", "evaluation_sha256",
            "changes_sha256", "reviewer_identity", "reviewer_agent_id", "reviewer_context_id",
            "status", "findings", "evidence_label", "reviewed_at",
        }
        if set(review) != required or review["schema_version"] != REVIEW_SCHEMA:
            raise ValidationError("Invalid Evo review schema or fields")
        if review["evaluation_id"] != evaluation["evaluation_id"] or review["candidate_package_id"] != evaluation["candidate_package_id"]:
            raise ValidationError("Evo review evaluation or candidate identity mismatch")
        if review["evaluation_sha256"] != sha256_bytes(evaluation_raw) or review["changes_sha256"] != evaluation["changes_sha256"]:
            raise ValidationError("Evo review does not bind the exact evaluation and candidate diff")
        for name in ("reviewer_identity", "reviewer_agent_id", "reviewer_context_id"):
            require_text(review[name], name)
        diagnosis, _ = _read_json(self.root / "evidence" / evaluation["signal_id"] / "diagnosis.json")
        if review["reviewer_identity"] == diagnosis["analyst_identity"]:
            raise ValidationError("Evo reviewer must be independent of the diagnosing analyst")
        if review["status"] not in {"approved", "rejected"}:
            raise ValidationError("Evo review status must be approved or rejected")
        if review["evidence_label"] not in {"deterministic", "live"}:
            raise ValidationError("Unsupported Evo review evidence_label")
        require_iso(review["reviewed_at"], "reviewed_at")
        findings = review["findings"]
        if not isinstance(findings, list):
            raise ValidationError("Evo review findings must be a list")
        for finding in findings:
            finding = require_dict(finding, "review finding")
            if set(finding) != {"issue", "severity", "delivery_blocking", "evidence_refs"}:
                raise ValidationError("Invalid Evo review finding")
            require_text(finding["issue"], "finding.issue")
            if finding["severity"] not in {"critical", "major", "minor"}:
                raise ValidationError("Unsupported Evo review severity")
            require_bool(finding["delivery_blocking"], "finding.delivery_blocking")
            if not isinstance(finding["evidence_refs"], list) or not finding["evidence_refs"]:
                raise ValidationError("Evo review findings require evidence_refs")
        if review["status"] == "approved" and any(item.get("delivery_blocking") for item in findings):
            raise ValidationError("An approved Evo review cannot contain blocking findings")
        for other in (self.root / "evaluations").glob("*/review.json"):
            existing, _ = _read_json(other)
            if existing.get("reviewer_context_id") == review["reviewer_context_id"] and existing.get("evaluation_id") != evaluation["evaluation_id"]:
                raise ValidationError("Evo reviewer context must be fresh for each evaluation")
        destination = evaluation_file.parent / "review.json"
        _write_record(destination, review)
        return review

    def decide(
        self,
        evaluation_path: str | Path,
        review_path: str | Path,
        candidate_package_root: str | Path,
        decision: str,
        reason: str,
        expected_active_package_id: str,
    ) -> dict[str, Any]:
        evaluation_file = Path(evaluation_path).resolve()
        evaluation, evaluation_raw = _read_json(evaluation_file)
        review, review_raw = _read_json(review_path)
        if evaluation.get("schema_version") != EVALUATION_RESULT_SCHEMA or review.get("schema_version") != REVIEW_SCHEMA:
            raise ValidationError("Evo decision requires recorded evaluation and review results")
        if review["evaluation_id"] != evaluation["evaluation_id"] or review["evaluation_sha256"] != sha256_bytes(evaluation_raw):
            raise ValidationError("Evo decision review does not match evaluation")
        require_text(reason, "decision reason")
        if decision not in {"adopt", "retain"}:
            raise ValidationError("Evo decision must be adopt or retain")
        active = self.releases.active()
        if active["release"]["package_id"] != _package_id(expected_active_package_id, "expected_active_package_id") or active["release"]["package_id"] != evaluation["baseline_package_id"]:
            raise ValidationError("Evo decision active release is stale or differs from the evaluated baseline")
        candidate_root = Path(candidate_package_root).resolve()
        candidate = build_package(candidate_root)
        if candidate["package_id"] != evaluation["candidate_package_id"] or review["candidate_package_id"] != candidate["package_id"]:
            raise ValidationError("Evo decision candidate hash is not the exact tested and reviewed hash")
        if decision == "adopt":
            if evaluation["gate"] != "final":
                raise ValidationError("Evo adoption requires a passing final evaluation with reserved cases consumed")
            if evaluation["evaluation_status"] != "passed" or review["status"] != "approved":
                raise ValidationError("Evo adoption requires a passed matched evaluation and approved independent review")
        decision_id = _identifier("decision", {
            "evaluation_id": evaluation["evaluation_id"], "review_sha256": sha256_bytes(review_raw),
            "decision": decision, "reason": reason,
        })
        record = {
            "schema_version": DECISION_SCHEMA,
            "decision_id": decision_id,
            "evaluation_id": evaluation["evaluation_id"],
            "evaluation_sha256": sha256_bytes(evaluation_raw),
            "review_sha256": sha256_bytes(review_raw),
            "baseline_package_id": evaluation["baseline_package_id"],
            "candidate_package_id": candidate["package_id"],
            "decision": decision,
            "reason": reason,
            "decided_at": _timestamp(self.clock()),
            "model_improvement_status": evaluation["model_improvement_status"],
            "active_package_id": active["release"]["package_id"],
            "rollback_path": None,
        }
        if decision == "adopt":
            adopted = self.releases.adopt(candidate_root)
            verified = self.releases.active()
            if verified["release"]["package_id"] != candidate["package_id"]:
                raise ValidationError("Evo adoption identity verification failed")
            rollback_id = _identifier("rollback", {"decision_id": decision_id, "from": evaluation["baseline_package_id"], "to": candidate["package_id"]})
            rollback = {
                "schema_version": ROLLBACK_SCHEMA,
                "rollback_id": rollback_id,
                "decision_id": decision_id,
                "from_package_id": candidate["package_id"],
                "to_package_id": evaluation["baseline_package_id"],
                "to_package_root": active["package_root"],
                "evaluation_sha256": sha256_bytes(evaluation_raw),
                "review_sha256": sha256_bytes(review_raw),
                "status": "available",
                "created_at": record["decided_at"],
            }
            rollback_path = self.root / "rollback" / f"{rollback_id}.json"
            _write_record(rollback_path, rollback)
            record["active_package_id"] = candidate["package_id"]
            record["rollback_path"] = str(rollback_path)
        path = self.root / "decisions" / f"{decision_id}.json"
        _write_record(path, record)
        return record

    def rollback(self, rollback_path: str | Path, reason: str, expected_active_package_id: str) -> dict[str, Any]:
        rollback_file = Path(rollback_path).resolve()
        rollback, _ = _read_json(rollback_file)
        if rollback.get("schema_version") != ROLLBACK_SCHEMA or rollback.get("status") != "available":
            raise ValidationError("Evo rollback record is unavailable or unsupported")
        require_text(reason, "rollback reason")
        active = self.releases.active()
        if active["release"]["package_id"] != rollback["from_package_id"] or active["release"]["package_id"] != _package_id(expected_active_package_id, "expected_active_package_id"):
            raise ValidationError("Evo rollback expected active package mismatch")
        restored = self.releases.adopt(rollback["to_package_root"])
        if restored["release"]["package_id"] != rollback["to_package_id"]:
            raise ValidationError("Evo rollback restored an unexpected package identity")
        result = {
            "schema_version": "zxy.evo-rollback-result/v1",
            "rollback_id": rollback["rollback_id"],
            "decision_id": rollback["decision_id"],
            "from_package_id": rollback["from_package_id"],
            "to_package_id": rollback["to_package_id"],
            "reason": reason,
            "rolled_back_at": _timestamp(self.clock()),
            "active_package_id": restored["release"]["package_id"],
            "status": "rolled_back",
        }
        _write_record(rollback_file.with_name(rollback_file.stem + "-result.json"), result)
        return result
