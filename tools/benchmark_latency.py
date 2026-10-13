import sys
import time
import statistics
import json
from pathlib import Path
from decimal import Decimal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app
from app.schemas import DecideRequest, DecideResponse
from app.engine import decide
from app.cost import compute_repair_cost
from app.symptoms import analyze

# Payloads for benchmarking
CASES = {
    "Example 1 (Repair D2)": {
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
    "Example 2 (Replace D1b)": {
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
    "Example 3 (Escalate D5)": {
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
        "symptom_text": "water pooling on kitchen floor, door doesn't latch",
    },
    "Hazard Case (D5d Escalate)": {
        "case_id": "C-2004",
        "product_category": "microwave",
        "product_age_months": 12,
        "purchase_price": 15000,
        "replacement_price": 14000,
        "warranty_status": "in_warranty",
        "fault_category": "electrical_or_control_board",
        "parts": [],
        "labour_hours": 1.0,
        "labour_rate_per_hour": 900,
        "technician_travel_minutes": 20,
        "prior_repairs_12m": 0,
        "customer_sentiment": "negative",
        "symptom_text": "sparks and distinct burning smell noticed coming from back vent",
    }
}

def percentile(vals, p):
    k = (len(vals) - 1) * p
    f = int(k)
    c = f + 1
    if c < len(vals):
        return vals[f] + (k - f) * (vals[c] - vals[f])
    return vals[f]

def stats_us(timings):
    t_us = sorted(t * 1e6 for t in timings)
    return {
        "count": len(t_us),
        "mean_us": statistics.mean(t_us),
        "median_us": statistics.median(t_us),
        "p90_us": percentile(t_us, 0.90),
        "p95_us": percentile(t_us, 0.95),
        "p99_us": percentile(t_us, 0.99),
        "min_us": min(t_us),
        "max_us": max(t_us),
        "mean_ms": statistics.mean(t_us) / 1000.0,
        "median_ms": statistics.median(t_us) / 1000.0,
        "p95_ms": percentile(t_us, 0.95) / 1000.0,
        "p99_ms": percentile(t_us, 0.99) / 1000.0,
    }

print("=" * 70)
print("SERVICEWISE LATENCY BENCHMARK")
print("=" * 70)

p1_raw = CASES["Example 1 (Repair D2)"]
p1_obj = DecideRequest.model_validate(p1_raw)

# Warmup
for _ in range(500):
    DecideRequest.model_validate(p1_raw)
    compute_repair_cost([p.price for p in p1_obj.parts], p1_obj.labour_hours, p1_obj.labour_rate_per_hour, p1_obj.technician_travel_minutes)
    analyze(p1_obj.symptom_text, p1_obj.fault_category)
    decide(p1_obj)

N_COMP = 5000

# Benchmark individual components
# A. Pydantic validation
times_val = []
for _ in range(N_COMP):
    t0 = time.perf_counter()
    DecideRequest.model_validate(p1_raw)
    times_val.append(time.perf_counter() - t0)

# B. Cost compute
times_cost = []
for _ in range(N_COMP):
    t0 = time.perf_counter()
    compute_repair_cost([p.price for p in p1_obj.parts], p1_obj.labour_hours, p1_obj.labour_rate_per_hour, p1_obj.technician_travel_minutes)
    times_cost.append(time.perf_counter() - t0)

# C. Symptom analysis
times_symp = []
for _ in range(N_COMP):
    t0 = time.perf_counter()
    analyze(p1_obj.symptom_text, p1_obj.fault_category)
    times_symp.append(time.perf_counter() - t0)

# D. Policy / Engine decision logic
times_eng = []
for _ in range(N_COMP):
    t0 = time.perf_counter()
    decide(p1_obj)
    times_eng.append(time.perf_counter() - t0)

print("\n--- 1. Granular Component Latency (5,000 runs) ---")
print(f"Pydantic Input Validation : Median {stats_us(times_val)['median_us']:.1f} µs | Mean {stats_us(times_val)['mean_us']:.1f} µs")
print(f"Cost Calculation (Decimal): Median {stats_us(times_cost)['median_us']:.1f} µs | Mean {stats_us(times_cost)['mean_us']:.1f} µs")
print(f"Symptom Analyzer (Regex)  : Median {stats_us(times_symp)['median_us']:.1f} µs | Mean {stats_us(times_symp)['mean_us']:.1f} µs")
print(f"Core Decision Engine (All): Median {stats_us(times_eng)['median_us']:.1f} µs | Mean {stats_us(times_eng)['mean_us']:.1f} µs")

# 2. Pure Engine Latency (DecideRequest -> DecideResponse) across test cases
N_ENG = 10000
print(f"\n--- 2. End-to-End Decision Engine Latency ({N_ENG:,} runs per case) ---")
for name, raw in CASES.items():
    obj = DecideRequest.model_validate(raw)
    timings = []
    # Warmup
    for _ in range(500):
        decide(obj)
    for _ in range(N_ENG):
        t0 = time.perf_counter()
        decide(obj)
        timings.append(time.perf_counter() - t0)
    st = stats_us(timings)
    print(f"\n{name}:")
    print(f"  Median: {st['median_us']:.1f} µs ({st['median_ms']:.4f} ms)")
    print(f"  Mean:   {st['mean_us']:.1f} µs ({st['mean_ms']:.4f} ms)")
    print(f"  P95:    {st['p95_us']:.1f} µs ({st['p95_ms']:.4f} ms)")
    print(f"  P99:    {st['p99_us']:.1f} µs ({st['p99_ms']:.4f} ms)")
    print(f"  Min:    {st['min_us']:.1f} µs | Max: {st['max_us']:.1f} µs")

# 3. HTTP API Latency via TestClient (Full ASGI stack)
client = TestClient(app)
N_HTTP = 2000
print(f"\n--- 3. Full HTTP API Endpoint Latency ({N_HTTP:,} requests via TestClient) ---")
for name, raw in CASES.items():
    timings = []
    # Warmup
    for _ in range(100):
        client.post("/decide", json=raw)
    for _ in range(N_HTTP):
        t0 = time.perf_counter()
        resp = client.post("/decide", json=raw)
        timings.append(time.perf_counter() - t0)
        assert resp.status_code == 200
    st = stats_us(timings)
    print(f"\n{name}:")
    print(f"  Median: {st['median_ms']:.3f} ms ({st['median_us']:.1f} µs)")
    print(f"  Mean:   {st['mean_ms']:.3f} ms")
    print(f"  P95:    {st['p95_ms']:.3f} ms")
    print(f"  P99:    {st['p99_ms']:.3f} ms")
    print(f"  Sequential Throughput: ~{int(1.0 / (st['mean_ms'] / 1000.0)):,} req/sec")

print("\n" + "=" * 70)
