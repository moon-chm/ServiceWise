"""D5 escalation conditions and the D6 precedence order."""

import pytest

from tests.conftest import is_one_sentence, make_case, run, with_cost

IN = {"warranty_status": "in_warranty"}
OUT = {"warranty_status": "out_of_warranty"}


# --- D5a: repeat repairs with negative sentiment -----------------------------------------------


@pytest.mark.parametrize(
    "repairs, sentiment, escalate",
    [(2, "negative", True), (3, "negative", True), (1, "negative", False), (2, "neutral", False),
     (5, "positive", False)],
)
def test_d5_repeat_repairs(repairs, sentiment, escalate):
    out = run(make_case(prior_repairs_12m=repairs, customer_sentiment=sentiment))
    assert (out.decision == "escalate") is escalate


def test_escalation_keeps_computable_cost():
    out = run(make_case(prior_repairs_12m=2, customer_sentiment="negative"))
    assert out.decision == "escalate" and out.estimated_repair_cost == 2500.0
    assert out.confidence == 0.7


# --- D5b: cost not computable ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "override",
    [
        {"labour_hours": None},
        {"labour_rate_per_hour": None},
        {"parts": [{"sku": "x", "description": "x", "price": None, "lead_time_days": 1}]},
    ],
)
def test_d5_uncomputable_cost_escalates(override):
    out = run(make_case(**override))
    assert out.decision == "escalate" and out.estimated_repair_cost is None
    assert "cannot be costed" in out.reason


def test_d5_uncomputable_cost_escalates_even_when_d1b_would_replace():
    # Q7: D5b is unconditional.
    case = make_case(labour_hours=None, **IN)
    case["parts"][0]["lead_time_days"] = 40
    assert run(case).decision == "escalate"


# --- D5c: replacement price null and the decision depends on it ------------------------------------


def test_null_replacement_decision_depends_escalates():
    out = run(make_case(replacement_price=None))
    assert out.decision == "escalate" and "Replacement price missing" in out.reason
    assert out.estimated_repair_cost == 2500.0


def test_zero_replacement_treated_as_missing():
    out = run(make_case(replacement_price=0))
    assert out.decision == "escalate" and "not a positive amount" in out.reason


def test_null_replacement_old_unit_out_of_warranty_replaces():
    out = run(make_case(replacement_price=None, product_age_months=100))  # 83% of life
    assert out.decision == "replace" and "rule D2" in out.reason


def test_null_replacement_long_lead_in_warranty_replaces():
    case = make_case(replacement_price=None, **IN)
    case["parts"][0]["lead_time_days"] = 30
    out = run(case)
    assert out.decision == "replace" and "rule D1b" in out.reason


def test_null_replacement_long_travel_but_rule_replaces_anyway():
    case = make_case(replacement_price=None, technician_travel_minutes=200, **IN)
    case["parts"][0]["lead_time_days"] = 30
    assert run(case).decision == "replace"


def test_null_replacement_long_travel_otherwise_repair_escalates():
    case = make_case(replacement_price=None, technician_travel_minutes=200, **IN)
    assert run(case).decision == "escalate"


# --- D5d/e via symptom text -----------------------------------------------------------------------


def test_hazard_escalates_and_keeps_cost():
    out = run(make_case(symptom_text="sparks coming from the back panel"))
    assert out.decision == "escalate" and out.estimated_repair_cost == 2500.0
    assert "safety hazard (sparks)" in out.reason


def test_contradiction_escalates():
    out = run(make_case(fault_category="not_cooling", symptom_text="the door will not close"))
    assert out.decision == "escalate"
    assert "door_seal_or_latch" in out.reason and "not_cooling" in out.reason


def test_multiple_triggers_all_listed_in_one_sentence():
    out = run(
        make_case(
            prior_repairs_12m=2,
            customer_sentiment="negative",
            labour_hours=None,
            symptom_text="smoke from the motor",
        )
    )
    assert out.decision == "escalate"
    assert "prior repairs" in out.reason and "cannot be costed" in out.reason and "smoke" in out.reason
    assert is_one_sentence(out.reason) and out.reason.endswith("rule D5.")


# --- Precedence -----------------------------------------------------------------------------------


def test_d5_wins_over_d3():
    case = with_cost(9000, travel=200, prior_repairs_12m=2, customer_sentiment="negative")
    assert run(case).decision == "escalate"


def test_d5_hazard_wins_over_d1b():
    case = make_case(symptom_text="smells of gas", **IN)
    case["parts"][0]["lead_time_days"] = 40
    assert run(case).decision == "escalate"


def test_d3_wins_over_d2_repair():
    # Out of warranty 45%: D2 would repair (<=50%), D3 replaces.
    out = run(with_cost(4500, travel=130, **OUT))
    assert out.decision == "replace" and "rule D3" in out.reason


def test_null_replacement_and_null_age_escalates_naming_both():
    out = run(make_case(replacement_price=None, product_age_months=None))
    assert out.decision == "escalate"
    assert "Replacement price and product age missing" in out.reason


def test_zero_cost_does_not_depend_on_missing_replacement_price():
    # Regression (found by the oracle fuzz in Phase 6): 0 is 0% of any price.
    out = run(make_case(parts=[], labour_hours=0, technician_travel_minutes=None,
                        replacement_price=None, warranty_status="in_warranty"))
    assert out.decision == "repair" and out.estimated_repair_cost == 0.0
