from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import unittest

import runtime.calculations as calculations
from runtime.calculations import ROUNDING, calculate
from runtime.validation import ValidationError

FIXTURE_PATH = Path(os.environ.get(
    "ZXY_QUANT_FIXTURE",
    "C:/Users/Lenovo/.kimi-code/inputs/evo/quantitative-valuation-0.1.7/fixtures/supported-valuation.json",
))
FIXTURE = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
CODE_SHA256 = hashlib.sha256(Path(calculations.__file__).read_bytes()).hexdigest()


def definition(key):
    if key.startswith("fcf_"):
        return "forecast_free_cash_flow"
    return key


def figure_requirement(key):
    if key.startswith("fcf_") or key in {"cash_and_investments", "total_debt", "other_claims", "subject_forward_ebitda"}:
        return {"unit": "USD", "currency": "USD", "scale": "millions"}
    if key == "subject_forward_eps":
        return {"unit": "USD per share", "currency": "USD", "scale": "units"}
    if key == "diluted_shares":
        return {"unit": "shares", "currency": "none", "scale": "millions"}
    return {"unit": "ratio", "currency": "none", "scale": "units"}


def specification(formula_id, inputs, input_kinds, scenario="Base"):
    figures = []
    for key, value in inputs.items():
        if input_kinds[key] not in {"reported", "forecast"}:
            continue
        source = FIXTURE["source"]
        figures.append({
            "schema_version": "zxy.source-figure/v1",
            "figure_id": f"{formula_id}-{scenario}-{key}",
            "input_key": key,
            "source_id": source["source_id"],
            "document_id": source["document_id"],
            "line_item": key,
            "period": "FY2027E",
            **figure_requirement(key),
            "accounting_definition": definition(key),
            "value": value,
            "locator": source["locator"],
            "sha256": source["sha256"],
            "is_synthetic": True,
            "limitations": source["limitations"],
        })
    calculation = {
        "schema_version": "zxy.calculation/v1",
        "calculation_id": f"synthetic-{formula_id}-{scenario.lower()}",
        "name": f"Synthetic {formula_id} {scenario}",
        "formula_id": formula_id,
        "formula_version": "v1",
        "source_figures": figures,
        "period": {"valuation": "FY2027E"},
        "unit": "USD per share",
        "currency": "USD",
        "inputs": dict(inputs),
        "rounding": ROUNDING,
        "code_artifact": "runtime/calculations.py",
        "code_sha256": CODE_SHA256,
    }
    valuation = {
        "method_selection_rationale": "Synthetic forward evidence supports the selected method and scenario.",
        "input_kinds": dict(input_kinds),
        "scenario": scenario,
        "assumption_rationales": {
            key: f"{scenario} synthetic rationale for {key}"
            for key, kind in input_kinds.items() if kind in {"assumption", "estimate"}
        },
    }
    if formula_id.startswith("comparable_company"):
        valuation["peer_selection_rationale"] = "Three wholly fictional peers with consistent forward definitions and valuation dates."
    return {"calculation": calculation, "valuation": valuation}


def dcf_request(scenario):
    inputs = FIXTURE["dcf_scenarios"][scenario]
    kinds = {key: "assumption" for key in inputs}
    kinds["fcf_1"] = "forecast"
    for key in ("cash_and_investments", "total_debt", "other_claims", "diluted_shares"):
        kinds[key] = "reported"
    return specification("dcf_equity_per_share", inputs, kinds, scenario)


def comparable_request(method):
    if method == "pe":
        inputs = FIXTURE["comparable_pe"]
        kinds = {key: "reported" for key in inputs}
        kinds["subject_forward_eps"] = "forecast"
        return specification("comparable_company_pe", inputs, kinds)
    inputs = FIXTURE["comparable_ev_ebitda"]
    kinds = {key: "reported" for key in inputs}
    kinds["subject_forward_ebitda"] = "forecast"
    return specification("comparable_company_ev_ebitda", inputs, kinds)


def execute(request):
    return calculate(request["calculation"], request["valuation"])


class QuantitativeValuationTests(unittest.TestCase):
    def test_base_bull_bear_dcf_equity_ranges_and_sensitivity(self):
        results = {}
        for scenario in ("Bear", "Base", "Bull"):
            with self.subTest(scenario=scenario):
                output = execute(dcf_request(scenario))
                self.assertEqual(output["valuation"]["scenario"], scenario)
                self.assertEqual(len(output["valuation"]["sensitivity"]), 4)
                results[scenario] = Decimal(output["calculation"]["result"])
                if scenario == "Base":
                    self.assertEqual(output["calculation"]["result"], FIXTURE["expected"]["base_dcf_equity_per_share"])
                    self.assertEqual(output["valuation"]["derived"]["enterprise_value"], FIXTURE["expected"]["base_dcf_enterprise_value"])
        self.assertLess(results["Bear"], results["Base"])
        self.assertGreater(results["Bull"], results["Base"])

    def test_comparable_company_pe_and_ev_ebitda(self):
        pe = execute(comparable_request("pe"))
        self.assertEqual(pe["calculation"]["result"], FIXTURE["expected"]["comparable_pe_equity_per_share"])
        self.assertEqual(pe["valuation"]["derived"]["peer_median"], FIXTURE["expected"]["peer_forward_pe_median"])
        self.assertEqual(len(pe["valuation"]["sensitivity"]), 4)
        ev = execute(comparable_request("ev_ebitda"))
        self.assertEqual(ev["calculation"]["result"], FIXTURE["expected"]["comparable_ev_ebitda_equity_per_share"])
        self.assertEqual(ev["valuation"]["derived"]["peer_median"], FIXTURE["expected"]["peer_ev_ebitda_median"])
        self.assertEqual(len(ev["valuation"]["sensitivity"]), 4)

    def test_forecast_provenance_and_assumption_rationales_required(self):
        request = dcf_request("Base")
        request["calculation"]["source_figures"] = [
            figure for figure in request["calculation"]["source_figures"] if figure["input_key"] != "fcf_1"
        ]
        with self.assertRaisesRegex(ValidationError, "Missing raw source figure for fcf_1"):
            execute(request)
        request = dcf_request("Base")
        del request["valuation"]["assumption_rationales"]["wacc"]
        with self.assertRaisesRegex(ValidationError, "input-specific rationale"):
            execute(request)

    def test_scenario_and_peer_rationale_required(self):
        request = dcf_request("Base")
        del request["valuation"]["scenario"]
        with self.assertRaisesRegex(ValidationError, "Base, Bull, or Bear"):
            execute(request)
        request = comparable_request("pe")
        del request["valuation"]["peer_selection_rationale"]
        with self.assertRaisesRegex(ValidationError, "peer_selection_rationale"):
            execute(request)

    def test_invalid_domains_and_mixed_unit_provenance_are_rejected(self):
        request = dcf_request("Base")
        request["calculation"]["inputs"]["wacc"] = request["calculation"]["inputs"]["terminal_growth"]
        with self.assertRaisesRegex(ValidationError, "WACC must exceed"):
            execute(request)
        request = dcf_request("Base")
        request["calculation"]["inputs"]["diluted_shares"] = "0"
        request["calculation"]["source_figures"][-1]["value"] = "0"
        with self.assertRaisesRegex(ValidationError, "Diluted shares must be positive"):
            execute(request)
        request = comparable_request("pe")
        request["calculation"]["inputs"]["peer_forward_pe_1"] = "0"
        request["calculation"]["source_figures"][1]["value"] = "0"
        with self.assertRaisesRegex(ValidationError, "Peer multiples must be positive"):
            execute(request)
        request = dcf_request("Base")
        share_figure = next(figure for figure in request["calculation"]["source_figures"] if figure["input_key"] == "diluted_shares")
        share_figure["unit"] = "USD"
        with self.assertRaisesRegex(ValidationError, "Unit mismatch for diluted_shares"):
            execute(request)


if __name__ == "__main__":
    unittest.main()
