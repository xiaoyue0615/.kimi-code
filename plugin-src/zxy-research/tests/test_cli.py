from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from tests.support import CLI, WORKSPACE, load_json, make_spec, write_json


class FoundationCliTests(unittest.TestCase):
    def run_cli(self, *arguments):
        return subprocess.run(["python", str(CLI), *arguments], cwd=WORKSPACE, text=True, capture_output=True)

    def test_calculate_operation(self):
        expected = load_json("base-company/data/expected-calculations.json")["calculations"][1]
        with tempfile.TemporaryDirectory() as temporary:
            request = write_json(Path(temporary) / "request.json", {
                "schema_version": "zxy.calculation-request/v1",
                "calculation": make_spec(expected),
            })
            result = self.run_cli("calculate", "--request", str(request))
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["operation"], "calculate")
        self.assertEqual(payload["calculation"]["result"], "0.43")

    def test_recalculate_operation_reports_wrong_analyst_values(self):
        expected_items = load_json("base-company/data/expected-calculations.json")["calculations"]
        expected = {item["formula_id"]: item for item in expected_items}
        defective = load_json("defective-candidates/wrong-calculations.json")["calculations"]
        defective = {item["formula_id"]: item for item in defective}
        specifications = [make_spec(expected[name]) for name in ("growth", "gross_margin", "current_ratio")]
        analysts = []
        for specification in specifications:
            analyst = dict(specification)
            analyst["result"] = defective[specification["formula_id"]]["claimed_result"]
            analysts.append(analyst)
        with tempfile.TemporaryDirectory() as temporary:
            request = write_json(Path(temporary) / "request.json", {
                "schema_version": "zxy.recalculation-request/v1",
                "analyst_calculations": analysts,
                "specifications": specifications,
            })
            result = self.run_cli("recalculate", "--request", str(request))
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["status"], "findings")
        self.assertEqual(payload["mismatch_count"], 3)

    def test_expected_validation_rejection_is_json_exit_two(self):
        with tempfile.TemporaryDirectory() as temporary:
            request = write_json(Path(temporary) / "request.json", {"schema_version": "unknown"})
            result = self.run_cli("calculate", "--request", str(request))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)["status"], "rejected")


if __name__ == "__main__":
    unittest.main()
