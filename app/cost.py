"""D0 repair-cost formula.

cost = sum(part prices) + labour_hours * rate + (travel_minutes / 60) * rate

Travel is one way and is NOT doubled (the brief says the formula already allows for the return).
Approved: null travel counts as 0 (flagged as assumed); null part price, null labour_hours or a
missing labour rate make the cost uncomputable.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, Sequence, Tuple, Union

Number = Union[int, float]


def to_decimal(value: Number) -> Decimal:
    # str() keeps the shortest repr of a float, so 0.1 stays 0.1 rather than its binary expansion.
    return Decimal(str(value))


@dataclass(frozen=True)
class CostResult:
    value: Optional[Decimal]
    missing: Tuple[str, ...]  # inputs that made the cost uncomputable
    travel_assumed_zero: bool

    @property
    def computable(self) -> bool:
        return self.value is not None


def compute_repair_cost(
    part_prices: Sequence[Optional[Number]],
    labour_hours: Optional[Number],
    labour_rate_per_hour: Optional[Number],
    travel_minutes: Optional[Number],
) -> CostResult:
    missing = []
    if any(p is None for p in part_prices):
        missing.append("part price")
    if labour_hours is None:
        missing.append("labour hours")
    if labour_rate_per_hour is None:
        missing.append("labour rate")
    travel_assumed_zero = travel_minutes is None
    if missing:
        return CostResult(None, tuple(missing), travel_assumed_zero)

    rate = to_decimal(labour_rate_per_hour)
    parts_total = sum((to_decimal(p) for p in part_prices), Decimal(0))
    labour = to_decimal(labour_hours) * rate
    travel = Decimal(0) if travel_assumed_zero else to_decimal(travel_minutes) / Decimal(60) * rate
    return CostResult(parts_total + labour + travel, (), travel_assumed_zero)
