"""Pure policy rules D1-D5 (Appendix D), using three-valued logic for missing inputs.

A rule result whose ``decision`` is None is *undetermined*: a missing value would change the
answer, so the engine escalates (approved universal rule, Phase 1 Q4/Q5).
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional, Sequence, Tuple

from app import constants as C
from app.cost import CostResult
from app.symptoms import SymptomSignals


@dataclass(frozen=True)
class ThresholdCheck:
    """A percentage comparison that decided an outcome (used for D6 and reasons)."""

    name: str  # "cost" or "age"
    value_pct: Decimal
    threshold_pct: Decimal


@dataclass(frozen=True)
class Outcome:
    decision: Optional[str]  # "repair", "replace" or None (undetermined)
    rule: str  # "D1a", "D1b", "D2", "D3"
    checks: Tuple[ThresholdCheck, ...] = ()
    missing: Tuple[str, ...] = ()  # inputs that left the outcome undetermined
    max_lead_days: Optional[int] = None
    lead_time_assumed: bool = False  # a null lead time was treated as "not over 21 days"


def percent(numerator: Optional[Decimal], denominator: Optional[Decimal]) -> Optional[Decimal]:
    if numerator == 0:
        return Decimal(0)  # a zero cost is 0% of any price, so a missing price cannot matter
    if numerator is None or denominator is None or denominator <= 0:
        return None
    return numerator / denominator * Decimal(100)


def age_percent(product_category: str, age_months: Optional[int]) -> Optional[Decimal]:
    if age_months is None:
        return None
    life_months = Decimal(C.EXPECTED_LIFE_YEARS[product_category] * 12)
    return Decimal(age_months) / life_months * Decimal(100)


def _and3(*values: Optional[bool]) -> Optional[bool]:
    if any(v is False for v in values):
        return False
    if all(v is True for v in values):
        return True
    return None


# --- D5 -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class EscalationTrigger:
    code: str  # "repeat_repairs", "uncomputable_cost", "hazard", "contradiction"
    text: str


def escalation_triggers(
    prior_repairs_12m: int,
    customer_sentiment: str,
    cost: CostResult,
    signals: SymptomSignals,
    fault_category: str,
) -> List[EscalationTrigger]:
    """D5 conditions that do not depend on the decision (D5c is handled by the engine)."""
    triggers = []
    if prior_repairs_12m >= C.D5_MIN_PRIOR_REPAIRS and customer_sentiment == "negative":
        triggers.append(
            EscalationTrigger(
                "repeat_repairs",
                f"{prior_repairs_12m} prior repairs in 12 months with negative sentiment",
            )
        )
    if not cost.computable:
        triggers.append(
            EscalationTrigger(
                "uncomputable_cost",
                f"{' and '.join(cost.missing)} missing so the repair cannot be costed",
            )
        )
    if signals.hazards:
        triggers.append(
            EscalationTrigger(
                "hazard", f"symptom text reports a safety hazard ({', '.join(signals.hazards)})"
            )
        )
    if signals.contradiction:
        triggers.append(
            EscalationTrigger(
                "contradiction",
                f"symptom text describes {signals.contradiction} but fault_category is {fault_category}",
            )
        )
    return triggers


# --- D4 -------------------------------------------------------------------------------------


def resolve_warranty(warranty_status: str, age_months: Optional[int]) -> Tuple[Tuple[str, ...], bool]:
    """Return (effective warranty options, whether D4 applied).

    in_warranty/extended -> "in"; out_of_warranty -> "out"; unknown -> by age, or both if age
    is null (approved Q5: the engine decides only if both options agree).
    """
    if warranty_status in ("in_warranty", "extended"):
        return ("in",), False
    if warranty_status == "out_of_warranty":
        return ("out",), False
    if age_months is None:
        return ("in", "out"), True
    if age_months > C.D4_MAX_IN_WARRANTY_AGE_MONTHS:
        return ("out",), True
    return ("in",), True


# --- D3 -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class TravelResult:
    fires: Optional[bool]  # True: replace; False: does not apply; None: depends on missing price
    checks: Tuple[ThresholdCheck, ...] = ()


def travel_rule(travel_minutes: Optional[int], cost_pct: Optional[Decimal]) -> TravelResult:
    # Approved Q1: null travel means D3 cannot fire.
    if travel_minutes is None or travel_minutes <= C.D3_MIN_TRAVEL_MINUTES:
        return TravelResult(False)
    if cost_pct is None:
        return TravelResult(None)
    check = (ThresholdCheck("cost", cost_pct, C.D3_MIN_COST_PCT),)
    return TravelResult(cost_pct > C.D3_MIN_COST_PCT, check)


# --- D1 / D2 --------------------------------------------------------------------------------


def in_warranty_rule(cost_pct: Optional[Decimal], lead_times: Sequence[Optional[int]]) -> Outcome:
    """D1b (lead time) wins over D1a (cost) - 'regardless of cost', confirmed by Example 2."""
    known = [d for d in lead_times if d is not None]
    lead_assumed = len(known) < len(lead_times)
    max_lead = max(known) if known else None
    if max_lead is not None and max_lead > C.D1B_MAX_LEAD_DAYS:
        return Outcome("replace", "D1b", max_lead_days=max_lead)
    if cost_pct is None:
        return Outcome(None, "D1a", missing=("replacement_price",), lead_time_assumed=lead_assumed)
    check = (ThresholdCheck("cost", cost_pct, C.D1A_MAX_COST_PCT),)
    decision = "replace" if cost_pct > C.D1A_MAX_COST_PCT else "repair"
    return Outcome(decision, "D1a", check, lead_time_assumed=lead_assumed)


def out_of_warranty_rule(cost_pct: Optional[Decimal], age_pct: Optional[Decimal]) -> Outcome:
    cost_ok = None if cost_pct is None else cost_pct <= C.D2_MAX_COST_PCT
    age_ok = None if age_pct is None else age_pct <= C.D2_MAX_AGE_PCT
    cost_check = () if cost_pct is None else (ThresholdCheck("cost", cost_pct, C.D2_MAX_COST_PCT),)
    age_check = () if age_pct is None else (ThresholdCheck("age", age_pct, C.D2_MAX_AGE_PCT),)
    verdict = _and3(cost_ok, age_ok)
    if verdict is True:
        return Outcome("repair", "D2", cost_check + age_check)
    if verdict is False:
        failed = (cost_check if cost_ok is False else ()) + (age_check if age_ok is False else ())
        return Outcome("replace", "D2", failed)
    missing = (("replacement_price",) if cost_ok is None else ()) + (
        ("product_age_months",) if age_ok is None else ()
    )
    return Outcome(None, "D2", missing=missing)


def warranty_rule(
    effective: str,
    cost_pct: Optional[Decimal],
    age_pct: Optional[Decimal],
    lead_times: Sequence[Optional[int]],
) -> Outcome:
    if effective == "in":
        return in_warranty_rule(cost_pct, lead_times)
    return out_of_warranty_rule(cost_pct, age_pct)
