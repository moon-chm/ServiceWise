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
