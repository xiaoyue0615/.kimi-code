from __future__ import annotations

import hashlib
import json
from pathlib import Path

from runtime.calculations import FORMULAS, ROUNDING


PLUGIN_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = PLUGIN_ROOT.parents[1]
RESOURCES = PLUGIN_ROOT / "tests" / "resources" / "synthetic"
CLI = PLUGIN_ROOT / "runtime" / "cli.py"
CODE_SHA256 = hashlib.sha256((PLUGIN_ROOT / "runtime" / "calculations.py").read_bytes()).hexdigest()


def load_json(relative: str):
    return json.loads((RESOURCES / relative).read_text(encoding="utf-8"))


def base_filing():
    return load_json("base-company/sources/fictional-filing.json")


def make_spec(expected, filing=None):
    filing = filing or base_filing()
    formula = FORMULAS[expected["formula_id"]]
    inputs = dict(expected["inputs"])
    period = {"current": "FY2025"}
    if "prior" in formula.period_inputs.values():
        period["prior"] = "FY2024"
    figures = []
    for key, value in inputs.items():
        period_key = formula.period_inputs[key]
        figures.append({
            "schema_version": "zxy.source-figure/v1",
            "figure_id": f"{expected['calculation_id']}-{key}",
            "input_key": key,
            "source_id": "synthetic-alder-fy2025-filing",
            "document_id": filing["document_id"],
            "line_item": key,
            "period": period[period_key],
            "unit": "USD",
            "currency": "USD",
            "scale": "millions",
            "accounting_definition": formula.definitions[key],
            "value": value,
            "locator": f"Fictional {period[period_key]} statement row {key}",
            "sha256": hashlib.sha256((RESOURCES / "base-company/sources/fictional-filing.json").read_bytes()).hexdigest(),
            "is_synthetic": True,
            "limitations": "Wholly fictional deterministic test input",
        })
    return {
        "schema_version": "zxy.calculation/v1",
        "calculation_id": expected["calculation_id"],
        "name": expected["calculation_id"].replace("-", " "),
        "formula_id": expected["formula_id"],
        "formula_version": expected["formula_version"],
        "source_figures": figures,
        "period": period,
        "unit": "USD",
        "currency": "USD",
        "inputs": inputs,
        "rounding": ROUNDING,
        "code_artifact": "runtime/calculations.py",
        "code_sha256": CODE_SHA256,
    }


def valuation_specification():
    fixture = load_json("base-company/data/valuation-known-answer.json")
    return fixture, {
        "schema_version": "zxy.calculation/v1",
        "calculation_id": "synthetic-gordon-value",
        "name": "Synthetic Gordon growth known answer",
        "formula_id": "gordon_growth",
        "formula_version": "v1",
        "source_figures": [],
        "period": {"valuation": "FY2025"},
        "unit": "USD",
        "currency": "USD",
        "inputs": {item["name"]: item["value"] for item in fixture["inputs"]},
        "rounding": ROUNDING,
        "code_artifact": "runtime/calculations.py",
        "code_sha256": CODE_SHA256,
    }


def valuation_metadata(fixture):
    return {
        "method_selection_rationale": fixture["selection_rationale"],
        "input_kinds": {item["name"]: item["kind"] for item in fixture["inputs"]},
    }


def dcf_specification():
    fixture, specification = valuation_specification()
    specification["formula_id"] = "dcf"
    specification["calculation_id"] = "synthetic-one-year-dcf"
    specification["inputs"] = {
        "fcf_1": specification["inputs"]["next_period_free_cash_flow"],
        "wacc": specification["inputs"]["wacc"],
        "terminal_growth": specification["inputs"]["terminal_growth"],
    }
    metadata = valuation_metadata(fixture)
    metadata["input_kinds"] = {"fcf_1": "assumption", "wacc": "assumption", "terminal_growth": "assumption"}
    return specification, metadata


def write_json(path: Path, payload) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path
