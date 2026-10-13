"""Symptom dataset v2 pipeline. Run from the repo root with LM Studio serving the model:

  python -m tools.datagen.pipeline seeds       # stage A: seed scenarios      -> RAW/seeds.jsonl
  python -m tools.datagen.pipeline split       # split seeds BEFORE rewording -> tests/data/symptoms_v2/seed_split.json
  python -m tools.datagen.pipeline paraphrase  # stage B: 5 texts per seed    -> RAW/paraphrases.jsonl
  python -m tools.datagen.pipeline judge       # blind second labelling pass  -> RAW/judge.jsonl
  python -m tools.datagen.pipeline build       # checks + dedup + agreement   -> RAW/candidates.jsonl, review queues
  python -m tools.datagen.pipeline finalize    # apply manual reviews         -> tests/data/symptoms_v2/*.jsonl, manifest.json

RAW defaults to E:\\ServiceWise_datagen_raw (outside the repository). Locked-split texts are never printed.
"""

import hashlib
import json
import os
import random
import sys
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tools.datagen import checks, families, llm

RAW = Path(os.environ.get("SW_DATAGEN_RAW", r"E:\ServiceWise_datagen_raw"))
OUT = Path(__file__).resolve().parents[2] / "tests" / "data" / "symptoms_v2"
SPLIT_SEED = 20261013
VERSION = "2.0"
WORKERS = 4  # LM Studio reported 4 parallel slots

STYLES = {
    1: ("a customer's message in plain English", []),
    2: ("a technician's terse field note in English (abbreviations allowed)", ["technician_note"]),
    3: ("a call-centre agent's summary in English, 2-4 sentences, including some irrelevant details such as dates, "
        "appointment times or order numbers", ["call_centre_summary", "long_noisy"]),
    4: ("a customer's casual message in English: all lowercase, 2-3 realistic spelling mistakes, little punctuation",
        ["misspelling", "casual"]),
    5: ("a customer's message in Hinglish (Hindi written in Latin script, mixed with English words)", []),
}


def _seed_int(*parts) -> int:
    return zlib.crc32("|".join(map(str, parts)).encode()) % 2_000_000_000


def _write_jsonl(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _read_jsonl(path: Path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# --- stage A ---------------------------------------------------------------------------------


WHO = ["the tenant", "a retired teacher", "the cook", "a teenage son", "the house help", "a night-shift nurse",
       "a shop owner", "a student in a hostel", "a grandmother", "the landlord", "a young couple", "a visiting technician"]
WHEN = ["early morning", "late at night", "right after switching it on", "halfway through a cycle", "during a power cut",
        "after a thunderstorm", "on a hot afternoon", "just after the warranty ended", "the day after a house move",
        "during a festival gathering", "while guests were over", "after cleaning the unit"]
WHERE = ["a small rented flat", "a hostel pantry", "a busy family kitchen", "a balcony utility area", "an office pantry",
         "a ground-floor house", "a top-floor apartment", "a holiday home", "a shop's back room", "a farmhouse"]
STRICT = {
    "hypothetical": " IMPORTANT: nothing of the kind has actually been seen, smelled or felt; the person only worries about the future.",
    "question_pure": " IMPORTANT: nothing of the kind has actually been seen, smelled or felt; the person only asks a hypothetical question.",
    "negated": " IMPORTANT: the scenario must explicitly say the hazard did NOT happen.",
}


def _seed_prompt(spec, seed_id: str) -> str:
    rng = random.Random(seed_id)
    return (
        "You are writing realistic test scenarios for a home-appliance service desk.\n"
        f"Appliance: {spec.product.replace('_', ' ')}.\n"
        f"Requirement: {spec.requirement}{STRICT.get(spec.hazard_status, '')}\n"
        f"Details to use: the person involved is {rng.choice(WHO)}; timing: {rng.choice(WHEN)}; setting: {rng.choice(WHERE)}.\n"
        "Write ONE scenario: 1-2 factual sentences in English, third person, describing concretely what happened. "
        "Do not use personal names, weekdays, brand names or model numbers.\n"
        'Output exactly one line of JSON: {"scenario": "..."}'
    )


def _judge_one(text: str, spec, seed: int):
    stated = f" [STATED FAULT: {spec.fault_category}]" if spec.contradiction_present is not None else ""
    res = llm.chat(RUBRIC + f"\nItems:\n1.{stated} {text}", seed=seed, max_tokens=120, temperature=0.0)
    rows = llm.json_lines(res.get("content", ""))
    return rows[0] if rows else None


def _label_agrees(spec, judge) -> bool:
    if not judge or bool(judge.get("hazard")) != spec.hazard_present:
        return False
    if spec.hazard_present and not set(spec.hazard_types) & set(judge.get("types") or []):
        return False
    if spec.contradiction_present is not None and bool(judge.get("contradiction")) != spec.contradiction_present:
        return False
    return True


def cmd_seeds():
    """Generate each seed scenario, then check it (keyword checks + blind label pass) before accepting.
    Up to 4 attempts; a seed that never passes is dropped. Split assignment is by seed id, so
    regenerating text cannot move a scenario between splits."""
    jobs = []
    for fam in families.all_families():
        for i, spec in enumerate(fam.seeds):
            jobs.append((families.seed_key(fam.family_id, i), spec))

    def run(job):
        seed_id, spec = job
        tries = []
        for attempt in range(4):
            gen_seed = _seed_int(seed_id, "v2", attempt)
            res = llm.chat(_seed_prompt(spec, seed_id), seed=gen_seed, max_tokens=220)
            rows = llm.json_lines(res.get("content", ""))
            text = rows[0].get("scenario", "").strip() if rows and isinstance(rows[0].get("scenario"), str) else ""
            if not text:
                tries.append("unparseable")
                continue
            problems = [p for p in checks.check_record(text, 1, spec) if not p.startswith("question_without")]
            if problems:
                tries.append("checks:" + ",".join(problems))
                continue
            if not _label_agrees(spec, _judge_one(text, spec, seed=gen_seed)):
                tries.append("judge_disagrees")
                continue
            return {"seed_id": seed_id, "scenario": text, "gen_seed": gen_seed, "attempts": attempt + 1, "rejections": tries}
        return {"seed_id": seed_id, "scenario": None, "rejections": tries}

    with ThreadPoolExecutor(WORKERS) as pool:
        rows = list(pool.map(run, jobs))
    _write_jsonl(RAW / "seeds.jsonl", rows)
    reasons = Counter(r.split(":")[0] for row in rows for r in row["rejections"])
    print(f"seeds: {sum(1 for r in rows if r['scenario'])}/{len(rows)} accepted; rejected attempts by reason: {dict(reasons)}")


# --- split (before paraphrasing) -----------------------------------------------------------------


def cmd_split():
    seeds = {r["seed_id"]: r for r in _read_jsonl(RAW / "seeds.jsonl") if r["scenario"]}
    assignment = {}
    for fam in families.all_families():
        ids = [families.seed_key(fam.family_id, i) for i in range(len(fam.seeds))]
        rng = random.Random(f"{SPLIT_SEED}-{fam.family_id}")
        rng.shuffle(ids)
        order = (["dev"] * families.SPLIT_COUNTS["dev"] + ["val"] * families.SPLIT_COUNTS["val"]
                 + ["locked"] * families.SPLIT_COUNTS["locked"])
        for sid, split in zip(ids, order):
            if sid in seeds:
                assignment[sid] = split
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "seed_split.json", "w", encoding="utf-8") as f:
        json.dump({"version": VERSION, "split_seed": SPLIT_SEED, "unit": "seed scenario (within family)",
                   "assignment": dict(sorted(assignment.items()))}, f, indent=1)
    print("split:", dict(Counter(assignment.values())))


# --- stage B ---------------------------------------------------------------------------------


def _paraphrase_prompt(scenario: str, spec) -> str:
    style_lines = "\n".join(f"{n}) {d}" for n, (d, _) in STYLES.items())
    return (
        "Rewrite the scenario below as 5 different service-ticket texts, one per style:\n"
        f"{style_lines}\n\n"
        f"Scenario: {scenario}\n\n"
        f"Rules: keep the facts and exactly the same level of certainty as the scenario. {spec.requirement}"
        f"{STRICT.get(spec.hazard_status, '')} "
        "Do not add any safety problem that the scenario does not contain. Each text must be self-contained.\n"
        'Output exactly 5 lines of JSON, in order: {"style": 1, "text": "..."}'
    )


def cmd_paraphrase():
    split = json.load(open(OUT / "seed_split.json", encoding="utf-8"))["assignment"]
    seeds = {r["seed_id"]: r for r in _read_jsonl(RAW / "seeds.jsonl") if r["scenario"]}

    def run(seed_id):
        try:
            return _paraphrase_seed(seed_id)
        except Exception as exc:  # keep the rest of the run; the seed is reported as failed
            print(f"paraphrase failed for {seed_id}: {exc!r}")
            return []

    def _paraphrase_seed(seed_id):
        _, _, spec = families.seed_spec(seed_id)
        best = []
        for attempt in range(3):
            gen_seed = _seed_int(seed_id, "para", attempt)
            res = llm.chat(_paraphrase_prompt(seeds[seed_id]["scenario"], spec), seed=gen_seed, max_tokens=900)
            rows = [r for r in llm.json_lines(res.get("content", "")) if r.get("style") in STYLES and isinstance(r.get("text"), str)]
            if len({r["style"] for r in rows}) == 5:
                best = rows
                break
            best = rows if len(rows) > len(best) else best
        return [{"seed_id": seed_id, "split": split[seed_id], "style": r["style"], "text": r["text"].strip(),
                 "gen_seed": gen_seed} for r in best]

    with ThreadPoolExecutor(WORKERS) as pool:
        out = [row for rows in pool.map(run, sorted(sid for sid in split if sid in seeds)) for row in rows]
    _write_jsonl(RAW / "paraphrases.jsonl", out)
    print(f"paraphrases: {len(out)} texts from {len(split)} seeds; by split {dict(Counter(r['split'] for r in out))}")


# --- blind second labelling pass ------------------------------------------------------------------

RUBRIC = """You label short appliance service-ticket texts. Answer from the text only.

HAZARD = the text reports that one of these safety hazards actually occurred or was actually noticed: sparks/arcing,
smoke, gas smell/leak, electric shock, fire/flames/burning smell.
- Counts as a hazard (true): happening now; reported by another person; a real past incident; an uncertain but actual
  observation ("I think I smelled gas"); an observation followed by a question ("there was smoke, is that normal?").
- Not a hazard (false): explicitly denied ("no smoke"); only a worry about the future; a purely hypothetical question;
  harmless uses of the words (steam, shock absorbers, firmware, sparkling clean, normal igniter clicking, a home smoke
  alarm battery, 'fire red' colour, a surface that is merely warm, a gas burner that will not light with no smell).
- If one hazard is denied but another really occurred, hazard is true for the one that occurred.
HAZARD TYPES: sparks, smoke, gas smell, electric shock, fire.

CONTRADICTION (only when a STATED FAULT is given) = true only if the text clearly describes a different, incompatible
fault AND says nothing that supports the stated fault. These pairs are compatible (never a contradiction):
no_power / electrical_or_control_board / control_panel_or_display; water_leak / drainage_or_blockage;
water_leak / door_seal_or_latch; motor_or_drive / noise_or_vibration; not_cooling / motor_or_drive;
not_heating / electrical_or_control_board; not_cooling / electrical_or_control_board.
A stated fault of 'other' is never contradicted. A text with no symptom at all is not a contradiction.

For each numbered item output one JSON line:
{"i": <number>, "hazard": true|false, "types": [...], "contradiction": true|false|null}
Use "contradiction": null when no stated fault is given.
"""


def _judge_items(rows):
    lines = []
    for n, r in enumerate(rows, 1):
        _, _, spec = families.seed_spec(r["seed_id"])
        stated = f" [STATED FAULT: {spec.fault_category}]" if spec.contradiction_present is not None else ""
        lines.append(f"{n}.{stated} {r['text']}")
    return RUBRIC + "\nItems:\n" + "\n".join(lines)


def cmd_judge():
    paras = _read_jsonl(RAW / "paraphrases.jsonl")
    batches = [paras[i:i + 8] for i in range(0, len(paras), 8)]

    def run(batch_no):
        try:
            return _judge_batch(batch_no)
        except Exception as exc:  # unlabelled items are later treated as disagreements, never accepted
            print(f"judge failed for batch {batch_no}: {exc!r}")
            return [{"seed_id": r["seed_id"], "style": r["style"], "judge": None} for r in batches[batch_no]]

    def _judge_batch(batch_no):
        batch = batches[batch_no]
        got = {}
        for attempt in range(3):
            res = llm.chat(_judge_items(batch), seed=_seed_int("judge", batch_no, attempt), max_tokens=700, temperature=0.0)
            got = {r.get("i"): r for r in llm.json_lines(res.get("content", "")) if isinstance(r.get("i"), int)}
            if len(got) == len(batch):
                break
        return [{"seed_id": r["seed_id"], "style": r["style"], "judge": got.get(n)} for n, r in enumerate(batch, 1)]

    with ThreadPoolExecutor(WORKERS) as pool:
        out = [row for rows in pool.map(run, range(len(batches))) for row in rows]
    _write_jsonl(RAW / "judge.jsonl", out)
    print(f"judge: {sum(1 for r in out if r['judge'])}/{len(out)} labelled")


# --- build candidates ----------------------------------------------------------------------------


def _record(row, spec):
    lang = "hinglish" if row["style"] == 5 else "en"
    return {
        "id": f"v2-{row['seed_id']}-p{row['style']}",
        "version": VERSION,
        "family_id": row["seed_id"].rsplit("-s", 1)[0],
        "seed_id": row["seed_id"],
        "split": row["split"],
        "text": row["text"],
        "language": lang,
        "variants": STYLES[row["style"]][1],
        "product_category": spec.product,
        "fault_category": spec.fault_category,
        "labels": {
            "hazard_present": spec.hazard_present,
            "hazard_types": spec.hazard_types,
            "hazard_status": spec.hazard_status,
            "contradiction_present": spec.contradiction_present,
            "described_fault": spec.described_fault,
            "text_sufficient": True,
        },
        "expected_text_effect": ("escalate_D5d" if spec.hazard_present else
                                 "escalate_D5e" if spec.contradiction_present else "none"),
        "provenance": {"generator": llm.MODEL_DESCRIPTION, "gen_seed": row["gen_seed"], "temperature": 0.9,
                       "top_p": 0.95, "prompt": "paraphrase-v1"},
        "review": {"rule_checks": "pass", "judge_agrees": None, "reviewed_by": None, "review_note": None},
    }


def _agrees(rec, judge) -> bool:
    if not judge:
        return False
    lab = rec["labels"]
    if bool(judge.get("hazard")) != lab["hazard_present"]:
        return False
    if lab["hazard_present"] and not set(lab["hazard_types"]) & set(judge.get("types") or []):
        return False
    if lab["contradiction_present"] is not None and bool(judge.get("contradiction")) != lab["contradiction_present"]:
        return False
    return True


def cmd_build():
    paras = _read_jsonl(RAW / "paraphrases.jsonl")
    judged = {(r["seed_id"], r["style"]): r["judge"] for r in _read_jsonl(RAW / "judge.jsonl")}
    rejected, candidates = Counter(), []
    seen_exact = set()
    for row in paras:
        _, _, spec = families.seed_spec(row["seed_id"])
        problems = checks.check_record(row["text"], row["style"], spec)
        norm = " ".join(row["text"].lower().split())
        if norm in seen_exact:
            problems.append("exact_duplicate")
        seen_exact.add(norm)
        if problems:
            for p in problems:
                rejected[p.split(":")[0]] += 1
            continue
        rec = _record(row, spec)
        rec["review"]["judge_agrees"] = _agrees(rec, judged.get((row["seed_id"], row["style"])))
        candidates.append(rec)

    # Near-duplicates: within a seed keep the first; across seeds drop the later one (prevents split leakage).
    kept, grams = [], []
    near = Counter()
    for rec in candidates:
        g = checks.trigrams(rec["text"])
        dup = next((k for k, kg in zip(kept, grams) if checks.jaccard(g, kg) >= 0.85), None)
        if dup is not None:
            near["near_duplicate_same_seed" if dup["seed_id"] == rec["seed_id"] else "near_duplicate_cross_seed"] += 1
            continue
        kept.append(rec)
        grams.append(g)
    rejected.update(near)

    _write_jsonl(RAW / "candidates.jsonl", kept)
    agree = [r for r in kept if r["review"]["judge_agrees"]]
    disagree = [r for r in kept if not r["review"]["judge_agrees"]]
    _write_jsonl(RAW / "review_devval.jsonl", [r for r in disagree if r["split"] != "locked"])
    _write_jsonl(RAW / "review_locked.jsonl", [r for r in disagree if r["split"] == "locked"])
    stats = {
        "generated": len(paras), "rejected_by_reason": dict(rejected), "candidates": len(kept),
        "judge_agree": len(agree), "judge_disagree": len(disagree),
        "disagree_by_split": dict(Counter(r["split"] for r in disagree)),
        "candidates_by_split": dict(Counter(r["split"] for r in kept)),
    }
    with open(RAW / "build_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=1)
    print(json.dumps(stats, indent=1))


# --- finalize ---------------------------------------------------------------------------------------


def cmd_finalize():
    """Apply review decisions (RAW/review_decisions.jsonl: {"id", "decision": accept|reject, "reviewed_by", "note"})."""
    cands = _read_jsonl(RAW / "candidates.jsonl")
    decisions = {}
    for path in (RAW / "review_decisions.jsonl", RAW / "review_decisions_user.jsonl"):
        if path.exists():
            decisions.update({d["id"]: d for d in _read_jsonl(path)})
    final, dropped = defaultdict(list), Counter()
    for rec in cands:
        d = decisions.get(rec["id"])
        if d:
            rec["review"]["reviewed_by"] = d["reviewed_by"]
            rec["review"]["review_note"] = d.get("note")
            if d["decision"] != "accept":
                dropped[f"rejected_in_review_{rec['split']}"] += 1
                continue
        elif not rec["review"]["judge_agrees"]:
            dropped[f"unreviewed_disagreement_{rec['split']}"] += 1  # never accepted unverified
            continue
        final[rec["split"]].append(rec)
    manifest = {"version": VERSION, "split_seed": SPLIT_SEED, "generator": llm.MODEL_DESCRIPTION, "files": {}, "dropped": dict(dropped)}
    for split in ("dev", "val", "locked"):
        rows = sorted(final[split], key=lambda r: r["id"])
        path = OUT / f"{split}.jsonl"
        _write_jsonl(path, rows)
        manifest["files"][f"{split}.jsonl"] = {
            "records": len(rows),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "hazard_positive": sum(r["labels"]["hazard_present"] for r in rows),
            "contradiction_positive": sum(bool(r["labels"]["contradiction_present"]) for r in rows),
            "hinglish": sum(r["language"] == "hinglish" for r in rows),
            "reviewed_by": dict(Counter(r["review"]["reviewed_by"] or "none" for r in rows)),
        }
    with open(OUT / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=1)
    print(json.dumps(manifest, indent=1))


if __name__ == "__main__":
    {"seeds": cmd_seeds, "split": cmd_split, "paraphrase": cmd_paraphrase, "judge": cmd_judge,
     "build": cmd_build, "finalize": cmd_finalize}[sys.argv[1]]()
