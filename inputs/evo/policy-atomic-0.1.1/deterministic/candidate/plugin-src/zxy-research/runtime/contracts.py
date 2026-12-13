from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Citation:
    source_id: str
    document_id: str
    locator: str
    sha256: str


@dataclass(frozen=True)
class SourceRef:
    schema_version: str
    source_id: str
    document_id: str
    title: str
    publisher: str
    url_or_path: str
    published_at: str
    retrieved_at: str
    period_start: str | None
    period_end: str | None
    unit: str | None
    currency: str | None
    scale: str | None
    locator: str
    sha256: str
    is_synthetic: bool
    limitations: str


@dataclass(frozen=True)
class SourceFigure:
    schema_version: str
    figure_id: str
    input_key: str
    source_id: str
    document_id: str
    line_item: str
    period: str
    unit: str
    currency: str
    scale: str
    accounting_definition: str
    value: str
    locator: str
    sha256: str
    is_synthetic: bool
    limitations: str


@dataclass(frozen=True)
class Claim:
    schema_version: str
    claim_id: str
    text: str
    kind: str
    citations: list[Citation]
    calculation_id: str | None
    material: bool
    limitations: str


@dataclass(frozen=True)
class Calculation:
    schema_version: str
    calculation_id: str
    name: str
    formula_id: str
    formula_version: str
    source_figures: list[SourceFigure]
    period: dict[str, str]
    unit: str
    currency: str
    inputs: dict[str, str]
    result: str | None
    rounding: str
    code_artifact: str
    code_sha256: str


@dataclass(frozen=True)
class Finding:
    schema_version: str
    finding_id: str
    review_round: int
    candidate_sha256: str
    evidence_snapshot_id: str
    category: str
    issue: str
    evidence_refs: list[str]
    severity: str
    delivery_blocking: bool
    required_correction: str
    status: str
    resolution_artifact_id: str | None


@dataclass(frozen=True)
class WorkRequest:
    schema_version: str
    run_id: str
    task_id: str
    request_id: str
    attempt_id: str
    role: str
    round: int
    state_revision: int
    package_id: str
    input_snapshot_id: str
    dependencies: list[str]
    frozen_candidate_sha256: str | None
    evidence_snapshot_id: str
    repair_allowance: int
    output_path: str


@dataclass(frozen=True)
class WorkerReport:
    schema_version: str
    run_id: str
    task_id: str
    request_id: str
    attempt_id: str
    role: str
    round: int
    state_revision: int
    package_id: str
    input_snapshot_id: str
    parent_agent_id: str
    child_agent_id: str
    status: str
    artifact_path: str
    artifact_sha256: str
    dependencies: list[str]
    started_at: str
    completed_at: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Candidate:
    schema_version: str
    candidate_id: str
    candidate_sha256: str
    report_sha256: str
    evidence_snapshot_id: str
    analyst_artifact_ids: list[str]
    calculation_ids: list[str]
    valuation_artifact_id: str | None
    valuation_inapplicability_reason: str | None
    open_findings: list[str]
    integrated_conclusion: str


@dataclass(frozen=True)
class FinalManifest:
    schema_version: str
    run_id: str
    package_id: str
    input_snapshot_id: str
    config_id: str
    package_sha256: str
    input_sha256: str
    config_sha256: str
    analytical_artifact_ids: list[str]
    calculation_artifact_ids: list[str]
    valuation_assumptions_artifact_id: str | None
    valuation_sensitivity_artifact_id: str | None
    review_rounds: list[dict[str, Any]]
    findings: list[Finding]
    resolutions: list[dict[str, Any]]
    report_sha256s: dict[str, str]
    executed_checks: list[dict[str, Any]]
    workflow_status: str
    financial_conclusion: str
    human_approval_identity: str | None
    human_approved_at: str | None
