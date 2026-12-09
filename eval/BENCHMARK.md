# GrokL10n QA — Judge Benchmark

A public, game-text benchmark for LLM localization judges. To our
knowledge no published benchmark measures LLM QA judges on game string
tables (existing QE evidence is WMT sentence translation); this set
exists to close that gap for our own tool first, and for anyone else
who wants to measure a judge on game text.

## Method
- 30 cases (golden.jsonl), EN -> PT-BR, each with an expected verdict
  and a one-line rationale. Cases cover: semantic drift, false friends,
  omissions, additions, register shifts, idioms (both directions),
  units under the flag policy, ICU plurals, glossary violations,
  untranslated and half-untranslated strings, swapped arguments,
  number formats, and correct-but-unusual traps.
- The judge enumerates errors; the verdict is computed from fixed
  weights (critical 25 / major 5 / minor 1). The benchmark scores the
  computed verdict against the expected one (exact match).
- Run: `XAI_API_KEY=... python eval/run_eval.py [--units flag]`
  The runner prints per-case results, overall accuracy, and the model
  used, and appends a row to the results table below when a human
  copies it in.

## Results
| Date | Model | Tool version | Accuracy | Notes |
|---|---|---|---|---|
| 2026-12-08 | grok-4.3 | 1.3.0 | 24/30 = 80% | Misses: g08/g19 register shifts missed (both directions), g13/g18 real meaning errors under-severitied to warn, g10/g21 false warns on correct-by-policy lines. Placeholder-gravity case (g04) now correctly fails. |
| 2026-12-08 | grok-4.3 | 1.3.1 | 25/30 = 83% | Calibration check (external verification run). Of the 6 targeted misses: g08/g18/g10/g21 fixed; g13 unchanged (still under-severitied to warn); g19 now seen but over-severitied to fail. NEW REGRESSIONS: g04 (placeholder, back to warn), g15 (half-untranslated, warn), g26 (literal idiom, warn) — all expected-fail cases under-called to warn. Freeze criterion (≥80% AND no new regression) NOT met. |
| 2026-12-08 | grok-4.7 | 1.3.2 | 25/30 = 83% | Final model test (external verification run; v1.3.2 prompt = v1.3.0 prompt, only the judge model changed). Resolves 6 of the 9 known 4.3 misses: g04/g08/g13/g15/g18/g26 — every content fail now caught, incl. g13 (missed by 4.3 in both its runs). All 5 of its misses are OVER-calls: g09 (warn→fail), g19 (warn→fail), g10/g21/g30 (ok→warn). New regressions vs both 4.3 runs: g09, g30. Mirror image of 4.3: no under-calls, over-severity instead. Pre-written decision rule (≥90% and no regression → propose as default judge) NOT met; same level as 4.3's best (83%). Runner does not record tokens; round cost not precisely measurable. |
| 2026-12-08 | grok-4.3 | 1.4.1 | 24/30 = 80% | Verification re-run (external verification run; v1.4.0 had crashed on NameError fail_at in _post, fixed in 1.4.1). Same score as the 1.3.0 baseline; borderline churn (g19 back to OK, g08/g09 flipped to miss). Tokens now printed: 24,892 in / 2,248 out. Sweep: fail_at −8…−20 all tie at 80%, −6 drops to 77% — no threshold beats the −10 default. Leg 2 (audit --band-repeat 1 on the golden set): 23/30 exact, 1 contested (g09 — band caught a would-be regression), 6 wrong non-contested, incl. ONE true regression: g24 (expected warn, got ok; a hit in both 4.3 base runs). Freeze criterion (leg-2 ≥80% AND no non-contested regression) NOT met. Tiebreak leg-2 re-run (same day): 24/30 exact, 2 contested (g19, g26 — band working), but g24 failed AGAIN non-contested (ok, score 0, zero errors enumerated — the judge simply does not see the 'treasure' addition, and an unseen error never enters the band). Per the pre-decided interpretation, v1.4.1 does NOT freeze; no third round. |

## Rules for contributors
- A case needs: source, target, expected verdict, and a rationale a
  reviewer can agree or disagree with in one reading.
- Changing an expectation requires changing the rationale in the same
  commit — the set is a standard, not a mood.
