"""D1-D4 rules and their threshold edges, checked through the engine.

Expected outcomes are written by hand from Appendix D/E, not computed by the code under test.
Unless stated, cases use replacement 10000, so cost N gives N/100 percent.
"""

import pytest

from tests.conftest import make_case, run, with_cost

IN = {"warranty_status": "in_warranty"}
OUT = {"warranty_status": "out_of_warranty"}


# --- D1a: in warranty, replace when cost > 60% -------------------------------------------------


@pytest.mark.parametrize(
    "cost, decision",
    [(5999, "repair"), (6000, "repair"), (6001, "replace"), (3000, "repair"), (9000, "replace")],
)
def test_d1a_cost_threshold(cost, decision):
    out = run(with_cost(cost, **IN))
    assert out.decision == decision
    assert "rule D1a" in out.reason


def test_extended_warranty_uses_d1():
    out = run(with_cost(5500, warranty_status="extended"))
    assert out.decision == "repair"  # D2 would replace at 55%
    assert "rule D1a" in out.reason and out.reason.startswith("Extended warranty")


# --- D1b: in warranty, replace when any lead time > 21 days -----------------------------------


@pytest.mark.parametrize("lead, decision, rule", [(21, "repair", "D1a"), (22, "replace", "D1b")])
def test_d1b_lead_time_threshold(lead, decision, rule):
    case = with_cost(2000, **IN)
    case["parts"][0]["lead_time_days"] = lead
    out = run(case)
    assert (out.decision, f"rule {rule}" in out.reason) == (decision, True)


def test_d1b_any_part_over_limit():
    case = with_cost(2000, **IN)
    case["parts"] = [
        {"sku": "A", "description": "a", "price": 700, "lead_time_days": 3},
        {"sku": "B", "description": "b", "price": 700, "lead_time_days": 30},
    ]
    out = run(case)
    assert out.decision == "replace" and "30 days" in out.reason and "rule D1b" in out.reason


def test_d1b_wins_over_d1a_repair_regardless_of_cost():
    case = with_cost(1000, **IN)  # 10%: D1a alone would repair
    case["parts"][0]["lead_time_days"] = 40
    out = run(case)
    assert out.decision == "replace" and "rule D1b" in out.reason
    assert out.confidence == 0.85


def test_d1b_not_applied_out_of_warranty():
    case = with_cost(2000, **OUT)
    case["parts"][0]["lead_time_days"] = 40
    out = run(case)
    assert out.decision == "repair" and "rule D2" in out.reason


def test_null_lead_time_does_not_trigger_d1b_and_lowers_confidence():
    case = with_cost(2000, **IN)
    case["parts"][0]["lead_time_days"] = None
    out = run(case)
    assert out.decision == "repair" and "rule D1a" in out.reason
    assert out.confidence == 0.85  # 0.90 - 0.05 assumed value


# --- D2: out of warranty -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "cost, decision", [(4999, "repair"), (5000, "repair"), (5001, "replace"), (8000, "replace")]
)
def test_d2_cost_threshold(cost, decision):
    out = run(with_cost(cost, **OUT))
    assert out.decision == decision and "rule D2" in out.reason


# Ages at and just over 70% of expected life (life*12*0.7), from Appendix E.
AGE_EDGES = [
    ("washing_machine", 84, 85),  # 120 months -> 84.0
    ("refrigerator", 100, 101),  # 144 -> 100.8
    ("dishwasher", 75, 76),  # 108 -> 75.6
    ("oven_or_cooktop", 109, 110),  # 156 -> 109.2
    ("air_conditioner", 84, 85),  # 120 -> 84.0
    ("water_heater", 67, 68),  # 96 -> 67.2
    ("microwave", 67, 68),  # 96 -> 67.2
]


@pytest.mark.parametrize("product, ok_age, over_age", AGE_EDGES)
def test_d2_age_threshold_every_product(product, ok_age, over_age):
    ok = run(with_cost(2000, product_category=product, product_age_months=ok_age, **OUT))
    over = run(with_cost(2000, product_category=product, product_age_months=over_age, **OUT))
    assert ok.decision == "repair"
    assert over.decision == "replace" and "age" in over.reason and "70% limit" in over.reason


def test_d2_both_conditions_fail_reason_names_both():
    out = run(with_cost(9000, product_age_months=110, **OUT))
    assert out.decision == "replace"
    assert "50% limit" in out.reason and "70% limit" in out.reason


# --- D3: travel ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "travel, cost, decision, rule",
    [
        (121, 4100, "replace", "D3"),  # both over
        (120, 4100, "repair", "D1a"),  # travel not over 120
        (121, 4000, "repair", "D1a"),  # cost exactly 40%: not over
        (121, 4001, "replace", "D3"),
    ],
)
def test_d3_thresholds_in_warranty(travel, cost, decision, rule):
    out = run(with_cost(cost, travel=travel, **IN))
    assert out.decision == decision and f"rule {rule}" in out.reason


def test_d3_applies_whatever_the_warranty():
    for status in ("in_warranty", "extended", "out_of_warranty", "unknown"):
        out = run(with_cost(4500, travel=200, warranty_status=status))
        assert out.decision == "replace" and "rule D3" in out.reason, status


def test_d3_wins_over_d1b():
    case = with_cost(5000, travel=150, **IN)
    case["parts"][0]["lead_time_days"] = 30
    out = run(case)
    assert out.decision == "replace" and "rule D3" in out.reason


def test_null_travel_d3_cannot_fire_and_confidence_lowered():
    case = with_cost(4500, **IN)
    case["technician_travel_minutes"] = None
    out = run(case)
    assert out.decision == "repair" and "rule D1a" in out.reason
    assert out.estimated_repair_cost == 4500.0
    assert out.confidence == 0.85


# --- D4: unknown warranty -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "age, decision, rule",
    [(24, "repair", "D1a"), (25, "replace", "D2")],  # 55% cost: D1 repairs, D2 replaces
)
def test_d4_age_cutoff(age, decision, rule):
    out = run(with_cost(5500, warranty_status="unknown", product_age_months=age))
    assert out.decision == decision and f"rule {rule}" in out.reason
    assert "rule D4" in out.reason
    assert out.confidence == 0.8  # 0.90 - 0.10 for D4


def test_d4_null_age_rules_agree_decides():
    out = run(with_cost(7000, warranty_status="unknown", product_age_months=None))
    assert out.decision == "replace"  # D1a (>60%) and D2 (>50%) both replace
    assert out.confidence == 0.8


def test_d4_null_age_rules_disagree_escalates():
    out = run(with_cost(5500, warranty_status="unknown", product_age_months=None))
    assert out.decision == "escalate" and out.estimated_repair_cost == 5500.0


def test_d4_null_age_d2_undetermined_escalates():
    # D1 repairs; D2 cost ok but age unknown -> cannot tell.
    out = run(with_cost(2000, warranty_status="unknown", product_age_months=None))
    assert out.decision == "escalate"


# --- Null age out of warranty (Q5) ---------------------------------------------------------------


def test_out_of_warranty_null_age_cost_over_limit_replaces():
    out = run(with_cost(6000, product_age_months=None, **OUT))
    assert out.decision == "replace" and "rule D2" in out.reason


def test_out_of_warranty_null_age_cost_ok_escalates():
    out = run(with_cost(2000, product_age_months=None, **OUT))
    assert out.decision == "escalate" and "age" in out.reason


# --- Empty parts --------------------------------------------------------------------------------


def test_empty_parts_is_computable():
    out = run(make_case(parts=[], **IN))
    # 1h*1000 + 30/60*1000 = 1500 -> 15%
    assert out.estimated_repair_cost == 1500.0 and out.decision == "repair"
