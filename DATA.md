# Data

The brief supplies no training data, only the reference tables (Appendix D thresholds, Appendix E
product lifespans, Appendix F allowed values) and three worked examples. **No model is trained, and
no model runs inside the service.** All data described here is used only to test the service.
Everything apart from the three examples is **synthetic**, written by hand or generated offline for
this project. None of it is Bruviti data, and none of it is drawn from real service tickets.

## Where the test data comes from

| Source | What it is | How the expected answer was obtained |
|---|---|---|
| Brief examples (3) | The three request/response pairs from section 3, copied verbatim (`tests/test_examples.py`) | Given by the brief. Costs re-checked by hand: 8150 and 16675 |
| Hand-written rule and API cases | One baseline case (`tests/conftest.py`) varied one field at a time; a helper builds cases whose cost is an exact chosen value, so ratios land exactly on, just below or just above each threshold | Worked out by hand from Appendix D/E, e.g. 60% → repair, 60.01% → replace |
| Product × fault × warranty grid (168) | Every product, every fault, in and out of warranty, with neutral text (`tests/test_adversarial.py`) | `tests/oracle.py` |
| Hypothesis cases | Random valid payloads (`tests/strategies.py`), random JSON for API fuzzing, and dataset texts for analyzer properties; fixed seeds (`derandomize=True`) | Oracle, invariants and metamorphic relations |
| Seeded random cases (20,000) | `python -m tests.fuzz_oracle`, seed 20261013 | `tests/oracle.py` |
| Hand-written symptom phrases (~150) | `tests/test_symptoms.py`, `tests/test_adversarial.py` and challenge set v1 (`tests/data/symptom_challenge_v1.json`) | Labelled by hand against D5 and the approved interpretations |
| **Symptom dataset v2 (2,302 texts)** | `tests/data/symptoms_v2/`, generated offline with a local language model. See below | Fixed by the scenario design, then checked (see below) |

### The oracle

`tests/oracle.py` is a second implementation of the policy, used only by tests. It shares no code
with `app/` and works differently: `Fraction` instead of `Decimal` arithmetic, and it handles a
missing replacement price or age by trying values from every decision region instead of the
engine's yes/no/unknown logic. Both were written with AI assistance (see AI.md), so they could share
a misreading of the brief; the hand-calculated cases and the brief's examples guard against that.

Generated policy cases use realistic ranges (part prices up to 20,000, labour up to 2,000 per hour,
replacement up to 100,000, ages up to 240 months, travel up to 300 minutes) plus exact boundary
values. In the 20,000-case run the mix was 56% escalate, 37% replace, 7% repair. **That mix reflects
the generator, not real tickets.**

## Symptom dataset v2

**Purpose:** measure how well the symptom analyzer (D5 safety hazards and text/field
contradictions) handles wording it was not written for, including Hinglish (Hindi in Latin script).

**How it was made** (code in `tools/datagen/`; raw outputs kept outside the repository):
1. **Design first.** 79 scenario families: 41 hazard families (5 hazard types × 8 framings: present,
   reported, historical, uncertain, question with an observation, negated, hypothetical, pure
   question; plus one "one hazard denied, another real"), 9 harmless look-alikes ("fire red",
   smoke alarms, shock absorbers, normal igniter sparks…), 5 ordinary faults, 12 contradiction pairs
   (including the brief's not_cooling + door example) and 12 non-contradiction families.
   **Each family fixes the label; the language model only writes text.**
2. **Seed scenarios.** 7 per family (553), written by `qwen/qwen3.5-9b` (GGUF Q4_K_M) running locally
   in LM Studio on the author's GPU (`reasoning_effort: none`, temperature 0.9, fixed per-call seeds).
   Each scenario was checked by keyword rules and a blind second labelling pass, with up to 4
   attempts; **513 passed**, 40 were dropped. A first attempt was discarded after a spot check found
   wrong labels and repetitive details.
3. **Split before rewording.** Within each family, scenarios were split by a fixed seed (20261013)
   into development (296), validation (73) and locked (144). All rewordings of a scenario stay in
   its split.
4. **Rewording.** Each scenario became 5 texts: customer message, technician note, call-centre
   summary with irrelevant details, casual text with typos, and Hinglish (2,565 texts).
5. **Validation.** Keyword rules rejected 247 texts (mostly questions without a question mark).
   No near-duplicates were found (trigram similarity ≥ 0.85). A blind second pass by the same model
   disagreed with 342 of the remaining 2,318.
6. **Review** (recorded per record in `review.reviewed_by`):
   - Claude reviewed **all 249** development/validation disagreements (236 accepted, 13 rejected:
     mostly garbled Hinglish or text that partly supported the stated fault) and a stratified 10%
     sample of agreed records (143; 3 rejected, all Hinglish).
   - The 93 locked-split disagreements were reviewed by the author (see *Locked evaluation review*
     below for what the artifacts do and do not show). Claude never read locked texts.
   - Disagreements were never accepted unreviewed.

### Locked Evaluation Review

The author reports manually reviewing all 93 disagreements identified in the locked evaluation review workflow. The review was intended to assess individual records, with the locked evaluation dataset kept separate from development and validation data.

The review artifacts require a provenance distinction: the original review CSVs contain blank decision fields, while separate prefilled copies contain acceptance decisions and notes. The prefilled copies are not, by themselves, evidence of the author's manual judgments. The exact origin of those prefilled decisions remains unverified.

No claim is made that the prefilled decisions were independently generated or independently validated. The locked evaluation results are reported separately from the manual review process.

The locked dataset's recorded hash matched the hash captured at evaluation time in the project audit. This supports file integrity at those checkpoints, but does not independently establish the correctness of every review label.

What the artifacts show (metadata only; no locked text or labels are reproduced here):
- The two review files given to the author (60 + 33 rows, no overlap, together exactly the 93
  disagreements) have empty decision columns.
- Two `*_prefilled.csv` copies (created 20:25 on 2026-10-13) hold an "accept" decision and a note
  for all 93 rows. Other locked-analysis files in the raw-output folder were created between 20:07
  and 20:22. Who or what produced these files is **not recorded**.
- The decision log used to build the dataset records 93 "accept" decisions attributed to the author,
  entered from the author's verdict in the chat at about 20:27.
- The analyzer rules were last changed at 19:52, before any of these files existed, and the single
  locked evaluation ran at 20:29. So the locked review could not have influenced the rules being
  evaluated.


**Final dataset** (`manifest.json` holds counts and SHA-256 hashes):

| Split | Records | Hazard positive | Contradiction positive | Hinglish |
|---|---|---|---|---|
| dev | 1,335 | 456 | 210 | 278 |
| val | 326 | 116 | 47 | 66 |
| locked | 641 | 225 | 100 | 139 |

**Label noise.** The second pass is the same model as the generator, so its agreement is not
validation. The review sample suggests about 2% of unreviewed labels are wrong, about 10% in
Hinglish. The 93 accepted locked disagreements may include a few borderline cases.

### Results: analyzer before and after the Phase 5 rule changes

The rules were changed using the **development** split only. Validation was measured once, and the
**locked** split once, with acceptance criteria fixed before it was opened
(`tests/data/symptoms_v2/results/`):

| Split | Signal | Precision before → after | Recall before → after | False-positive rate before → after |
|---|---|---|---|---|
| dev (tuned on) | Hazard | 0.746 → 0.953 | 0.671 → 0.932 | 11.8% → 2.4% |
| | Contradiction | 0.918 → 0.985 | 0.643 → 0.948 | 4.5% → 1.1% |
| val (once) | Hazard | 0.757 → 0.924 | 0.750 → 0.940 | 13.3% → 4.3% |
| | Contradiction | 0.865 → 0.878 | 0.681 → 0.915 | 7.7% → 9.2% |
| **locked (once)** | **Hazard** | **0.727 → 0.890** | **0.676 → 0.898** | **13.7% → 6.0%** |
| | **Contradiction** | **0.899 → 0.957** | **0.710 → 0.890** | **6.6% → 3.3%** |

On the locked split the hazard-recall gain has a paired 95% interval of +0.165 to +0.285, and
contradiction precision is 0.957 (interval 0.902–0.991). All four criteria passed, but the
contradiction-precision margin is thin. **The locked split has now been used once; any further rule
change needs a new, separately generated locked set before claiming improvement.** These are
synthetic results, not a prediction of the hidden test score.

### Changes after the locked evaluation

Three analyzer bugs found in a later audit were fixed after the locked evaluation (B2: "shocked by
the bill" counted as an electric shock; B3: Hinglish "hum" ("we") read as motor humming; B4:
recurring or conditional reports such as "smoke comes out if I run it" were missed). They were
checked with hand-written regression tests (`tests/test_bugfixes.py`) and on development and
validation only; **the locked split was not re-scored**, so the locked figures above describe the
analyzer before these fixes.

| Split | Hazard P / R / FPR | Contradiction P / R |
|---|---|---|
| dev, before → after the fixes | 0.953 / 0.932 / 2.4% → 0.955 / 0.932 / 2.3% | 0.985 / 0.948 → 0.990 / 0.948 |
| val, before → after the fixes | 0.924 / 0.940 / 4.3% → 0.922 / 0.922 / 4.3% | 0.878 / 0.915 → unchanged |

The narrower shock wording (B2) costs two validation shock reports that the broader rule caught,
in exchange for no longer escalating everyday uses of "shocked".

A second audit led to four more changes, also checked only with hand-written regression tests and
on development and validation (no change to either split's results; the locked split was not
re-scored): S1, English non-occurrence after the hazard word ("smoke never comes out", "burning
smell has not been noticed") is treated as a negation; S2, people smoking and "non-smoking" are not
appliance smoke; S3, "tingling" counts only as a felt sensation ("felt a tingling", "tingling feel
hua"), not "a tingling noise"; S4, only the first 200,000 characters of the symptom text are
analysed, so a 1 MB request takes about 0.1 s. **A hazard mentioned only after the first 200,000
characters is not detected.**

### Challenge set v1 (earlier, smaller)

52 hand-written phrases, run once before tuning (hazard P 0.88 / R 0.70; contradiction P 1.00 /
R 0.89), then used for development. They are kept as regression tests.

## What it tests

Decision classes, every rule and threshold, precedence and missing-value handling are mapped to
test IDs in [POLICY_COVERAGE.md](POLICY_COVERAGE.md). The development and validation splits also
act as regression floors (`tests/test_symptom_dataset_regression.py`). The locked split is not
scored by the test suite.

## Limitations and what we expect to break on real data

- **Wording.** The analyzer is a set of regular expressions. On the locked split, **gas-smell recall
  is only 0.66** and Hinglish hazard recall is 0.72, against 0.95 for English. A few common
  misspellings ("sparkes", "smokin") and "shock lagta hai" style Hinglish were added after the
  locked evaluation (dev/val scores unchanged); other misspellings are still missed. Real tickets will contain phrasings, languages and
  scripts it does not recognise. Unrecognised text never escalates on its own, so the main risk is
  **missed hazards**.
- **False alarms remain:** "fire red" style wording (10 of 25 locked false alarms) and some
  hypothetical worries (15%).
- **Synthetic and single-source.** All v2 text comes from one 9B model with one prompt style; the
  "no safety issue" remarks it adds make some negatives easier than real tickets. Hazard words were
  banned in the ordinary-fault and contradiction families, so their hazard false-positive rate is
  low partly by construction.
- **Negation and reported speech** use short windows. Long, convoluted sentences may be misread.
- **Contradictions** are detected only for the fault phrases in `app/symptoms.py`, and only when
  nothing supports the stated fault. Conflicts between structured fields are not checked (not in D5).
- **Formats.** One currency, plain JSON numbers; `"1,200"` and units are rejected.
- **Confidence** values are hand-set to match the brief and are not calibrated.
- **One author, with AI assistance.** Blind spots shared between the engine, the oracle, the
  generator and the labels would not show up in these tests.
