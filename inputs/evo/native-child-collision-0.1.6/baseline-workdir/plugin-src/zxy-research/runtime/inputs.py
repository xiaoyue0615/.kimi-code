from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

try:
    from .validation import (
        ValidationError, require_bool, require_dict, require_hash, require_iso,
        require_relative_path, require_text, source_ref_from_dict,
    )
except ImportError:
    from validation import (
        ValidationError, require_bool, require_dict, require_hash, require_iso,
        require_relative_path, require_text, source_ref_from_dict,
    )


INPUT_MANIFEST_SCHEMA = "zxy.input-manifest/v1"
SOURCE_SNAPSHOT_SCHEMA = "zxy.source-snapshot/v1"


def _source_snapshot(payload: dict[str, Any]) -> dict[str, Any]:
    schema = payload.get("schema_version")
    if schema == INPUT_MANIFEST_SCHEMA:
        required = {"schema_version", "input_id", "input_version", "retrieval_cutoff", "is_synthetic", "source_refs", "files"}
        missing = required - payload.keys()
        unknown = payload.keys() - required - {"notice"}
        if missing or unknown:
            raise ValidationError(
                f"Input manifest fields mismatch; missing={sorted(missing)}, unknown={sorted(unknown)}"
            )
        require_text(payload["input_version"], "input_version")
        require_iso(payload["retrieval_cutoff"], "retrieval_cutoff")
        return {
            "schema_version": SOURCE_SNAPSHOT_SCHEMA,
            "snapshot_id": require_text(payload["input_id"], "input_id"),
            "input_version": payload["input_version"],
            "retrieval_cutoff": payload["retrieval_cutoff"],
            "is_synthetic": payload["is_synthetic"],
            **({"notice": require_text(payload["notice"], "notice")} if "notice" in payload else {}),
            "sources": payload["source_refs"],
        }
    if schema == SOURCE_SNAPSHOT_SCHEMA:
        required = {"schema_version", "snapshot_id", "is_synthetic", "sources"}
        missing = required - payload.keys()
        unknown = payload.keys() - required - {"notice", "input_version", "retrieval_cutoff"}
        if missing or unknown:
            raise ValidationError(
                f"Source snapshot fields mismatch; missing={sorted(missing)}, unknown={sorted(unknown)}"
            )
        if "retrieval_cutoff" in payload:
            require_iso(payload["retrieval_cutoff"], "retrieval_cutoff")
        return dict(payload)
    raise ValidationError("Unsupported input schema_version; expected input-manifest/v1 or source-snapshot/v1")


def normalize_input_snapshot(payload: Any) -> dict[str, Any]:
    raw = require_dict(payload, "input snapshot")
    snapshot = _source_snapshot(raw)
    require_text(snapshot["snapshot_id"], "snapshot_id")
    synthetic = require_bool(snapshot["is_synthetic"], "is_synthetic")
    sources = snapshot["sources"]
    if not isinstance(sources, list) or not sources:
        raise ValidationError("Input sources must be a non-empty list")
    normalized = []
    seen = set()
    for item in sources:
        source = dict(require_dict(item, "source reference"))
        source["schema_version"] = SOURCE_SNAPSHOT_SCHEMA.replace("source-snapshot", "source-ref")
        parsed = source_ref_from_dict({
            key: value for key, value in source.items()
            if key not in {"local_path", "notice"}
        })
        if parsed.source_id in seen:
            raise ValidationError(f"Duplicate source_id: {parsed.source_id}")
        seen.add(parsed.source_id)
        if parsed.is_synthetic != synthetic:
            raise ValidationError(f"Source synthetic flag differs from input snapshot: {parsed.source_id}")
        normalized_source = asdict(parsed)
        if "local_path" in source:
            normalized_source["local_path"] = require_relative_path(source["local_path"], "source.local_path")
        if "notice" in source:
            normalized_source["notice"] = require_text(source["notice"], "source.notice")
        normalized.append(normalized_source)
    snapshot["sources"] = normalized
    return snapshot


def _local_path(root: Path, value: str, name: str) -> Path:
    relative = require_relative_path(value, name)
    path = (root / relative).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise ValidationError(f"{name} escapes the input directory") from exc
    return path


def _verify_file(root: Path, relative: str, expected_hash: str, expected_length: int | None = None) -> None:
    path = _local_path(root, relative, "input file path")
    content = path.read_bytes()
    require_hash(expected_hash, f"{relative}.sha256")
    if hashlib.sha256(content).hexdigest() != expected_hash:
        raise ValidationError(f"Input file SHA-256 mismatch: {relative}")
    if expected_length is not None and len(content) != expected_length:
        raise ValidationError(f"Input file byte length mismatch: {relative}")


def _verify_manifest_files(root: Path, payload: dict[str, Any], synthetic: bool) -> dict[str, str]:
    files = payload.get("files")
    if not isinstance(files, list) or not files:
        raise ValidationError("Input manifest files must be a non-empty list")
    references = {}
    for item in files:
        entry = require_dict(item, "input manifest file")
        if set(entry) != {"path", "role", "byte_length", "sha256", "is_synthetic"}:
            raise ValidationError("Input manifest file fields mismatch")
        relative = require_relative_path(entry["path"], "input file path")
        require_text(entry["role"], f"{relative}.role")
        length = entry["byte_length"]
        if not isinstance(length, int) or isinstance(length, bool) or length < 0:
            raise ValidationError(f"{relative}.byte_length must be a nonnegative integer")
        if require_bool(entry["is_synthetic"], f"{relative}.is_synthetic") != synthetic:
            raise ValidationError(f"Input file synthetic flag differs from manifest: {relative}")
        if relative in references:
            raise ValidationError(f"Duplicate input manifest file: {relative}")
        _verify_file(root, relative, entry["sha256"], length)
        references[relative] = entry["sha256"]
    return references


def load_input_snapshot(path: str | Path) -> tuple[dict[str, Any], bytes]:
    input_path = Path(path).resolve()
    raw_bytes = input_path.read_bytes()
    payload = require_dict(json.loads(raw_bytes), "input snapshot")
    snapshot = normalize_input_snapshot(payload)
    root = input_path.parent
    file_hashes = {}
    if payload.get("schema_version") == INPUT_MANIFEST_SCHEMA:
        file_hashes = _verify_manifest_files(root, payload, snapshot["is_synthetic"])
    for source in snapshot["sources"]:
        local_path = source.get("local_path")
        if local_path is None and not urlparse(source["url_or_path"]).scheme:
            local_path = source["url_or_path"]
        if local_path is not None:
            _verify_file(root, local_path, source["sha256"])
            if file_hashes and file_hashes.get(local_path) != source["sha256"]:
                raise ValidationError(f"Source reference lacks a matching input manifest file: {local_path}")
    return snapshot, raw_bytes
