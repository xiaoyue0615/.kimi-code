from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
import uuid

try:
    from .packaging import atomic_write_json, build_package, verify_package
    from .validation import ValidationError, require_dict
except ImportError:
    from packaging import atomic_write_json, build_package, verify_package
    from validation import ValidationError, require_dict


class ReleaseStore:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        self.releases = self.root / "releases"
        self.active_path = self.root / "active-release.json"

    def adopt(self, package_root: str | Path) -> dict[str, Any]:
        source = Path(package_root).resolve()
        descriptor = build_package(source)
        destination = self.releases / descriptor["package_id"]
        if destination.exists():
            existing = self._read_descriptor(destination)
            if existing != descriptor:
                raise ValidationError("Immutable release snapshot identity differs")
            verify_package(destination, existing)
        else:
            temporary = self.releases / f".pending-{uuid.uuid4().hex}"
            temporary.parent.mkdir(parents=True, exist_ok=True)
            try:
                for reference in descriptor["files"]:
                    relative = Path(reference["path"])
                    target = temporary / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    content = (source / relative).read_bytes()
                    with target.open("xb") as handle:
                        handle.write(content)
                        handle.flush()
                        os.fsync(handle.fileno())
                atomic_write_json(temporary / "release.json", descriptor)
                os.replace(temporary, destination)
            finally:
                if temporary.exists():
                    import shutil
                    shutil.rmtree(temporary)
        pointer = {
            "schema_version": "zxy.active-release/v1",
            "package_id": descriptor["package_id"],
            "snapshot_path": str(destination),
        }
        atomic_write_json(self.active_path, pointer)
        return {
            "package_root": str(destination),
            "release": descriptor,
            "active_release_path": str(self.active_path),
        }

    def _read_descriptor(self, snapshot: Path) -> dict[str, Any]:
        descriptor = require_dict(json.loads((snapshot / "release.json").read_text(encoding="utf-8")), "release descriptor")
        if descriptor.get("schema_version") != "zxy.package-release/v1":
            raise ValidationError("Unsupported release descriptor schema_version")
        return descriptor

    def active(self) -> dict[str, Any]:
        try:
            pointer = require_dict(json.loads(self.active_path.read_text(encoding="utf-8")), "active release")
        except FileNotFoundError as exc:
            raise ValidationError("No active release has been adopted") from exc
        if pointer.get("schema_version") != "zxy.active-release/v1":
            raise ValidationError("Unsupported active release schema_version")
        snapshot = Path(pointer.get("snapshot_path", "")).resolve()
        try:
            snapshot.relative_to(self.releases.resolve())
        except ValueError as exc:
            raise ValidationError("Active release snapshot escapes the release store") from exc
        descriptor = self._read_descriptor(snapshot)
        if descriptor["package_id"] != pointer.get("package_id") or snapshot.name != descriptor["package_id"]:
            raise ValidationError("Active release pointer identity mismatch")
        verify_package(snapshot, descriptor)
        return {
            "package_root": str(snapshot),
            "release": descriptor,
            "active_release_path": str(self.active_path),
        }
