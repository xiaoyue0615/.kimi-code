from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sys

try:
    from .calculations import calculate as calculate_record
    from .calculations import recalculate as recalculate_record
    from .validation import ValidationError, require_dict
except ImportError:
    from calculations import calculate as calculate_record
    from calculations import recalculate as recalculate_record
    from validation import ValidationError, require_dict


def emit(payload: dict, stream=sys.stdout) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True), file=stream)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_relative_path(value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise ValidationError(f"Unsafe fixture path: {value}")
    return path


def verify_fixtures(args: argparse.Namespace) -> dict:
    manifest_path = Path(args.manifest).resolve()
    workspace = Path(args.workspace).resolve() if args.workspace else Path.cwd().resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != "zxy.fixture-manifest/v1":
        raise ValidationError("Unknown fixture manifest schema_version")
    fixtures = manifest.get("fixtures")
    if not isinstance(fixtures, list) or not fixtures:
        raise ValidationError("Fixture manifest must contain fixtures")
    results = []
    seen = set()
    for entry in fixtures:
        original_rel = safe_relative_path(entry["original_path"])
        copied_rel = safe_relative_path(entry["copied_path"])
        pair = (original_rel.as_posix(), copied_rel.as_posix())
        if pair in seen:
            raise ValidationError(f"Duplicate fixture pair: {pair}")
        seen.add(pair)
        original = workspace / original_rel
        copied = workspace / copied_rel
        result = {"original_path": pair[0], "copied_path": pair[1]}
        try:
            original_bytes = original.read_bytes()
            copied_bytes = copied.read_bytes()
            expected_length = entry["byte_length"]
            expected_hash = entry["sha256"]
            if entry.get("is_synthetic") is not True:
                raise ValidationError("Copied deterministic fixtures must be explicitly synthetic")
            if len(original_bytes) != expected_length or len(copied_bytes) != expected_length:
                raise ValidationError("Fixture byte length mismatch")
            if hashlib.sha256(original_bytes).hexdigest() != expected_hash:
                raise ValidationError("Original fixture SHA-256 mismatch")
            if hashlib.sha256(copied_bytes).hexdigest() != expected_hash:
                raise ValidationError("Copied fixture SHA-256 mismatch")
            if original_bytes != copied_bytes:
                raise ValidationError("Original and copied fixture bytes differ")
            result["status"] = "verified"
        except (OSError, KeyError, ValidationError) as exc:
            result["status"] = "failed"
            result["error"] = str(exc)
        results.append(result)
    failures = [result for result in results if result["status"] != "verified"]
    return {
        "operation": "verify-fixtures",
        "status": "failed" if failures else "verified",
        "evidence_label": "deterministic",
        "manifest": str(manifest_path),
        "fixture_count": len(results),
        "failure_count": len(failures),
        "results": results,
    }


def calculate_command(args: argparse.Namespace) -> dict:
    request = require_dict(json.loads(Path(args.request).read_text(encoding="utf-8")), "calculation request")
    if request.get("schema_version") != "zxy.calculation-request/v1" or set(request) - {"schema_version", "calculation", "valuation"} or "calculation" not in request:
        raise ValidationError("Invalid calculation request schema or fields")
    result = calculate_record(request["calculation"], request.get("valuation"))
    result["operation"] = "calculate"
    return result


def recalculate_command(args: argparse.Namespace) -> dict:
    request = json.loads(Path(args.request).read_text(encoding="utf-8"))
    result = recalculate_record(request)
    result["operation"] = "recalculate"
    return result


def host_probe(args: argparse.Namespace) -> dict:
    runtime_path = Path(__file__).resolve()
    plugin_root = runtime_path.parent.parent
    result = {
        "operation": "host-probe",
        "status": "success",
        "evidence_label": "live",
        "skill_dir_argument": str(Path(args.skill_dir).resolve()),
        "runtime_path": str(runtime_path),
        "plugin_root": str(plugin_root),
        "plugin_root_env": os.environ.get("KIMI_PLUGIN_ROOT"),
        "cwd": str(Path.cwd().resolve()),
        "artifact_path": str(Path(args.output).resolve()),
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, output)
    return result


def record_hook(args: argparse.Namespace) -> dict:
    destination = os.environ.get("ZXY_PROBE_LOG")
    if not destination:
        raise ValidationError("ZXY_PROBE_LOG is required")
    payload = json.load(sys.stdin)
    record = {
        "received_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "payload": payload,
    }
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    return {"status": "recorded"}


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="zxy-research")
    subparsers = result.add_subparsers(dest="operation", required=True)
    fixtures = subparsers.add_parser("verify-fixtures")
    fixtures.add_argument("--manifest", required=True)
    fixtures.add_argument("--workspace")
    fixtures.set_defaults(handler=verify_fixtures)
    calculate_parser = subparsers.add_parser("calculate")
    calculate_parser.add_argument("--request", required=True)
    calculate_parser.set_defaults(handler=calculate_command)
    recalculate_parser = subparsers.add_parser("recalculate")
    recalculate_parser.add_argument("--request", required=True)
    recalculate_parser.set_defaults(handler=recalculate_command)
    probe = subparsers.add_parser("host-probe")
    probe.add_argument("--skill-dir", required=True)
    probe.add_argument("--output", required=True)
    probe.set_defaults(handler=host_probe)
    hook = subparsers.add_parser("record-hook")
    hook.set_defaults(handler=record_hook)
    return result


def main() -> int:
    args = parser().parse_args()
    try:
        result = args.handler(args)
        failed = result.get("status") == "failed"
        emit(result, stream=sys.stderr if failed else sys.stdout)
        return 2 if failed else 0
    except (ValidationError, OSError, KeyError, json.JSONDecodeError) as exc:
        emit({"status": "rejected", "error": str(exc)}, stream=sys.stderr)
        return 2
    except Exception as exc:
        emit({"status": "error", "error": str(exc)}, stream=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
