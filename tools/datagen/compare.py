"""Paired comparison of the baseline and improved symptom analyzers on one split.

  python -m tools.datagen.compare --split locked --allow-locked --out tests/data/symptoms_v2/results/locked_comparison.json

Acceptance criteria (approved before the locked set was opened):
  C1 hazard-recall gain: the 95% paired bootstrap interval is above 0;
  C2 false-positive rate on hazard-negative records rises by at most 1 percentage point (point estimate);
  C3 contradiction precision of the improved analyzer is >= 0.95 and not below the baseline;
  C4 the full test suite passes (checked separately; recorded by the caller).
Bootstrap: resample seed scenarios (clusters), 1000 resamples, seed 20261013.
"""

import argparse
import hashlib
import importlib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

from tools.datagen.evaluate import BOOT_N, BOOT_SEED, DATA, evaluate

BASELINE = "tools.datagen.baseline_symptoms_v1"
IMPROVED = "app.symptoms"


def _rate(num, den):
    return num / den if den else None


def _metrics(items):
    """items: (hazard_label, base_pred, new_pred, contra_label|None, base_c, new_c)."""
    out = {}
    pos = [i for i in items if i[0]]
    neg = [i for i in items if not i[0]]
    for tag, k in (("base", 1), ("new", 2)):
        out[f"{tag}_hazard_recall"] = _rate(sum(1 for i in pos if i[k]), len(pos))
        out[f"{tag}_hazard_fpr"] = _rate(sum(1 for i in neg if i[k]), len(neg))
        c = [i for i in items if i[3] is not None]
        kc = 4 if tag == "base" else 5
        predicted = [i for i in c if i[kc]]
        out[f"{tag}_contra_precision"] = _rate(sum(1 for i in predicted if i[3]), len(predicted))
        out[f"{tag}_contra_recall"] = _rate(sum(1 for i in c if i[3] and i[kc]), sum(1 for i in c if i[3]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--allow-locked", action="store_true")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.split == "locked" and not args.allow_locked:
        sys.exit("refusing to evaluate the locked split without --allow-locked")

    path = DATA / f"{args.split}.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [r for r in rows if r["labels"].get("text_sufficient", True)]
    base, new = importlib.import_module(BASELINE), importlib.import_module(IMPROVED)

    clusters = defaultdict(list)
    for r in rows:
        has_c = r["labels"]["contradiction_present"] is not None
        clusters[r["seed_id"]].append((
            r["labels"]["hazard_present"],
            bool(base.find_hazards(r["text"])),
            bool(new.find_hazards(r["text"])),
            r["labels"]["contradiction_present"] if has_c else None,
            (base.find_contradiction(r["text"], r["fault_category"]) is not None) if has_c else None,
            (new.find_contradiction(r["text"], r["fault_category"]) is not None) if has_c else None,
        ))
    all_items = [i for c in clusters.values() for i in c]
    point = _metrics(all_items)

    rng = random.Random(BOOT_SEED)
    keys = list(clusters)
    diffs = defaultdict(list)
    for _ in range(BOOT_N):
        sample = [i for _ in keys for i in clusters[keys[rng.randrange(len(keys))]]]
        m = _metrics(sample)
        for name in ("hazard_recall", "hazard_fpr", "contra_precision", "contra_recall"):
            if m[f"new_{name}"] is not None and m[f"base_{name}"] is not None:
                diffs[name].append(m[f"new_{name}"] - m[f"base_{name}"])
        if m["new_contra_precision"] is not None:
            diffs["new_contra_precision_level"].append(m["new_contra_precision"])

    def ci(v):
        v = sorted(v)
        return [round(v[int(0.025 * len(v))], 4), round(v[min(len(v) - 1, int(0.975 * len(v)))], 4)] if v else None

    intervals = {k: ci(v) for k, v in diffs.items()}
    criteria = {
        "C1_hazard_recall_gain_ci_above_0": bool(intervals["hazard_recall"] and intervals["hazard_recall"][0] > 0),
        "C2_fpr_increase_at_most_1pp": (point["new_hazard_fpr"] - point["base_hazard_fpr"]) <= 0.01,
        "C3_contra_precision_ge_0.95_and_not_below_baseline": (
            point["new_contra_precision"] is not None and point["new_contra_precision"] >= 0.95
            and point["new_contra_precision"] >= (point["base_contra_precision"] or 0)),
    }
    report = {
        "split": args.split, "records": len(rows), "scenarios": len(keys),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "baseline_analyzer": BASELINE, "improved_analyzer": IMPROVED,
        "bootstrap": {"seed": BOOT_SEED, "resamples": BOOT_N, "unit": "seed scenario"},
        "point": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in point.items()},
        "paired_difference_ci95": intervals,
        "criteria": criteria,
        "baseline_detail": evaluate([dict(r) for r in rows], base),
        "improved_detail": evaluate([dict(r) for r in rows], new),
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("split", "records", "scenarios", "point", "paired_difference_ci95", "criteria")}, indent=1))


if __name__ == "__main__":
    main()
