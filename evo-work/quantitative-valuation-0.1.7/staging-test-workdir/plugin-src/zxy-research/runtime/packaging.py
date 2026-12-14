from __future__ import annotations

import json
import os
from pathlib import Path, PurePath
from typing import Any
import uuid

try:
    from .storage import canonical_json, sha256_bytes, sha256_file
    from .validation import ValidationError, require_dict, require_text
except ImportError:
    from storage import canonical_json, sha256_bytes, sha256_file
    from validation import ValidationError, require_dict, require_text


PACKAGE_DIRECTORIES = ("agents", "commands", "runtime", "skills")


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("xb") as handle:
            handle.write(canonical_json(payload))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def package_files(root: str | Path) -> list[dict[str, Any]]:
    package_root = Path(root).resolve()
    manifest_path = package_root / "kimi.plugin.json"
    manifest = require_dict(json.loads(manifest_path.read_text(encoding="utf-8")), "plugin manifest")
    require_text(manifest.get("name"), "manifest.name")
    require_text(manifest.get("version"), "manifest.version")
    paths = [manifest_path]
    for directory in PACKAGE_DIRECTORIES:
        base = package_root / directory
        if not base.is_dir():
            raise ValidationError(f"Package directory is missing: {directory}")
        paths.extend(
            path for path in base.rglob("*")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix not in {".pyc", ".pyo"}
        )
    files = []
    seen = set()
    for path in paths:
        relative = PurePath(path.relative_to(package_root).as_posix())
        if relative.as_posix() in seen:
            raise ValidationError(f"Duplicate package path: {relative.as_posix()}")
        seen.add(relative.as_posix())
        files.append({
            "path": relative.as_posix(),
            "byte_length": path.stat().st_size,
            "sha256": sha256_file(path),
        })
    files.sort(key=lambda item: item["path"])
    return files


def build_package(root: str | Path) -> dict[str, Any]:
    package_root = Path(root).resolve()
    manifest = json.loads((package_root / "kimi.plugin.json").read_text(encoding="utf-8"))
    files = package_files(package_root)
    content_digest = sha256_bytes(canonical_json(files))
    return {
        "schema_version": "zxy.package-release/v1",
        "package_id": f"{manifest['version']}+{content_digest}",
        "version": manifest["version"],
        "content_digest": content_digest,
        "files": files,
    }


def verify_package(root: str | Path, descriptor: dict[str, Any]) -> dict[str, Any]:
    expected = require_dict(descriptor, "package release")
    if expected.get("schema_version") != "zxy.package-release/v1":
        raise ValidationError("Unsupported package release schema_version")
    actual = build_package(root)
    if actual != expected:
        raise ValidationError("Available package files do not match the bound release manifest")
    return actual


def active_pointer_for(package_root: Path) -> str | None:
    if package_root.parent.name != "releases":
        return None
    evolution_root = package_root.parent.parent
    pointer = evolution_root / "active-release.json"
    return str(pointer) if pointer.is_file() else None


def bind_release(
    project_root: str | Path,
    package_root: str | Path,
    descriptor: dict[str, Any],
) -> dict[str, Any]:
    root = Path(package_root).resolve()
    bound = {
        "schema_version": "zxy.bound-release/v1",
        "package_root": str(root),
        "active_release_path": active_pointer_for(root),
        "release": descriptor,
    }
    atomic_write_json(Path(project_root).resolve() / ".research" / "release.json", bound)
    return bound


def load_release(path: str | Path) -> dict[str, Any]:
    descriptor = require_dict(json.loads(Path(path).read_text(encoding="utf-8")), "package release")
    if descriptor.get("schema_version") != "zxy.package-release/v1":
        raise ValidationError("Unsupported package release schema_version")
    return descriptor
