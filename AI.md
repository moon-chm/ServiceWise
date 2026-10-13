# AI tools used

### AI-Assisted Development and Tool Disclosure

The project was developed with assistance from the following tools:

- **Claude Code:** Used for code implementation, project analysis, testing support, and development workflow assistance, as applicable to the work actually performed.
- **ChatGPT:** Used for engineering guidance, planning, prompt preparation, review, and interpretation of project requirements.
- **Stitch MCP:** Used to assist with the ServiceWise UI/UX redesign.
- **LM Studio with Qwen3.5-9B Q4_K_M:** Used offline, on the author's GPU, to write the synthetic symptom texts and a blind second label for review triage (confirmed by `tools/datagen/llm.py`, the `provenance.generator` field of every record in `tests/data/symptoms_v2/`, and the raw generation outputs). Not used by the running service.

The repair-versus-replace decision engine operates through the application's local policy implementation; it does not require a remote LLM or external AI API at request time.

Human review and automated checks are distinct activities. Any claims about manual verification, independent labeling, model agreement, or dataset acceptance must reflect the actual recorded process and available evidence.

## Detailed Tool Breakdown

| Tool | Used for |
|---|---|
| **Claude Code** (Anthropic CLI agent, model Claude Opus 5.5) | Worked phase by phase under written instructions, with the author approving each phase before the next began: |
| | • Read the brief, drafted the requirements and the list of ambiguous points with a recommendation for each. The author approved every interpretation (see NOTES.md). |
| | • Proposed the architecture and test plans. |
| | • Wrote the application code (`app/`), all tests, the oracle, the data generators, the symptom challenge set and the dataset tools (`tools/datagen/`). |
| | • Rewrote the page's script for correctness, safe rendering and accessibility on top of the author's visual redesign. |
| | • Ran the test suites, the oracle comparison, coverage, clean-install and live-server checks and the dataset evaluations, and reported actual results. Diagnosed and fixed defects the tests found (e.g. the NaN-in-422 crash, the zero-cost edge case, a slow analyzer path, several symptom-rule regressions). |
| | • Reviewed generated dataset records: every development/validation disagreement (249) and a 10% sample of agreed records (143). It never read the locked split. |
| | • Drafted README.md, DATA.md, NOTES.md, AI.md and POLICY_COVERAGE.md. |
| **ChatGPT** | Engineering guidance, planning, prompt preparation, review, and interpretation of project requirements. |
| **Stitch MCP** | Generated visual architecture, design tokens, and layout components for the ServiceWise Bento redesign. |
| **Qwen3.5-9B** (`qwen/qwen3.5-9b`, GGUF Q4_K_M, run locally in LM Studio on the author's GPU) | **Offline test-data generation only.** Wrote the seed scenarios and the reworded ticket texts of symptom dataset v2, and gave a blind second label that was used only to decide which records needed review. It never decided a label, and it is not used by the service. |

## What the author did

- Wrote the phase-by-phase instructions and the safety rules for the agent (no commits, no pushes,
  no network use or downloads without approval).
- Supplied the brief, approved each phase, and chose the policy interpretations, including the
  2026-10-13 change to the hazard labels.
- Guided the page's visual redesign (layout, guided form, presets) using Stitch MCP.
- Reviewed the 93 locked-split disagreements.
- Ran the app and the tests locally, and owns the commits and the submission.


## How the output was checked

- Every result quoted in the docs comes from a command that was actually run.
- The decision engine is checked against the brief's three examples, hand-calculated threshold
  cases, and `tests/oracle.py`, an independent reimplementation. The oracle was also written with AI
  assistance, so the hand-calculated cases and the brief's examples are the independent anchor.
- The symptom rules were changed using development data only; validation and the locked split were
  each scored once, against criteria fixed in advance (DATA.md).
- No AI or LLM call happens at request time. The running service is plain Python.
