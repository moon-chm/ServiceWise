"""API robustness: arbitrary JSON and type-mutated payloads must give 200 or 422, never a crash."""

import json

from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.main import app
from tests.conftest import make_case

client = TestClient(app)
PROFILE = settings(max_examples=200, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])

json_values = st.recursive(
    st.none() | st.booleans() | st.integers(-10**12, 10**12) | st.floats(allow_nan=False, allow_infinity=False)
    | st.text(max_size=30),
    lambda children: st.lists(children, max_size=4) | st.dictionaries(st.text(max_size=12), children, max_size=4),
    max_leaves=12,
)
FIELDS = list(make_case().keys())


def _ok_response(r):
    assert r.status_code in (200, 422), r.text
    body = r.json()
    if r.status_code == 200:
        assert set(body) == {"case_id", "decision", "estimated_repair_cost", "confidence", "reason"}
        assert body["decision"] in {"repair", "replace", "escalate"} and 0 <= body["confidence"] <= 1
    else:
        assert isinstance(body["detail"], list)


@PROFILE
@given(json_values)
def test_arbitrary_json_body_never_crashes(value):
    _ok_response(client.post("/decide", content=json.dumps(value), headers={"content-type": "application/json"}))


@PROFILE
@given(st.sampled_from(FIELDS), json_values)
def test_one_field_replaced_by_anything_never_crashes(field, value):
    _ok_response(client.post("/decide", json=make_case(**{field: value})))


@PROFILE
@given(st.lists(st.sampled_from(FIELDS), unique=True, max_size=len(FIELDS)))
def test_any_subset_of_fields_removed_never_crashes(removed):
    case = make_case()
    for f in removed:
        del case[f]
    _ok_response(client.post("/decide", json=case))


@PROFILE
@given(st.binary(max_size=200))
def test_raw_bytes_never_crash(raw):
    # Bodies that are not valid UTF-8 are rejected by FastAPI with 400 ("error parsing the body");
    # valid UTF-8 that is not valid JSON gets 422. Either way: a client error, never a 5xx.
    r = client.post("/decide", content=raw, headers={"content-type": "application/json"})
    assert r.status_code in (200, 400, 422)
    assert "detail" in r.json() or r.status_code == 200
