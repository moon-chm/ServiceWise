"""The three worked examples from the brief, copied verbatim (section 3)."""

import pytest

from tests.conftest import run

EXAMPLES = [
    (
        {
            "case_id": "C-2001",
            "product_category": "washing_machine",
            "product_age_months": 30,
            "purchase_price": 38000,
            "replacement_price": 36000,
            "warranty_status": "out_of_warranty",
            "fault_category": "motor_or_drive",
            "parts": [{"sku": "WM-MTR-114", "description": "Drive motor", "price": 6200, "lead_time_days": 4}],
            "labour_hours": 1.5,
            "labour_rate_per_hour": 900,
            "technician_travel_minutes": 40,
            "prior_repairs_12m": 0,
            "customer_sentiment": "neutral",
            "symptom_text": "drum does not turn, motor hums",
        },
        {"decision": "repair", "estimated_repair_cost": 8150.0, "confidence": 0.9, "rule": "D2"},
    ),
    (
        {
            "case_id": "C-2002",
            "product_category": "refrigerator",
            "product_age_months": 8,
            "purchase_price": 52000,
            "replacement_price": 49000,
            "warranty_status": "in_warranty",
            "fault_category": "not_cooling",
            "parts": [{"sku": "RF-CMP-220", "description": "Compressor", "price": 14500, "lead_time_days": 28}],
            "labour_hours": 2.0,
            "labour_rate_per_hour": 900,
            "technician_travel_minutes": 25,
            "prior_repairs_12m": 0,
            "customer_sentiment": "negative",
            "symptom_text": "fridge warm for 3 days, food spoiled",
        },
        {"decision": "replace", "estimated_repair_cost": 16675.0, "confidence": 0.85, "rule": "D1b"},
    ),
    (
        {
            "case_id": "C-2003",
            "product_category": "dishwasher",
            "product_age_months": 50,
            "purchase_price": 41000,
            "replacement_price": None,
            "warranty_status": "extended",
            "fault_category": "water_leak",
            "parts": [{"sku": "DW-PMP-031", "description": "Drain pump", "price": None, "lead_time_days": 6}],
            "labour_hours": 1.0,
            "labour_rate_per_hour": 900,
            "technician_travel_minutes": 70,
            "prior_repairs_12m": 2,
            "customer_sentiment": "negative",
            "symptom_text": "third leak this year, I want this sorted or taken away",
        },
        {"decision": "escalate", "estimated_repair_cost": None, "confidence": 0.7, "rule": "D5"},
    ),
]


@pytest.mark.parametrize("request_body, expected", EXAMPLES, ids=["example1", "example2", "example3"])
def test_brief_example(request_body, expected):
    out = run(request_body)
    assert out.case_id == request_body["case_id"]
    assert out.decision == expected["decision"]
    assert out.estimated_repair_cost == expected["estimated_repair_cost"]
    assert out.confidence == expected["confidence"]
    assert f"rule {expected['rule']}" in out.reason


def test_example1_reason_matches_brief_wording():
    out = run(EXAMPLES[0][0])
    assert out.reason == (
        "Out of warranty, repair cost 23% of replacement, age within 70% of expected life: rule D2."
    )


def test_example2_reason_matches_brief_wording():
    out = run(EXAMPLES[1][0])
    assert out.reason == "In warranty and part lead time 28 days exceeds the 21-day limit: rule D1b."


def test_example3_reason_names_both_triggers():
    reason = run(EXAMPLES[2][0]).reason
    assert "prior repairs" in reason and "negative sentiment" in reason
    assert "part price missing" in reason
