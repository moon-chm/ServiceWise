# Notes

## Decisions

- **Rules, not ML.** The brief gives an explicit policy and no labelled data, so the service applies
  Appendix D directly: deterministic, explainable, about 2 ms per request.
- **Order:** D0 cost → D5 escalate → D4 effective warranty → D3 travel → D1 (D1b before D1a) or D2;
  D6 lowers confidence near a threshold without changing the decision. D1b over D1a follows
  "regardless of cost" and Example 2.
- **Missing values:** escalate only if the missing value could change the decision; otherwise decide
  with lower confidence (the brief's "rules cannot settle" and D5's "decision depends on it").
- **Exact `Decimal` arithmetic**, so comparisons at exactly 40/50/60/70% are reliable.
- **Symptom text** is handled by rules, measured on a 2,302-text synthetic dataset generated offline
  with a local model (DATA.md). Rules changed on development data only; the locked split was used
  once, with criteria fixed in advance.

## Interpretations the brief leaves open (agreed before coding)

| Topic | Choice |
|---|---|
| Null travel / null lead time | Travel costs 0 and D3 can't fire; that part can't trigger D1b; confidence −0.05 each |
| Missing or zero replacement price; null age | Escalate only if the decision depends on it; unknown warranty with no age decides only if both branches agree |
| Null part price or labour hours | Always escalate (D5b names no exception) |
| D6 "two thresholds within 2 points" | A cost or age ratio within ±2 points (inclusive) of its % threshold; confidence −0.10 |
| Hazards | The five named plus close variants. **Changed 2026-10-13 (author-approved):** a noticed incident counts even if uncertain ("I think I smelled gas"), past, or followed by a question; negated mentions, future worries and purely hypothetical questions don't (previously every "might"/"maybe" clause and every question was ignored). Harmless senses ("fire red", smoke alarm, worn shocks, igniter sparks) don't count |
| Contradictions | Text clearly describes an incompatible fault and nothing supports the stated one |
| Input contract | Extra fields ignored; lenient enum spelling; negative numbers, NaN, unknown values → 422 |
| Confidence | 0.90 rule-based repair/replace, 0.85 D1b/D3, 0.70 escalate, minus penalties; heuristic |

## Cut, and why

- **A local NLP model in the service.** It would add a model file, a heavier install and startup
  time. The rules met every pre-agreed target on the locked split, and no model was benchmarked.
- **Misspellings and most non-English text:** only a few common misspellings ("sparkes", "smokin")
  and a small Hinglish vocabulary are recognised.
- **Checks between structured fields** (e.g. age vs warranty): not in D5; would add escalations.
- **File upload on the page:** the endpoint takes JSON, so the page takes JSON.

## Known limitations

- Locked-split gas-smell recall is 0.66, Hinglish hazard recall 0.72; contradiction precision 0.957
  passes the 0.95 target by a thin margin.
- Confidence is not calibrated. Defaults for omitted fields are choices, not brief rules.
- Python 3.10.0 can't run the Hypothesis tests (CPython bug fixed in 3.10.1); the service runs.

## What I would do next

1. Measure hazard recall on real tickets first: a missed hazard is the costliest error.
2. Generate a fresh locked set (other models, other prompt styles) before any further rule change.
3. Benchmark a small local embedding model against the rules; adopt it only if it clearly wins.
4. Calibrate confidence once labelled outcomes exist.
