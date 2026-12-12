from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path, PurePath
import re
import threading
from typing import Any, Callable, Iterator
import uuid

try:
    from .validation import ValidationError, require_dict, require_hash, require_relative_path, require_text
except ImportError:
    from validation import ValidationError, require_dict, require_hash, require_relative_path, require_text

if os.name == "nt":
    import msvcrt
else:
    import fcntl


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_THREAD_LOCKS: dict[str, threading.Lock] = {}
_THREAD_LOCKS_GUARD = threading.Lock()


def canonical_json(payload: Any) -> bytes:
    return (json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def require_id(value: Any, name: str) -> str:
    text = require_text(value, name)
    if not _ID.fullmatch(text) or text in {".", ".."}:
        raise ValidationError(f"{name} must be a safe identifier")
    return text


class RunStore:
    def __init__(self, project_root: str | Path, run_id: str):
        self.project_root = Path(project_root).resolve()
        self.run_id = require_id(run_id, "run_id")
        self.root = self.project_root / ".research" / "runs" / self.run_id
        self.checkpoint_path = self.root / "checkpoint.json"
        self.events_path = self.root / "events.jsonl"
        self.lock_path = self.root / ".lock"
        with _THREAD_LOCKS_GUARD:
            self._thread_lock = _THREAD_LOCKS.setdefault(str(self.lock_path), threading.Lock())

    def _path(self, relative: str) -> Path:
        safe = require_relative_path(relative, "artifact path")
        candidate = (self.root / safe).resolve()
        try:
            candidate.relative_to(self.root.resolve())
        except ValueError as exc:
            raise ValidationError("Artifact path escapes the run directory") from exc
        return candidate

    @contextmanager
    def locked(self) -> Iterator[None]:
        self.root.mkdir(parents=True, exist_ok=True)
        with self._thread_lock:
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

    def _checkpoint_hash(self, checkpoint: dict[str, Any]) -> str:
        return sha256_bytes(canonical_json(checkpoint))

    def _append_event(self, event: dict[str, Any]) -> None:
        with self.events_path.open("ab") as handle:
            handle.write((json.dumps(event, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())

    def _replace_checkpoint(self, checkpoint: dict[str, Any]) -> None:
        temporary = self.root / f"checkpoint-{uuid.uuid4().hex}.tmp"
        try:
            with temporary.open("wb") as handle:
                handle.write(canonical_json(checkpoint))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.checkpoint_path)
            self._fsync_directory(self.root)
        finally:
            if temporary.exists():
                temporary.unlink()

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        if os.name == "nt":
            return
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def initialize(self, checkpoint: dict[str, Any], event: dict[str, Any] | None = None) -> dict[str, Any]:
        with self.locked():
            if self.checkpoint_path.exists() or self.events_path.exists():
                raise ValidationError(f"Run already exists: {self.run_id}")
            initial = deepcopy(require_dict(checkpoint, "checkpoint"))
            if initial.get("revision") != 0:
                raise ValidationError("Initial checkpoint revision must be zero")
            self._append_event({
                "revision": 0,
                "type": "initialized",
                "payload": event or {},
                "checkpoint_sha256": self._checkpoint_hash(initial),
            })
            self._replace_checkpoint(initial)
            self._fsync_directory(self.root)
            return deepcopy(initial)

    def _read_checkpoint_unlocked(self) -> dict[str, Any]:
        try:
            checkpoint = require_dict(json.loads(self.checkpoint_path.read_text(encoding="utf-8")), "checkpoint")
        except FileNotFoundError as exc:
            raise ValidationError(f"Run does not exist: {self.run_id}") from exc
        except json.JSONDecodeError as exc:
            raise ValidationError("Authoritative checkpoint is malformed; restore it from a verified snapshot") from exc
        if not isinstance(checkpoint.get("revision"), int) or isinstance(checkpoint.get("revision"), bool) or checkpoint["revision"] < 0:
            raise ValidationError("Checkpoint revision must be a nonnegative integer")
        if checkpoint.get("run_id") != self.run_id:
            raise ValidationError("Checkpoint run_id mismatch")
        return checkpoint

    def read_checkpoint(self) -> dict[str, Any]:
        with self.locked():
            self._recover_unlocked()
            return deepcopy(self._read_checkpoint_unlocked())

    def mutate(
        self,
        expected_revision: int,
        event_type: str,
        payload: dict[str, Any],
        transition: Callable[[dict[str, Any]], Any],
        artifacts: list[tuple[str, bytes]] | None = None,
    ) -> tuple[dict[str, Any], Any]:
        if not isinstance(expected_revision, int) or isinstance(expected_revision, bool) or expected_revision < 0:
            raise ValidationError("expected_revision must be a nonnegative integer")
        with self.locked():
            self._recover_unlocked()
            current = self._read_checkpoint_unlocked()
            if current["revision"] != expected_revision:
                raise ValidationError(f"Stale expected_revision {expected_revision}; current revision is {current['revision']}")
            for relative, content in artifacts or []:
                self._write_immutable_unlocked(relative, content)
            candidate = deepcopy(current)
            result = transition(candidate)
            candidate["revision"] = current["revision"] + 1
            require_text(event_type, "event_type")
            event = {
                "revision": candidate["revision"],
                "type": event_type,
                "payload": deepcopy(payload),
                "checkpoint_sha256": self._checkpoint_hash(candidate),
            }
            self._append_event(event)
            self._replace_checkpoint(candidate)
            return deepcopy(candidate), result

    def _write_immutable_unlocked(self, relative: str, content: bytes) -> dict[str, str]:
        path = self._path(relative)
        if not relative.startswith(("attempts/", "integrated/", "final/")):
            raise ValidationError("Immutable artifacts must be under attempts, integrated, or final")
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            if not path.is_file() or sha256_file(path) != sha256_bytes(content):
                raise ValidationError(f"Immutable artifact already differs: {relative}")
        else:
            temporary = path.with_name(path.name + f".{uuid.uuid4().hex}.tmp")
            try:
                with temporary.open("xb") as handle:
                    handle.write(content)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, path)
                self._fsync_directory(path.parent)
            finally:
                if temporary.exists():
                    temporary.unlink()
        return {"path": PurePath(relative).as_posix(), "sha256": sha256_bytes(content)}

    def write_immutable(self, relative: str, content: bytes) -> dict[str, str]:
        with self.locked():
            return self._write_immutable_unlocked(relative, content)

    def read_artifact(self, reference: dict[str, Any]) -> bytes:
        require_dict(reference, "artifact reference")
        path = self._path(require_relative_path(reference.get("path"), "artifact.path"))
        require_hash(reference.get("sha256"), "artifact.sha256")
        content = path.read_bytes()
        if sha256_bytes(content) != reference["sha256"]:
            raise ValidationError(f"Artifact hash mismatch: {reference['path']}")
        return content

    def _quarantine_unlocked(self, label: str, content: bytes) -> dict[str, str]:
        require_text(label, "quarantine label")
        digest = sha256_bytes(content)
        safe_label = re.sub(r"[^A-Za-z0-9._-]+", "-", label).strip("-") or "delivery"
        relative = f"quarantine/{safe_label}-{digest[:16]}-{uuid.uuid4().hex}.json"
        path = self._path(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        return {"path": PurePath(relative).as_posix(), "sha256": digest}

    def quarantine(self, label: str, content: bytes) -> dict[str, str]:
        with self.locked():
            return self._quarantine_unlocked(label, content)

    def recover(self) -> dict[str, Any]:
        with self.locked():
            actions = self._recover_unlocked()
            return {
                "status": "recovered",
                "evidence_label": "deterministic",
                "run_id": self.run_id,
                "revision": self._read_checkpoint_unlocked()["revision"],
                "actions": actions,
            }

    def _referenced_paths(self, checkpoint: dict[str, Any]) -> set[str]:
        index = checkpoint.get("artifact_index", {})
        if not isinstance(index, dict):
            raise ValidationError("checkpoint.artifact_index must be an object")
        referenced = set()
        for artifact_id, reference in index.items():
            require_text(artifact_id, "artifact_id")
            require_dict(reference, f"artifact_index.{artifact_id}")
            relative = require_relative_path(reference.get("path"), "artifact path")
            require_hash(reference.get("sha256"), "artifact hash")
            path = self._path(relative)
            if not path.is_file() or sha256_file(path) != reference["sha256"]:
                raise ValidationError(f"Checkpoint artifact is missing or hash-mismatched: {relative}")
            referenced.add(PurePath(relative).as_posix())
        return referenced

    def _recover_unlocked(self) -> list[str]:
        checkpoint = self._read_checkpoint_unlocked()
        referenced = self._referenced_paths(checkpoint)
        actions = []
        valid_events = []
        event_bytes = bytearray()
        malformed_tail = False
        if self.events_path.exists():
            raw_lines = self.events_path.read_bytes().splitlines(keepends=True)
            for raw_line in raw_lines:
                if malformed_tail:
                    break
                try:
                    event = require_dict(json.loads(raw_line), "event")
                    revision = event.get("revision")
                    if not isinstance(revision, int) or isinstance(revision, bool) or not 0 <= revision <= checkpoint["revision"]:
                        raise ValidationError("Event is outside the authoritative revision")
                    if revision != len(valid_events):
                        raise ValidationError("Event revisions are not consecutive")
                    require_hash(event.get("checkpoint_sha256"), "event checkpoint hash")
                    valid_events.append(event)
                    event_bytes.extend(raw_line if raw_line.endswith(b"\n") else raw_line + b"\n")
                except (json.JSONDecodeError, UnicodeDecodeError, ValidationError):
                    malformed_tail = True
            if len(valid_events) != checkpoint["revision"] + 1:
                malformed_tail = True
            if valid_events and valid_events[-1]["checkpoint_sha256"] != self._checkpoint_hash(checkpoint):
                raise ValidationError("Latest trace event does not match the authoritative checkpoint")
            if malformed_tail or self.events_path.read_bytes() != bytes(event_bytes):
                original = self.events_path.read_bytes()
                self._quarantine_unlocked("unreferenced-trace-tail", original)
                temporary = self.root / f"events-{uuid.uuid4().hex}.tmp"
                with temporary.open("wb") as handle:
                    handle.write(event_bytes)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary, self.events_path)
                actions.append("truncated_unreferenced_trace_tail")
        else:
            raise ValidationError("Authoritative checkpoint trace is missing")

        protected = {"checkpoint.json", "events.jsonl", ".lock"}
        for directory in ("attempts", "integrated", "final"):
            base = self.root / directory
            if not base.exists():
                continue
            for path in sorted(base.rglob("*")):
                if not path.is_file():
                    continue
                relative = path.relative_to(self.root).as_posix()
                if relative not in referenced or path.name.endswith(".tmp"):
                    content = path.read_bytes()
                    self._quarantine_unlocked("unreferenced-artifact", content)
                    path.unlink()
                    actions.append(f"quarantined:{relative}")
        for path in sorted(self.root.glob("*.tmp")):
            if path.name not in protected:
                self._quarantine_unlocked("interrupted-temporary-file", path.read_bytes())
                path.unlink()
                actions.append(f"quarantined:{path.name}")
        return actions
