"""Metamorphic relations. Each follows directly from the brief's policy:

MR1 case_id is echoed only, so changing it changes nothing else.
MR2 purchase_price is used by no rule, so changing it changes nothing.
MR3 every rule compares ratios of money amounts, so scaling all money fields by k > 0 keeps
    decision, confidence and reason, and scales the cost by k.
MR4 D0 is a sum, so adding a part with known price p (lead time 0) raises a computable cost by p.
MR5 a negated hazard clause ("no smoke or sparks") states no hazard and no fault, so appending
    it changes nothing.
MR6 sum and "any part" are order-independent, so reordering parts changes nothing.
MR7 enum spelling (case, spaces, hyphens) and unknown extra fields are not policy inputs.
MR8 with every input known and a repair outcome, raising replacement_price only lowers the
    cost ratios, so the decision stays repair.

Relations are skipped where their premise fails (e.g. MR4 needs a computable cost).
"""

import copy

from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from tests.conftest import run
from tests.strategies import cases

PROFILE = settings(max_examples=200, deadline=None, derandomize=True,
                   suppress_health_check=[HealthCheck.too_slow])


def _same(a, b, include_cost=True):
    keys = ["decision", "confidence", "reason"] + (["estimated_repair_cost"] if include_cost else [])
    return {k: getattr(a, k) for k in keys} == {k: getattr(b, k) for k in keys}


@PROFILE
@given(cases(), st.text(max_size=10))
def test_mr1_case_id(sample, new_id):
    payload, _ = sample
    other = dict(payload, case_id=new_id)
    assert _same(run(payload), run(other)) and run(other).case_id == new_id


@PROFILE
@given(cases(), st.one_of(st.none(), st.integers(0, 10**6)))
def test_mr2_purchase_price_irrelevant(sample, price):
    payload, _ = sample
    assert _same(run(payload), run(dict(payload, purchase_price=price)))


@PROFILE
@given(cases(), st.sampled_from([2, 4, 0.5]))  # powers of two scale floats exactly
def test_mr3_scale_money(sample, k):
    payload, _ = sample
    scaled = copy.deepcopy(payload)
    for field in ("replacement_price", "purchase_price", "labour_rate_per_hour"):
        if scaled[field] is not None:
            scaled[field] = scaled[field] * k
    for p in scaled["parts"]:
        if p["price"] is not None:
            p["price"] = p["price"] * k
    a, b = run(payload), run(scaled)
    assert _same(a, b, include_cost=False)
    if a.estimated_repair_cost is not None:
        assert abs(b.estimated_repair_cost - a.estimated_repair_cost * k) <= 0.01 * max(k, 1) + 1e-6


@PROFILE
@given(cases(), st.integers(0, 1_000_000).map(lambda c: c / 100))
def test_mr4_add_priced_part(sample, price):
    payload, _ = sample
    base = run(payload)
    assume(base.estimated_repair_cost is not None)
    more = copy.deepcopy(payload)
    more["parts"].append({"sku": "NEW", "description": "added", "price": price, "lead_time_days": 0})
    assert abs(run(more).estimated_repair_cost - (base.estimated_repair_cost + price)) <= 0.011


@PROFILE
@given(cases())
def test_mr5_negated_hazard_clause(sample):
    payload, _ = sample
    text = payload["symptom_text"]
    other = dict(payload, symptom_text=(text + ". " if text else "") + "No smoke or sparks.")
    assert _same(run(payload), run(other))


@PROFILE
@given(cases())
def test_mr6_part_order(sample):
    payload, _ = sample
    assume(len(payload["parts"]) > 1)
    other = copy.deepcopy(payload)
    other["parts"].reverse()
    assert _same(run(payload), run(other))


@PROFILE
@given(cases())
def test_mr7_enum_spelling_and_extra_fields(sample):
    payload, _ = sample
    other = dict(
        payload,
        warranty_status=" " + payload["warranty_status"].replace("_", "-").upper() + " ",
        product_category=payload["product_category"].replace("_", " ").title(),
        customer_sentiment=payload["customer_sentiment"].capitalize(),
        unexpected_field={"decision": "replace"},
    )
    assert _same(run(payload), run(other))


@PROFILE
@given(cases(allow_hazard=False, allow_nulls=False), st.sampled_from([1.5, 2, 10]))
def test_mr8_higher_replacement_keeps_repair(sample, k):
    payload, _ = sample
    assume(payload["replacement_price"] and payload["product_age_months"] is not None)
    base = run(payload)
    assume(base.decision == "repair")
    assert run(dict(payload, replacement_price=payload["replacement_price"] * k)).decision == "repair"
