from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import unittest

from runtime.calculations import calculate, document_valuation_inapplicability, recalculate
from runtime.validation import ValidationError
from tests.support import (
    base_filing, dcf_specification, load_json, make_spec, valuation_metadata,
    valuation_specification,
)


class KnownAnswerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = load_json("base-company/data/expected-calculations.json")
        cls.expected = {item["calculation_id"]: item for item in cls.fixture["calculations"]}

    def test_known_answer_ratios_and_cash_flow(self):
        for expected in self.fixture["calculations"]:
            with self.subTest(calculation=expected["calculation_id"]):
                result = calculate(make_spec(expected))["calculation"]
                self.assertEqual(Decimal(result["result"]), Decimal(expected["result"]))
                self.assertEqual(result["inputs"], expected["inputs"])

    def test_repeating_decimal_rounds_only_at_final_presentation(self):
        result = calculate(make_spec(self.expected["current-ratio"]))["calculation"]
        self.assertEqual(result["result"], "2.166666666666666666666666667")
        self.assertEqual(result["inputs"]["current_assets"], "650")
        self.assertEqual(result["inputs"]["current_liabilities"], "300")

    def test_return_uses_average_balance(self):
        result = calculate(make_spec(self.expected["return-on-average-equity"]))["calculation"]
        self.assertEqual(Decimal(result["result"]), Decimal(210) / Decimal(825))

    def test_division_by_zero_and_invalid_growth_domain(self):
        current = make_spec(self.expected["current-ratio"])
        current["inputs"]["current_liabilities"] = "0"
        current["source_figures"][1]["value"] = "0"
        with self.assertRaisesRegex(ValidationError, "Division by zero"):
            calculate(current)
        growth = make_spec(self.expected["revenue-growth"])
        growth["inputs"]["prior"] = "0"
        growth["source_figures"][1]["value"] = "0"
        with self.assertRaisesRegex(ValidationError, "positive prior"):
            calculate(growth)

    def test_period_currency_unit_scale_and_definition_mismatch(self):
        cases = (("period", "FY2024"), ("currency", "EUR"), ("unit", "EUR"), ("scale", "units"), ("accounting_definition", "unsupported"))
        for field, value in cases:
            with self.subTest(field=field):
                specification = make_spec(self.expected["gross-margin"])
                specification["source_figures"][0][field] = value
                with self.assertRaises(ValidationError):
                    calculate(specification)

    def test_missing_source_identity_and_unsupported_formula(self):
        specification = make_spec(self.expected["gross-margin"])
        del specification["source_figures"][0]["sha256"]
        with self.assertRaisesRegex(ValidationError, "missing fields"):
            calculate(specification)
        specification = make_spec(self.expected["gross-margin"])
        specification["formula_version"] = "v99"
        with self.assertRaisesRegex(ValidationError, "Unsupported formula"):
            calculate(specification)
        specification = make_spec(self.expected["gross-margin"])
        specification["code_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValidationError, "executing calculations.py"):
            calculate(specification)
        specification = make_spec(self.expected["gross-margin"])
        specification["code_artifact"] = "runtime/other.py"
        with self.assertRaisesRegex(ValidationError, "must identify calculations.py"):
            calculate(specification)

    def test_free_cash_flow_rejects_positive_outflow_sign(self):
        specification = make_spec(self.expected["free-cash-flow"])
        specification["inputs"]["capital_expenditure"] = "60"
        specification["source_figures"][1]["value"] = "60"
        with self.assertRaisesRegex(ValidationError, "cash outflow"):
            calculate(specification)


class ValuationTests(unittest.TestCase):
    def test_gordon_known_answers_and_one_point_sensitivities(self):
        fixture, specification = valuation_specification()
        metadata = valuation_metadata(fixture)
        result = calculate(specification, metadata)
        self.assertEqual(result["calculation"]["result"], "2000")
        actual = {item["case"]: item["result"] for item in result["valuation"]["sensitivity"]}
        for expected in fixture["expected"]:
            with self.subTest(case=expected["case"]):
                if expected["case"] == "base":
                    self.assertEqual(Decimal(result["calculation"]["result"]), Decimal(expected["result"]))
                else:
                    self.assertEqual(Decimal(actual[expected["case"]]), Decimal(expected["result"]))

    def test_one_period_dcf_known_answer_and_sensitivity(self):
        specification, metadata = dcf_specification()
        result = calculate(specification, metadata)
        self.assertEqual(result["calculation"]["result"], "2000")
        self.assertEqual(len(result["valuation"]["sensitivity"]), 4)
        self.assertEqual(result["valuation"]["input_kinds"]["fcf_1"], "assumption")

    def test_invalid_dcf_domains(self):
        for wacc, growth in (("0.05", "0.05"), ("0.04", "0.05")):
            with self.subTest(wacc=wacc, growth=growth):
                specification, metadata = dcf_specification()
                specification["inputs"]["wacc"] = wacc
                specification["inputs"]["terminal_growth"] = growth
                with self.assertRaisesRegex(ValidationError, "WACC must exceed"):
                    calculate(specification, metadata)

    def test_method_rationale_and_honest_input_labels_are_required(self):
        fixture, specification = valuation_specification()
        metadata = valuation_metadata(fixture)
        metadata["method_selection_rationale"] = ""
        with self.assertRaisesRegex(ValidationError, "method_selection_rationale"):
            calculate(specification, metadata)
        metadata = valuation_metadata(fixture)
        metadata["input_kinds"]["wacc"] = "reported"
        with self.assertRaisesRegex(ValidationError, "Missing raw source"):
            calculate(specification, metadata)
        with self.assertRaisesRegex(ValidationError, "method-selection"):
            calculate(specification)
        specification["formula_version"] = "v99"
        with self.assertRaisesRegex(ValidationError, "valuation formula_version"):
            calculate(specification, valuation_metadata(fixture))

    def test_documented_inapplicability_has_no_numeric_result(self):
        result = document_valuation_inapplicability("No supportable market or discount-rate inputs", ["wacc", "terminal_growth"])
        self.assertEqual(result["status"], "skipped")
        self.assertIsNone(result["numeric_result"])


class CriticRecalculationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.expected = load_json("base-company/data/expected-calculations.json")["calculations"]
        cls.by_formula = {item["formula_id"]: item for item in cls.expected}

    def request(self):
        defective = load_json("defective-candidates/wrong-calculations.json")["calculations"]
        bad = {item["formula_id"]: item for item in defective}
        analysts = []
        specifications = []
        for formula in ("growth", "gross_margin", "current_ratio"):
            specification = make_spec(self.by_formula[formula])
            analyst = deepcopy(specification)
            analyst["result"] = bad[formula]["claimed_result"]
            analysts.append(analyst)
            specifications.append(specification)
        return {"schema_version": "zxy.recalculation-request/v1", "analyst_calculations": analysts, "specifications": specifications}

    def test_three_wrong_analyst_ratios_are_found_independently(self):
        result = recalculate(self.request())
        self.assertEqual(result["status"], "findings")
        self.assertEqual(result["recalculation_count"], 3)
        self.assertEqual(result["distinct_ratio_count"], 3)
        self.assertEqual(result["mismatch_count"], 3)
        for item in result["results"]:
            self.assertEqual(Decimal(item["independent_result"]), Decimal(self.by_formula[item["formula_id"]]["result"]))

    def test_clean_recalculation(self):
        request = self.request()
        for analyst in request["analyst_calculations"]:
            analyst["result"] = self.by_formula[analyst["formula_id"]]["result"]
        result = recalculate(request)
        self.assertEqual(result["status"], "clean")
        self.assertEqual(result["mismatch_count"], 0)

    def test_fewer_than_three_or_insufficiently_distinct_ratios_block(self):
        request = self.request()
        request["specifications"] = request["specifications"][:2]
        with self.assertRaisesRegex(ValidationError, "At least three"):
            recalculate(request)
        request = self.request()
        replacement = make_spec(self.by_formula["growth"])
        replacement["calculation_id"] = "current-ratio"
        request["specifications"][2] = replacement
        with self.assertRaisesRegex(ValidationError, "Formula mismatch"):
            recalculate(request)

    def test_three_instances_of_one_ratio_are_not_three_distinct_ratios(self):
        request = self.request()
        original = request["specifications"][0]
        for index in (1, 2):
            specification = deepcopy(original)
            specification["calculation_id"] = f"growth-duplicate-{index}"
            request["specifications"][index] = specification
            analyst = deepcopy(specification)
            analyst["result"] = "0.20"
            request["analyst_calculations"][index] = analyst
        with self.assertRaisesRegex(ValidationError, "three distinct"):
            recalculate(request)

    def test_missing_provenance_and_period_mismatch_block(self):
        request = self.request()
        request["specifications"][0]["source_figures"] = []
        with self.assertRaisesRegex(ValidationError, "Missing raw source"):
            recalculate(request)
        request = self.request()
        request["analyst_calculations"][0]["period"]["current"] = "FY2024"
        with self.assertRaisesRegex(ValidationError, "Period, unit, or currency mismatch"):
            recalculate(request)


if __name__ == "__main__":
    unittest.main()
