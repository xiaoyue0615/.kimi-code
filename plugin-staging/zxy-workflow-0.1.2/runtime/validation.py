from __future__ import annotations

from dataclasses import fields
from decimal import Decimal, InvalidOperation
import datetime as dt
import re
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlparse

try:
    from .contracts import (
        Candidate, Citation, Claim, Calculation, FinalManifest, Finding, SourceFigure,
        SourceRef, WorkerReport, WorkRequest,
    )
except ImportError:
    from contracts import (
        Candidate, Citation, Claim, Calculation, FinalManifest, Finding, SourceFigure,
        SourceRef, WorkerReport, WorkRequest,
    )


class ValidationError(ValueError):
    pass


T = TypeVar("T")
_HASH = re.compile(r"^[0-9a-f]{64}$")
_SCHEMAS = {
    "SourceRef": "zxy.source-ref/v1",
    "SourceFigure": "zxy.source-figure/v1",
    "Claim": "zxy.claim/v1",
    "Calculation": "zxy.calculation/v1",
    "Finding": "zxy.finding/v1",
    "WorkRequest": "zxy.work-request/v1",
    "WorkerReport": "zxy.worker-report/v1",
    "Candidate": "zxy.candidate/v1",
    "FinalManifest": "zxy.final-manifest/v1",
}
_CLAIM_KINDS = {"reported", "assumption", "derived", "forecast", "estimate", "judgment"}
_SEVERITIES = {"critical", "major", "minor"}
_FINDING_STATUSES = {"open", "resolved", "accepted_minor"}


def require_dict(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValidationError(f"{name} must be an object")
    return value


def require_text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} must be a non-empty string")
    return value


def require_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise ValidationError(f"{name} must be boolean")
    return value


def require_hash(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _HASH.fullmatch(value):
        raise ValidationError(f"{name} must be a lowercase SHA-256 hash")
    return value


def require_decimal(value: Any, name: str) -> Decimal:
    if not isinstance(value, str):
        raise ValidationError(f"{name} must be a decimal string")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValidationError(f"{name} is not a valid decimal") from exc
    if not result.is_finite():
        raise ValidationError(f"{name} must be finite")
    return result


def require_iso(value: Any, name: str) -> str:
    text = require_text(value, name)
    try:
        dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{name} must be an ISO-8601 date or timestamp") from exc
    return text


def require_relative_path(value: Any, name: str) -> str:
    text = require_text(value, name)
    path = Path(text)
    if path.is_absolute() or ".." in path.parts:
        raise ValidationError(f"{name} must be a safe relative path")
    return text


def require_url_or_path(value: Any, name: str) -> str:
    text = require_text(value, name)
    parsed = urlparse(text)
    if parsed.scheme:
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValidationError(f"{name} must be an HTTP(S) URL or safe relative path")
        return text
    return require_relative_path(text, name)


def _construct(cls: type[T], data: Any, schema: str) -> T:
    payload = require_dict(data, cls.__name__)
    names = {field.name for field in fields(cls)}
    missing = names - payload.keys()
    unknown = payload.keys() - names
    if missing:
        raise ValidationError(f"{cls.__name__} missing fields: {', '.join(sorted(missing))}")
    if unknown:
        raise ValidationError(f"{cls.__name__} unknown fields: {', '.join(sorted(unknown))}")
    if payload.get("schema_version") != schema:
        raise ValidationError(f"Unsupported {cls.__name__} schema_version")
    return cls(**payload)


def source_ref_from_dict(data: Any) -> SourceRef:
    source = _construct(SourceRef, data, _SCHEMAS["SourceRef"])
    require_text(source.source_id, "source_id")
    require_text(source.document_id, "document_id")
    require_text(source.title, "title")
    require_text(source.publisher, "publisher")
    require_url_or_path(source.url_or_path, "url_or_path")
    require_iso(source.published_at, "published_at")
    require_iso(source.retrieved_at, "retrieved_at")
    if source.period_start is not None:
        require_iso(source.period_start, "period_start")
    if source.period_end is not None:
        require_iso(source.period_end, "period_end")
    if source.period_start and source.period_end and source.period_start > source.period_end:
        raise ValidationError("period_start cannot follow period_end")
    require_text(source.locator, "locator")
    require_hash(source.sha256, "sha256")
    require_bool(source.is_synthetic, "is_synthetic")
    require_text(source.limitations, "limitations")
    return source


def source_figure_from_dict(data: Any) -> SourceFigure:
    figure = _construct(SourceFigure, data, _SCHEMAS["SourceFigure"])
    for name in (
        "figure_id", "input_key", "source_id", "document_id", "line_item", "period",
        "unit", "currency", "scale", "accounting_definition", "locator", "limitations",
    ):
        require_text(getattr(figure, name), name)
    require_decimal(figure.value, "value")
    require_hash(figure.sha256, "sha256")
    require_bool(figure.is_synthetic, "is_synthetic")
    return figure


def citation_from_dict(data: Any) -> Citation:
    payload = require_dict(data, "Citation")
    names = {field.name for field in fields(Citation)}
    if set(payload) != names:
        raise ValidationError("Citation fields must be source_id, document_id, locator, sha256")
    citation = Citation(**payload)
    require_text(citation.source_id, "citation.source_id")
    require_text(citation.document_id, "citation.document_id")
    require_text(citation.locator, "citation.locator")
    require_hash(citation.sha256, "citation.sha256")
    return citation


def claim_from_dict(data: Any) -> Claim:
    payload = dict(require_dict(data, "Claim"))
    citations = payload.get("citations")
    if not isinstance(citations, list):
        raise ValidationError("citations must be a list")
    payload["citations"] = [citation_from_dict(item) for item in citations]
    claim = _construct(Claim, payload, _SCHEMAS["Claim"])
    require_text(claim.claim_id, "claim_id")
    require_text(claim.text, "text")
    if claim.kind not in _CLAIM_KINDS:
        raise ValidationError("Unsupported claim kind")
    require_bool(claim.material, "material")
    require_text(claim.limitations, "limitations")
    if claim.material and claim.kind == "reported" and not claim.citations:
        raise ValidationError("Material reported claims require document-specific citations")
    if claim.kind == "derived" and not claim.calculation_id:
        raise ValidationError("Derived claims require a calculation_id")
    if claim.calculation_id is not None:
        require_text(claim.calculation_id, "calculation_id")
    return claim


def calculation_from_dict(data: Any, require_result: bool = True) -> Calculation:
    payload = dict(require_dict(data, "Calculation"))
    figures = payload.get("source_figures")
    if not isinstance(figures, list):
        raise ValidationError("source_figures must be a list")
    payload["source_figures"] = [source_figure_from_dict(item) for item in figures]
    if not require_result and "result" not in payload:
        payload["result"] = None
    calculation = _construct(Calculation, payload, _SCHEMAS["Calculation"])
    for name in ("calculation_id", "name", "formula_id", "formula_version", "unit", "currency", "rounding"):
        require_text(getattr(calculation, name), name)
    require_relative_path(calculation.code_artifact, "code_artifact")
    require_hash(calculation.code_sha256, "code_sha256")
    if not isinstance(calculation.period, dict) or not calculation.period:
        raise ValidationError("period must be a non-empty object")
    for key, value in calculation.period.items():
        require_text(key, "period key")
        require_text(value, f"period.{key}")
    if not isinstance(calculation.inputs, dict) or not calculation.inputs:
        raise ValidationError("inputs must be a non-empty object")
    for key, value in calculation.inputs.items():
        require_text(key, "input key")
        require_decimal(value, f"inputs.{key}")
    if require_result:
        require_decimal(calculation.result, "result")
    elif calculation.result is not None:
        require_decimal(calculation.result, "result")
    return calculation


def finding_from_dict(data: Any) -> Finding:
    finding = _construct(Finding, data, _SCHEMAS["Finding"])
    require_text(finding.finding_id, "finding_id")
    if not isinstance(finding.review_round, int) or finding.review_round < 1:
        raise ValidationError("review_round must be a positive integer")
    require_hash(finding.candidate_sha256, "candidate_sha256")
    require_text(finding.evidence_snapshot_id, "evidence_snapshot_id")
    require_text(finding.category, "category")
    require_text(finding.issue, "issue")
    if not isinstance(finding.evidence_refs, list) or not finding.evidence_refs:
        raise ValidationError("evidence_refs must be a non-empty list")
    for ref in finding.evidence_refs:
        require_text(ref, "evidence_ref")
    if finding.severity not in _SEVERITIES:
        raise ValidationError("Unsupported finding severity")
    require_bool(finding.delivery_blocking, "delivery_blocking")
    if finding.severity in {"critical", "major"} and not finding.delivery_blocking:
        raise ValidationError("Critical and major findings must block delivery")
    require_text(finding.required_correction, "required_correction")
    if finding.status not in _FINDING_STATUSES:
        raise ValidationError("Unsupported finding status")
    if finding.status in {"resolved", "accepted_minor"} and not finding.resolution_artifact_id:
        raise ValidationError("Resolved or dispositioned findings require a resolution_artifact_id")
    if finding.status == "accepted_minor" and finding.severity != "minor":
        raise ValidationError("Only minor findings can use accepted_minor")
    return finding


def require_nonnegative_int(value: Any, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValidationError(f"{name} must be a nonnegative integer")
    return value


def _require_string_list(value: Any, name: str, allow_empty: bool = True) -> list[str]:
    if not isinstance(value, list) or (not allow_empty and not value):
        raise ValidationError(f"{name} must be {'a' if allow_empty else 'a non-empty'} list")
    result = [require_text(item, f"{name} item") for item in value]
    if len(set(result)) != len(result):
        raise ValidationError(f"{name} entries must be distinct")
    return result


def work_request_from_dict(data: Any) -> WorkRequest:
    request = _construct(WorkRequest, data, _SCHEMAS["WorkRequest"])
    for name in (
        "run_id", "task_id", "request_id", "attempt_id", "role", "package_id",
        "input_snapshot_id", "evidence_snapshot_id", "output_path",
    ):
        require_text(getattr(request, name), name)
    require_relative_path(request.output_path, "output_path")
    require_nonnegative_int(request.round, "round")
    require_nonnegative_int(request.state_revision, "state_revision")
    require_nonnegative_int(request.repair_allowance, "repair_allowance")
    _require_string_list(request.dependencies, "dependencies")
    if request.frozen_candidate_sha256 is not None:
        require_hash(request.frozen_candidate_sha256, "frozen_candidate_sha256")
    return request


def worker_report_from_dict(data: Any) -> WorkerReport:
    report = _construct(WorkerReport, data, _SCHEMAS["WorkerReport"])
    for name in (
        "run_id", "task_id", "request_id", "attempt_id", "role", "package_id",
        "input_snapshot_id", "parent_agent_id", "child_agent_id", "artifact_path",
    ):
        require_text(getattr(report, name), name)
    if report.parent_agent_id == report.child_agent_id:
        raise ValidationError("parent_agent_id and child_agent_id must be distinct")
    require_nonnegative_int(report.round, "round")
    require_nonnegative_int(report.state_revision, "state_revision")
    require_hash(report.artifact_sha256, "artifact_sha256")
    _require_string_list(report.dependencies, "dependencies")
    if report.status not in {"submitted", "completed"}:
        raise ValidationError("Worker report status must be submitted or completed")
    require_iso(report.started_at, "started_at")
    require_iso(report.completed_at, "completed_at")
    if dt.datetime.fromisoformat(report.completed_at.replace("Z", "+00:00")) < dt.datetime.fromisoformat(report.started_at.replace("Z", "+00:00")):
        raise ValidationError("completed_at cannot precede started_at")
    require_dict(report.payload, "payload")
    return report


def candidate_from_dict(data: Any) -> Candidate:
    candidate = _construct(Candidate, data, _SCHEMAS["Candidate"])
    require_text(candidate.candidate_id, "candidate_id")
    require_hash(candidate.candidate_sha256, "candidate_sha256")
    require_hash(candidate.report_sha256, "report_sha256")
    require_text(candidate.evidence_snapshot_id, "evidence_snapshot_id")
    _require_string_list(candidate.analyst_artifact_ids, "analyst_artifact_ids", allow_empty=False)
    _require_string_list(candidate.calculation_ids, "calculation_ids", allow_empty=False)
    if (candidate.valuation_artifact_id is None) == (candidate.valuation_inapplicability_reason is None):
        raise ValidationError("Candidate requires exactly one valuation artifact or inapplicability reason")
    if candidate.valuation_artifact_id is not None:
        require_text(candidate.valuation_artifact_id, "valuation_artifact_id")
    if candidate.valuation_inapplicability_reason is not None:
        require_text(candidate.valuation_inapplicability_reason, "valuation_inapplicability_reason")
    _require_string_list(candidate.open_findings, "open_findings")
    if candidate.integrated_conclusion not in {"positive", "neutral", "negative", "inconclusive"}:
        raise ValidationError("Unsupported integrated conclusion")
    return candidate


def final_manifest_from_dict(data: Any) -> FinalManifest:
    payload = dict(require_dict(data, "FinalManifest"))
    findings = payload.get("findings")
    if not isinstance(findings, list):
        raise ValidationError("findings must be a list")
    payload["findings"] = [finding_from_dict(item) for item in findings]
    manifest = _construct(FinalManifest, payload, _SCHEMAS["FinalManifest"])
    for name in ("run_id", "package_id", "input_snapshot_id", "config_id", "workflow_status"):
        require_text(getattr(manifest, name), name)
    for name in ("package_sha256", "input_sha256", "config_sha256"):
        require_hash(getattr(manifest, name), name)
    _require_string_list(manifest.analytical_artifact_ids, "analytical_artifact_ids", allow_empty=False)
    _require_string_list(manifest.calculation_artifact_ids, "calculation_artifact_ids", allow_empty=False)
    for name in ("valuation_assumptions_artifact_id", "valuation_sensitivity_artifact_id"):
        value = getattr(manifest, name)
        if value is not None:
            require_text(value, name)
    if (manifest.valuation_assumptions_artifact_id is None) != (manifest.valuation_sensitivity_artifact_id is None):
        raise ValidationError("Valuation assumptions and sensitivity artifacts must be supplied together")
    for name in ("review_rounds", "resolutions", "executed_checks"):
        value = getattr(manifest, name)
        if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
            raise ValidationError(f"{name} must be a list of objects")
    if not isinstance(manifest.report_sha256s, dict) or not manifest.report_sha256s:
        raise ValidationError("report_sha256s must be a non-empty object")
    for name, value in manifest.report_sha256s.items():
        require_text(name, "report name")
        require_hash(value, f"report_sha256s.{name}")
    if manifest.workflow_status != "verified":
        raise ValidationError("Final manifest workflow_status must be verified")
    if manifest.financial_conclusion not in {"positive", "neutral", "negative", "inconclusive"}:
        raise ValidationError("Unsupported financial conclusion")
    if (manifest.human_approval_identity is None) != (manifest.human_approved_at is None):
        raise ValidationError("Human approval identity and timestamp must be supplied together")
    if manifest.human_approval_identity is not None:
        require_text(manifest.human_approval_identity, "human_approval_identity")
        require_iso(manifest.human_approved_at, "human_approved_at")
    return manifest


def conflicting_observations(observations: Any) -> list[dict[str, Any]]:
    if not isinstance(observations, list):
        raise ValidationError("observations must be a list")
    groups: dict[tuple, list[dict[str, Any]]] = {}
    for item in observations:
        observation = require_dict(item, "observation")
        for name in ("source_id", "line_item", "period", "unit", "scale", "value", "locator"):
            require_text(observation.get(name), name)
        require_decimal(observation["value"], "value")
        key = tuple(observation[name] for name in ("line_item", "period", "unit", "scale"))
        groups.setdefault(key, []).append(observation)
    conflicts = []
    for key, group in groups.items():
        values = {Decimal(item["value"]) for item in group}
        if len(values) > 1:
            conflicts.append({
                "line_item": key[0], "period": key[1], "unit": key[2], "scale": key[3],
                "status": "unresolved",
                "observations": [{"source_id": item["source_id"], "value": item["value"], "locator": item["locator"]} for item in group],
            })
    return conflicts
