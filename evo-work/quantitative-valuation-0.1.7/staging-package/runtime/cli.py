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
    from .controller import Controller
    from .dependencies import UpdateManager
    from .evo import EvoManager
    from .releases import ReleaseStore
    from .validation import ValidationError, require_dict
except ImportError:
    from calculations import calculate as calculate_record
    from calculations import recalculate as recalculate_record
    from controller import Controller
    from dependencies import UpdateManager
    from evo import EvoManager
    from releases import ReleaseStore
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


def controller_command(args: argparse.Namespace) -> dict:
    if args.operation == "init":
        return Controller.init(
            args.project_root, args.run_id, args.brief, args.config, args.input,
            args.package, args.package_id,
        )
    controller = Controller(args.project_root, args.run_id)
    if args.operation == "resume":
        if args.expected_revision is None:
            return controller.resume(args.package_root)
        return controller.resume_paused(args.expected_revision, args.package_root)
    if args.operation == "status":
        return controller.status()
    if args.operation == "next":
        return controller.next()
    if args.operation == "dispatch":
        return controller.dispatch(args.expected_revision)
    if args.operation == "submit":
        return controller.submit(args.expected_revision, args.report)
    if args.operation == "integrate":
        return controller.integrate(args.expected_revision, args.candidate, args.report)
    if args.operation == "complete-review":
        return controller.complete_review(args.expected_revision)
    if args.operation == "finalize":
        return controller.finalize(args.expected_revision, args.report)
    if args.operation == "enforce-deadline":
        return controller.enforce_deadline()
    if args.operation == "migrate":
        return controller.migrate(args.expected_revision, args.package_root, args.migration)
    if args.operation == "pause":
        return controller.pause(args.expected_revision)
    if args.operation == "cancel":
        return controller.cancel(args.expected_revision)
    if args.operation == "approve":
        return controller.approve(args.expected_revision, args.manifest, args.identity)
    if args.operation == "verify-package":
        return controller.verify_package(args.manifest)
    raise ValidationError(f"Unsupported Controller operation: {args.operation}")


def update_command(args: argparse.Namespace) -> dict:
    manager = UpdateManager(args.project_root)
    if args.operation == "activate-update":
        return manager.activate(args.update_case_id, args.updated_run_id, args.expected_revision)
    checkpoint = None
    if args.previous_outputs is None:
        if not args.original_run_id:
            raise ValidationError("update requires --previous-outputs or --original-run-id")
        checkpoint = Controller(args.project_root, args.original_run_id).store.read_checkpoint()
    return manager.create_or_resume(
        args.trigger,
        previous_outputs_path=args.previous_outputs,
        original_snapshot_path=args.original_snapshot,
        original_run_id=args.original_run_id,
        checkpoint=checkpoint,
    )


def release_command(args: argparse.Namespace) -> dict:
    store = ReleaseStore(args.release_root)
    if args.operation == "adopt-release":
        result = store.adopt(args.package_root)
    else:
        result = store.active()
    return {"operation": args.operation, "status": "verified", "evidence_label": "deterministic", **result}


def evo_command(args: argparse.Namespace) -> dict:
    manager = EvoManager(args.workspace_root, release_root=args.release_root)
    if args.operation == "evo-capture":
        result = manager.capture(args.evidence, args.observation)
    elif args.operation == "evo-diagnose":
        result = manager.diagnose(args.signal, args.diagnosis, args.evaluation_cases)
    elif args.operation == "evo-candidate":
        result = manager.create_candidate(
            args.signal, args.diagnosis, args.baseline_package, args.candidate_package, args.changes,
        )
    elif args.operation == "evo-evaluate":
        result = manager.evaluate(args.candidate, args.evaluation, args.evaluation_cases)
    elif args.operation == "evo-review":
        result = manager.record_review(args.evaluation, args.review)
    elif args.operation == "evo-decide":
        result = manager.decide(
            args.evaluation, args.review, args.candidate_package, args.decision,
            args.reason, args.expected_active_package,
        )
    elif args.operation == "evo-rollback":
        result = manager.rollback(args.rollback, args.reason, args.expected_active_package)
    else:
        raise ValidationError(f"Unsupported Evo operation: {args.operation}")
    return {"operation": args.operation, "record_status": "recorded", **result}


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

    def add_controller_parser(name: str) -> argparse.ArgumentParser:
        command = subparsers.add_parser(name)
        command.add_argument("--project-root", default=".")
        command.add_argument("--run-id", required=True)
        command.set_defaults(handler=controller_command)
        return command

    initialize = add_controller_parser("init")
    initialize.add_argument("--brief", required=True)
    initialize.add_argument("--config", required=True)
    initialize.add_argument("--input", required=True)
    initialize.add_argument("--package", required=True)
    initialize.add_argument("--package-id", required=True)
    resume_parser = add_controller_parser("resume")
    resume_parser.add_argument("--expected-revision", type=int)
    resume_parser.add_argument("--package-root")
    add_controller_parser("status")
    add_controller_parser("next")
    for name in ("dispatch", "pause", "cancel", "complete-review"):
        command = add_controller_parser(name)
        command.add_argument("--expected-revision", type=int, required=True)
    add_controller_parser("enforce-deadline")
    finalize_parser = add_controller_parser("finalize")
    finalize_parser.add_argument("--expected-revision", type=int, required=True)
    finalize_parser.add_argument("--report", required=True)
    submit_parser = add_controller_parser("submit")
    submit_parser.add_argument("--expected-revision", type=int, required=True)
    submit_parser.add_argument("--report", required=True)
    integrate_parser = add_controller_parser("integrate")
    integrate_parser.add_argument("--expected-revision", type=int, required=True)
    integrate_parser.add_argument("--candidate", required=True)
    integrate_parser.add_argument("--report", required=True)
    approve_parser = add_controller_parser("approve")
    approve_parser.add_argument("--expected-revision", type=int, required=True)
    approve_parser.add_argument("--manifest", required=True)
    approve_parser.add_argument("--identity", required=True)
    verify_parser = add_controller_parser("verify-package")
    verify_parser.add_argument("--manifest", required=True)
    migrate_parser = add_controller_parser("migrate")
    migrate_parser.add_argument("--expected-revision", type=int, required=True)
    migrate_parser.add_argument("--package-root", required=True)
    migrate_parser.add_argument("--migration", required=True)

    update_parser = subparsers.add_parser("update")
    update_parser.add_argument("--project-root", default=".")
    update_parser.add_argument("--trigger", required=True)
    update_parser.add_argument("--previous-outputs")
    update_parser.add_argument("--original-snapshot")
    update_parser.add_argument("--original-run-id")
    update_parser.set_defaults(handler=update_command)
    activate_update = subparsers.add_parser("activate-update")
    activate_update.add_argument("--project-root", default=".")
    activate_update.add_argument("--update-case-id", required=True)
    activate_update.add_argument("--updated-run-id", required=True)
    activate_update.add_argument("--expected-revision", type=int, required=True)
    activate_update.set_defaults(handler=update_command)
    for name in ("adopt-release", "active-release"):
        release_parser = subparsers.add_parser(name)
        release_parser.add_argument("--release-root", required=True)
        if name == "adopt-release":
            release_parser.add_argument("--package-root", required=True)
        release_parser.set_defaults(handler=release_command)

    def add_evo_parser(name: str) -> argparse.ArgumentParser:
        command = subparsers.add_parser(name)
        command.add_argument("--workspace-root", required=True)
        command.add_argument("--release-root")
        command.set_defaults(handler=evo_command)
        return command

    capture = add_evo_parser("evo-capture")
    capture.add_argument("--evidence", required=True)
    capture.add_argument("--observation")
    diagnose = add_evo_parser("evo-diagnose")
    diagnose.add_argument("--signal", required=True)
    diagnose.add_argument("--diagnosis", required=True)
    diagnose.add_argument("--evaluation-cases")
    candidate = add_evo_parser("evo-candidate")
    candidate.add_argument("--signal", required=True)
    candidate.add_argument("--diagnosis", required=True)
    candidate.add_argument("--baseline-package", required=True)
    candidate.add_argument("--candidate-package", required=True)
    candidate.add_argument("--changes", required=True)
    evaluate = add_evo_parser("evo-evaluate")
    evaluate.add_argument("--candidate", required=True)
    evaluate.add_argument("--evaluation", required=True)
    evaluate.add_argument("--evaluation-cases")
    review = add_evo_parser("evo-review")
    review.add_argument("--evaluation", required=True)
    review.add_argument("--review", required=True)
    decide = add_evo_parser("evo-decide")
    decide.add_argument("--evaluation", required=True)
    decide.add_argument("--review", required=True)
    decide.add_argument("--candidate-package", required=True)
    decide.add_argument("--decision", choices=("adopt", "retain"), required=True)
    decide.add_argument("--reason", required=True)
    decide.add_argument("--expected-active-package", required=True)
    rollback = add_evo_parser("evo-rollback")
    rollback.add_argument("--rollback", required=True)
    rollback.add_argument("--reason", required=True)
    rollback.add_argument("--expected-active-package", required=True)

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
