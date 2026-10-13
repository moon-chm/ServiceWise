# ServiceWise -- Repair vs Replace Decision Engine

> **Deterministic. Auditable. Sub-millisecond. Zero dependencies at request time.**

A production-grade repair-vs-replace decision service for appliance service cases,
built for the Bruviti Campus Drive 2026 -- Use Case 2.

Given one service case (product, warranty, parts, labour, travel, history, and the
customer's own words), the engine applies a written policy and returns a decision
(`repair`, `replace`, or `escalate`), an exact cost estimate, a confidence score,
and a one-sentence reason that cites the specific rule that decided it.

---

## What makes this different

| Dimension | This project | Typical ML approach |
|---|---|---|
| **Decision logic** | Deterministic rule engine (D0-D6) | Probabilistic model |
| **Latency (engine core)** | **71-97 us median** | 10s-100s of ms (GPU/API) |
| **Network at request time** | None -- fully offline | Often (cloud API call) |
| **Explainability** | Every decision names its rule (`rule D2.`) | Post-hoc attribution |
| **Auditability** | 100% -- deterministic, reproducible | Sampling required |
| **Financial precision** | Python `Decimal` + `ROUND_HALF_UP` | Float arithmetic |
| **Test coverage** | 607 tests, 0 failures | Accuracy metrics only |
| **Cold-start time** | ~0 ms -- pure Python, no model load | Seconds |

> **No ML model. No LLM. No network call. No GPU. No cloud dependency.**
> The decision is pure Python arithmetic and regex over the seven policy rules.

---

## Measured Performance (real benchmarks, offline)

All numbers measured with `time.perf_counter()`, 10 000 iterations per case after 500 warm-up runs.

### Engine core -- `decide(request)` only

| Case | Median | P95 | P99 |
|---|---|---|---|
| Repair -- D2 (Washing Machine) | **70.8 us** | 145.2 us | 236.8 us |
| Replace -- D1b (Refrigerator) | **72.4 us** | 141.6 us | 231.9 us |
| Escalate -- D5 (Dishwasher) | **60.7 us** | 115.8 us | 165.8 us |
| Hazard -- D5d (Microwave) | **97.2 us** | 193.2 us | 303.7 us |

### Component breakdown (5 000 runs each)

| Sub-component | Median |
|---|---|
| Symptom analyzer (regex -- hazard + contradiction) | 38.4 us |
| Pydantic input validation | 9.9 us |
| Cost calculation (Decimal arithmetic) | 3.7 us |

### Full HTTP stack -- `POST /decide` via ASGI TestClient (no real network)

| Case | Median | P99 | Throughput |
|---|---|---|---|
| Repair -- D2 | 4.8 ms | 29.5 ms | ~119 req/sec |
| Replace -- D1b | 4.7 ms | 30.1 ms | ~140 req/sec |
| Escalate -- D5 | 6.1 ms | 31.9 ms | ~104 req/sec |
| Hazard -- D5d | 6.6 ms | 31.0 ms | ~103 req/sec |

**The engine runs 133x faster than a 10 ms SLA target at median.**
The browser UI displays end-to-end round-trip latency (typically 8-12 ms on localhost) after every evaluation.

---

## Install and run

Requires **Python 3.10.1 or newer**.

**Linux / macOS:**
```bash
python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt && \
  .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

**Windows (PowerShell 7 / Command Prompt):**
```powershell
python -m pip install -r requirements.txt; python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open **<http://localhost:8000/>** -- fill in the guided form or load one of three preset cases,
and see the decision, exact cost breakdown, confidence, and the rule that decided it.

---

## API

| Method | Path | Description |
|---|---|---|
| `POST` | `/decide` | Submit one service case, get a decision |
| `GET` | `/health` | `{"status": "ok"}` when the service is ready |
| `GET` | `/` | Interactive single-page UI (zero CDN, zero external requests) |

### Quick example

```bash
curl -s -X POST http://localhost:8000/decide \
  -H "Content-Type: application/json" -d '{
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
  "symptom_text": "drum does not turn, motor hums"
}'
```

**Response:**
```json
{
  "case_id": "C-2001",
  "decision": "repair",
  "estimated_repair_cost": 8150.0,
  "confidence": 0.9,
  "reason": "Out of warranty, repair cost 23% of replacement, age within 70% of expected life: rule D2."
}
```

> **Cost breakdown:** Parts Rs.6200 + Labour (1.5 h x Rs.900) Rs.1350 + Travel (40 min x Rs.900/60) Rs.600 = **Rs.8150.00**
> Computed with exact Decimal arithmetic -- no floating-point rounding.

### Request fields

`case_id` (string), `product_category` (7 values), `product_age_months` (integer or null),
`purchase_price` / `replacement_price` (number or null), `warranty_status`
(`in_warranty`, `extended`, `out_of_warranty`, `unknown`), `fault_category` (12 values),
`parts` (list of `sku`, `description`, `price`, `lead_time_days`), `labour_hours`,
`labour_rate_per_hour`, `technician_travel_minutes`, `prior_repairs_12m`, `customer_sentiment`
(`negative`, `neutral`, `positive`), `symptom_text`.

**Input tolerance:** enum values are normalised -- `"Out-of Warranty"`, `"out of warranty"`, and
`"out_of_warranty"` all resolve correctly. Extra fields are silently ignored. HTTP 422 is returned
for missing required fields, unknown enum values, negative numbers, or malformed JSON.

---

## Decision logic (policy D0-D6)

Rules are applied in strict precedence order. Every response cites the rule that decided it.

```
D0  Compute exact repair cost:
      parts_total + (labour_hours x rate) + (travel_min / 60 x rate)

D5  Escalate immediately if any of:
      - Safety hazard in symptom text (sparks, smoke, gas smell, electric shock, fire)
      - 2+ prior repairs in 12 months AND negative customer sentiment
      - Any cost input is missing (part price, labour hours, or labour rate)
      - Symptom text contradicts the declared fault_category

D4  Warranty normalisation:
      unknown warranty -> out_of_warranty if age > 24 months, else in_warranty

D3  Travel > 120 min AND repair cost > 40% of replacement price -> replace

D1  In warranty or extended warranty:
      D1b  Any part lead time > 21 days -> replace   (wins over D1a)
      D1a  Repair cost > 60% of replacement -> replace
      else -> repair

D2  Out of warranty:
      cost <= 50% of replacement AND age <= 70% of expected product life -> repair
      else -> replace

D6  Borderline confidence:
      ratio within +/-2 pp of the threshold -> lower confidence
      (never changes the decision, only the confidence score)
```

**Missing values:** if a null field (replacement price, age) could flip the outcome, the case
escalates. If every possible value yields the same decision, it is returned with reduced confidence.

---

## Tests

607 tests, all offline. Run with:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

**Test categories:**

| Category | What it covers |
|---|---|
| Unit + boundary | Each rule at, below, and above every numeric threshold |
| Precedence | Rules D0-D6 applied in correct strict order |
| API contract | HTTP 200 / 422 / 400 shapes, field presence, enum normalisation |
| Fuzzing + adversarial | Random and adversarial inputs; Hypothesis property-based tests |
| Metamorphic | Monotonicity: higher cost -> same or worse decision |
| Oracle regression | 20 000 random cases cross-checked against an independent reimplementation |
| Symptom dataset | 186-record labelled corpus; precision / recall regression floors enforced |
| Page logic (JS) | 22 Node.js tests for bidirectional form sync (skipped if Node is absent) |

Expected results come from hand calculation or from `tests/oracle.py` --
an independent reimplementation of the policy used to validate the main engine.

> **Python 3.10.0 note:** Hypothesis fails due to a CPython dataclass bug fixed in 3.10.1.
> Use `py -3.14 -m venv .venv` to create a virtual environment with a newer interpreter.

---

## Architecture

```
app/
  main.py        HTTP layer only -- /decide, /health, /  (no policy logic here)
  engine.py      Orchestrates rules D0-D6, sets confidence, writes the reason string
  policy.py      Rules D1-D5 as pure stateless functions
  cost.py        D0 cost formula -- exact Decimal arithmetic, ROUND_HALF_UP
  symptoms.py    Hazard and contradiction detection -- rule-based regex, zero ML
  schemas.py     Pydantic v2 request/response models, enum normalisation, validation
  constants.py   All thresholds, product lifespans, allowed enums, confidence values
  static/        index.html -- self-contained SPA, zero CDN, zero external requests

tests/           607 tests, oracle, fuzz runner, challenge set v1, symptom dataset v2
tools/datagen/   Offline dev tools: dataset generation, scoring, evaluation (never used by the service)
```

**Design principles:**

- **Separation of concerns:** `main.py` handles HTTP; `engine.py` orchestrates rules; `policy.py`
  and `cost.py` are pure functions with no I/O or side effects.
- **Determinism:** identical inputs always produce identical outputs. No randomness, no sampling.
- **Decimal arithmetic:** cost and ratio comparisons use Python `Decimal` throughout -- thresholds
  are exact and reproducible regardless of platform.
- **Zero runtime model:** the decision path imports nothing optional and loads no file at startup.

---

## Further reading

- [NOTES.md](NOTES.md) -- open interpretations in the policy brief and how they were resolved
- [POLICY_COVERAGE.md](POLICY_COVERAGE.md) -- which test covers which rule
- [DATA.md](DATA.md) -- how the test data and symptom dataset were created
- [AI.md](AI.md) -- AI-assisted development and full tool disclosure
