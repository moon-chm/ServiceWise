"""Regression guards on symptom dataset v2 (development and validation splits only).

Floors are set a few points below the measured Phase 5 results (dev: hazard P 0.953 / R 0.932 /
FPR 0.024, contradiction P 0.985 / R 0.948; val: hazard R 0.940 / FPR 0.043, contradiction R 0.915),
so a change that degrades the analyzer fails here. The locked split is deliberately not used in tests:
it was evaluated once (Phase 6) and must not become a tuning target.
"""

import hashlib
import json
from pathlib import Path

import pytest

from app.symptoms import find_contradiction, find_hazards

DATA = Path(__file__).parent / "data" / "symptoms_v2"
MANIFEST = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))


def _load(split):
    return [json.loads(line) for line in (DATA / f"{split}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


def _scores(rows):
    tp = fp = fn = tn = ctp = cfp = cfn = 0
    for r in rows:
        y, p = r["labels"]["hazard_present"], bool(find_hazards(r["text"]))
        tp += y and p
        fp += (not y) and p
        fn += y and not p
        tn += (not y) and not p
        c = r["labels"]["contradiction_present"]
        if c is not None:
            pc = find_contradiction(r["text"], r["fault_category"]) is not None
            ctp += c and pc
            cfp += (not c) and pc
            cfn += c and not pc
    return {
        "hazard_precision": tp / (tp + fp), "hazard_recall": tp / (tp + fn), "hazard_fpr": fp / (fp + tn),
        "contra_precision": ctp / (ctp + cfp), "contra_recall": ctp / (ctp + cfn),
    }


@pytest.mark.parametrize("split", ["dev.jsonl", "val.jsonl", "locked.jsonl"])
def test_dataset_files_match_manifest(split):
    assert hashlib.sha256((DATA / split).read_bytes()).hexdigest() == MANIFEST["files"][split]["sha256"]


FLOORS = {
    "dev": {"hazard_precision": 0.92, "hazard_recall": 0.90, "hazard_fpr_max": 0.04,
            "contra_precision": 0.95, "contra_recall": 0.92},
    "val": {"hazard_precision": 0.88, "hazard_recall": 0.90, "hazard_fpr_max": 0.07,
            "contra_precision": 0.82, "contra_recall": 0.85},
}


@pytest.mark.parametrize("split", ["dev", "val"])
def test_analyzer_meets_floors(split):
    s = _scores(_load(split))
    f = FLOORS[split]
    assert s["hazard_precision"] >= f["hazard_precision"], s
    assert s["hazard_recall"] >= f["hazard_recall"], s
    assert s["hazard_fpr"] <= f["hazard_fpr_max"], s
    assert s["contra_precision"] >= f["contra_precision"], s
    assert s["contra_recall"] >= f["contra_recall"], s
