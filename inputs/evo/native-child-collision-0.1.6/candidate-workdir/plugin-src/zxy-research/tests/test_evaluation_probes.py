import unittest
from runtime.calculations import calculate
from runtime.validation import ValidationError
from tests.support import load_json, make_spec

class EvaluationProbes(unittest.TestCase):
    def test_missing_financial_input(self):
        expected = {x["formula_id"]: x for x in load_json("base-company/data/expected-calculations.json")["calculations"]}
        specification = make_spec(expected["free_cash_flow"])
        del specification["inputs"]["capital_expenditure"]
        specification["source_figures"] = [x for x in specification["source_figures"] if x["input_key"] != "capital_expenditure"]
        with self.assertRaises(ValidationError):
            calculate(specification)
