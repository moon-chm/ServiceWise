"""Structural checks of the page served at / (no browser needed)."""

import re
from html.parser import HTMLParser

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
HTML = client.get("/").text.replace("\r\n", "\n")  # line endings vary by editor


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def _tags():
    c = _Collector()
    c.feed(HTML)
    return c.tags


def test_every_form_label_is_linked_to_an_existing_control():
    tags = _tags()
    ids = {a.get("id") for _, a in tags if a.get("id")}
    labels = [a for t, a in tags if t == "label"]
    assert labels, "expected form labels"
    for a in labels:
        assert a.get("for") in ids, f"label without a matching control: {a}"


def test_mode_switch_uses_buttons_with_pressed_state():
    tags = dict((a.get("id"), (t, a)) for t, a in _tags() if a.get("id"))
    for mode_id, pressed in (("mode-form", "true"), ("mode-json", "false")):
        tag, attrs = tags[mode_id]
        assert tag == "button" and attrs.get("type") == "button"
        assert attrs.get("aria-pressed") == pressed


def test_raw_response_toggle_is_a_button():
    assert '<button type="button" class="raw-header" id="raw-toggle" aria-expanded="true"' in HTML
    assert 'onclick=' not in HTML


def test_no_logo_asset_or_brand_wordmark():
    assert "bruviti_logo" not in HTML
    assert "Bruviti Logo" not in HTML
    assert "Bruviti Campus Drive 2026 — Use Case 2" in HTML
    assert "<title>ServiceWise — Repair vs Replace Decision Engine</title>" in HTML


def test_every_referenced_asset_is_served():
    # Any src/href that is not inline data must resolve, so loading the page logs no 404.
    refs = re.findall(r'(?:src|href)="([^"]+)"', HTML)
    external = [r for r in refs if not r.startswith(("data:", "#"))]
    for ref in external:
        assert client.get(ref).status_code == 200, ref


def test_tab_icon_svg_declares_namespace():
    icon = re.search(r'<link rel="icon" href="([^"]+)"', HTML).group(1)
    assert icon.startswith("data:image/svg+xml,")
    assert "xmlns=%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22" in icon


def test_no_hardcoded_status_or_performance_claims():
    for claim in ("Engine Online", "1.75 ms", "Sub-second", "v1.0.0"):
        assert claim not in HTML
    assert 'id="health-status"' in HTML and 'fetch("/health"' in HTML
    assert 'id="last-latency"' in HTML


def test_no_silent_defaults_in_page_script():
    for fabricated in ("?? 900", ": 900;", "C-CUSTOM", "?? 0"):
        assert fabricated not in HTML


def test_user_values_never_interpolated_into_html():
    # Part fields are created with DOM APIs; no template literal writes a value attribute.
    assert 'value="${' not in HTML
    assert "row.innerHTML" not in HTML
    # Every interpolation into result HTML goes through esc(...) or a whitelisted class/number.
    script = re.search(r'function renderResult\(data, elapsedMs\) \{(.*?)\n      \}\n', HTML, re.S).group(1)
    for expr in re.findall(r"' \+ (.*?) \+ '", script):
        assert expr.startswith(("esc(", "cls", "confPct", "(confOk", "(data.estimated_repair_cost")), expr


def test_numeric_inputs_report_invalid_text_instead_of_dropping_it():
    assert 'type="number"' not in HTML


def test_page_is_self_contained():
    for external in ("http://", "https://", "//cdn", "googleapis"):
        assert external not in HTML.replace("http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg", "")
