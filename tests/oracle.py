"""Independent reference implementation of the policy, for tests only.

Written separately from app/ and deliberately in a different style:
- exact Fraction arithmetic instead of Decimal;
- missing replacement price / age handled by brute force: try representative values from every
  decision region and escalate if they disagree (instead of the app's three-valued logic);
- symptom-text signals are passed in as known labels, never computed here.

It does not import anything from app/.
"""

from fractions import Fraction
from typing import Optional, Tuple

LIFE_YEARS = {
    "washing_machine": 10, "refrigerator": 12, "dishwasher": 9, "oven_or_cooktop": 13,
    "air_conditioner": 10, "water_heater": 8, "microwave": 8,
}

# Cost-to-replacement ratios covering every region: <=40, 40-50, 50-60, >60 percent.
_RATIO_SAMPLES = [Fraction(30, 100), Fraction(45, 100), Fraction(55, 100), Fraction(65, 100), Fraction(3, 2)]


def _f(x) -> Fraction:
    return Fraction(str(x))


def oracle_cost(case: dict) -> Optional[Fraction]:
    parts = case.get("parts") or []
    hours = case.get("labour_hours")
    rate = case.get("labour_rate_per_hour")
    if hours is None or rate is None or any(p.get("price") is None for p in parts):
        return None
    travel = case.get("technician_travel_minutes") or 0
    total = Fraction(0)
    for p in parts:
        total += _f(p["price"])
    return total + _f(hours) * _f(rate) + Fraction(travel, 60) * _f(rate)


def _concrete(case: dict, cost: Fraction, replacement: Fraction, age: int) -> str:
    """Apply D3, D4, D1, D2 with every value known."""
    ratio = cost / replacement
    travel = case.get("technician_travel_minutes")
    if travel is not None and travel > 120 and ratio > Fraction(40, 100):
        return "replace"
    status = case["warranty_status"]
    if status == "unknown":
        status = "out_of_warranty" if age > 24 else "in_warranty"
    if status in ("in_warranty", "extended"):
        leads = [p.get("lead_time_days") for p in case.get("parts") or []]
        if any(d is not None and d > 21 for d in leads):
            return "replace"
        return "replace" if ratio > Fraction(60, 100) else "repair"
    life_months = LIFE_YEARS[case["product_category"]] * 12
    if ratio <= Fraction(50, 100) and Fraction(age, life_months) <= Fraction(70, 100):
        return "repair"
    return "replace"


def oracle_decision(case: dict, hazard: bool = False, contradiction: bool = False) -> Tuple[str, Optional[Fraction]]:
    cost = oracle_cost(case)
    prior = case.get("prior_repairs_12m") or 0
    sentiment = case.get("customer_sentiment") or "neutral"
    if (prior >= 2 and sentiment == "negative") or cost is None or hazard or contradiction:
        return "escalate", cost

    rep = case.get("replacement_price")
    if rep is not None and rep > 0:
        replacements = [_f(rep)]
    elif cost == 0:
        replacements = [Fraction(1)]  # ratio is 0 whatever the price
    else:
        replacements = [cost / r for r in _RATIO_SAMPLES]

    age = case.get("product_age_months")
    if age is not None:
        ages = [age]
    else:
        life_months = LIFE_YEARS[case["product_category"]] * 12
        seventy = (life_months * 7) // 10
        ages = [0, 24, 25, seventy, seventy + 1, 1000]

    outcomes = {_concrete(case, cost, r, a) for r in replacements for a in ages}
    return (outcomes.pop() if len(outcomes) == 1 else "escalate"), cost
