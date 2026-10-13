"""Reference tables and policy thresholds from the brief (Appendix D, E, F)."""

from decimal import Decimal

PRODUCT_CATEGORIES = (
    "washing_machine",
    "refrigerator",
    "dishwasher",
    "oven_or_cooktop",
    "air_conditioner",
    "water_heater",
    "microwave",
)

FAULT_CATEGORIES = (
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
)

WARRANTY_STATUSES = ("in_warranty", "extended", "out_of_warranty", "unknown")
SENTIMENTS = ("negative", "neutral", "positive")

# Appendix E. Expected product life in years.
EXPECTED_LIFE_YEARS = {
    "washing_machine": 10,
    "refrigerator": 12,
    "dishwasher": 9,
    "oven_or_cooktop": 13,
    "air_conditioner": 10,
    "water_heater": 8,
    "microwave": 8,
}

# Appendix D thresholds. Percentages are percent of replacement price / expected life.
D1A_MAX_COST_PCT = Decimal(60)  # replace when cost pct > 60
D1B_MAX_LEAD_DAYS = 21  # replace when any lead time > 21
D2_MAX_COST_PCT = Decimal(50)  # repair requires cost pct <= 50
D2_MAX_AGE_PCT = Decimal(70)  # repair requires age pct <= 70
D3_MIN_TRAVEL_MINUTES = 120  # D3 needs travel > 120
D3_MIN_COST_PCT = Decimal(40)  # D3 needs cost pct > 40
D4_MAX_IN_WARRANTY_AGE_MONTHS = 24  # unknown warranty: age > 24 -> out of warranty
D5_MIN_PRIOR_REPAIRS = 2  # >= 2 prior repairs with negative sentiment -> escalate
D6_NEAR_PP = Decimal(2)  # ratio within +/-2 percentage points of a % threshold

# Heuristic confidence (not calibrated). Base values match the brief's examples.
CONF_REPAIR_OR_COST_RULE = 0.90
CONF_HARD_REPLACE = 0.85  # D1b, D3
CONF_ESCALATE = 0.70
PENALTY_D4_UNKNOWN_WARRANTY = 0.10
PENALTY_D6_NEAR_THRESHOLD = 0.10
PENALTY_ASSUMED_VALUE = 0.05
CONF_MIN = 0.05
CONF_MAX = 0.99
