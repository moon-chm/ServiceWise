"""Synthetic symptom challenge set v1 (tests/data/symptom_challenge_v1.json).

History, recorded honestly: the set was written before being run, then evaluated once against
the Phase 3 analyzer (hazard P=0.88 R=0.70; contradiction P=1.00 R=0.89). The misses were fixed
by generalising the patterns, so the set is now development data, not a held-out benchmark.
"""

import json
from pathlib import Path

import pytest

from app.symptoms import find_contradiction, find_hazards

DATA = json.loads((Path(__file__).parent / "data" / "symptom_challenge_v1.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("row", DATA["hazard"], ids=lambda r: r["text"][:40])
def test_hazard_challenge(row):
    assert bool(find_hazards(row["text"])) is row["label"]


@pytest.mark.parametrize("row", DATA["contradiction"], ids=lambda r: f"{r['fault_category']}:{r['text'][:30]}")
def test_contradiction_challenge(row):
    assert (find_contradiction(row["text"], row["fault_category"]) is not None) is row["label"]
