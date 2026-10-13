"""Evaluate the symptom analyzer (app/symptoms.py) on symptom dataset v2.

  python -m tools.datagen.evaluate --splits dev val --out tests/data/symptoms_v2/results/<name>.json

Definitions (fixed before the baseline was run):
- Hazard: positive label = labels.hazard_present; positive prediction = find_hazards(text) is non-empty.
  This is exactly the D5d escalation signal. Type agreement is reported separately.
- Contradiction: evaluated only where labels.contradiction_present is not null (C/N/F families);
  positive prediction = find_contradiction(text, fault_category) is not None (the D5e signal).
- Records with labels.text_sufficient == false are excluded.
- 95% intervals: percentile bootstrap, resampling seed scenarios (clusters), 1000 resamples, seed 20261013.
The locked split is refused unless --allow-locked is given (reserved for the locked evaluation phase).
"""

import argparse
import hashlib
import json
import platform
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

import importlib

DATA = Path(__file__).resolve().parents[2] / "tests" / "data" / "symptoms_v2"
BOOT_SEED = 20261013
BOOT_N = 1000


def load(split):
    path = DATA / f"{split}.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows, hashlib.sha256(path.read_bytes()).hexdigest()


def prf(tp, fp, fn, tn):
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f1 = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
    fpr = fp / (fp + tn) if fp + tn else None
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": p, "recall": r, "f1": f1, "false_positive_rate": fpr}


def counts(items):
    tp = sum(1 for y, p in items if y and p)
    fp = sum(1 for y, p in items if not y and p)
    fn = sum(1 for y, p in items if y and not p)
    tn = sum(1 for y, p in items if not y and not p)
    return tp, fp, fn, tn


def bootstrap(clusters, metric):
    """clusters: list of lists of (y, pred). Returns (lo, hi) of the metric over resampled clusters."""
    rng = random.Random(BOOT_SEED)
    vals = []
    for _ in range(BOOT_N):
        sample = [item for _ in clusters for item in clusters[rng.randrange(len(clusters))]]
        v = prf(*counts(sample))[metric]
        if v is not None:
            vals.append(v)
    if not vals:
        return None
    vals.sort()
    return [round(vals[int(0.025 * len(vals))], 4), round(vals[min(len(vals) - 1, int(0.975 * len(vals)))], 4)]


def r4(d):
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in d.items()}


def evaluate(rows, analyzer):
    find_hazards, find_contradiction = analyzer.find_hazards, analyzer.find_contradiction
    rows = [r for r in rows if r["labels"].get("text_sufficient", True)]
    haz, con = [], []
    timings = []
    for r in rows:
        t0 = time.perf_counter()
        found = find_hazards(r["text"])
        c = find_contradiction(r["text"], r["fault_category"]) if r["labels"]["contradiction_present"] is not None else None
        timings.append(time.perf_counter() - t0)
        r["_pred_hazard"] = bool(found)
        r["_pred_types"] = found
        haz.append(r)
        if r["labels"]["contradiction_present"] is not None:
            r["_pred_contra"] = c is not None
            r["_pred_contra_cat"] = c
            con.append(r)

    def block(records, ykey, pkey, group_fns):
        items = [(r["labels"][ykey], r[pkey]) for r in records]
        res = r4(prf(*counts(items)))
        clusters = defaultdict(list)
        for r in records:
            clusters[r["seed_id"]].append((r["labels"][ykey], r[pkey]))
        cl = list(clusters.values())
        res["ci95"] = {m: bootstrap(cl, m) for m in ("precision", "recall", "f1")}
        res["n"] = len(records)
        res["by"] = {}
        for name, fn in group_fns.items():
            groups = defaultdict(list)
            for r in records:
                groups[fn(r)].append((r["labels"][ykey], r[pkey]))
            res["by"][name] = {g: dict(r4(prf(*counts(v))), n=len(v)) for g, v in sorted(groups.items())}
        return res

    style = lambda r: "hinglish" if r["language"] == "hinglish" else ("+".join(r["variants"]) or "plain")  # noqa: E731
    group = lambda r: r["family_id"].split("-")[0]  # noqa: E731
    hazard = block(haz, "hazard_present", "_pred_hazard", {
        "status": lambda r: r["labels"]["hazard_status"],
        "hazard_type": lambda r: (r["labels"]["hazard_types"] or ["none"])[0],
        "language": lambda r: r["language"],
        "style": style,
        "family_group": group,
    })
    tp_records = [r for r in haz if r["labels"]["hazard_present"] and r["_pred_hazard"]]
    hazard["type_agreement_on_true_positives"] = {
        "n": len(tp_records),
        "label_type_found": sum(1 for r in tp_records if set(r["labels"]["hazard_types"]) & set(r["_pred_types"])),
    }
    contradiction = block(con, "contradiction_present", "_pred_contra", {
        "family_group": group,
        "language": lambda r: r["language"],
        "style": style,
        "family": lambda r: r["family_id"],
    })
    errors = {
        "hazard_false_negatives": [r["id"] for r in haz if r["labels"]["hazard_present"] and not r["_pred_hazard"]],
        "hazard_false_positives": [r["id"] for r in haz if not r["labels"]["hazard_present"] and r["_pred_hazard"]],
        "contradiction_false_negatives": [r["id"] for r in con if r["labels"]["contradiction_present"] and not r["_pred_contra"]],
        "contradiction_false_positives": [r["id"] for r in con if not r["labels"]["contradiction_present"] and r["_pred_contra"]],
    }
    timings.sort()
    timing = {"texts": len(timings), "median_us": round(timings[len(timings) // 2] * 1e6, 1),
              "p99_us": round(timings[int(0.99 * (len(timings) - 1))] * 1e6, 1), "max_us": round(timings[-1] * 1e6, 1)}
    return {"hazard": hazard, "contradiction": contradiction, "errors": errors, "cpu_time_per_text": timing}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", nargs="+", default=["dev", "val"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--allow-locked", action="store_true")
    ap.add_argument("--label", default="")
    ap.add_argument("--analyzer", default="app.symptoms")
    args = ap.parse_args()
    if "locked" in args.splits and not args.allow_locked:
        sys.exit("refusing to evaluate the locked split without --allow-locked")
    analyzer = importlib.import_module(args.analyzer)
    report = {"label": args.label, "analyzer": args.analyzer, "python": platform.python_version(),
              "machine": platform.processor() or platform.machine(), "bootstrap": {"seed": BOOT_SEED, "resamples": BOOT_N},
              "splits": {}}
    for split in args.splits:
        rows, digest = load(split)
        report["splits"][split] = {"records": len(rows), "sha256": digest, **evaluate(rows, analyzer)}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    for split, res in report["splits"].items():
        h, c = res["hazard"], res["contradiction"]
        print(f"[{split}] n={res['records']}")
        print(f"  hazard        P={h['precision']} R={h['recall']} F1={h['f1']} FPR={h['false_positive_rate']} "
              f"(tp={h['tp']} fp={h['fp']} fn={h['fn']} tn={h['tn']}) CI95 R={h['ci95']['recall']} P={h['ci95']['precision']}")
        print(f"  contradiction P={c['precision']} R={c['recall']} F1={c['f1']} FPR={c['false_positive_rate']} "
              f"(tp={c['tp']} fp={c['fp']} fn={c['fn']} tn={c['tn']}) CI95 R={c['ci95']['recall']} P={c['ci95']['precision']}")
        print(f"  cpu per text: {res['cpu_time_per_text']}")


if __name__ == "__main__":
    main()
