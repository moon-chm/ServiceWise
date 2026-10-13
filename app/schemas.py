"""Request/response models for POST /decide.

Approved contract choices (Phase 1, Q8-Q10):
- unknown extra properties are ignored;
- omitted nullable fields are null; omitted/null parts, symptom_text, prior_repairs_12m and
  customer_sentiment default to [], "", 0 and "neutral";
- omitted/null labour_rate_per_hour is allowed and makes the cost uncomputable (escalate);
- enum strings are normalised for case, surrounding spaces, inner spaces and hyphens;
- unknown enum values, wrong types, booleans as numbers, NaN/Infinity and negative numbers
  are rejected (HTTP 422).
"""

import re
from typing import Annotated, Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

ProductCategory = Literal[
    "washing_machine",
    "refrigerator",
    "dishwasher",
    "oven_or_cooktop",
    "air_conditioner",
    "water_heater",
    "microwave",
]
FaultCategory = Literal[
    "no_power",
    "not_heating",
    "not_cooling",
    "water_leak",
    "drainage_or_blockage",
    "noise_or_vibration",
    "door_seal_or_latch",
    "control_panel_or_display",
    "electrical_or_control_board",
    "motor_or_drive",
    "installation_or_setup",
    "other",
]
WarrantyStatus = Literal["in_warranty", "extended", "out_of_warranty", "unknown"]
Sentiment = Literal["negative", "neutral", "positive"]
Decision = Literal["repair", "replace", "escalate"]

NonNegFloat = Annotated[float, Field(ge=0, allow_inf_nan=False)]
NonNegInt = Annotated[int, Field(ge=0)]

_NUMERIC_FIELDS = (
    "product_age_months",
    "purchase_price",
    "replacement_price",
    "labour_hours",
    "labour_rate_per_hour",
    "technician_travel_minutes",
    "prior_repairs_12m",
)


def _normalise_enum(value: Any) -> Any:
    if isinstance(value, str):
        return re.sub(r"[\s\-]+", "_", value.strip().lower())
    return value


def _reject_bool(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("boolean is not a valid number")
    return value


class Part(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sku: Optional[str] = None
    description: Optional[str] = None
    price: Optional[NonNegFloat] = None
    lead_time_days: Optional[NonNegInt] = None

    @field_validator("sku", "description", mode="before")
    @classmethod
    def _text_or_number(cls, v: Any) -> Any:
        # Descriptive only; accept numeric SKUs rather than reject the whole case.
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return str(v)
        return v

    @field_validator("price", "lead_time_days", mode="before")
    @classmethod
    def _no_bool(cls, v: Any) -> Any:
        return _reject_bool(v)


class DecideRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    case_id: str
    product_category: ProductCategory
    product_age_months: Optional[NonNegInt] = None
    purchase_price: Optional[NonNegFloat] = None
    replacement_price: Optional[NonNegFloat] = None
    warranty_status: WarrantyStatus
    fault_category: FaultCategory
    parts: List[Part] = Field(default_factory=list)
    labour_hours: Optional[NonNegFloat] = None
    labour_rate_per_hour: Optional[NonNegFloat] = None
    technician_travel_minutes: Optional[NonNegInt] = None
    prior_repairs_12m: NonNegInt = 0
    customer_sentiment: Sentiment = "neutral"
    symptom_text: str = ""

    @field_validator(
        "product_category", "warranty_status", "fault_category", "customer_sentiment", mode="before"
    )
    @classmethod
    def _enum(cls, v: Any) -> Any:
        return _normalise_enum(v)

    @field_validator(*_NUMERIC_FIELDS, mode="before")
    @classmethod
    def _no_bool(cls, v: Any) -> Any:
        return _reject_bool(v)

    @field_validator("parts", mode="before")
    @classmethod
    def _parts_default(cls, v: Any) -> Any:
        return [] if v is None else v

    @field_validator("symptom_text", mode="before")
    @classmethod
    def _text_default(cls, v: Any) -> Any:
        return "" if v is None else v

    @field_validator("prior_repairs_12m", mode="before")
    @classmethod
    def _prior_default(cls, v: Any) -> Any:
        return 0 if v is None else v

    @field_validator("customer_sentiment", mode="before")
    @classmethod
    def _sentiment_default(cls, v: Any) -> Any:
        return "neutral" if v is None else v


class DecideResponse(BaseModel):
    case_id: str
    decision: Decision
    estimated_repair_cost: Optional[float]
    confidence: float = Field(ge=0, le=1)
    reason: str
