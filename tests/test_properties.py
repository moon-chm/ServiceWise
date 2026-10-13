"""Property-based tests (Hypothesis). Expected decisions/costs come from tests/oracle.py."""

from hypothesis import HealthCheck, given, settings

from tests.conftest import is_one_sentence, run
from tests.oracle import oracle_decision
from tests.strategies import cases

PROFILE = settings(max_examples=400, deadline=None, derandomize=True,
                   suppress_health_check=[HealthCheck.too_slow])


@PROFILE
@given(cases())
def test_engine_matches_independent_oracle(sample):
    payload, hazard = sample
    out = run(payload)
    expected_decision, expected_cost = oracle_decision(payload, hazard=hazard)
    assert out.decision == expected_decision, (payload, out.reason)
    if expected_cost is None:
        assert out.estimated_repair_cost is None
    else:
        assert abs(out.estimated_repair_cost - float(expected_cost)) <= 0.01


@PROFILE
@given(cases())
def test_output_invariants(sample):
    payload, _ = sample
    out = run(payload)
    assert out.case_id == payload["case_id"]
    assert out.decision in {"repair", "replace", "escalate"}
    assert 0.0 <= out.confidence <= 1.0
    assert is_one_sentence(out.reason) and "rule D" in out.reason
    if out.decision != "escalate":
        assert out.estimated_repair_cost is not None  # never repair/replace without a cost


@PROFILE
@given(cases())
def test_deterministic(sample):
    payload, _ = sample
    assert run(payload) == run(payload)


@PROFILE
@given(cases(allow_hazard=False, allow_nulls=False))
def test_fully_specified_cases_escalate_only_for_repeat_repairs(sample):
    # With every value present and neutral text, the only possible D5 trigger is D5a.
    payload, _ = sample
    out = run(payload)
    if out.decision == "escalate" and payload["replacement_price"] != 0.0:
        assert payload["prior_repairs_12m"] >= 2 and payload["customer_sentiment"] == "negative"
