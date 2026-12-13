from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from decimal import Decimal, localcontext
import hashlib
from pathlib import Path
from typing import Callable, Any

try:
    from .validation import ValidationError, calculation_from_dict, require_decimal, require_dict, require_text
except ImportError:
    from validation import ValidationError, calculation_from_dict, require_decimal, require_dict, require_text


ROUNDING = "50-digit Decimal calculation; 28-significant-digit final presentation"
_INPUT_KINDS = {"reported", "assumption", "forecast", "estimate"}


@dataclass(frozen=True)
class Formula:
    formula_id: str
    version: str
    definitions: dict[str, str]
    period_inputs: dict[str, str]
    operation: Callable[[dict[str, Decimal]], Decimal]
    ratio: bool = True


def _divide(numerator: Decimal, denominator: Decimal, name: str) -> Decimal:
    if denominator == 0:
        raise ValidationError(f"Division by zero: {name}")
    return numerator / denominator


def _growth(inputs: dict[str, Decimal]) -> Decimal:
    if inputs["prior"] <= 0:
        raise ValidationError("Growth requires a positive prior-period value")
    return _divide(inputs["current"] - inputs["prior"], inputs["prior"], "prior")


def _free_cash_flow(inputs: dict[str, Decimal]) -> Decimal:
    if inputs["capital_expenditure"] > 0:
        raise ValidationError("Capital expenditure must be represented as a cash outflow <= 0")
    return inputs["operating_cash_flow"] + inputs["capital_expenditure"]


def _average_return(inputs: dict[str, Decimal]) -> Decimal:
    average = (inputs["opening_equity"] + inputs["closing_equity"]) / Decimal(2)
    return _divide(inputs["net_income"], average, "average equity")


def _formula(operation: Callable[[dict[str, Decimal]], Decimal]) -> Callable[[dict[str, Decimal]], Decimal]:
    return lambda inputs: _divide(operation(inputs), inputs["revenue"], "revenue")


FORMULAS = {
    "growth": Formula("growth", "v1", {"current": "current_value", "prior": "prior_value"}, {"current": "current", "prior": "prior"}, _growth),
    "gross_margin": Formula("gross_margin", "v1", {"revenue": "net_sales", "cost_of_sales": "cost_of_sales"}, {"revenue": "current", "cost_of_sales": "current"}, _formula(lambda inputs: inputs["revenue"] - inputs["cost_of_sales"])),
    "operating_margin": Formula("operating_margin", "v1", {"operating_income": "operating_income", "revenue": "net_sales"}, {"operating_income": "current", "revenue": "current"}, _formula(lambda inputs: inputs["operating_income"])),
    "net_margin": Formula("net_margin", "v1", {"net_income": "net_income", "revenue": "net_sales"}, {"net_income": "current", "revenue": "current"}, _formula(lambda inputs: inputs["net_income"])),
    "return_on_average_capital": Formula("return_on_average_capital", "v1", {"net_income": "net_income", "opening_equity": "opening_equity", "closing_equity": "closing_equity"}, {"net_income": "current", "opening_equity": "prior", "closing_equity": "current"}, _average_return),
    "current_ratio": Formula("current_ratio", "v1", {"current_assets": "current_assets", "current_liabilities": "current_liabilities"}, {"current_assets": "current", "current_liabilities": "current"}, lambda inputs: _divide(inputs["current_assets"], inputs["current_liabilities"], "current_liabilities")),
    "debt_to_equity": Formula("debt_to_equity", "v1", {"total_debt": "total_debt", "total_equity": "total_equity"}, {"total_debt": "current", "total_equity": "current"}, lambda inputs: _divide(inputs["total_debt"], inputs["total_equity"], "total_equity")),
    "debt_to_assets": Formula("debt_to_assets", "v1", {"total_debt": "total_debt", "total_assets": "total_assets"}, {"total_debt": "current", "total_assets": "current"}, lambda inputs: _divide(inputs["total_debt"], inputs["total_assets"], "total_assets")),
    "cash_flow_conversion": Formula("cash_flow_conversion", "v1", {"operating_cash_flow": "operating_cash_flow", "net_income": "net_income"}, {"operating_cash_flow": "current", "net_income": "current"}, lambda inputs: _divide(inputs["operating_cash_flow"], inputs["net_income"], "net_income")),
    "free_cash_flow": Formula("free_cash_flow", "v1", {"operating_cash_flow": "operating_cash_flow", "capital_expenditure": "capital_expenditure_cash_outflow"}, {"operating_cash_flow": "current", "capital_expenditure": "current"}, _free_cash_flow, ratio=False),
}
_VALUATION_FORMULAS = {"gordon_growth", "dcf"}


def _present(value: Decimal) -> str:
    with localcontext() as context:
        context.prec = 28
        text = format(+value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _verify_code(code_artifact: str, code_sha256: str) -> None:
    if Path(code_artifact).name != "calculations.py":
        raise ValidationError("code_artifact must identify calculations.py")
    actual = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if code_sha256 != actual:
        raise ValidationError("code_sha256 does not match the executing calculations.py")


def _validate_figures(calculation, definitions: dict[str, str], period_inputs: dict[str, str], input_kinds: dict[str, str]) -> None:
    figures = calculation.source_figures
    by_input = {}
    scales = set()
    for figure in figures:
        if figure.input_key in by_input:
            raise ValidationError(f"Duplicate source figure for input {figure.input_key}")
        by_input[figure.input_key] = figure
        scales.add(figure.scale)
        if figure.unit != calculation.unit:
            raise ValidationError(f"Unit mismatch for {figure.input_key}")
        if figure.currency != calculation.currency:
            raise ValidationError(f"Currency mismatch for {figure.input_key}")
    if len(scales) > 1:
        raise ValidationError("Source figure scales are inconsistent")
    for key in definitions:
        kind = input_kinds[key]
        figure = by_input.get(key)
        if kind == "reported" and figure is None:
            raise ValidationError(f"Missing raw source figure for {key}")
        if figure is None:
            continue
        if key not in definitions:
            raise ValidationError(f"Unsupported source input {key}")
        if figure.accounting_definition != definitions[key]:
            raise ValidationError(f"Accounting definition mismatch for {key}")
        expected_period = calculation.period.get(period_inputs[key])
        if expected_period is None or figure.period != expected_period:
            raise ValidationError(f"Period mismatch for {key}")
        if require_decimal(figure.value, f"{key} source value") != Decimal(calculation.inputs[key]):
            raise ValidationError(f"Input and raw source value differ for {key}")
    for key in by_input:
        if key not in definitions:
            raise ValidationError(f"Unexpected source figure for {key}")


def _input_kinds(calculation, valuation: dict[str, Any] | None, keys: set[str]) -> dict[str, str]:
    if valuation is None:
        return {key: "reported" for key in keys}
    supplied = valuation.get("input_kinds")
    if not isinstance(supplied, dict) or set(supplied) != keys:
        raise ValidationError("Valuation input_kinds must identify every input exactly")
    for key, kind in supplied.items():
        if kind not in _INPUT_KINDS:
            raise ValidationError(f"Unsupported valuation input kind for {key}")
    return supplied


def _validate_valuation(valuation: Any) -> dict[str, Any]:
    payload = require_dict(valuation, "valuation")
    if set(payload) != {"method_selection_rationale", "input_kinds"}:
        raise ValidationError("Valuation requires method_selection_rationale and input_kinds")
    require_text(payload["method_selection_rationale"], "method_selection_rationale")
    return payload


def _gordon(inputs: dict[str, Decimal]) -> Decimal:
    spread = inputs["wacc"] - inputs["terminal_growth"]
    if spread <= 0:
        raise ValidationError("WACC must exceed terminal growth")
    return _divide(inputs["next_period_free_cash_flow"], spread, "WACC minus terminal growth")


def _dcf(inputs: dict[str, Decimal], years: int) -> Decimal:
    spread = inputs["wacc"] - inputs["terminal_growth"]
    if spread <= 0:
        raise ValidationError("WACC must exceed terminal growth")
    value = Decimal(0)
    for year in range(1, years + 1):
        value += _divide(inputs[f"fcf_{year}"], (Decimal(1) + inputs["wacc"]) ** year, f"discount factor year {year}")
    terminal = _divide(inputs[f"fcf_{years}"] * (Decimal(1) + inputs["terminal_growth"]), spread, "terminal spread")
    return value + _divide(terminal, (Decimal(1) + inputs["wacc"]) ** years, "terminal discount factor")


def _valuation_result(calculation, valuation: dict[str, Any], inputs: dict[str, Decimal]) -> tuple[Decimal, list[dict[str, str]]]:
    years = len([key for key in inputs if key.startswith("fcf_")]) if calculation.formula_id == "dcf" else 0
    operation = _gordon if calculation.formula_id == "gordon_growth" else lambda values: _dcf(values, years)
    result = operation(inputs)
    sensitivity = []
    for input_key, label in (("wacc", "wacc"), ("terminal_growth", "growth")):
        for direction, shock in (("minus", Decimal("-0.01")), ("plus", Decimal("0.01"))):
            changed = dict(inputs)
            changed[input_key] += shock
            sensitivity.append({
                "case": f"{label}_{direction}_1pp",
                "input": input_key,
                "shock": str(shock),
                "wacc": _present(changed["wacc"]),
                "terminal_growth": _present(changed["terminal_growth"]),
                "result": _present(operation(changed)),
            })
    return result, sensitivity


def calculate(specification: Any, valuation: Any = None) -> dict[str, Any]:
    calculation = calculation_from_dict(specification, require_result=False)
    _verify_code(calculation.code_artifact, calculation.code_sha256)
    if calculation.rounding != ROUNDING:
        raise ValidationError(f"rounding must be: {ROUNDING}")
    valuation_payload = _validate_valuation(valuation) if valuation is not None else None
    if calculation.formula_id in _VALUATION_FORMULAS:
        if calculation.formula_version != "v1":
            raise ValidationError("Unsupported valuation formula_version")
        if valuation_payload is None:
            raise ValidationError("Valuation method-selection rationale and input kinds are required")
        if calculation.formula_id == "gordon_growth":
            keys = {"next_period_free_cash_flow", "wacc", "terminal_growth"}
        else:
            forecast_keys = {key for key in calculation.inputs if key.startswith("fcf_")}
            expected_forecasts = {f"fcf_{index}" for index in range(1, len(forecast_keys) + 1)}
            if not forecast_keys or forecast_keys != expected_forecasts:
                raise ValidationError("DCF forecast inputs must be consecutive fcf_1 through fcf_n")
            keys = {"wacc", "terminal_growth"} | expected_forecasts
        definitions = {key: "forecast_free_cash_flow" for key in keys if key.startswith("fcf_")}
        definitions.update({"next_period_free_cash_flow": "next_period_free_cash_flow", "wacc": "wacc", "terminal_growth": "terminal_growth"})
        definitions = {key: definitions[key] for key in keys}
        period_inputs = {key: "valuation" for key in keys}
    else:
        if valuation_payload is not None:
            raise ValidationError("valuation metadata is only valid for valuation formulas")
        formula = FORMULAS.get(calculation.formula_id)
        if formula is None or calculation.formula_version != formula.version:
            raise ValidationError("Unsupported formula_id or formula_version")
        keys = set(formula.definitions)
        definitions = formula.definitions
        period_inputs = formula.period_inputs
    if set(calculation.inputs) != keys:
        raise ValidationError(f"Inputs must be exactly: {', '.join(sorted(keys))}")
    if set(calculation.period) != set(period_inputs.values()):
        raise ValidationError(f"Period must contain exactly: {', '.join(sorted(set(period_inputs.values())))}")
    input_kinds = _input_kinds(calculation, valuation_payload, keys)
    _validate_figures(calculation, definitions, period_inputs, input_kinds)
    with localcontext() as context:
        context.prec = 50
        inputs = {key: Decimal(value) for key, value in calculation.inputs.items()}
        if calculation.formula_id in _VALUATION_FORMULAS:
            result, sensitivity = _valuation_result(calculation, valuation_payload, inputs)
        else:
            result = FORMULAS[calculation.formula_id].operation(inputs)
            sensitivity = []
    record = replace(calculation, result=_present(result))
    output = {"status": "calculated", "evidence_label": "deterministic", "calculation": asdict(record)}
    if valuation_payload is not None:
        output["valuation"] = {
            "method_selection_rationale": valuation_payload["method_selection_rationale"],
            "input_kinds": input_kinds,
            "sensitivity": sensitivity,
        }
    return output


def recalculate(request: Any) -> dict[str, Any]:
    payload = require_dict(request, "recalculation request")
    if payload.get("schema_version") != "zxy.recalculation-request/v1" or set(payload) != {"schema_version", "analyst_calculations", "specifications"}:
        raise ValidationError("Invalid recalculation request schema or fields")
    analyst_list = payload["analyst_calculations"]
    specifications = payload["specifications"]
    if not isinstance(analyst_list, list) or not isinstance(specifications, list):
        raise ValidationError("analyst_calculations and specifications must be lists")
    if len(specifications) < 3:
        raise ValidationError("At least three independent ratio specifications are required")
    analysts = {}
    for item in analyst_list:
        analyst = calculation_from_dict(item)
        if analyst.calculation_id in analysts:
            raise ValidationError("Duplicate analyst calculation_id")
        analysts[analyst.calculation_id] = analyst
    results = []
    formula_ids = set()
    calculation_ids = set()
    for specification in specifications:
        calculation = calculation_from_dict(specification, require_result=False)
        formula = FORMULAS.get(calculation.formula_id)
        if formula is None or not formula.ratio:
            raise ValidationError("Critic specifications must be supported ratios")
        if calculation.calculation_id in calculation_ids:
            raise ValidationError("Critic calculation IDs must be distinct")
        calculation_ids.add(calculation.calculation_id)
        formula_ids.add(calculation.formula_id)
        analyst = analysts.get(calculation.calculation_id)
        if analyst is None:
            raise ValidationError(f"Missing analyst calculation {calculation.calculation_id}")
        if analyst.formula_id != calculation.formula_id or analyst.formula_version != calculation.formula_version:
            raise ValidationError(f"Formula mismatch for {calculation.calculation_id}")
        if analyst.period != calculation.period or analyst.unit != calculation.unit or analyst.currency != calculation.currency:
            raise ValidationError(f"Period, unit, or currency mismatch for {calculation.calculation_id}")
        calculated = calculate(specification)["calculation"]
        matches = Decimal(calculated["result"]) == Decimal(analyst.result)
        results.append({
            "calculation_id": calculation.calculation_id,
            "formula_id": calculation.formula_id,
            "period": calculation.period,
            "unit": calculation.unit,
            "currency": calculation.currency,
            "source_figure_ids": [figure.figure_id for figure in calculation.source_figures],
            "independent_result": calculated["result"],
            "analyst_result": analyst.result,
            "matches": matches,
        })
    if len(formula_ids) < 3:
        raise ValidationError("At least three distinct relevant ratios are required")
    mismatches = [result for result in results if not result["matches"]]
    return {
        "status": "findings" if mismatches else "clean",
        "evidence_label": "deterministic",
        "recalculation_count": len(results),
        "distinct_ratio_count": len(formula_ids),
        "mismatch_count": len(mismatches),
        "results": results,
    }


def document_valuation_inapplicability(reason: Any, missing_inputs: Any) -> dict[str, Any]:
    require_text(reason, "reason")
    if not isinstance(missing_inputs, list) or not all(isinstance(item, str) and item for item in missing_inputs):
        raise ValidationError("missing_inputs must be a list of non-empty strings")
    return {
        "schema_version": "zxy.valuation-inapplicability/v1",
        "status": "skipped",
        "reason": reason,
        "missing_inputs": missing_inputs,
        "numeric_result": None,
    }
