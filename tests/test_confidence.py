"""D6 near-threshold confidence and general confidence/reason invariants."""

import pytest

from tests.conftest import is_one_sentence, make_case, run, with_cost

IN = {"warranty_status": "in_warranty"}
OUT = {"warranty_status": "out_of_warranty"}


@pytest.mark.parametrize(
    "cost, near",
    [
        (4700, False),  # 47%: 3 points from 50
        (4800, True),  # 48%: exactly 2 points, inclusive
        (4999, True),
        (5000, True),
        (5200, True),  # replace side, 2 points over
        (5201, False),
    ],
)
def test_d6_near_d2_cost_threshold(cost, near):
    out = run(with_cost(cost, **OUT))
    expected_decision = "repair" if cost <= 5000 else "replace"
    assert out.decision == expected_decision  # D6 never changes the decision
    assert out.confidence == (0.8 if near else 0.9)
    assert ("within 2 points" in out.reason) is near


@pytest.mark.parametrize("cost, near", [(5799, False), (5800, True), (6200, True), (6201, False)])
def test_d6_near_d1a_threshold(cost, near):
    out = run(with_cost(cost, **IN))
    assert out.confidence == (0.8 if near else 0.9)


def test_d6_near_d2_age_threshold():
    # washing machine 82 months = 68.3% of 120 -> within 2 points of 70
    out = run(with_cost(2000, product_age_months=82, **OUT))
    assert out.decision == "repair" and out.confidence == 0.8


def test_d6_near_d3_threshold_when_d3_does_not_fire():
    # travel over 120 but cost 39% (1 point under 40): D3 does not fire, D1a repairs, lower confidence
    out = run(with_cost(3900, travel=121, **IN))
    assert out.decision == "repair" and out.confidence == 0.8


def test_d6_not_applied_to_day_limits():
    case = with_cost(2000, **IN)
    case["parts"][0]["lead_time_days"] = 22  # 1 day over 21: not a percentage threshold
    assert run(case).confidence == 0.85


def test_penalties_stack():
    # Unknown warranty (age 30 -> out), near 50% cost, null travel: 0.9 - 0.1 - 0.1 - 0.05
    case = with_cost(4900, warranty_status="unknown", product_age_months=30)
    case["technician_travel_minutes"] = None
    out = run(case)
    assert out.decision == "repair" and out.confidence == 0.65


SAMPLE_CASES = [
    make_case(),
    make_case(warranty_status="in_warranty"),
    make_case(replacement_price=None),
    make_case(labour_hours=None),
    make_case(symptom_text="fire!"),
    with_cost(9000, travel=200),
    with_cost(5000, warranty_status="unknown", product_age_months=None),
]


@pytest.mark.parametrize("case", SAMPLE_CASES)
def test_confidence_bounded_and_reason_is_one_sentence(case):
    out = run(case)
    assert 0 <= out.confidence <= 1
    assert is_one_sentence(out.reason)
    assert "rule D" in out.reason


def test_deterministic_and_case_id_independent():
    a = run(make_case(case_id="A"))
    b = run(make_case(case_id="something else"))
    assert a.model_dump(exclude={"case_id"}) == b.model_dump(exclude={"case_id"})
    assert run(make_case(case_id="A")) == a
    assert b.case_id == "something else"
