# ServiceWise — Repair vs Replace Decision Engine

> **Deterministic · Auditable · Sub-millisecond · Fully offline**

ServiceWise decides whether a broken appliance should be **repaired**, **replaced**, or
**escalated** to a human. It was built for Bruviti Campus Drive 2026, Use Case 2.

You send it one service case: product, warranty, parts, labour, travel, repair history, and
the customer's own description of the problem. It returns:

- a **decision**: `repair`, `replace`, or `escalate`
- the **exact repair cost**
- a **confidence** score
- a one-sentence **reason** that names the policy rule behind the decision

There is no ML model, no LLM, no network call, and no GPU. Every decision comes from plain
Python arithmetic and regex rules, so the same input always gives the same output.

---

## At a glance

All figures below were measured on one laptop (Intel Core 7 240H, 16 threads, 24 GB RAM,
Windows 11, Python 3.14.0). See [Performance](#performance) and [Quality](#quality-and-accuracy)
for the full breakdown and how to reproduce each one.

| Metric | Result |
|---|---|
| Decision engine latency (median) | **0.04–0.06 ms** (38–60 µs) |
| Real HTTP request over TCP (median, one client) | **0.80 ms** |
| Sustained throughput, single worker | **~1,200 requests/s** |
| Server start-up (launch to first healthy response) | **0.58 s** |
| Server memory (resident) | **~62 MB** |
| Automated tests | **627** (625 pass, 2 expected failures), 88 s |
| Code coverage of `app/` | **99%** (512 of 515 statements) |
| Engine vs independent oracle | **20,000 / 20,000** random cases agree, 0 mismatches |
| Hazard detection, validation split | Precision **0.922**, recall **0.922** |
| Hazard detection, held-out locked split | Precision **0.890**, recall **0.898** |
| Runtime dependencies | **4** (FastAPI, Starlette, Uvicorn, Pydantic) |
| Application code | **1,158 lines** across 7 modules |

---

## Contents

1. [Quick start](#quick-start)
2. [Step-by-step setup](#step-by-step-setup)
3. [Using the app](#using-the-app)
4. [API reference](#api-reference)
5. [How decisions are made](#how-decisions-are-made)
6. [Running the tests](#running-the-tests)
7. [Quality and accuracy](#quality-and-accuracy)
8. [Performance](#performance)
9. [Project structure](#project-structure)
10. [Troubleshooting](#troubleshooting)
11. [Further reading](#further-reading)

---

## Quick start

You need **Python 3.10.1 or newer**. Then, from the project folder:

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --port 8000
```

Open **<http://localhost:8000/>** in your browser.

---

## Step-by-step setup

### 1. Check your Python version

```bash
python --version      # Windows
python3 --version     # macOS / Linux
```

You need **3.10.1 or newer**. Python 3.10.0 has a dataclass bug that breaks the test suite.
Get a newer version from <https://www.python.org/downloads/> if needed.
On Windows, `python` may point to an older install. Run `py -0p` to list every installed
version, and create the environment with the `py` launcher instead, e.g. `py -3.14 -m venv .venv`.

### 2. Get the code

Clone the repository, or copy the project folder, then open a terminal in it:

```bash
git clone <repository-url> ServiceWise
cd ServiceWise
```

### 3. Create a virtual environment

This keeps the project's packages separate from the rest of your system.

| OS | Command |
|---|---|
| Windows | `py -3 -m venv .venv` (uses the newest installed Python) |
| macOS / Linux | `python3 -m venv .venv` |

> **If a `.venv` folder already exists, don't run this again with a different Python version.**
> The packages inside are compiled for the original version and will stop loading.
> To switch versions, delete `.venv` first and then recreate it.

### 4. Activate it (optional but convenient)

| OS / shell | Command |
|---|---|
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |
| Windows Command Prompt | `.venv\Scripts\activate.bat` |
| macOS / Linux | `source .venv/bin/activate` |

Once activated, `python` and `pip` point to the virtual environment, and the commands
below work the same on every OS. To leave it later, run `deactivate`.

> If you skip activation, replace `python` below with `.venv\Scripts\python` (Windows)
> or `.venv/bin/python` (macOS / Linux).

### 5. Install dependencies

```bash
python -m pip install -r requirements.txt
```

This installs FastAPI, Starlette, Uvicorn, and Pydantic, the only runtime dependencies.

### 6. Start the server

```bash
python -m uvicorn app.main:app --port 8000
```

You should see `Uvicorn running on http://127.0.0.1:8000`. Press **Ctrl+C** to stop it.

To let other machines on your network reach it, add `--host 0.0.0.0`.
For auto-reload while editing code, add `--reload`.

### 7. Check that it works

- Browser: open <http://localhost:8000/>
- Health check: open <http://localhost:8000/health>. It should show `{"status":"ok"}`
- Interactive API docs (from FastAPI): <http://localhost:8000/docs>

---

## Using the app

The web page at `/` has two ways to enter a case:

- **Guided form**: fill in the fields, or load one of the three preset cases.
- **JSON editor**: edit the raw request directly. The form and editor stay in sync.

After you click evaluate, the page shows the decision, the cost breakdown, the confidence,
the rule that decided it, and the round-trip latency.

The page is a single self-contained file. It loads nothing from a CDN or any outside source,
so it works with no internet connection.

---

## API reference

| Method | Path | Description |
|---|---|---|
| `POST` | `/decide` | Submit one service case and get a decision |
| `GET` | `/health` | Returns `{"status": "ok"}` when the service is ready |
| `GET` | `/` | The interactive web page |

### Example request

**macOS / Linux / Git Bash**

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

**Windows PowerShell**

```powershell
$body = @{
  case_id = "C-2001"; product_category = "washing_machine"; product_age_months = 30
  purchase_price = 38000; replacement_price = 36000; warranty_status = "out_of_warranty"
  fault_category = "motor_or_drive"
  parts = @(@{ sku = "WM-MTR-114"; description = "Drive motor"; price = 6200; lead_time_days = 4 })
  labour_hours = 1.5; labour_rate_per_hour = 900; technician_travel_minutes = 40
  prior_repairs_12m = 0; customer_sentiment = "neutral"
  symptom_text = "drum does not turn, motor hums"
} | ConvertTo-Json -Depth 3

Invoke-RestMethod -Method Post -Uri http://localhost:8000/decide -ContentType "application/json" -Body $body
```

### Example response

```json
{
  "case_id": "C-2001",
  "decision": "repair",
  "estimated_repair_cost": 8150.0,
  "confidence": 0.9,
  "reason": "Out of warranty, repair cost 23% of replacement, age within 70% of expected life: rule D2."
}
```

How the cost is calculated:

| Item | Calculation | Amount |
|---|---|---|
| Parts | Drive motor | ₹6,200 |
| Labour | 1.5 h × ₹900 | ₹1,350 |
| Travel | 40 min × ₹900 / 60 | ₹600 |
| **Total** | | **₹8,150** |

All money is calculated with exact `Decimal` arithmetic, so there are no floating-point
rounding errors.

### Request fields

| Field | Type | Allowed values / notes |
|---|---|---|
| `case_id` | string | Any identifier |
| `product_category` | string | One of 7 product types, e.g. `washing_machine`, `refrigerator` |
| `product_age_months` | integer or null | |
| `purchase_price` | number or null | |
| `replacement_price` | number or null | |
| `warranty_status` | string | `in_warranty`, `extended`, `out_of_warranty`, `unknown` |
| `fault_category` | string | One of 12 fault types, e.g. `motor_or_drive` |
| `parts` | list | Each item has `sku`, `description`, `price`, `lead_time_days` |
| `labour_hours` | number | |
| `labour_rate_per_hour` | number | |
| `technician_travel_minutes` | number | |
| `prior_repairs_12m` | integer | Repairs in the last 12 months |
| `customer_sentiment` | string | `negative`, `neutral`, `positive` |
| `symptom_text` | string | The customer's own description |

The full list of allowed values is in [`app/constants.py`](app/constants.py).

**Input tolerance**

- Enum values are normalised: `"Out-of Warranty"`, `"out of warranty"`, and
  `"out_of_warranty"` are all accepted.
- Extra fields are ignored.
- **HTTP 422** is returned for missing required fields, unknown enum values,
  negative numbers, or malformed JSON.

---

## How decisions are made

Rules are checked in a fixed order. The first rule that applies decides the case, and the
response always names it.

| Step | Rule | What it does |
|---|---|---|
| 1 | **D0** | Calculate the repair cost: parts + (labour hours × rate) + (travel minutes ÷ 60 × rate) |
| 2 | **D5** | **Escalate** if there is a safety hazard (sparks, smoke, gas smell, shock, fire), **or** 2+ repairs in 12 months with negative sentiment, **or** a missing cost input, **or** symptoms that contradict the stated fault |
| 3 | **D4** | If warranty is `unknown`: treat as out of warranty when older than 24 months, otherwise in warranty |
| 4 | **D3** | **Replace** if travel is over 120 min **and** repair cost is over 40% of the replacement price |
| 5 | **D1** | In warranty / extended: **replace** if any part takes over 21 days (D1b) or repair costs over 60% of replacement (D1a), otherwise **repair** |
| 6 | **D2** | Out of warranty: **repair** if cost ≤ 50% of replacement **and** age ≤ 70% of expected life, otherwise **replace** |
| 7 | **D6** | If the cost ratio is within ±2 percentage points of a threshold, lower the confidence. This never changes the decision |

**Missing values:** if a missing field (such as replacement price or age) could change the
outcome, the case is escalated. If every possible value gives the same decision, that decision
is returned with lower confidence.

---

## Running the tests

Install the development dependencies once, then run pytest:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Expected result, in about **90 seconds**, fully offline:

```
625 passed, 2 xfailed
```

The two `xfail`s are known edge cases that are documented and deliberately left unfixed.

Useful variations:

```bash
python -m pytest -q                       # compact output
python -m pytest tests/test_policy.py     # one file only
python -m pytest --cov=app                # with a coverage report
python -m tests.fuzz_oracle               # 20,000-case oracle comparison (not part of pytest)
```

### What the 627 tests cover

| Test file | Tests | What it checks |
|---|---:|---|
| `test_adversarial.py` | 197 | Unusual inputs: every product × fault × warranty combination, huge numbers, Unicode, hazard traps, malformed payloads |
| `test_symptoms.py` | 82 | Hazard and contradiction detection, phrase by phrase |
| `test_bugfixes.py` | 65 | Regression tests for audit findings B1–B4 |
| `test_symptom_challenge.py` | 52 | Hand-written challenge set v1 (34 hazard, 18 contradiction phrases) |
| `test_policy.py` | 39 | Each rule at, below, and above every numeric threshold |
| `test_ui_logic.py` | 38 | Page logic in Node.js: form/JSON sync, rule tags, cost preview, what-if and CSV import checked against the real engine (skipped if Node isn't installed) |
| `test_api.py` | 28 | HTTP 200 / 400 / 422 responses, fields, enum normalisation |
| `test_precedence.py` | 24 | Rules applied in the correct order |
| `test_confidence.py` | 22 | Confidence values, including the borderline (D6) adjustments |
| `test_schemas.py` | 21 | Request validation and input normalisation |
| `test_cost.py` | 12 | Exact repair-cost arithmetic and rounding |
| `test_ui_page.py` | 15 | Page structure, safe HTML, self-contained, and every Evals figure matches the repository's result files |
| `test_metamorphic.py` | 8 | A higher cost never gives a better decision |
| `test_examples.py` | 6 | The three worked examples from the brief, verbatim |
| `test_symptom_dataset_regression.py` | 5 | Dataset hashes and minimum precision / recall floors |
| `test_symptom_properties.py` | 5 | Property-based tests for the symptom analyser |
| `test_properties.py` | 4 | Property-based tests checked against the independent oracle |
| `test_api_fuzz.py` | 4 | Random JSON, mutated fields and raw bytes always give 200 or 422, never a crash |
| **Total** | **627** | |

The property-based tests (Hypothesis) generate about **5,500 random cases** on each run,
with a fixed seed so every run is reproducible.

---

## Quality and accuracy

### Code coverage

`python -m pytest --cov=app`

| Module | Statements | Coverage |
|---|---:|---:|
| `constants.py` | 23 | 100% |
| `cost.py` | 27 | 100% |
| `main.py` | 23 | 100% |
| `policy.py` | 92 | 100% |
| `engine.py` | 121 | 99% |
| `schemas.py` | 73 | 99% |
| `symptoms.py` | 156 | 99% |
| **Total** | **515** | **99%** (3 lines uncovered) |

### Decision correctness: independent oracle

`tests/oracle.py` is a separate, from-scratch implementation of the policy. The fuzz runner
sends both implementations 20,000 random cases, including missing values and inputs sitting
exactly on each threshold, and compares the decision and the cost.

`python -m tests.fuzz_oracle`

| Cases | Mismatches | Repair | Replace | Escalate |
|---:|---:|---:|---:|---:|
| 20,000 | **0** | 1,419 | 7,476 | 11,105 |

### Symptom analysis: hazards and contradictions

The symptom analyser reads the customer's text and flags **safety hazards** (sparks, smoke,
gas, shock, fire) and **contradictions** (symptoms that don't match the declared fault).
It was measured on a 2,302-record labelled dataset (English and Hinglish) split three ways:

| Split | Records | Purpose |
|---|---:|---|
| dev | 1,335 | Used to tune the rules |
| val | 326 | Checked once per change, never tuned on |
| locked | 641 | Held out, opened exactly **once** with pass criteria fixed beforehand |

**Current analyser** (re-measured for this README):

| Split | Hazard precision | Hazard recall | Hazard false-alarm rate | Contradiction precision | Contradiction recall |
|---|---:|---:|---:|---:|---:|
| dev | 0.955 | 0.932 | 2.3% | 0.990 | 0.948 |
| val | 0.922 | 0.922 | 4.3% | 0.878 | 0.915 |

**Locked split, single evaluation** (before vs after rule tuning):

| Signal | Precision | Recall | False-alarm rate |
|---|---|---|---|
| Hazard | 0.727 → **0.890** | 0.676 → **0.898** | 13.7% → **6.0%** |
| Contradiction | 0.899 → **0.957** | 0.710 → **0.890** | 6.6% → **3.3%** |

The locked figures come from before the later audit fixes; the locked split was deliberately
not re-scored. All of this data is synthetic, so treat it as evidence that the rules work,
not as a forecast of real-world accuracy. On the locked split, gas-smell recall is 0.66 and
Hinglish hazard recall is 0.72, compared with 0.95 for English: these are the known weak spots.
[DATA.md](DATA.md) has the full methodology and limitations.

---

## Performance

**Test machine:** Intel Core 7 240H (16 threads), 24 GB RAM, Windows 11, Python 3.14.0.
Your numbers will vary with hardware, but the proportions should be similar.

### 1. Decision engine only

The `decide(request)` call itself, with no HTTP. 10,000 runs per case after 500 warm-up runs.

| Case | Median | Mean | P95 | P99 |
|---|---:|---:|---:|---:|
| Repair (D2, washing machine) | **47.1 µs** | 48.4 µs | 54.7 µs | 73.6 µs |
| Replace (D1b, refrigerator) | **47.0 µs** | 48.0 µs | 53.2 µs | 61.0 µs |
| Escalate (D5, dishwasher) | **38.1 µs** | 38.6 µs | 41.3 µs | 49.5 µs |
| Hazard (D5d, microwave) | **59.6 µs** | 61.3 µs | 65.7 µs | 76.4 µs |

1 ms = 1,000 µs, so a decision takes about **one-twentieth of a millisecond**.

### 2. Where the time goes

5,000 runs each.

| Step | Median | Share of a decision |
|---|---:|---:|
| Symptom analyser (regex) | 25.2 µs | ~52% |
| Pydantic input validation | 6.6 µs | separate (runs before `decide`) |
| Cost calculation (`Decimal`) | 2.4 µs | ~5% |
| Whole decision | 48.5 µs | 100% |

### 3. Real HTTP server over TCP

A real `uvicorn` server (one worker, default settings) on `127.0.0.1`, with requests sent
by `httpx` over a keep-alive connection. 5,000 requests per row after 300 warm-up requests.

| Endpoint | Median | P95 | P99 | Throughput |
|---|---:|---:|---:|---:|
| `GET /health` | 0.55 ms | 0.80 ms | 0.95 ms | ~1,690 req/s |
| `POST /decide` | **0.80 ms** | 1.05 ms | 1.27 ms | **~1,200 req/s** |

### 4. Under concurrent load

The same server, 5,000 `POST /decide` requests sent concurrently from a single `httpx` async
client on the same machine.

| Concurrent requests | Median | P95 | P99 | Throughput |
|---:|---:|---:|---:|---:|
| 10 | 7.5 ms | 13.1 ms | 20.2 ms | **~1,210 req/s** |
| 50 | 62 ms | 380 ms | 610 ms | ~440 req/s |

One worker reaches its limit at about 1,200 requests/s. Beyond that, extra requests queue,
so latency rises. Because the client shares the CPU with the server, the 50-request row is a
pessimistic figure. To scale up, run more workers, e.g. `--workers 4`. The engine keeps no
state, so workers need no coordination.

### 5. Start-up and footprint

| Metric | Result |
|---|---:|
| Launch to first healthy `/health` response | 0.58 s |
| Server memory (resident, after the load test) | ~62 MB |
| `/decide` response size | 190 bytes |
| Web page size (`/`, everything inlined) | 68 KB |
| Runtime dependencies | 4 packages |

### 6. Inside the Python test client

These are the numbers `tools/benchmark_latency.py` prints. They go through FastAPI's in-process
`TestClient`, which adds its own overhead, so they are slower than the real server above.
2,000 requests per case.

| Case | Median | P95 | P99 |
|---|---:|---:|---:|
| Repair (D2) | 2.14 ms | 4.30 ms | 20.5 ms |
| Replace (D1b) | 2.61 ms | 16.6 ms | 26.9 ms |
| Escalate (D5) | 1.77 ms | 2.39 ms | 17.4 ms |
| Hazard (D5d) | 1.85 ms | 2.45 ms | 17.9 ms |

### Reproduce these numbers

```bash
python tools/benchmark_latency.py     # sections 1, 2 and 6
python -m pytest --cov=app            # coverage
python -m tests.fuzz_oracle           # oracle comparison
```

Sections 3–5 came from a separate load-test script run against a live server (not included
in the repo). Any HTTP load tool (`hey`, `wrk`, `locust`) pointed at
`POST http://127.0.0.1:8000/decide` will give comparable figures.

### Compared with a typical ML approach

| | ServiceWise | Typical ML / LLM service |
|---|---|---|
| Decision logic | Fixed rules (D0–D6) | Probabilistic |
| Decision latency | ~0.05 ms | Tens to hundreds of ms |
| Network needed | No | Often (cloud API) |
| Explanation | Every answer names its rule | Added afterwards, if at all |
| Reproducible | Always, bit-for-bit | Not guaranteed |
| Money arithmetic | Exact `Decimal` | Floating point |
| Start-up | 0.58 s, no model to load | Seconds to minutes |
| Memory | ~62 MB | Hundreds of MB to many GB |

---

## Project structure

```
ServiceWise/
├── app/
│   ├── main.py         HTTP layer: /decide, /health, /  (no policy logic)
│   ├── engine.py       Runs rules D0–D6, sets confidence, writes the reason
│   ├── policy.py       Rules D1–D5 as pure functions
│   ├── cost.py         D0 cost formula, exact Decimal arithmetic
│   ├── symptoms.py     Hazard and contradiction detection (regex, no ML)
│   ├── schemas.py      Pydantic request/response models and validation
│   ├── constants.py    Thresholds, product lifespans, allowed values
│   └── static/
│       └── index.html  Self-contained web page
├── tests/              627 tests, oracle, fuzz runner, 2,302-record symptom dataset
├── tools/
│   ├── benchmark_latency.py   Latency benchmark
│   └── datagen/               Offline dataset tools (never used by the service)
├── requirements.txt        Runtime dependencies
└── requirements-dev.txt    Test dependencies
```

**Design principles**

- **Separation of concerns:** `main.py` only handles HTTP. `policy.py` and `cost.py` are pure
  functions with no I/O.
- **Deterministic:** the same input always gives the same output.
- **Exact arithmetic:** costs and ratios use `Decimal`, so results are identical on every platform.
- **Nothing to load:** the service reads no model or data file at start-up.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `python` is not recognised (Windows) | Use `py` instead, or reinstall Python with **"Add python.exe to PATH"** ticked |
| `python: command not found` (macOS / Linux) | Use `python3` |
| PowerShell says running scripts is disabled when activating | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or skip activation and call `.venv\Scripts\python` directly |
| `No module named uvicorn` / `fastapi` | The virtual environment isn't being used. Activate it, or call its Python directly, and re-run `pip install -r requirements.txt` |
| Port 8000 already in use | Pick another port: `--port 8001`, then open `http://localhost:8001/` |
| `No module named 'pydantic_core._pydantic_core'` | `.venv` was recreated with a different Python version than the one its packages were built for. Delete `.venv`, recreate it (`py -3.14 -m venv .venv`), and reinstall requirements |
| Hypothesis tests fail on Python 3.10.0 | Upgrade to 3.10.1 or newer, delete `.venv`, and recreate it |
| JS page-logic tests show as skipped | Install Node.js if you want them to run. Skipping them is fine |

---

## Further reading

- [NOTES.md](NOTES.md): open questions in the policy brief and how they were resolved
- [POLICY_COVERAGE.md](POLICY_COVERAGE.md): which test covers which rule
- [DATA.md](DATA.md): how the test data and symptom dataset were created
- [AI.md](AI.md): how AI tools were used during development
