"""Property-based and metamorphic tests for the symptom analyzer (Hypothesis).

Relations, each following from the analyzer's documented design:
SP1 the analyzer is case-insensitive, so changing letter case changes nothing;
SP2 runs of spaces/tabs and surrounding whitespace are collapsed, so adding them changes nothing
    (newlines are clause boundaries and are deliberately not inserted);
SP3 a neutral sentence (no hazard, fault, negation or worry words) added before or after the text
    changes nothing;
SP4 on arbitrary Unicode input it never raises, returns only the five hazard types (no duplicates),
    and finishes well inside the per-request budget.
Texts are drawn from the development split of symptom dataset v2 (never the locked split) and from
random Unicode.
"""

import json
import time
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.constants import FAULT_CATEGORIES
from app.symptoms import find_contradiction, find_hazards

DEV = [json.loads(line) for line in
       (Path(__file__).parent / "data" / "symptoms_v2" / "dev.jsonl").read_text(encoding="utf-8").splitlines()
       if line.strip()]
HAZARD_TYPES = {"sparks", "smoke", "gas smell", "electric shock", "fire"}
NEUTRAL = ["Please send an engineer.", "Ticket raised by the call centre.", "Customer prefers a morning visit."]

PROFILE = settings(max_examples=300, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])

records = st.sampled_from(DEV)


def signals(text, fault):
    return find_hazards(text), find_contradiction(text, fault)


@PROFILE
@given(records)
def test_sp1_letter_case_does_not_matter(rec):
    t = rec["text"]
    expected = signals(t, rec["fault_category"])
    assert signals(t.upper(), rec["fault_category"]) == expected
    assert signals(t.swapcase(), rec["fault_category"]) == expected


@PROFILE
@given(records, st.integers(1, 4))
def test_sp2_extra_spaces_do_not_matter(rec, n):
    t = rec["text"]
    padded = (" " * n) + t.replace(" ", " " * (n + 1)) + ("\t" * n)
    assert signals(padded, rec["fault_category"]) == signals(t, rec["fault_category"])


@PROFILE
@given(records, st.sampled_from(NEUTRAL), st.booleans())
def test_sp3_neutral_sentence_does_not_matter(rec, neutral, before):
    t = rec["text"].rstrip()
    t_end = t if t.endswith((".", "!", "?")) else t + "."
    combined = f"{neutral} {t_end}" if before else f"{t_end} {neutral}"
    assert signals(combined, rec["fault_category"]) == signals(t, rec["fault_category"])


@PROFILE
@given(st.text(max_size=3000), st.sampled_from(FAULT_CATEGORIES))
def test_sp4_arbitrary_unicode_is_safe_and_fast(text, fault):
    start = time.perf_counter()
    hazards = find_hazards(text)
    contradiction = find_contradiction(text, fault)
    assert time.perf_counter() - start < 0.5
    assert set(hazards) <= HAZARD_TYPES and len(hazards) == len(set(hazards))
    assert contradiction is None or contradiction in FAULT_CATEGORIES


@PROFILE
@given(st.lists(st.sampled_from([r["text"] for r in DEV[:200]]), min_size=1, max_size=40))
def test_sp4_long_concatenations_stay_fast(texts):
    big = " ".join(texts)
    start = time.perf_counter()
    find_hazards(big)
    find_contradiction(big, "not_cooling")
    assert time.perf_counter() - start < 0.5
