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

## Contents

1. [Quick start](#quick-start)
2. [Step-by-step setup](#step-by-step-setup)
3. [Using the app](#using-the-app)
4. [API reference](#api-reference)
5. [How decisions are made](#how-decisions-are-made)
6. [Running the tests](#running-the-tests)
7. [Performance](#performance)
8. [Project structure](#project-structure)
9. [Troubleshooting](#troubleshooting)
10. [Further reading](#further-reading)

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

The suite has **607 tests**, all offline, and takes about 40 seconds. Expected result:
`605 passed, 2 xfailed` (the two xfails are known, documented edge cases).

Useful variations:

```bash
python -m pytest -q                       # compact output
python -m pytest tests/test_policy.py     # one file only
python -m pytest --cov=app                # with a coverage report
```

| Test category | What it checks |
|---|---|
| Unit and boundary | Each rule at, below, and above every numeric threshold |
| Precedence | Rules applied in the correct order |
| API contract | HTTP 200 / 400 / 422 responses, fields, enum normalisation |
| Fuzzing and adversarial | Random and hostile inputs, plus Hypothesis property-based tests |
| Metamorphic | A higher cost never gives a better decision |
| Oracle regression | 20,000 random cases checked against an independent reimplementation (`tests/oracle.py`) |
| Symptom dataset | A 186-record labelled corpus with minimum precision / recall |
| Page logic (JS) | 22 Node.js tests for form sync. Skipped automatically if Node.js is not installed |

---

## Performance

Measured offline with `time.perf_counter()`: 10,000 runs per case after 500 warm-up runs.
Re-run on your own machine with:

```bash
python tools/benchmark_latency.py
```

### Engine only (`decide(request)`)

| Case | Median | P95 | P99 |
|---|---|---|---|
| Repair (D2, washing machine) | **70.8 µs** | 145.2 µs | 236.8 µs |
| Replace (D1b, refrigerator) | **72.4 µs** | 141.6 µs | 231.9 µs |
| Escalate (D5, dishwasher) | **60.7 µs** | 115.8 µs | 165.8 µs |
| Hazard (D5d, microwave) | **97.2 µs** | 193.2 µs | 303.7 µs |

### Where the time goes (5,000 runs each)

| Component | Median |
|---|---|
| Symptom analyser (regex) | 38.4 µs |
| Pydantic input validation | 9.9 µs |
| Cost calculation | 3.7 µs |

### Full HTTP stack (`POST /decide` through the ASGI test client)

| Case | Median | P99 | Throughput |
|---|---|---|---|
| Repair (D2) | 4.8 ms | 29.5 ms | ~119 req/s |
| Replace (D1b) | 4.7 ms | 30.1 ms | ~140 req/s |
| Escalate (D5) | 6.1 ms | 31.9 ms | ~104 req/s |
| Hazard (D5d) | 6.6 ms | 31.0 ms | ~103 req/s |

At the median, the engine is about **133× faster** than a 10 ms target.

### Compared with a typical ML approach

| | ServiceWise | Typical ML model |
|---|---|---|
| Decision logic | Fixed rules (D0–D6) | Probabilistic |
| Engine latency | ~70–100 µs | Tens to hundreds of ms |
| Network needed | No | Often (cloud API) |
| Explanation | Every answer names its rule | Added afterwards, if at all |
| Reproducible | Always | Not guaranteed |
| Money arithmetic | Exact `Decimal` | Floating point |
| Start-up time | Instant | Seconds (model load) |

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
├── tests/              607 tests, oracle, fuzz runner, datasets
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
