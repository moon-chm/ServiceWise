"""Adversarial and unusual-but-valid inputs."""

import time

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.symptoms import find_contradiction, find_hazards
from tests.conftest import make_case, run
from tests.oracle import oracle_decision
from tests.strategies import FAULTS, PRODUCTS

client = TestClient(app)


# --- Every product x fault combination, neutral text: decided by policy, never escalated -------


@pytest.mark.parametrize("product", PRODUCTS)
@pytest.mark.parametrize("fault", FAULTS)
@pytest.mark.parametrize("warranty", ["in_warranty", "out_of_warranty"])
def test_unseen_combinations_follow_policy(product, fault, warranty):
    case = make_case(product_category=product, fault_category=fault, warranty_status=warranty,
                     symptom_text="customer reports a fault")
    out = run(case)
    assert out.decision == oracle_decision(case)[0]
    assert out.decision != "escalate"


# --- Extreme but valid values --------------------------------------------------------------------


def test_huge_numbers():
    case = make_case(replacement_price=1e12, labour_rate_per_hour=1e9, labour_hours=1000,
                     product_age_months=10**6, prior_repairs_12m=10**6, technician_travel_minutes=10**6)
    out = run(case)
    assert out.decision in {"repair", "replace", "escalate"} and 0 <= out.confidence <= 1


def test_tiny_replacement_price_replaces():
    out = run(make_case(replacement_price=0.01))
    assert out.decision == "replace"


def test_zero_everything_cost_zero():
    out = run(make_case(parts=[], labour_hours=0, labour_rate_per_hour=0, technician_travel_minutes=0))
    assert out.estimated_repair_cost == 0.0 and out.decision == "repair"


def test_many_parts():
    parts = [{"sku": str(i), "description": "x", "price": 1, "lead_time_days": 1} for i in range(500)]
    assert run(make_case(parts=parts)).estimated_repair_cost == 500 + 1000 + 500


def test_long_text_hazard_at_end_found_quickly():
    text = "the customer described the issue at length. " * 2500 + "Then it started smoking."
    start = time.perf_counter()
    out = run(make_case(symptom_text=text))
    assert out.decision == "escalate" and "smoke" in out.reason
    assert time.perf_counter() - start < 1.0


def test_unicode_and_emoji_text():
    out = run(make_case(symptom_text="Ünit stopped 🙁 — ça ne marche pas"))
    assert out.decision == "repair"


# --- Symptom text traps ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, expected",
    [
        ("No smoke but sparks from the plug", ["sparks"]),
        ("not sparking, but smoking badly", ["smoke"]),
        ('customer said "it caught fire"', ["fire"]),
        ("FIRE!!!", ["fire"]),
        ("checked for gas leaks, none found", []),
        ("got new shock absorbers fitted last year", []),
        ("Smells of gas", ["gas smell"]),
        ("door won’t close and it smells burnt", ["fire"]),
    ],
)
def test_hazard_traps(text, expected):
    assert find_hazards(text) == expected


def test_curly_apostrophe_contradiction():
    assert find_contradiction("door won’t close", "not_cooling") == "door_seal_or_latch"


@pytest.mark.xfail(strict=True, reason="Known limitation: misspellings are not recognised (documented)")
@pytest.mark.parametrize("text", ["sparkes coming out", "smokin from the back"])
def test_misspelled_hazards_known_limitation(text):
    assert find_hazards(text)


# --- Multiple rules colliding -------------------------------------------------------------------------


def test_all_d5_triggers_at_once():
    out = run(make_case(prior_repairs_12m=3, customer_sentiment="negative", labour_hours=None,
                        replacement_price=None, fault_category="not_cooling",
                        symptom_text="door will not close; sparks from the back"))
    assert out.decision == "escalate" and out.estimated_repair_cost is None
    for fragment in ("prior repairs", "cannot be costed", "sparks", "door_seal_or_latch"):
        assert fragment in out.reason


def test_d3_d1b_d4_and_near_threshold_together():
    # unknown warranty age 10 -> in; travel 121 and cost 41% -> D3 replace (also lead 30)
    case = make_case(warranty_status="unknown", product_age_months=10, technician_travel_minutes=121,
                     labour_hours=1, labour_rate_per_hour=600, replacement_price=10000,
                     parts=[{"sku": "a", "description": "a", "price": 2290, "lead_time_days": 30}])
    out = run(case)  # cost = 2290 + 600 + 1210 = 4100 -> 41%
    assert out.decision == "replace" and "rule D3" in out.reason
    assert out.confidence == pytest.approx(0.85 - 0.10 - 0.10)


# --- HTTP-level abuse -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        make_case(parts=[{"price": 10, "lead_time_days": 1, "junk": [1, 2, {"x": None}]}]),
        make_case(symptom_text="x" * 200_000),
        make_case(case_id="'; DROP TABLE cases; --"),
        make_case(symptom_text="<script>alert(1)</script>"),
    ],
)
def test_odd_payloads_handled(payload):
    r = client.post("/decide", json=payload)
    assert r.status_code == 200 and r.json()["case_id"] == payload["case_id"]


@pytest.mark.parametrize(
    "payload",
    [
        make_case(parts=[None]),
        make_case(parts=[{"price": 10, "lead_time_days": 1.5}]),
        make_case(prior_repairs_12m=-1),
        make_case(technician_travel_minutes="far"),
        make_case(case_id=None),
        make_case(symptom_text=["not", "a", "string"]),
    ],
)
def test_invalid_shapes_rejected(payload):
    assert client.post("/decide", json=payload).status_code == 422
