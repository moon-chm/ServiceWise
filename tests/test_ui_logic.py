"""Behaviour of the page's pure logic block (<script id="sw-logic">), run in Node.js.

Skipped (with a reason) when Node.js is not installed; the structural tests in test_ui_page.py
still run. No npm packages are used.
"""

import json
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.test_examples import EXAMPLES

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not installed: page logic tests skipped")

client = TestClient(app)
LOGIC = re.search(r'<script id="sw-logic">(.*?)</script>', client.get("/").text, re.S).group(1)


def js(body: str, tmp_path, **data):
    """Run `body` with UI = the page's logic and DATA = data; body must `return` a JSON value."""
    script = tmp_path / "run.js"
    script.write_text(
        LOGIC + "\nconst UI = globalThis.ServiceWiseUI;\nconst DATA = " + json.dumps(data) + ";\n"
        + "const out = (function () {" + body + "})();\nprocess.stdout.write(JSON.stringify(out));\n",
        encoding="utf-8",
    )
    done = subprocess.run([NODE, str(script)], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


ALL_FIELDS = ["case_id", "product_category", "product_age_months", "purchase_price", "replacement_price",
              "warranty_status", "fault_category", "labour_hours", "labour_rate_per_hour",
              "technician_travel_minutes", "prior_repairs_12m", "customer_sentiment", "symptom_text"]


def form_submit(tmp_path, base, edits=None, parts=None):
    """Simulate: load base into the form, apply edits (field -> raw string), submit."""
    return js(
        """
        const values = UI.formValuesFromPayload(DATA.base);
        const dirty = [];
        for (const [k, v] of Object.entries(DATA.edits)) { values.fields[k] = v; dirty.push(k); }
        let partsDirty = false;
        if (DATA.parts !== null) { values.parts = DATA.parts; partsDirty = true; }
        return UI.payloadFromForm(DATA.base, values, dirty, partsDirty);
        """,
        tmp_path, base=base, edits=edits or {}, parts=parts,
    )


# --- missing case ID and blank / null handling ---------------------------------------------------


def test_missing_case_id_is_a_validation_error_not_a_made_up_id(tmp_path):
    out = form_submit(tmp_path, {}, edits={"case_id": "   ", "product_category": "microwave",
                                           "warranty_status": "unknown", "fault_category": "other"})
    assert any(e["field"] == "case_id" for e in out["errors"])
    assert out["payload"]["case_id"] == "   "  # nothing replaced it


def test_blank_required_enums_are_reported(tmp_path):
    out = form_submit(tmp_path, {}, edits={"case_id": "X"})
    fields = {e["field"] for e in out["errors"]}
    assert {"product_category", "warranty_status", "fault_category"} <= fields


def test_blank_nullable_numbers_become_null_not_defaults(tmp_path):
    base = dict(EXAMPLES[0][0])
    out = form_submit(tmp_path, base, edits={"labour_rate_per_hour": "", "prior_repairs_12m": "",
                                             "replacement_price": "", "technician_travel_minutes": ""})
    p = out["payload"]
    assert out["errors"] == []
    assert p["labour_rate_per_hour"] is None  # previously silently became 900
    assert p["prior_repairs_12m"] is None and p["replacement_price"] is None
    assert p["technician_travel_minutes"] is None


def test_blank_optional_enum_is_omitted_so_the_api_schema_applies(tmp_path):
    out = form_submit(tmp_path, dict(EXAMPLES[0][0]), edits={"customer_sentiment": ""})
    assert "customer_sentiment" not in out["payload"] and out["errors"] == []


def test_invalid_number_is_reported_not_silently_dropped(tmp_path):
    out = form_submit(tmp_path, dict(EXAMPLES[0][0]), edits={"labour_hours": "abc"})
    assert [e["field"] for e in out["errors"]] == ["labour_hours"]


def test_zero_is_kept_as_zero(tmp_path):
    out = form_submit(tmp_path, dict(EXAMPLES[0][0]), edits={"prior_repairs_12m": "0", "labour_hours": "0"})
    assert out["payload"]["prior_repairs_12m"] == 0 and out["payload"]["labour_hours"] == 0


def test_blank_part_fields_are_null(tmp_path):
    parts = [{"sku": "", "description": " ", "price": "", "lead_time_days": ""}]
    out = form_submit(tmp_path, dict(EXAMPLES[0][0]), parts=parts)
    assert out["payload"]["parts"] == [{"sku": None, "description": None, "price": None, "lead_time_days": None}]


# --- preservation between Guided Form and Raw JSON -------------------------------------------------


@pytest.mark.parametrize("index", [0, 1, 2])
def test_brief_examples_round_trip_unchanged(tmp_path, index):
    base = EXAMPLES[index][0]
    out = form_submit(tmp_path, base)
    assert out["errors"] == [] and out["payload"] == base


def test_values_the_form_cannot_represent_survive_a_round_trip(tmp_path):
    base = dict(EXAMPLES[0][0], warranty_status="In-Warranty", product_age_months="30",
                extra_field={"keep": [1, 2]}, case_id=2001)
    out = form_submit(tmp_path, base)
    assert out["payload"] == base


def test_editing_one_field_changes_only_that_field(tmp_path):
    base = dict(EXAMPLES[1][0], extra_field="kept")
    out = form_submit(tmp_path, base, edits={"product_age_months": "40"})
    expected = dict(base, product_age_months=40)
    assert out["payload"] == expected


def test_form_values_from_payload_shows_nulls_as_blank(tmp_path):
    out = js("return UI.formValuesFromPayload(DATA.p);", tmp_path, p=EXAMPLES[2][0])
    assert out["fields"]["replacement_price"] == "" and out["parts"][0]["price"] == ""
    assert set(out["fields"]) == set(ALL_FIELDS)


# --- safe rendering --------------------------------------------------------------------------------


NASTY = '12" hose <img src=x onerror=alert(1)> & \'quote\''


def test_escape_html_neutralises_markup(tmp_path):
    out = js("return UI.escapeHtml(DATA.s);", tmp_path, s=NASTY)
    assert "<" not in out and ">" not in out and '"' not in out and "'" not in out
    assert out == "12&quot; hose &lt;img src=x onerror=alert(1)&gt; &amp; &#39;quote&#39;"


def test_part_text_with_quotes_and_markup_round_trips_exactly(tmp_path):
    parts = [{"sku": NASTY, "description": NASTY, "price": "10", "lead_time_days": "2"}]
    out = form_submit(tmp_path, dict(EXAMPLES[0][0]), parts=parts)
    assert out["payload"]["parts"][0]["sku"] == NASTY and out["payload"]["parts"][0]["description"] == NASTY


def test_decision_class_is_whitelisted(tmp_path):
    out = js("return [UI.decisionClass('Repair'), UI.decisionClass('escalate'), UI.decisionClass('x\" onmouseover=\"y')];",
             tmp_path)
    assert out == ["repair", "escalate", "unknown"]


# --- /health status and request tracking -----------------------------------------------------------


def test_health_states(tmp_path):
    out = js(
        """return [UI.describeHealth({ok: true, status: 200, body: {status: 'ok'}}),
                   UI.describeHealth({ok: false, status: 503, body: null}),
                   UI.describeHealth({error: 'TypeError: Failed to fetch'}),
                   UI.describeHealth(null)];""",
        tmp_path,
    )
    assert [o["state"] for o in out] == ["online", "degraded", "offline", "offline"]


def test_only_the_latest_request_may_render(tmp_path):
    out = js("const t = UI.createRequestTracker(); const a = t.start(); const b = t.start();"
             "return [t.isCurrent(a), t.isCurrent(b)];", tmp_path)
    assert out == [False, True]


def test_latency_is_formatted_from_the_measurement(tmp_path):
    assert js("return [UI.formatLatency(2.04), UI.formatLatency(NaN)];", tmp_path) == ["2.0 ms", "—"]


# --- what the form sends gets the same answer as the raw request -----------------------------------


@pytest.mark.parametrize("index", [0, 1, 2])
def test_form_path_sends_the_same_request_and_gets_the_same_response(tmp_path, index):
    base = EXAMPLES[index][0]
    sent = form_submit(tmp_path, base)["payload"]
    assert client.post("/decide", json=sent).json() == client.post("/decide", json=base).json()


# --- rule tag, policy reference, cost preview ------------------------------------------------------


def _decide(body):
    return client.post("/decide", json=body).json()


def test_policy_reference_matches_constants(tmp_path):
    from decimal import Decimal

    from app import constants as C

    out = js("return {life: UI.LIFE_YEARS, t: UI.THRESHOLDS};", tmp_path)
    assert out["life"] == C.EXPECTED_LIFE_YEARS
    t = out["t"]
    assert Decimal(t["d1a_cost_pct"]) == C.D1A_MAX_COST_PCT and t["d1b_lead_days"] == C.D1B_MAX_LEAD_DAYS
    assert Decimal(t["d2_cost_pct"]) == C.D2_MAX_COST_PCT and Decimal(t["d2_age_pct"]) == C.D2_MAX_AGE_PCT
    assert t["d3_travel_minutes"] == C.D3_MIN_TRAVEL_MINUTES and Decimal(t["d3_cost_pct"]) == C.D3_MIN_COST_PCT
    assert t["d4_age_months"] == C.D4_MAX_IN_WARRANTY_AGE_MONTHS and Decimal(t["d6_near_pp"]) == C.D6_NEAR_PP


def test_rule_tag_is_the_deciding_rule_not_the_first_mention(tmp_path):
    base = dict(EXAMPLES[0][0])
    reasons = [
        _decide(dict(base, warranty_status="unknown"))["reason"],  # "... (rule D4), ...: rule D2."
        _decide(dict(base, warranty_status="unknown", product_age_months=None, parts=[]))["reason"],
        _decide(EXAMPLES[1][0])["reason"],
        _decide(EXAMPLES[2][0])["reason"],
    ]
    assert "(rule D4)" in reasons[0]
    out = js("return DATA.r.map(UI.ruleFromReason);", tmp_path, r=reasons)
    assert out[0] == "D2" and out[2] == "D1b" and out[3] == "D5"
    assert reasons[1].endswith(": rule " + out[1] + ".")


def test_last_repairable_month_matches_the_engine(tmp_path):
    from app import constants as C

    months = js("return Object.keys(UI.LIFE_YEARS).map(k => [k, UI.lastRepairableMonth(k)]);", tmp_path)
    for product, last in months:
        body = dict(EXAMPLES[0][0], product_category=product, warranty_status="out_of_warranty", parts=[])
        assert _decide(dict(body, product_age_months=last))["decision"] == "repair", product
        assert _decide(dict(body, product_age_months=last + 1))["decision"] == "replace", product
        assert last == C.EXPECTED_LIFE_YEARS[product] * 12 * 7 // 10


@pytest.mark.parametrize("edit", [{}, {"technician_travel_minutes": None}, {"labour_hours": None},
                                  {"labour_rate_per_hour": None}, {"parts": [{"price": None}]},
                                  {"parts": [{"price": 0.1}, {"price": 0.2}], "labour_hours": 0.1}])
def test_cost_preview_matches_the_service(tmp_path, edit):
    body = dict(EXAMPLES[0][0], **edit)
    out = js("return UI.costPreview(DATA.b);", tmp_path, b=body)
    served = _decide(dict(body, symptom_text=""))["estimated_repair_cost"]
    assert out["total"] == served
    assert out["computable"] == (served is not None)
    assert out["travelAssumedZero"] == (body["technician_travel_minutes"] is None)


# --- what-if simulator agrees with the engine at the policy's own thresholds -----------------------


def test_simulator_with_policy_thresholds_reproduces_the_engine(tmp_path):
    import tests.fuzz_oracle as fz

    fz.rng.seed(20261014)
    cases, results = [], []
    for _ in range(1500):
        payload, _hazard = fz.random_case()
        r = client.post("/decide", json=payload)
        if r.status_code == 200:
            cases.append(payload)
            results.append(r.json())
    out = js("return DATA.c.map((p, i) => UI.simulatePolicy(p, DATA.r[i]));", tmp_path, c=cases, r=results)
    supported = [(o, r) for o, r in zip(out, results) if o["supported"]]
    assert len(supported) > 300  # enough decided, complete cases to be a real check
    mismatches = [(o, r) for o, r in supported if o["decision"] != r["decision"]]
    assert mismatches == []
    assert all(not o["supported"] for o, r in zip(out, results) if r["decision"] == "escalate")


def test_simulator_moves_with_a_threshold(tmp_path):
    body = dict(EXAMPLES[0][0])  # repair at 22.6% cost, 25% of life
    served = _decide(body)
    out = js("const t = Object.assign({}, UI.THRESHOLDS, {d2_cost_pct: 20});"
             "return [UI.simulatePolicy(DATA.b, DATA.r), UI.simulatePolicy(DATA.b, DATA.r, t)];",
             tmp_path, b=body, r=served)
    assert out[0]["decision"] == "repair" and out[1]["decision"] == "replace" and out[1]["rule"] == "D2"


# --- bulk input parsing and export -----------------------------------------------------------------


def test_brief_examples_survive_csv_round_trip(tmp_path):
    bodies = [e[0] for e in EXAMPLES]
    out = js("return UI.casesFromCsv(UI.casesToCsv(DATA.b));", tmp_path, b=bodies)
    assert out["errors"] == [] and out["cases"] == bodies


def test_csv_blank_cells_are_not_filled_in(tmp_path):
    csv = ("case_id,product_category,warranty_status,fault_category,replacement_price,labour_rate_per_hour,"
           "part_price,symptom_text\n"
           'K-1,microwave,unknown,other,,,,"sparks, then smoke"\n')
    out = js("return UI.casesFromCsv(DATA.c);", tmp_path, c=csv)
    case = out["cases"][0]
    assert case["replacement_price"] is None and case["labour_rate_per_hour"] is None
    assert "parts" not in case  # an all-blank part row adds no part
    assert case["symptom_text"] == "sparks, then smoke"
    for absent in ("purchase_price", "labour_hours", "prior_repairs_12m", "customer_sentiment"):
        assert absent not in case


def test_csv_bad_rows_are_reported_and_not_sent(tmp_path):
    csv = "case_id,product_category,labour_hours,colour\nA,microwave,abc,red\n,microwave,1,\nB,microwave,2,\n"
    out = js("return UI.casesFromCsv(DATA.c);", tmp_path, c=csv)
    assert [c["case_id"] for c in out["cases"]] == ["B"]
    assert [e["row"] for e in out["errors"]] == [2, 3]
    assert out["ignored"] == ["colour"]


def test_json_lines_are_accepted(tmp_path):
    text = "\n".join(json.dumps(e[0]) for e in EXAMPLES)
    out = js("return UI.casesFromJson(DATA.t);", tmp_path, t=text)
    assert out["errors"] == [] and len(out["cases"]) == 3


def test_csv_cells_are_quoted_and_formula_safe(tmp_path):
    out = js("return [UI.csvCell('a,b'), UI.csvCell('say \"hi\"'), UI.csvCell('=SUM(A1)'), UI.csvCell(-5), UI.csvCell(null)];",
             tmp_path)
    assert out == ['"a,b"', '"say ""hi"""', "'=SUM(A1)", "-5", ""]
