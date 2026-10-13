"""Seeded random comparison of the engine against tests/oracle.py (not collected by pytest).

Run from the repo root:  python -m tests.fuzz_oracle [N]
Default N is 20000 with seed 20261013; output lists the first mismatches and a decision count.
"""

import copy
import random
import sys

from app.engine import decide
from app.schemas import DecideRequest
from tests.oracle import oracle_decision
from tests.strategies import FAULTS, HAZARD_TEXT, NEUTRAL_TEXT, PRODUCTS, SENTIMENTS, WARRANTIES

rng = random.Random(20261013)


def maybe(value, p=0.10):
    return None if rng.random() < p else value


def money():
    return rng.randint(0, 2_000_000) / 100


def random_case():
    hazard = rng.random() < 0.1
    payload = {
        "case_id": str(rng.random()),
        "product_category": rng.choice(PRODUCTS),
        "product_age_months": maybe(rng.choice([rng.randint(0, 240), 24, 25, 67, 68, 84, 85, 100, 101])),
        "purchase_price": maybe(money()),
        "replacement_price": maybe(rng.choice([rng.randint(1, 10_000_000) / 100, 0.0, rng.randint(1, 30000)])),
        "warranty_status": rng.choice(WARRANTIES),
        "fault_category": rng.choice(FAULTS),
        "parts": [
            {
                "sku": "s",
                "description": "d",
                "price": maybe(rng.choice([money(), rng.randint(0, 20000)]), 0.05),
                "lead_time_days": maybe(rng.choice([rng.randint(0, 40), 21, 22])),
            }
            for _ in range(rng.randint(0, 4))
        ],
        "labour_hours": maybe(rng.randint(0, 32) / 4, 0.08),
        "labour_rate_per_hour": maybe(rng.randint(1, 200_000) / 100, 0.05),
        "technician_travel_minutes": maybe(rng.choice([rng.randint(0, 300), 120, 121])),
        "prior_repairs_12m": rng.randint(0, 4),
        "customer_sentiment": rng.choice(SENTIMENTS),
        "symptom_text": rng.choice(HAZARD_TEXT if hazard else NEUTRAL_TEXT),
    }
    return payload, hazard


def matches(out, expected_decision, expected_cost) -> bool:
    if out.decision != expected_decision:
        return False
    if expected_cost is None:
        cost_ok = out.estimated_repair_cost is None
    else:
        cost_ok = out.estimated_repair_cost is not None and abs(out.estimated_repair_cost - float(expected_cost)) <= 0.01
    return cost_ok and 0 <= out.confidence <= 1 and out.reason.endswith(".") and ". " not in out.reason


def main(n: int) -> int:
    mismatches = 0
    counts = {}
    for _ in range(n):
        payload, hazard = random_case()
        out = decide(DecideRequest(**copy.deepcopy(payload)))
        expected_decision, expected_cost = oracle_decision(payload, hazard=hazard)
        counts[out.decision] = counts.get(out.decision, 0) + 1
        if not matches(out, expected_decision, expected_cost):
            mismatches += 1
            if mismatches <= 5:
                print("MISMATCH", expected_decision, out.model_dump(), payload)
    print(f"cases={n} mismatches={mismatches} decisions={counts}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 20000))
