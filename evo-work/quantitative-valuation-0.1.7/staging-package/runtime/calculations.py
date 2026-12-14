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
_VALUATION_FORMULAS = {
    "gordon_growth",
    "dcf",
    "dcf_equity_per_share",
    "comparable_company_pe",
    "comparable_company_ev_ebitda",
}
_DCF_FORMULAS = {"dcf", "dcf_equity_per_share"}
_COMPARABLE_FORMULAS = {"comparable_company_pe", "comparable_company_ev_ebitda"}
_SCENARIO_FORMULAS = {"dcf_equity_per_share"} | _COMPARABLE_FORMULAS
_BRIDGE_INPUTS = {"cash_and_investments", "total_debt", "other_claims", "diluted_shares"}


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


def _validate_figures(
    calculation,
    definitions: dict[str, str],
    period_inputs: dict[str, str],
    input_kinds: dict[str, str],
    required_figure_kinds: set[str] | None = None,
    figure_requirements: dict[str, dict[str, str]] | None = None,
) -> None:
    required_figure_kinds = required_figure_kinds or {"reported"}
    figures = calculation.source_figures
    by_input = {}
    scales = set()
    for figure in figures:
        if figure.input_key in by_input:
            raise ValidationError(f"Duplicate source figure for input {figure.input_key}")
        by_input[figure.input_key] = figure
        scales.add(figure.scale)
        expected = (figure_requirements or {}).get(figure.input_key)
        expected_unit = expected["unit"] if expected else calculation.unit
        expected_currency = expected["currency"] if expected else calculation.currency
        if figure.unit != expected_unit:
            raise ValidationError(f"Unit mismatch for {figure.input_key}")
        if figure.currency != expected_currency:
            raise ValidationError(f"Currency mismatch for {figure.input_key}")
        if expected and figure.scale != expected["scale"]:
            raise ValidationError(f"Scale mismatch for {figure.input_key}")
    if figure_requirements is None and len(scales) > 1:
        raise ValidationError("Source figure scales are inconsistent")
    for key in definitions:
        kind = input_kinds[key]
        figure = by_input.get(key)
        if kind in required_figure_kinds and figure is None:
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
    required = {"method_selection_rationale", "input_kinds"}
    optional = {"scenario", "assumption_rationales", "peer_selection_rationale"}
    if not required <= set(payload) or set(payload) - required - optional:
        raise ValidationError("Valuation requires method_selection_rationale and input_kinds")
    require_text(payload["method_selection_rationale"], "method_selection_rationale")
    if "scenario" in payload and payload["scenario"] not in {"Base", "Bull", "Bear"}:
        raise ValidationError("Valuation scenario must be Base, Bull, or Bear")
    if "assumption_rationales" in payload:
        rationales = require_dict(payload["assumption_rationales"], "assumption_rationales")
        for key, rationale in rationales.items():
            require_text(key, "assumption rationale input")
            require_text(rationale, f"assumption rationale for {key}")
    if "peer_selection_rationale" in payload:
        require_text(payload["peer_selection_rationale"], "peer_selection_rationale")
    return payload


def _validate_scenario_metadata(valuation: dict[str, Any], input_kinds: dict[str, str], formula_id: str) -> None:
    if formula_id not in _SCENARIO_FORMULAS:
        if set(valuation) - {"method_selection_rationale", "input_kinds"}:
            raise ValidationError("Scenario metadata is only valid for scenario valuation formulas")
        return
    if valuation.get("scenario") not in {"Base", "Bull", "Bear"}:
        raise ValidationError("Scenario valuation requires Base, Bull, or Bear")
    assumption_keys = {key for key, kind in input_kinds.items() if kind in {"assumption", "estimate"}}
    rationales = valuation.get("assumption_rationales")
    if not isinstance(rationales, dict) or set(rationales) != assumption_keys:
        raise ValidationError("Every assumption and estimate requires an input-specific rationale")
    if formula_id in _COMPARABLE_FORMULAS and "peer_selection_rationale" not in valuation:
        raise ValidationError("Comparable-company valuation requires peer_selection_rationale")


def _consecutive_inputs(inputs: dict[str, str], prefix: str, minimum: int, label: str) -> set[str]:
    supplied = {key for key in inputs if key.startswith(prefix)}
    expected = {f"{prefix}{index}" for index in range(1, len(supplied) + 1)}
    if len(supplied) < minimum or supplied != expected:
        raise ValidationError(f"{label} must be consecutive {prefix}1 through {prefix}n with at least {minimum} inputs")
    return supplied


def _figure_requirements(keys: set[str]) -> dict[str, dict[str, str]]:
    requirements = {}
    for key in keys:
        if key.startswith("fcf_") or key in _BRIDGE_INPUTS - {"diluted_shares"} or key == "subject_forward_ebitda":
            requirement = {"unit": "USD", "currency": "USD", "scale": "millions"}
        elif key == "subject_forward_eps":
            requirement = {"unit": "USD per share", "currency": "USD", "scale": "units"}
        elif key == "diluted_shares":
            requirement = {"unit": "shares", "currency": "none", "scale": "millions"}
        else:
            requirement = {"unit": "ratio", "currency": "none", "scale": "units"}
        requirements[key] = requirement
    return requirements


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


def _peer_median(inputs: dict[str, Decimal], prefix: str) -> Decimal:
    values = sorted(value for key, value in inputs.items() if key.startswith(prefix))
    if any(value <= 0 for value in values):
        raise ValidationError("Peer multiples must be positive")
    middle = len(values) // 2
    if len(values) % 2:
        return values[middle]
    return (values[middle - 1] + values[middle]) / Decimal(2)


def _equity_per_share(enterprise_value: Decimal, inputs: dict[str, Decimal]) -> Decimal:
    if inputs["diluted_shares"] <= 0:
        raise ValidationError("Diluted shares must be positive")
    equity_value = enterprise_value + inputs["cash_and_investments"] - inputs["total_debt"] - inputs["other_claims"]
    return _divide(equity_value, inputs["diluted_shares"], "diluted_shares")


def _comparable_pe(inputs: dict[str, Decimal]) -> Decimal:
    if inputs["subject_forward_eps"] <= 0:
        raise ValidationError("Subject forward EPS must be positive")
    return inputs["subject_forward_eps"] * _peer_median(inputs, "peer_forward_pe_")


def _comparable_ev_ebitda(inputs: dict[str, Decimal]) -> Decimal:
    if inputs["subject_forward_ebitda"] <= 0:
        raise ValidationError("Subject forward EBITDA must be positive")
    enterprise_value = inputs["subject_forward_ebitda"] * _peer_median(inputs, "peer_ev_ebitda_")
    return _equity_per_share(enterprise_value, inputs)


def _valuation_result(
    calculation,
    valuation: dict[str, Any],
    inputs: dict[str, Decimal],
) -> tuple[Decimal, list[dict[str, str]], dict[str, str]]:
    years = len([key for key in inputs if key.startswith("fcf_")]) if calculation.formula_id in _DCF_FORMULAS else 0
    details: dict[str, Decimal] = {}
    if calculation.formula_id == "gordon_growth":
        operation = _gordon
    elif calculation.formula_id == "dcf":
        operation = lambda values: _dcf(values, years)
    elif calculation.formula_id == "dcf_equity_per_share":
        operation = lambda values: _equity_per_share(_dcf(values, years), values)
        details["enterprise_value"] = _dcf(inputs, years)
    elif calculation.formula_id == "comparable_company_pe":
        operation = _comparable_pe
        details["peer_median"] = _peer_median(inputs, "peer_forward_pe_")
    else:
        operation = _comparable_ev_ebitda
        details["peer_median"] = _peer_median(inputs, "peer_ev_ebitda_")
        details["enterprise_value"] = inputs["subject_forward_ebitda"] * details["peer_median"]
    result = operation(inputs)
    sensitivity = []
    if calculation.formula_id in _DCF_FORMULAS | {"gordon_growth"}:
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
    else:
        subject_key = "subject_forward_eps" if calculation.formula_id == "comparable_company_pe" else "subject_forward_ebitda"
        peer_prefix = "peer_forward_pe_" if calculation.formula_id == "comparable_company_pe" else "peer_ev_ebitda_"
        for input_key, label in ((subject_key, "subject_metric"), (peer_prefix, "peer_multiple")):
            for direction, shock in (("minus", Decimal("-0.1")), ("plus", Decimal("0.1"))):
                changed = dict(inputs)
                factor = Decimal(1) + shock
                if input_key == subject_key:
                    changed[subject_key] *= factor
                else:
                    for key in changed:
                        if key.startswith(peer_prefix):
                            changed[key] *= factor
                sensitivity.append({
                    "case": f"{label}_{direction}_10pct",
                    "input": input_key,
                    "shock": str(shock),
                    "result": _present(operation(changed)),
                })
    return result, sensitivity, {key: _present(value) for key, value in details.items()}


def calculate(specification: Any, valuation: Any = None) -> dict[str, Any]:
    calculation = calculation_from_dict(specification, require_result=False)
    _verify_code(calculation.code_artifact, calculation.code_sha256)
    if calculation.rounding != ROUNDING:
        raise ValidationError(f"rounding must be: {ROUNDING}")
    valuation_payload = _validate_valuation(valuation) if valuation is not None else None
    figure_requirements = None
    required_figure_kinds = {"reported"}
    if calculation.formula_id in _VALUATION_FORMULAS:
        if calculation.formula_version != "v1":
            raise ValidationError("Unsupported valuation formula_version")
        if valuation_payload is None:
            raise ValidationError("Valuation method-selection rationale and input kinds are required")
        if calculation.formula_id == "gordon_growth":
            keys = {"next_period_free_cash_flow", "wacc", "terminal_growth"}
        elif calculation.formula_id in _DCF_FORMULAS:
            forecast_keys = _consecutive_inputs(calculation.inputs, "fcf_", 1, "DCF forecast inputs")
            keys = {"wacc", "terminal_growth"} | forecast_keys
            if calculation.formula_id == "dcf_equity_per_share":
                keys |= _BRIDGE_INPUTS
        elif calculation.formula_id == "comparable_company_pe":
            keys = {"subject_forward_eps"} | _consecutive_inputs(calculation.inputs, "peer_forward_pe_", 3, "Peer forward P/E inputs")
        else:
            keys = {"subject_forward_ebitda"} | _BRIDGE_INPUTS | _consecutive_inputs(calculation.inputs, "peer_ev_ebitda_", 3, "Peer EV/EBITDA inputs")
        definitions = {key: "forecast_free_cash_flow" for key in keys if key.startswith("fcf_")}
        definitions.update({
            "next_period_free_cash_flow": "next_period_free_cash_flow",
            "wacc": "wacc",
            "terminal_growth": "terminal_growth",
            "cash_and_investments": "cash_and_investments",
            "total_debt": "total_debt",
            "other_claims": "other_claims",
            "diluted_shares": "diluted_shares",
            "subject_forward_eps": "subject_forward_eps",
            "subject_forward_ebitda": "subject_forward_ebitda",
        })
        definitions.update({key: key for key in keys if key.startswith(("peer_forward_pe_", "peer_ev_ebitda_"))})
        definitions = {key: definitions[key] for key in keys}
        period_inputs = {key: "valuation" for key in keys}
        if calculation.formula_id in _SCENARIO_FORMULAS:
            figure_requirements = _figure_requirements(keys)
            required_figure_kinds = {"reported", "forecast"}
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
    if valuation_payload is not None:
        _validate_scenario_metadata(valuation_payload, input_kinds, calculation.formula_id)
    _validate_figures(
        calculation,
        definitions,
        period_inputs,
        input_kinds,
        required_figure_kinds=required_figure_kinds,
        figure_requirements=figure_requirements,
    )
    details = {}
    with localcontext() as context:
        context.prec = 50
        inputs = {key: Decimal(value) for key, value in calculation.inputs.items()}
        if calculation.formula_id in _VALUATION_FORMULAS:
            result, sensitivity, details = _valuation_result(calculation, valuation_payload, inputs)
        else:
            result = FORMULAS[calculation.formula_id].operation(inputs)
            sensitivity = []
    record = replace(calculation, result=_present(result))
    output = {"status": "calculated", "evidence_label": "deterministic", "calculation": asdict(record)}
    if valuation_payload is not None:
        valuation_output = {
            "method_selection_rationale": valuation_payload["method_selection_rationale"],
            "input_kinds": input_kinds,
            "sensitivity": sensitivity,
        }
        for key in ("scenario", "assumption_rationales", "peer_selection_rationale"):
            if key in valuation_payload:
                valuation_output[key] = valuation_payload[key]
        if details:
            valuation_output["derived"] = details
        output["valuation"] = valuation_output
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
