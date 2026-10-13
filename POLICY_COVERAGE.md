# Policy coverage

Maps every rule in Appendix D of the brief, each threshold edge and each precedence interaction to
the tests that exercise it. Test IDs are `file::test` under `tests/`. "Oracle" means the expected
result comes from `tests/oracle.py`, an independent reimplementation (Fraction arithmetic,
brute-force handling of missing values, no imports from `app/`).

This is **policy coverage**. Source line/branch coverage is reported separately at the end.

## D0 — repair cost

| Condition | Tests |
|---|---|
| Formula, travel one way (not doubled) | `test_cost::test_example_1_cost_travel_not_doubled`, `test_example_2_cost` |
| Several parts summed; empty parts | `test_cost::test_multiple_parts_summed`, `test_empty_parts_costs_labour_and_travel_only`, `test_policy::test_empty_parts_is_computable` |
| Null travel = 0, flagged (approved Q1) | `test_cost::test_null_travel_counts_as_zero_and_is_flagged`, `test_policy::test_null_travel_d3_cannot_fire_and_confidence_lowered` |
| Zero is not null | `test_cost::test_zero_values_are_not_null`, `test_adversarial::test_zero_everything_cost_zero` |
| Uncomputable: part price / labour hours / labour rate null | `test_cost::test_uncomputable` (5 cases) |
| Exact decimal arithmetic | `test_cost::test_decimal_precision_no_float_drift` |
| Cost matches oracle on generated cases | `test_properties::test_engine_matches_independent_oracle`*, `tests/fuzz_oracle.py` (below) |
| Adding a priced part adds exactly its price | `test_metamorphic::test_mr4_add_priced_part`* |

## D1 — in warranty / extended

| Condition | Tests |
|---|---|
| D1a: 59.99% / 60% → repair, 60.01% → replace | `test_policy::test_d1a_cost_threshold` (5 cases) |
| Extended warranty uses D1 | `test_policy::test_extended_warranty_uses_d1` |
| D1b: lead 21 → no, 22 → replace | `test_policy::test_d1b_lead_time_threshold` |
| D1b: any one part over the limit | `test_policy::test_d1b_any_part_over_limit` |
| **D1b wins over D1a** ("regardless of cost") | `test_policy::test_d1b_wins_over_d1a_repair_regardless_of_cost`, `test_examples::test_brief_example[example2]` |
| D1b not applied out of warranty | `test_policy::test_d1b_not_applied_out_of_warranty` |
| Null lead time: no D1b, lower confidence (Q2) | `test_policy::test_null_lead_time_does_not_trigger_d1b_and_lowers_confidence` |

## D2 — out of warranty

| Condition | Tests |
|---|---|
| Cost 49.99% / 50% → repair, 50.01% → replace | `test_policy::test_d2_cost_threshold` (4 cases) |
| Age at / just over 70% of life, **all 7 products** | `test_policy::test_d2_age_threshold_every_product` (7 cases) |
| Both conditions fail | `test_policy::test_d2_both_conditions_fail_reason_names_both` |
| Null age: cost over limit → replace; cost OK → escalate (Q5) | `test_policy::test_out_of_warranty_null_age_cost_over_limit_replaces`, `test_out_of_warranty_null_age_cost_ok_escalates` |
| Brief example 1 | `test_examples::test_brief_example[example1]`, `test_example1_reason_matches_brief_wording` |

## D3 — travel

| Condition | Tests |
|---|---|
| Travel 120 / 121, cost 40% / 40.01% / 41% | `test_policy::test_d3_thresholds_in_warranty` (4 cases) |
| Applies under every warranty status | `test_policy::test_d3_applies_whatever_the_warranty` |
| Null travel: D3 cannot fire (Q1) | `test_policy::test_null_travel_d3_cannot_fire_and_confidence_lowered` |
| Null replacement + long travel: decide only if the rule replaces anyway | `test_precedence::test_null_replacement_long_travel_but_rule_replaces_anyway`, `test_null_replacement_long_travel_otherwise_repair_escalates` |

## D4 — unknown warranty

| Condition | Tests |
|---|---|
| Age 24 → in warranty (D1), 25 → out (D2); confidence lowered | `test_policy::test_d4_age_cutoff` |
| Null age, both rules agree → decide | `test_policy::test_d4_null_age_rules_agree_decides` |
| Null age, rules disagree / undetermined → escalate | `test_policy::test_d4_null_age_rules_disagree_escalates`, `test_d4_null_age_d2_undetermined_escalates` |

## D5 — escalation

| Condition | Tests |
|---|---|
| (a) ≥2 repairs + negative: 1/2/3 repairs, other sentiments | `test_precedence::test_d5_repeat_repairs` (5 cases) |
| (b) cost uncomputable (part price, hours, rate) | `test_precedence::test_d5_uncomputable_cost_escalates` (3), `test_d5_uncomputable_cost_escalates_even_when_d1b_would_replace` (Q7) |
| (c) replacement null and decision depends on it | `test_precedence::test_null_replacement_decision_depends_escalates`, `test_zero_replacement_treated_as_missing`, `test_null_replacement_and_null_age_escalates_naming_both` |
| (c) replacement null but decision does not depend on it | `test_precedence::test_null_replacement_old_unit_out_of_warranty_replaces`, `test_null_replacement_long_lead_in_warranty_replaces`, `test_zero_cost_does_not_depend_on_missing_replacement_price` |
| (d) hazards: 5 types, variants, negation, hypotheticals, look-alike words | `test_symptoms::test_hazard_detected` (15), `test_no_hazard` (15), `test_added_vocabulary` (9), `test_added_harmless_and_negated_forms` (10), `test_adversarial::test_hazard_traps` (8), `test_symptom_challenge::test_hazard_challenge` (34) |
| (d) approved label change (2026-10-13): noticed incidents count even if uncertain, past or questioned; future worries and hypothetical questions don't | `test_symptoms::test_observed_incidents_count_even_if_uncertain_past_or_questioned` (5), `test_future_worries_and_hypothetical_questions_do_not_count` (5) |
| (e) contradiction: the brief's example, compatible pairs, negated cues, unfamiliar text | `test_symptoms::test_contradiction_detected` (5), `test_no_contradiction` (10), `test_contradiction_denials_and_new_fault_phrases` (5), `test_supporting_text_prevents_contradiction` (3), `test_symptom_challenge::test_contradiction_challenge` (18), `test_adversarial::test_curly_apostrophe_contradiction` |
| (d)/(e) robustness: letter case, spacing, neutral sentences, arbitrary Unicode, speed | `test_symptom_properties::test_sp1_*` … `test_sp4_*` (5 Hypothesis tests, 300 examples each) |
| (d)/(e) measured quality: regression floors on symptom dataset v2 (dev/val only) and file integrity | `test_symptom_dataset_regression::test_analyzer_meets_floors` (2), `test_dataset_files_match_manifest` (3) |
| Escalation keeps a computable cost | `test_precedence::test_escalation_keeps_computable_cost`, `test_hazard_escalates_and_keeps_cost` |
| Several triggers listed in one sentence | `test_precedence::test_multiple_triggers_all_listed_in_one_sentence`, `test_adversarial::test_all_d5_triggers_at_once`, `test_examples::test_example3_reason_names_both_triggers` |
| Escalation is not a fallback: every product × fault × warranty decides by policy | `test_adversarial::test_unseen_combinations_follow_policy` (168) |

## D6 — precedence and near-threshold confidence

| Condition | Tests |
|---|---|
| D5 over D3 | `test_precedence::test_d5_wins_over_d3` |
| D5 over D1b | `test_precedence::test_d5_hazard_wins_over_d1b` |
| D3 over D1b; D3 over D2 repair | `test_policy::test_d3_wins_over_d1b`, `test_precedence::test_d3_wins_over_d2_repair` |
| D3 + D1b + D4 + near-threshold together | `test_adversarial::test_d3_d1b_d4_and_near_threshold_together` |
| Near D2 cost: 47 / 48 / 49.99 / 50 / 52 / 52.01% | `test_confidence::test_d6_near_d2_cost_threshold` (6) |
| Near D1a cost: 57.99 / 58 / 62 / 62.01% | `test_confidence::test_d6_near_d1a_threshold` (4) |
| Near D2 age; near D3 when D3 does not fire | `test_confidence::test_d6_near_d2_age_threshold`, `test_d6_near_d3_threshold_when_d3_does_not_fire` |
| Not applied to day limits | `test_confidence::test_d6_not_applied_to_day_limits` |
| D6 never changes the decision | `test_confidence::test_d6_near_d2_cost_threshold` (asserts decision) |
| Penalties stack; confidence always in [0, 1] | `test_confidence::test_penalties_stack`, `test_confidence_bounded_and_reason_is_one_sentence`, `test_properties::test_output_invariants`* |

## Results (final check)

Run with the project virtual environment (`.venv`, Python 3.14.0, `requirements-dev.txt`):

| Suite | Result |
|---|---|
| Full suite, 607 tests | **605 passed, 2 xfailed** (known limitation: misspelled hazard words) |
| Hypothesis: 4 policy property tests (400 examples), 8 metamorphic (200), 5 symptom properties (300), 4 API fuzz (200) | All `derandomize=True`; every test reached its example budget |
| Seeded random comparison against the oracle (`python -m tests.fuzz_oracle`, 20,000 cases, seed 20261013) | **0 mismatches** in decision, cost (±0.01), confidence range and reason format |
| Symptom dataset v2, locked split (scored once; see DATA.md) | Hazard P 0.890 / R 0.898; contradiction P 0.957 / R 0.890; all pre-registered criteria met |

The machine's global Python 3.10.0 cannot run Hypothesis 6.168.5 (a CPython 3.10.0 dataclass bug,
fixed in 3.10.1); the other tests pass there too (519 passed, 2 xfailed).

## Source coverage (measured, separate from the above)

`pytest --cov=app --cov-branch` over the full suite in `.venv`: **99%** (485 statements,
158 branches; 3 statements and 4 branches missed). Missed: a defensive engine branch the rules
cannot reach (`engine.py:102`); converting a numeric part `sku` to a string (`schemas.py:84`), which
no test sends; and in `symptoms.py` a phrase with its own negation followed by "none" (line 102)
plus one branch of the negation helper. High line coverage does not by itself show the policy is right; the tables above
and the oracle comparison are the evidence for that.
