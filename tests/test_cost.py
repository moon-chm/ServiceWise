"""D0 repair-cost formula. Expected values are hand-calculated."""

from decimal import Decimal

import pytest

from app.cost import compute_repair_cost


def test_example_1_cost_travel_not_doubled():
    # 6200 + 1.5*900 + (40/60)*900 = 6200 + 1350 + 600
    r = compute_repair_cost([6200], 1.5, 900, 40)
    assert r.value == Decimal("8150")


def test_example_2_cost():
    # 14500 + 2*900 + (25/60)*900 = 14500 + 1800 + 375
    assert compute_repair_cost([14500], 2.0, 900, 25).value == Decimal("16675")


def test_multiple_parts_summed():
    assert compute_repair_cost([100, 250.5, 49.5], 2, 50, 60).value == Decimal("550")


def test_empty_parts_costs_labour_and_travel_only():
    assert compute_repair_cost([], 2, 100, 30).value == Decimal("250")


def test_null_travel_counts_as_zero_and_is_flagged():
    r = compute_repair_cost([100], 1, 100, None)
    assert r.value == Decimal("200")
    assert r.travel_assumed_zero


def test_zero_values_are_not_null():
    r = compute_repair_cost([0], 0, 0, 0)
    assert r.value == Decimal("0")
    assert r.computable and not r.travel_assumed_zero


@pytest.mark.parametrize(
    "parts, hours, rate, missing",
    [
        ([None], 1, 100, ("part price",)),
        ([100, None], 1, 100, ("part price",)),
        ([100], None, 100, ("labour hours",)),
        ([100], 1, None, ("labour rate",)),
        ([None], None, None, ("part price", "labour hours", "labour rate")),
    ],
)
def test_uncomputable(parts, hours, rate, missing):
    r = compute_repair_cost(parts, hours, rate, 10)
    assert r.value is None
    assert not r.computable
    assert r.missing == missing


def test_decimal_precision_no_float_drift():
    # 0.1 + 0.2 must be exactly 0.3 in the cost.
    assert compute_repair_cost([0.1, 0.2], 0, 0, 0).value == Decimal("0.3")
