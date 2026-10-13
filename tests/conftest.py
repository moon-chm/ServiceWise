import copy
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.engine import decide  # noqa: E402
from app.schemas import DecideRequest  # noqa: E402

# A neutral, fully specified baseline: out of warranty, cheap repair, young unit, no D5 triggers.
# cost = 1000 + 1*1000 + (30/60)*1000 = 2500 -> 25% of 10000; age 12/120 = 10%.
BASE_CASE = {
    "case_id": "T-BASE",
    "product_category": "washing_machine",
    "product_age_months": 12,
    "purchase_price": 12000,
    "replacement_price": 10000,
    "warranty_status": "out_of_warranty",
    "fault_category": "motor_or_drive",
    "parts": [{"sku": "P-1", "description": "part", "price": 1000, "lead_time_days": 5}],
    "labour_hours": 1,
    "labour_rate_per_hour": 1000,
    "technician_travel_minutes": 30,
    "prior_repairs_12m": 0,
    "customer_sentiment": "neutral",
    "symptom_text": "drum does not turn",
}


def make_case(**overrides):
    case = copy.deepcopy(BASE_CASE)
    case.update(overrides)
    return case


def with_cost(cost_total, replacement=10000, travel=0, **overrides):
    """Case whose D0 cost equals cost_total exactly.

    Uses labour 1h at 600/h, so travel costs exactly 10 per minute; one part carries the rest.
    """
    labour = 600
    part = cost_total - labour - travel * 10
    assert part >= 0
    return make_case(
        parts=[{"sku": "P", "description": "p", "price": part, "lead_time_days": 5}],
        labour_hours=1,
        labour_rate_per_hour=600,
        replacement_price=replacement,
        technician_travel_minutes=travel,
        **overrides,
    )


def is_one_sentence(reason):
    """Ends with a period and has no sentence break before it (decimals like 70.1% are fine)."""
    return reason.endswith(".") and not re.search(r"\.\s", reason)


def run(case):
    return decide(DecideRequest(**case))


@pytest.fixture
def base_case():
    return make_case()
