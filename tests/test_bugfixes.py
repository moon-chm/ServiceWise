"""Regression tests for audit findings B1-B4 (2026-10-13). Hand-written; no dataset records used."""

import math

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.symptoms import find_contradiction, find_hazards
from tests.conftest import make_case

client = TestClient(app)


def _part(price):
    return [{"sku": "P", "description": "p", "price": price, "lead_time_days": 1}]


# --- B1: very large but valid numbers must not cause HTTP 500 --------------------------------------


@pytest.mark.parametrize("price", [1e25, 1e26, 1e27, 1e100, 1.7e308])
def test_b1_huge_part_price_is_costed_not_crashed(price):
    r = client.post("/decide", json=make_case(parts=_part(price)))
    assert r.status_code == 200
    body = r.json()
    assert body["estimated_repair_cost"] == pytest.approx(price + 1000 + 500, rel=1e-12)
    assert body["decision"] == "replace"  # far above any threshold
    assert body["reason"].endswith(".") and ". " not in body["reason"]


@pytest.mark.parametrize(
    "override",
    [
        {"parts": _part(1.7e308) + _part(1.7e308)},  # sum exceeds the largest JSON number
        {"labour_hours": 1e200, "labour_rate_per_hour": 1e200},  # product exceeds it
    ],
)
def test_b1_cost_too_large_to_represent_escalates_with_null_cost(override):
    r = client.post("/decide", json=make_case(**override))
    assert r.status_code == 200
    body = r.json()
    assert body["decision"] == "escalate" and body["estimated_repair_cost"] is None
    assert "too large to represent" in body["reason"]


def test_b1_normal_rounding_unchanged():
    # 1000.005 + 1000 + 500 -> rounds half up to 2500.01
    r = client.post("/decide", json=make_case(parts=_part(1000.005)))
    assert r.json()["estimated_repair_cost"] == 2500.01


@pytest.mark.parametrize("raw", ['NaN', 'Infinity', '-Infinity', '1e400'])
def test_b1_non_finite_inputs_still_rejected(raw):
    body = '{"case_id":"X","product_category":"microwave","warranty_status":"in_warranty",' \
           '"fault_category":"other","replacement_price":' + raw + '}'
    r = client.post("/decide", content=body, headers={"content-type": "application/json"})
    assert r.status_code == 422


def test_b1_response_cost_is_always_finite_json():
    r = client.post("/decide", json=make_case(parts=_part(1.7e308)))
    cost = r.json()["estimated_repair_cost"]
    assert cost is None or math.isfinite(cost)


# --- B2: "shocked"/"shocking" in the everyday sense is not an electric shock -----------------------


@pytest.mark.parametrize(
    "text",
    [
        "I was shocked by the repair quote",
        "the bill was shocking",
        "we were shocked at the price",
        "the customer was shocked at the final repair bill",
        "nothing shocked us when we touched the door",
    ],
)
def test_b2_everyday_shocked_is_not_a_hazard(text):
    assert find_hazards(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "I got a shock when I touched the door",
        "my son was shocked by the washer",
        "it shocked me when I opened it",
        "felt the shock right away",
        "shock on water heater during power cut",
        "electric shock from the tap",
        "touching the casing gives a small shock",
        "experienced a shock from the microwave",
        "shocked on contact with the AC unit",
        "touch = shock",
    ],
)
def test_b2_genuine_electric_shock_still_detected(text):
    assert "electric shock" in find_hazards(text)


def test_b2_api_does_not_escalate_a_shocking_bill():
    r = client.post("/decide", json=make_case(symptom_text="drum does not turn and I was shocked by the repair quote"))
    assert r.json()["decision"] != "escalate"


# --- B3: Hinglish "hum" ("we") is not motor humming ------------------------------------------------


@pytest.mark.parametrize(
    "text, stated",
    [
        ("hum ne machine on ki par kuch nahi hua", "no_power"),
        ("hum log ghar par nahi the, display blank hai", "control_panel_or_display"),
    ],
)
def test_b3_hinglish_we_is_not_a_motor_cue(text, stated):
    assert find_contradiction(text, stated) is None


@pytest.mark.parametrize(
    "text, stated, expected",
    [
        ("the motor hums but the drum does not turn", "no_power", "motor_or_drive"),
        ("there is a low hum and the fan won't spin", "no_power", "motor_or_drive"),
        ("loud humming noise from the unit", "water_leak", "noise_or_vibration"),
    ],
)
def test_b3_real_motor_hum_still_recognised(text, stated, expected):
    assert find_contradiction(text, stated) == expected


# --- B4: recurring or conditional reports are observations; possibilities are not ---------------------


@pytest.mark.parametrize(
    "text, hazard",
    [
        ("smoke comes out if I run it for ten minutes", "smoke"),
        ("smoke will come out whenever I start it", "smoke"),
        ("it sparks if I plug it in", "sparks"),
        ("every time I switch it on there is a burning smell", "fire"),
        ("it smells of gas whenever the oven is on", "gas smell"),
    ],
)
def test_b4_recurring_or_conditional_reports_count(text, hazard):
    assert hazard in find_hazards(text)


@pytest.mark.parametrize(
    "text",
    [
        "worried it might catch fire in the future",
        "if it starts smoking I will unplug it",
        "please check if there is any smoke",
        "it could give a shock whenever someone touches it",
        "I am afraid sparks will fly every time it rains",
    ],
)
def test_b4_possibilities_and_worries_still_do_not_count(text):
    assert find_hazards(text) == []


# --- S1: English negation stated after the hazard word (second audit) --------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "smoke never comes out, just noisy",
        "sparks never appeared",
        "smoke doesn't come out but it is noisy",
        "the smell of gas is gone now",
        "burning smell has not been noticed",
    ],
)
def test_s1_non_occurrence_after_the_word_is_not_a_hazard(text):
    assert find_hazards(text) == []


@pytest.mark.parametrize(
    "text, hazard",
    [("smoke is still coming out", "smoke"), ("sparks came out of the plug", "sparks"),
     ("the gas smell is strong near the hob", "gas smell")],
)
def test_s1_ongoing_hazards_still_count(text, hazard):
    assert hazard in find_hazards(text)


# --- S2: people smoking / non-smoking are not appliance smoke ----------------------------------------


@pytest.mark.parametrize(
    "text",
    ["the technician was smoking outside", "non-smoking household", "smell of cigarette smoke in the room"],
)
def test_s2_people_smoking_is_not_a_hazard(text):
    assert find_hazards(text) == []


@pytest.mark.parametrize("text", ["the oven was smoking badly", "smoke coming from the microwave"])
def test_s2_appliance_smoke_still_counts(text):
    assert "smoke" in find_hazards(text)


# --- S3: "tingling" only as a felt sensation --------------------------------------------------------


def test_s3_tingling_noise_is_not_a_shock():
    assert find_hazards("heater gives a tingling noise") == []


@pytest.mark.parametrize(
    "text",
    [
        "felt a tingling when touching the door",
        "i felt like an unusual tingling sensation",
        "tingling in my fingers after using it",
        "tingling when I touch the casing",
        "mujhe thoda sa tingling feel hua tha",
    ],
)
def test_s3_felt_tingling_is_a_shock(text):
    assert "electric shock" in find_hazards(text)


# --- S4: very large symptom text stays inside the one-second budget -----------------------------------


def test_s4_one_megabyte_text_is_fast_end_to_end():
    import time

    text = "it started smoking. " + "customer explains the issue. " * 36000  # ~1 MB
    start = time.perf_counter()
    r = client.post("/decide", json=make_case(symptom_text=text))
    elapsed = time.perf_counter() - start
    assert r.status_code == 200 and r.json()["decision"] == "escalate"  # hazard near the start is found
    assert elapsed < 1.0


def test_s4_analysis_limit_is_documented_constant():
    from app.symptoms import MAX_ANALYSED_CHARS

    assert MAX_ANALYSED_CHARS == 200_000
    text = "customer explains the issue. " * 6000 + "then it started smoking."  # ~174 KB, under the limit
    assert len(text) < MAX_ANALYSED_CHARS and "smoke" in find_hazards(text)
