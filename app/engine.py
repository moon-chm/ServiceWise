"""Decision orchestration: D0 cost -> D5 escalation -> D4 warranty -> D3 travel -> D1/D2,
then D6 confidence adjustment and a one-sentence reason.
"""

import math
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import List, Optional, Sequence, Tuple

from app import constants as C
from app.cost import compute_repair_cost, to_decimal
from app.policy import (
    Outcome,
    ThresholdCheck,
    age_percent,
    escalation_triggers,
    percent,
    resolve_warranty,
    travel_rule,
    warranty_rule,
)
from app.schemas import DecideRequest, DecideResponse
from app.symptoms import analyze

_WARRANTY_LABEL = {
    "in_warranty": "In warranty",
    "extended": "Extended warranty",
    "out_of_warranty": "Out of warranty",
}


def decide(req: DecideRequest) -> DecideResponse:
    cost = compute_repair_cost(
        [p.price for p in req.parts],
        req.labour_hours,
        req.labour_rate_per_hour,
        req.technician_travel_minutes,
    )
    cost_out = _cost_to_float(cost.value)
    # A finite input can still produce a cost too large for a JSON number (e.g. huge hours x rate).
    cost_unrepresentable = cost.value is not None and cost_out is None

    # D5: escalation wins over everything.
    signals = analyze(req.symptom_text, req.fault_category)
    triggers = escalation_triggers(
        req.prior_repairs_12m, req.customer_sentiment, cost, signals, req.fault_category
    )
    trigger_texts = [t.text for t in triggers]
    if cost_unrepresentable:
        trigger_texts.append("the repair cost is too large to represent")
    if trigger_texts:
        body = "Escalated because " + "; ".join(trigger_texts)
        return _escalate(req, cost_out, f"{body}: rule D5.")

    replacement = None if req.replacement_price is None else to_decimal(req.replacement_price)
    cost_pct = percent(cost.value, replacement)
    age_pct = age_percent(req.product_category, req.product_age_months)
    options, d4_applied = resolve_warranty(req.warranty_status, req.product_age_months)
    lead_times = [p.lead_time_days for p in req.parts]

    # D3 before D1/D2.
    travel = travel_rule(req.technician_travel_minutes, cost_pct)
    if travel.fires is True:
        outcome = Outcome("replace", "D3", travel.checks)
        body = (
            f"Travel {req.technician_travel_minutes} minutes exceeds the {C.D3_MIN_TRAVEL_MINUTES}-minute limit "
            f"and repair cost {_fmt_pct(travel.checks[0])} of replacement exceeds the 40% limit"
        )
        return _decided(req, cost_out, outcome, body, "D3", d4_applied, cost.travel_assumed_zero, [])

    outcomes = [warranty_rule(o, cost_pct, age_pct, lead_times) for o in options]
    missing = _undetermined_inputs(outcomes, travel.fires)
    if missing:
        return _escalate(req, cost_out, _unsettled_reason(missing, req, options))

    # Here every option is decided and they agree; D3 was either not applicable or unknown
    # but irrelevant because the warranty rule replaces anyway.
    extra_checks = list(travel.checks)  # D3 evaluated and did not fire: its % threshold mattered
    if len(outcomes) == 1:
        outcome = outcomes[0]
        body = _outcome_body(outcome, _warranty_phrase(req, options, d4_applied))
        rule = outcome.rule
    else:
        outcome = outcomes[0]
        rule = " and ".join(sorted({o.rule for o in outcomes}))
        body = (
            "Warranty unknown with product age missing, but the in- and out-of-warranty rules "
            f"both give {outcome.decision}"
        )
    return _decided(
        req, cost_out, outcome, body, rule, d4_applied, cost.travel_assumed_zero, extra_checks,
        lead_assumed=any(o.lead_time_assumed for o in outcomes),
        all_checks=[c for o in outcomes for c in o.checks],
    )


# --- helpers --------------------------------------------------------------------------------


def _cost_to_float(value: Optional[Decimal]) -> Optional[float]:
    """Round to cents and convert for the response; None if not computable or not representable.

    The default decimal context has 28 significant digits, so quantizing a very large cost raised
    InvalidOperation (HTTP 500). The precision is sized to the value instead.
    """
    if value is None:
        return None
    with localcontext() as ctx:
        ctx.prec = max(28, value.adjusted() + 4)
        rounded = value.quantize(Decimal("0.01"), ROUND_HALF_UP)
    out = float(rounded)
    return out if math.isfinite(out) else None


def _undetermined_inputs(outcomes: Sequence[Outcome], travel_fires: Optional[bool]) -> Tuple[str, ...]:
    missing: List[str] = []
    for o in outcomes:
        missing.extend(m for m in o.missing if m not in missing)
    decisions = {o.decision for o in outcomes}
    if None not in decisions and len(decisions) > 1 and "product_age_months" not in missing:
        missing.append("product_age_months")
    if travel_fires is None and decisions != {"replace"} and "replacement_price" not in missing:
        # D3 could turn this into replace, but the missing replacement price hides whether it does.
        missing.insert(0, "replacement_price")
    return tuple(missing)


def _unsettled_reason(missing: Tuple[str, ...], req: DecideRequest, options: Tuple[str, ...]) -> str:
    if "replacement_price" in missing and "product_age_months" in missing:
        return "Replacement price and product age missing and the decision depends on them: rule D5."
    if "replacement_price" in missing:
        price = "missing" if req.replacement_price is None else "not a positive amount"
        return f"Replacement price {price} and the decision depends on it: rule D5."
    if len(options) == 2:
        return (
            "Warranty unknown and product age missing, and the in- and out-of-warranty rules "
            "disagree, so D4 cannot settle it: rule D5."
        )
    return "Out of warranty with product age missing and the D2 age limit decides it: rule D5."


def _warranty_phrase(req: DecideRequest, options: Tuple[str, ...], d4_applied: bool) -> str:
    if not d4_applied:
        return _WARRANTY_LABEL[req.warranty_status]
    side = "out of" if options == ("out",) else "in"
    return f"Warranty unknown, treated as {side} warranty at {req.product_age_months} months (rule D4),"


def _outcome_body(outcome: Outcome, warranty: str) -> str:
    joiner = " " if warranty.endswith(",") else " and "
    if outcome.rule == "D1b":
        return (
            f"{warranty}{joiner}part lead time {outcome.max_lead_days} days exceeds the "
            f"{C.D1B_MAX_LEAD_DAYS}-day limit"
        )
    if outcome.rule == "D1a":
        verb = "exceeds" if outcome.decision == "replace" else "is within"
        return f"{warranty}{joiner}repair cost {_fmt_pct(outcome.checks[0])} of replacement {verb} the 60% limit"
    # D2
    if outcome.decision == "repair":
        cost_check = outcome.checks[0]
        return (
            f"{warranty.rstrip(',')}, repair cost {_fmt_pct(cost_check)} of replacement, "
            "age within 70% of expected life"
        )
    parts = []
    for check in outcome.checks:
        if check.name == "cost":
            parts.append(f"repair cost {_fmt_pct(check)} of replacement exceeds the 50% limit")
        else:
            parts.append(f"age {_fmt_pct(check)} of expected life exceeds the 70% limit")
    return f"{warranty}{joiner}{' and '.join(parts)}"


def _fmt_pct(check: ThresholdCheck) -> str:
    """Whole-number percent; one decimal when rounding would hide which side of the limit it is."""
    with localcontext() as ctx:
        ctx.prec = max(28, check.value_pct.adjusted() + 4)  # very large ratios exceed 28 digits
        whole = check.value_pct.quantize(Decimal(1), ROUND_HALF_UP)
        if whole == check.threshold_pct and check.value_pct != check.threshold_pct:
            return f"{check.value_pct.quantize(Decimal('0.1'), ROUND_HALF_UP)}%"
    return f"{whole}%"


def _is_near(checks: Sequence[ThresholdCheck]) -> bool:
    return any(abs(c.value_pct - c.threshold_pct) <= C.D6_NEAR_PP for c in checks)


def _decided(
    req: DecideRequest,
    cost_out: Optional[float],
    outcome: Outcome,
    body: str,
    rule: str,
    d4_applied: bool,
    travel_assumed: bool,
    extra_checks: Sequence[ThresholdCheck],
    lead_assumed: bool = False,
    all_checks: Optional[Sequence[ThresholdCheck]] = None,
) -> DecideResponse:
    checks = list(all_checks if all_checks is not None else outcome.checks) + list(extra_checks)
    near = _is_near(checks)
    hard_rules = {"D1b", "D3"}
    base = C.CONF_HARD_REPLACE if set(rule.split(" and ")) & hard_rules else C.CONF_REPAIR_OR_COST_RULE
    confidence = base
    if d4_applied:
        confidence -= C.PENALTY_D4_UNKNOWN_WARRANTY
    if near:
        confidence -= C.PENALTY_D6_NEAR_THRESHOLD
    if travel_assumed:
        confidence -= C.PENALTY_ASSUMED_VALUE
    if lead_assumed:
        confidence -= C.PENALTY_ASSUMED_VALUE
    near_note = ", within 2 points of a threshold" if near else ""
    return DecideResponse(
        case_id=req.case_id,
        decision=outcome.decision,
        estimated_repair_cost=cost_out,
        confidence=_clamp(confidence),
        reason=f"{body}{near_note}: rule {rule}.",
    )


def _escalate(req: DecideRequest, cost_out: Optional[float], reason: str) -> DecideResponse:
    return DecideResponse(
        case_id=req.case_id,
        decision="escalate",
        estimated_repair_cost=cost_out,
        confidence=C.CONF_ESCALATE,
        reason=reason,
    )


def _clamp(value: float) -> float:
    return round(min(C.CONF_MAX, max(C.CONF_MIN, value)), 2)
