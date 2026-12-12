from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import datetime as dt
import json
import os
from pathlib import Path, PurePath
import threading
from typing import Any, Callable, Iterator
import uuid

try:
    from .storage import canonical_json, sha256_bytes, sha256_file
    from .validation import ValidationError, require_dict, require_hash, require_relative_path, require_text
except ImportError:
    from storage import canonical_json, sha256_bytes, sha256_file
    from validation import ValidationError, require_dict, require_hash, require_relative_path, require_text

if os.name == "nt":
    import msvcrt
else:
    import fcntl


_UPDATE_THREAD_LOCK = threading.Lock()


def _timestamp(value: dt.datetime) -> str:
    if value.tzinfo is None:
        raise ValidationError("Update clock must return an aware datetime")
    return value.isoformat()


class DependencyGraph:
    def __init__(self, artifacts: list[dict[str, Any]]):
        self.nodes: dict[str, dict[str, Any]] = {}
        self.order: list[str] = []
        for item in artifacts:
            artifact = require_dict(item, "dependency artifact")
            artifact_id = require_text(artifact.get("artifact_id"), "artifact_id")
            if artifact_id in self.nodes:
                raise ValidationError(f"Duplicate dependency artifact: {artifact_id}")
            dependencies = artifact.get("dependencies")
            if not isinstance(dependencies, list) or not all(isinstance(value, str) and value for value in dependencies):
                raise ValidationError(f"Artifact dependencies must be a string list: {artifact_id}")
            if len(set(dependencies)) != len(dependencies):
                raise ValidationError(f"Artifact dependencies must be distinct: {artifact_id}")
            self.nodes[artifact_id] = {
                "artifact_id": artifact_id,
                "role": require_text(artifact.get("role"), f"{artifact_id}.role"),
                "dependencies": list(dependencies),
                "status": require_text(artifact.get("status"), f"{artifact_id}.status"),
            }
            self.order.append(artifact_id)
        self._validate_cycles()

    @classmethod
    def from_previous_outputs(cls, payload: Any) -> DependencyGraph:
        previous = require_dict(payload, "previous outputs")
        if previous.get("schema_version") != "zxy.previous-outputs/v1":
            raise ValidationError("Unsupported previous outputs schema_version")
        require_text(previous.get("case_id"), "previous outputs case_id")
        artifacts = previous.get("artifacts")
        if not isinstance(artifacts, list) or not artifacts:
            raise ValidationError("Previous outputs must contain artifacts")
        return cls(artifacts)

    @classmethod
    def from_checkpoint(cls, checkpoint: dict[str, Any]) -> DependencyGraph:
        artifacts = []
        requests = checkpoint.get("requests", {})
        for role, committed in checkpoint.get("committed_tasks", {}).items():
            request = requests.get(committed["request_id"], {}).get("request", {})
            dependencies = list(request.get("dependencies", []))
            if role == "data-researcher" and not dependencies:
                dependencies = [checkpoint["input_snapshot_id"], checkpoint["config_id"]]
            artifacts.append({
                "artifact_id": committed["artifact_id"], "role": role,
                "dependencies": dependencies, "status": "committed",
            })
        known = set(checkpoint.get("committed_tasks", {}))
        for artifact_id, reference in checkpoint.get("artifact_index", {}).items():
            if reference.get("kind") == "calculation" and artifact_id not in known:
                artifacts.append({
                    "artifact_id": artifact_id, "role": "calculation",
                    "dependencies": [reference["parent_artifact_id"]], "status": "committed",
                })
        candidate = checkpoint.get("candidate")
        if candidate:
            dependencies = list(candidate["analyst_artifact_ids"]) + list(candidate["calculation_ids"])
            if candidate.get("valuation_artifact_id"):
                dependencies.append(candidate["valuation_artifact_id"])
            artifacts.append({
                "artifact_id": candidate["artifact_id"], "role": "research-lead",
                "dependencies": dependencies, "status": "committed",
            })
            for review in checkpoint.get("reviews", []):
                artifacts.append({
                    "artifact_id": f"review-round-{review['round']}", "role": "critic-lead",
                    "dependencies": [candidate["artifact_id"]], "status": review["status"],
                })
        if checkpoint.get("final_manifest"):
            artifacts.append({
                "artifact_id": "approved-final-manifest", "role": "final-manifest",
                "dependencies": [candidate["artifact_id"]] if candidate else [],
                "status": "verified",
            })
        return cls(artifacts)

    def _validate_cycles(self) -> None:
        visiting = set()
        visited = set()

        def visit(artifact_id: str) -> None:
            if artifact_id in visiting:
                raise ValidationError("Dependency graph contains a cycle")
            if artifact_id in visited or artifact_id not in self.nodes:
                return
            visiting.add(artifact_id)
            for dependency in self.nodes[artifact_id]["dependencies"]:
                visit(dependency)
            visiting.remove(artifact_id)
            visited.add(artifact_id)

        for artifact_id in self.order:
            visit(artifact_id)

    def invalidate(self, seeds: set[str]) -> tuple[list[str], list[str]]:
        unknown = seeds - set(self.nodes)
        if unknown:
            raise ValidationError(f"Unknown invalidation seeds: {', '.join(sorted(unknown))}")
        affected = set(seeds)
        changed = True
        while changed:
            changed = False
            for artifact_id in self.order:
                if artifact_id in affected:
                    continue
                if any(dependency in affected for dependency in self.nodes[artifact_id]["dependencies"]):
                    affected.add(artifact_id)
                    changed = True
        invalidated = [artifact_id for artifact_id in self.order if artifact_id in affected]
        reusable = [
            artifact_id for artifact_id in self.order
            if artifact_id not in affected and self.nodes[artifact_id]["status"] in {"committed", "clean"}
        ]
        return invalidated, reusable


def _source_map(snapshot: dict[str, Any]) -> dict[str, dict[str, Any]]:
    sources = snapshot.get("sources")
    if not isinstance(sources, list):
        raise ValidationError("Source snapshot sources must be a list")
    result = {}
    for source in sources:
        source = require_dict(source, "snapshot source")
        source_id = require_text(source.get("source_id"), "source_id")
        require_hash(source.get("sha256"), f"{source_id}.sha256")
        if source_id in result:
            raise ValidationError(f"Duplicate snapshot source: {source_id}")
        result[source_id] = source
    return result


def invalidation_plan(
    graph: DependencyGraph,
    trigger: dict[str, Any],
    original_snapshot: dict[str, Any] | None,
    new_snapshot: dict[str, Any],
) -> dict[str, list[str]]:
    trigger_kind = require_text(trigger.get("trigger_kind"), "trigger_kind")
    new_sources = _source_map(new_snapshot)
    original_sources = _source_map(original_snapshot) if original_snapshot is not None else {}
    changed_sources = {
        source_id for source_id, source in new_sources.items()
        if source_id not in original_sources or original_sources[source_id].get("sha256") != source["sha256"]
    }
    seeds = {
        artifact_id for artifact_id, node in graph.nodes.items()
        if changed_sources.intersection(node["dependencies"])
    }
    if trigger_kind in {"new_quarterly_filing", "new_annual_filing"}:
        seeds.update(
            artifact_id for artifact_id, node in graph.nodes.items()
            if node["role"] == "financial-analyst"
        )
    elif trigger_kind == "material_announcement":
        seeds.update(
            artifact_id for artifact_id, node in graph.nodes.items()
            if node["role"] in {"business-analyst", "financial-analyst"}
        )
    explicit = trigger.get("affected_artifact_ids", [])
    if not isinstance(explicit, list) or not all(isinstance(value, str) and value for value in explicit):
        raise ValidationError("affected_artifact_ids must be a string list")
    seeds.update(explicit)
    invalidated, reusable = graph.invalidate(seeds)
    return {
        "changed_source_ids": sorted(changed_sources),
        "invalidated_artifact_ids": invalidated,
        "reusable_artifact_ids": reusable,
    }


class UpdateManager:
    def __init__(self, project_root: str | Path, clock: Callable[[], dt.datetime] | None = None):
        self.project_root = Path(project_root).resolve()
        self.root = self.project_root / ".research" / "updates"
        self.lock_path = self.project_root / ".research" / "updates.lock"
        self.clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))

    @contextmanager
    def locked(self) -> Iterator[None]:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        with _UPDATE_THREAD_LOCK:
            with self.lock_path.open("a+b") as handle:
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"\0")
                    handle.flush()
                    os.fsync(handle.fileno())
                handle.seek(0)
                if os.name == "nt":
                    msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                else:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    handle.seek(0)
                    if os.name == "nt":
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _case_path(self, update_case_id: str) -> Path:
        return self.root / update_case_id / "case.json"

    def _read_case(self, update_case_id: str) -> dict[str, Any]:
        path = self._case_path(update_case_id)
        case = require_dict(json.loads(path.read_text(encoding="utf-8")), "update case")
        if case.get("update_case_id") != update_case_id or case.get("schema_version") != "zxy.update-case/v1":
            raise ValidationError("Update case identity or schema mismatch")
        return case

    @staticmethod
    def _write_case(path: Path, case: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f"case-{uuid.uuid4().hex}.tmp")
        try:
            with temporary.open("xb") as handle:
                handle.write(canonical_json(case))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if temporary.exists():
                temporary.unlink()

    def create_or_resume(
        self,
        trigger_path: str | Path,
        previous_outputs_path: str | Path | None = None,
        original_snapshot_path: str | Path | None = None,
        original_run_id: str | None = None,
        checkpoint: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        trigger_file = Path(trigger_path).resolve()
        trigger_bytes = trigger_file.read_bytes()
        trigger = require_dict(json.loads(trigger_bytes), "update trigger")
        if trigger.get("schema_version") != "zxy.update-trigger/v1":
            raise ValidationError("Unsupported update trigger schema_version")
        original_case_id = require_text(trigger.get("original_case_id"), "original_case_id")
        require_text(trigger.get("trigger_id"), "trigger_id")
        snapshot_relative = PurePath(require_relative_path(trigger.get("new_snapshot_path"), "new_snapshot_path"))
        new_snapshot_path = (trigger_file.parent / Path(snapshot_relative)).resolve()
        try:
            new_snapshot_path.relative_to(trigger_file.parent)
        except ValueError as exc:
            raise ValidationError("New snapshot path escapes the trigger directory") from exc
        new_snapshot_bytes = new_snapshot_path.read_bytes()
        new_snapshot = require_dict(json.loads(new_snapshot_bytes), "new source snapshot")
        if new_snapshot.get("schema_version") != "zxy.source-snapshot/v1":
            raise ValidationError("Unsupported new snapshot schema_version")
        require_text(new_snapshot.get("snapshot_id"), "new snapshot_id")
        if previous_outputs_path is not None:
            previous_bytes = Path(previous_outputs_path).read_bytes()
            previous = require_dict(json.loads(previous_bytes), "previous outputs")
            graph = DependencyGraph.from_previous_outputs(previous)
            if previous["case_id"] != original_case_id:
                raise ValidationError("Update trigger original case does not match previous outputs")
            previous_sha256 = sha256_bytes(previous_bytes)
        elif checkpoint is not None:
            if checkpoint["config_id"] != original_case_id:
                raise ValidationError("Update trigger original case does not match the original run")
            graph = DependencyGraph.from_checkpoint(checkpoint)
            previous_sha256 = sha256_bytes(canonical_json(graph.nodes))
        else:
            raise ValidationError("Update requires previous outputs or an original run checkpoint")
        original_snapshot = None
        original_snapshot_sha256 = None
        if original_snapshot_path is not None:
            original_snapshot_bytes = Path(original_snapshot_path).read_bytes()
            original_snapshot = require_dict(json.loads(original_snapshot_bytes), "original source snapshot")
            original_snapshot_sha256 = sha256_bytes(original_snapshot_bytes)
        plan = invalidation_plan(graph, trigger, original_snapshot, new_snapshot)
        trigger_sha256 = sha256_bytes(trigger_bytes)
        dedup_key = sha256_bytes(canonical_json({
            "project_root": str(self.project_root),
            "original_case_id": original_case_id,
            "trigger_sha256": trigger_sha256,
        }))
        update_case_id = "update-" + dedup_key[:24]
        with self.locked():
            path = self._case_path(update_case_id)
            if path.exists():
                existing = self._read_case(update_case_id)
                if existing["dedup_key"] != dedup_key:
                    raise ValidationError("Update case deduplication identity mismatch")
                if existing["new_snapshot_sha256"] != sha256_bytes(new_snapshot_bytes):
                    raise ValidationError("Deduplicated trigger has a different new snapshot; issue a new trigger manifest")
                return {
                    "operation": "update", "status": "existing", "created": False,
                    "evidence_label": "deterministic", "case": existing,
                }
            case = {
                "schema_version": "zxy.update-case/v1",
                "update_case_id": update_case_id,
                "revision": 0,
                "project_root": str(self.project_root),
                "original_case_id": original_case_id,
                "original_run_id": original_run_id,
                "trigger_id": trigger["trigger_id"],
                "trigger_kind": trigger["trigger_kind"],
                "trigger_path": str(trigger_file),
                "trigger_sha256": trigger_sha256,
                "new_snapshot_id": new_snapshot["snapshot_id"],
                "new_snapshot_path": str(new_snapshot_path),
                "new_snapshot_sha256": sha256_bytes(new_snapshot_bytes),
                "original_snapshot_sha256": original_snapshot_sha256,
                "previous_outputs_sha256": previous_sha256,
                "dependency_graph": [deepcopy(graph.nodes[artifact_id]) for artifact_id in graph.order],
                "dedup_key": dedup_key,
                **plan,
                "status": "PENDING_REEXECUTION",
                "current": False,
                "required_clean_full_reviews": 2,
                "updated_run_id": None,
                "created_at": _timestamp(self.clock()),
                "updated_at": _timestamp(self.clock()),
            }
            self._write_case(path, case)
        return {
            "operation": "update", "status": "created", "created": True,
            "evidence_label": "deterministic", "case": deepcopy(case),
        }

    def activate(self, update_case_id: str, updated_run_id: str, expected_revision: int) -> dict[str, Any]:
        require_text(updated_run_id, "updated_run_id")
        with self.locked():
            case = self._read_case(update_case_id)
            if case["revision"] != expected_revision:
                raise ValidationError("Stale update case revision")
            if case["current"]:
                return {"operation": "activate-update", "status": "CURRENT", "case": deepcopy(case)}
            if updated_run_id == case["original_run_id"]:
                raise ValidationError("Updated outputs require a new run identity")
            try:
                from .controller import Controller
            except ImportError:
                from controller import Controller
            checkpoint = Controller(self.project_root, updated_run_id).store.read_checkpoint()
            if checkpoint["status"] != "COMPLETED" or checkpoint["clean_review_streak"] < 2:
                raise ValidationError("Updated outputs require verified delivery and two clean full reviews")
            if checkpoint["input_sha256"] != case["new_snapshot_sha256"] or checkpoint["config_id"] != case["original_case_id"]:
                raise ValidationError("Updated run does not match the update snapshot and original case")
            case["revision"] += 1
            case["status"] = "CURRENT"
            case["current"] = True
            case["updated_run_id"] = updated_run_id
            case["updated_at"] = _timestamp(self.clock())
            self._write_case(self._case_path(update_case_id), case)
        return {"operation": "activate-update", "status": "CURRENT", "case": deepcopy(case)}
