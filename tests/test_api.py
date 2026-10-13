"""HTTP contract tests for /decide, /health and / (run in-process, no network)."""

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import make_case

client = TestClient(app)
RESPONSE_FIELDS = {"case_id", "decision", "estimated_repair_cost", "confidence", "reason"}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_index_served_as_html():
    r = client.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")


def test_decide_response_contract():
    r = client.post("/decide", json=make_case())
    assert r.status_code == 200
    body = r.json()
    assert set(body) == RESPONSE_FIELDS
    assert body["decision"] in {"repair", "replace", "escalate"}
    assert isinstance(body["estimated_repair_cost"], float)
    assert 0 <= body["confidence"] <= 1
    assert isinstance(body["reason"], str) and body["reason"]


@pytest.mark.parametrize("case_id", ["C-2001", "  spaced id  ", "ünïcødé-✓", ""])
def test_case_id_echoed_unchanged(case_id):
    assert client.post("/decide", json=make_case(case_id=case_id)).json()["case_id"] == case_id


def test_null_cost_serialised_as_null():
    body = client.post("/decide", json=make_case(labour_hours=None)).json()
    assert body["estimated_repair_cost"] is None and body["decision"] == "escalate"


def test_all_three_decisions_reachable_over_http():
    seen = {
        client.post("/decide", json=make_case()).json()["decision"],
        client.post("/decide", json=make_case(product_age_months=110)).json()["decision"],
        client.post("/decide", json=make_case(symptom_text="smoke!")).json()["decision"],
    }
    assert seen == {"repair", "replace", "escalate"}


def test_extra_fields_ignored_and_cannot_override():
    body = client.post("/decide", json=make_case(decision="replace", confidence=0.1, foo={"a": 1})).json()
    assert body["decision"] == "repair" and body["confidence"] == 0.9


def test_missing_optional_fields_accepted():
    case = make_case()
    for k in ("purchase_price", "symptom_text", "customer_sentiment", "prior_repairs_12m"):
        del case[k]
    assert client.post("/decide", json=case).status_code == 200


@pytest.mark.parametrize(
    "payload",
    [
        make_case(product_category="toaster"),
        make_case(warranty_status=7),
        make_case(replacement_price="cheap"),
        make_case(labour_hours=-1),
        make_case(parts=[{"price": "x"}]),
        {"case_id": "only-id"},
        [],
        "just a string",
    ],
)
def test_invalid_payload_returns_422(payload):
    r = client.post("/decide", json=payload)
    assert r.status_code == 422
    assert "detail" in r.json()


@pytest.mark.parametrize("raw", ['{"case_id": ', "not json", "", '{"replacement_price": NaN}'])
def test_malformed_json_returns_422(raw):
    r = client.post("/decide", content=raw, headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_nan_in_numeric_field_rejected():
    raw = json.dumps(make_case()).replace('"replacement_price": 10000', '"replacement_price": NaN')
    r = client.post("/decide", content=raw, headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_wrong_method():
    assert client.get("/decide").status_code == 405


def test_brief_example_over_http():
    payload = {
        "case_id": "C-2002", "product_category": "refrigerator", "product_age_months": 8,
        "purchase_price": 52000, "replacement_price": 49000, "warranty_status": "in_warranty",
        "fault_category": "not_cooling",
        "parts": [{"sku": "RF-CMP-220", "description": "Compressor", "price": 14500, "lead_time_days": 28}],
        "labour_hours": 2.0, "labour_rate_per_hour": 900, "technician_travel_minutes": 25,
        "prior_repairs_12m": 0, "customer_sentiment": "negative",
        "symptom_text": "fridge warm for 3 days, food spoiled",
    }
    assert client.post("/decide", json=payload).json() == {
        "case_id": "C-2002",
        "decision": "replace",
        "estimated_repair_cost": 16675.0,
        "confidence": 0.85,
        "reason": "In warranty and part lead time 28 days exceeds the 21-day limit: rule D1b.",
    }


def test_page_is_self_contained_and_uses_real_endpoint():
    html = client.get("/").text
    assert 'fetch("/decide"' in html
    for external in ("http://", "https://", "//cdn", "googleapis"):
        assert external not in html


def test_page_declares_inline_icon():
    # An inline icon stops browsers requesting /favicon.ico, which would log a 404.
    assert '<link rel="icon" href="data:image/svg+xml,' in client.get("/").text
