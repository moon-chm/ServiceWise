"""Request model validation (approved Phase 1 Q8-Q10)."""

import math

import pytest
from pydantic import ValidationError

from app.schemas import DecideRequest
from tests.conftest import make_case


def test_enum_normalisation():
    req = DecideRequest(**make_case(warranty_status=" Out-Of Warranty ", customer_sentiment="NEGATIVE"))
    assert req.warranty_status == "out_of_warranty" and req.customer_sentiment == "negative"


def test_extra_fields_ignored():
    req = DecideRequest(**make_case(unexpected="x", decision="repair"))
    assert not hasattr(req, "unexpected")


def test_defaults_for_omitted_fields():
    case = make_case()
    for k in ("parts", "symptom_text", "prior_repairs_12m", "customer_sentiment", "labour_rate_per_hour",
              "product_age_months", "replacement_price", "technician_travel_minutes"):
        del case[k]
    req = DecideRequest(**case)
    assert req.parts == [] and req.symptom_text == "" and req.prior_repairs_12m == 0
    assert req.customer_sentiment == "neutral" and req.labour_rate_per_hour is None
    assert req.product_age_months is None and req.replacement_price is None


def test_explicit_nulls_take_defaults():
    req = DecideRequest(**make_case(parts=None, symptom_text=None, prior_repairs_12m=None, customer_sentiment=None))
    assert req.parts == [] and req.symptom_text == "" and req.prior_repairs_12m == 0
    assert req.customer_sentiment == "neutral"


@pytest.mark.parametrize(
    "override",
    [
        {"product_category": "toaster"},
        {"warranty_status": "lifetime"},
        {"fault_category": "broken"},
        {"customer_sentiment": "angry"},
        {"replacement_price": -1},
        {"labour_hours": -0.5},
        {"product_age_months": 3.5},
        {"product_age_months": True},
        {"replacement_price": math.nan},
        {"replacement_price": math.inf},
        {"labour_hours": "lots"},
        {"parts": [{"price": -5}]},
        {"parts": "not a list"},
    ],
)
def test_invalid_values_rejected(override):
    with pytest.raises(ValidationError):
        DecideRequest(**make_case(**override))


@pytest.mark.parametrize("field", ["case_id", "product_category", "warranty_status", "fault_category"])
def test_required_fields(field):
    case = make_case()
    del case[field]
    with pytest.raises(ValidationError):
        DecideRequest(**case)
