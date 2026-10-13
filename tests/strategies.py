"""Hypothesis strategies producing valid /decide payloads with labelled symptom text."""

from hypothesis import strategies as st

PRODUCTS = ["washing_machine", "refrigerator", "dishwasher", "oven_or_cooktop",
            "air_conditioner", "water_heater", "microwave"]
FAULTS = ["no_power", "not_heating", "not_cooling", "water_leak", "drainage_or_blockage",
          "noise_or_vibration", "door_seal_or_latch", "control_panel_or_display",
          "electrical_or_control_board", "motor_or_drive", "installation_or_setup", "other"]
WARRANTIES = ["in_warranty", "extended", "out_of_warranty", "unknown"]
SENTIMENTS = ["negative", "neutral", "positive"]

# Text with no hazard and no fault-category cue: can never escalate on its own.
NEUTRAL_TEXT = [
    "", "customer reports a problem with the appliance", "issue started last week",
    "unit stopped working properly", "please send an engineer", "no smoke or sparks seen",
    "intermittent fault, customer unsure when it began", "Bought it from the local store",
]
# Text that states a hazard as present.
HAZARD_TEXT = [
    "sparks from the back panel", "smoke coming out of the vent", "strong gas smell",
    "it gave me an electric shock", "caught fire this morning",
]

money = st.integers(min_value=0, max_value=2_000_000).map(lambda c: c / 100)  # 2 dp, up to 20k
positive_money = st.integers(min_value=1, max_value=10_000_000).map(lambda c: c / 100)  # up to 100k
rate = st.integers(min_value=1, max_value=200_000).map(lambda c: c / 100)  # up to 2k per hour


def rarely_none(strategy, one_in=10):
    """None roughly one time in `one_in`, so escalation does not dominate the samples."""
    return st.integers(0, one_in - 1).flatmap(lambda i: st.none() if i == 0 else strategy)


boundary_ints = lambda *vals: st.sampled_from(list(vals))  # noqa: E731

part = st.fixed_dictionaries(
    {
        "sku": st.text(max_size=8),
        "description": st.text(max_size=20),
        "price": rarely_none(money, 20),
        "lead_time_days": rarely_none(st.one_of(st.integers(0, 40), boundary_ints(21, 22))),
    }
)


@st.composite
def cases(draw, allow_hazard=True, allow_nulls=True):
    """Return (payload, hazard_label). Contradiction is impossible by construction."""
    nullable = rarely_none if allow_nulls else (lambda s: s)
    hazard = allow_hazard and draw(st.integers(0, 9)) == 0
    payload = {
        "case_id": draw(st.text(max_size=12)),
        "product_category": draw(st.sampled_from(PRODUCTS)),
        "product_age_months": draw(nullable(st.one_of(st.integers(0, 240), boundary_ints(24, 25, 67, 68, 84, 85, 100, 101)))),
        "purchase_price": draw(nullable(money)),
        "replacement_price": draw(nullable(st.one_of(positive_money, positive_money, positive_money, st.just(0.0)))),
        "warranty_status": draw(st.sampled_from(WARRANTIES)),
        "fault_category": draw(st.sampled_from(FAULTS)),
        "parts": draw(st.lists(part, max_size=4)),
        "labour_hours": draw(nullable(st.integers(0, 32).map(lambda q: q / 4))),
        "labour_rate_per_hour": draw(nullable(rate)),
        "technician_travel_minutes": draw(nullable(st.one_of(st.integers(0, 300), boundary_ints(120, 121)))),
        "prior_repairs_12m": draw(st.integers(0, 4)),
        "customer_sentiment": draw(st.sampled_from(SENTIMENTS)),
        "symptom_text": draw(st.sampled_from(HAZARD_TEXT if hazard else NEUTRAL_TEXT)),
    }
    if not allow_nulls:
        for p in payload["parts"]:
            if p["price"] is None:
                p["price"] = 1.0
    return payload, hazard
