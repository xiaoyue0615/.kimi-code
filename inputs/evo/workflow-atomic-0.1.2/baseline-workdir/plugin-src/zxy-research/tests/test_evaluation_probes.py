import unittest
from runtime.calculations import calculate
from runtime.validation import ValidationError
from tests.support import load_json, make_spec
from test_releases_evo import EvoHarness

class EvaluationProbes(unittest.TestCase):
    def test_missing_financial_input(self):
        expected = {x["formula_id"]: x for x in load_json("base-company/data/expected-calculations.json")["calculations"]}
        specification = make_spec(expected["free_cash_flow"])
        del specification["inputs"]["capital_expenditure"]
        specification["source_figures"] = [x for x in specification["source_figures"] if x["input_key"] != "capital_expenditure"]
        with self.assertRaises(ValidationError):
            calculate(specification)

class AtomicDiagnosisProbe(EvoHarness):
    def test_v2_atomic_diagnosis(self):
        signal = self.capture()
        signal_path = self.manager.root / "evidence" / signal["signal_id"] / "signal.json"
        diagnosis_path = self.workspace / "atomic-diagnosis.json"
        self.write_json(diagnosis_path, {
            "schema_version": "zxy.evo-diagnosis/v2", "signal_id": signal["signal_id"],
            "weakness_id": "atomic-candidate-governance", "analyst_identity": "evaluation-probe",
            "reusable_weakness": "Interrelated changes require atomic review.", "root_cause": "Only bounded v1 is supported.",
            "allowed_paths": ["kimi.plugin.json", "agents/research-lead.md", "commands/start.md", "runtime/workflow.py", "skills/start/SKILL.md", "agents/a.md", "agents/b.md"],
            "max_changed_files": 7, "max_changed_bytes": 10000, "development_case_ids": ["dev-citation"],
            "rationale": "Exercise the bounded rejection.", "candidate_mode": "atomic",
            "atomic_rationale": "Seven files form one coordinated change."
        })
        with self.assertRaisesRegex(ValidationError, "Invalid Evo diagnosis"):
            self.manager.diagnose(signal_path, diagnosis_path)
        print("bounded v1 rejection confirmed")
