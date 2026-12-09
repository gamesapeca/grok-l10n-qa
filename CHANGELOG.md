# Changelog

## 1.0.2 — 2026-12-08
- Documentation patch: corrected a stale line in
  docs/DEVELOPMENT.md that still named grok-4 as the client
  default (it is grok-4.3 since v0.4.2). No code changes.
- This release also publishes the GitHub Action to the
  GitHub Marketplace.

## 1.0.1 — 2026-12-08
- GitHub Action: the repository root now carries a composite
  `action.yml`, so any project can audit its string tables in CI with
  `uses: gamesapeca/grok-l10n-qa@v1.0.1`. Inputs mirror the CLI
  (strings, glossary, grok, xai-api-key, model, extra-args); reports
  are uploaded as workflow artifacts and the job fails on findings,
  like the CLI's exit code. The action's command path was validated
  locally against the bundled samples before release.

## 1.0.0 — first public release, 2026-12-08
Public numbering starts here. The code in this release is the
culmination of the internal development line recorded below
(0.1.0 -> 1.4.1, all built and verified on 2026-12-08); the judge
configuration it ships is the one verified end-to-end on a real
game (frozen internally as 1.3.2: benchmark 24/30 = 80% with
grok-4.3, triangulation proof 12 fail -> 1 fail on absolved lines),
together with the verified 1.4.x features (decision memory,
boundary-band re-judgment, tunable thresholds). The full internal
history — including the versions that failed verification and why —
is kept below, unedited, as the project's lab notebook.


## Freeze verdict — 2026-12-08
v1.4.1 does NOT freeze. The pre-written rule required no
non-contested regression against the double-baseline cases; the
tiebreak run reproduced g24 (an addition the judge never sees:
verdict ok, score 0, zero errors enumerated) a second time,
uncontested. v1.3.2 remains the frozen version of record.
v1.4.1 stands as verified-but-not-frozen: its features work as
designed (the band converted g09, g19 and g26 from silent wrong
verdicts into human decisions across the two runs; the sweep
confirmed fail_at=-10; decision memory is implemented and tested),
but the freeze belongs to the version that passed the full proof.

## 1.4.1 — 2026-12-08
- Bug fix (found by the v1.4.0 verification run, which crashed on the
  first case): _post() used fail_at/warn_at without receiving them —
  the new thresholds were threaded into review_string's signature but
  not into the function that computes the verdict. v1.4.0 as shipped
  could not complete any judged review. The unit suite passed because
  no test called review_string end-to-end; that hole is now closed by
  ReviewStringEndToEndTest, which stubs only the network and walks
  build_payload -> _post -> compute_verdict, asserting the verdict
  under default and custom thresholds.

## 1.4.0 — 2026-12-08
- Boundary-band re-judgment (--band-repeat N): warn/fail verdicts with
  score >= -15 are re-judged fresh; if the repeats cross the fail line
  both ways the string is marked contested for a human, never averaged
  (the GEMBA-MQM V2 lesson, applied at the boundary only, so cost
  stays bounded).
- Human-decision memory (--decisions FILE, recorded with
  `python3 -m grok_l10n_qa.decisions`): strings the reviewer already
  approved as-is are exempted from re-judging, and the most similar
  past rulings ride in the judge payload as project memory
  (LQA-Memory-lite; Smartling's pattern at CLI scale).
- Tunable verdict thresholds (--fail-at / --warn-at) and a threshold
  sweep in eval/run_eval.py (--sweep), which also prints token usage
  totals — thresholds chosen from labelled data, not folklore.
- Note: this version reopens the freeze by the owner's decision; it
  becomes the frozen version only after a live verification run under
  the standing rule (accuracy at/above the v1.3.2 baseline, no new
  regressions).

## 1.3.2 — 2026-12-08
- FREEZE. The prompt is reverted to the exact v1.3.0 wording — the
  version that passed the full closing test (80% benchmark +
  triangulation proof). The v1.3.1 calibration is NOT carried: its
  verification run scored 83% but regressed three borderline cases
  (g04, g15, g26: fail -> warn), and the freeze rule requires no
  regressions. The cache-key fix from 1.3.1 (reference column) is
  kept — it is a pure bug fix with a regression test. Calibration
  learnings are recorded in docs/DEVELOPMENT.md as measured backlog.

## 1.3.1 — 2026-12-08
- Bug fix (found by the closing test): the verdict-cache key ignored
  the reference column, so triangulation runs silently reused
  pivot-only verdicts (27/28 hits). The key now includes the reference
  (glossary and configuration were already included).
- Prompt calibration from the 30-case benchmark misses, as general
  rules: false friends and wrong person/gender are critical; register
  is judged explicitly in both directions; under the flag policy, a
  preserved unit/number is never an error.

## 1.3.0 — 2026-12-08
- Provider-agnostic judge client: the tool stays Grok-first by default
  (xAI endpoint, GROK_MODEL), but any OpenAI-compatible API can drive
  the judgment layer via LLM_BASE_URL / LLM_API_KEY / LLM_MODEL —
  including local runtimes. This also lets the golden benchmark score
  judges from different providers against each other, and is the
  on-ramp for a true cross-family blind second judge.

## 1.2.0 — 2026-12-08
- Triangulation mode: an optional `reference` column/field carries the
  game's original-language text. When present, the judge receives it
  as `reference_original` with an explicit instruction: the reference
  is the ultimate authority and the source column may be an imperfect
  pivot. Born from the Minds Beneath Us pilot, where the game's own
  English column rewrote, compressed and misaligned lines — judging
  PT-BR against the pivot alone convicted correct translations that
  the Chinese original absolved (~25 of 30 Grok fails in one lot).

## 1.1.0 — 2026-12-08
- Apply fixes: `--apply report.json --fixed-out file` writes a corrected
  copy of the table (CSV, JSON, PO, Unity CSV) from accepted Grok
  suggestions, with a changes log. The input is never overwritten;
  contested and suppressed findings are never auto-applied.
- Streaming saves: during a Grok run, the verdict cache and a partial
  report are rewritten every 10 reviews — an interrupted run loses a
  handful of reviews, not the whole audit.
- Benchmark: the golden set grows to 30 cases and gains
  `eval/BENCHMARK.md` (method, scoring, results table) — a public,
  game-text judge benchmark in the making.

## 1.0.0 — 2026-12-08
Research-driven redesign (AutoMQM / GEMBA-MQM, Xbench/Weblate,
Crowdin AI Pipelines — see docs/DEVELOPMENT.md):
- The judge no longer emits a verdict or score. It enumerates errors
  ({span, category, severity, detail}); the CLI computes the verdict
  from fixed weights (critical 25 / major 5 / minor 1). Reproducible
  and model-swappable.
- Bidirectional consistency: different sources collapsed into one
  identical target are flagged (`collapsed_translation`), plus an
  ALL-CAPS counterpart check (`caps_mismatch`).
- Retrieved precedent: the 2 most similar lines from the same table
  ride along with every review (`--no-precedent` disables).
- Blind second judge: `--escalate MODEL` re-judges warn/fail strings
  without seeing the first verdict; disagreement is flagged
  `contested` for the human queue, never averaged.
- Findings baseline: `--baseline` suppresses accepted findings
  (deterministic kinds and grok_ok/grok_warn/grok_fail).
- Context sidecar: `--context-file` injects per-key notes about where
  a string appears; short fragments are marked for lenient judging.
- Pseudolocalization: `--pseudo-out` writes an accented, ~40% expanded,
  bracket-marked table for in-game layout/hardcoding tests.

## 0.9.0 — 2026-12-08
- Evaluation harness (`eval/`): a 12-case golden set with expected
  verdicts and a runner that scores the judge's accuracy — quality of
  the judgment layer is now a measurable, regressable number.
- Verdict cache (`--cache file.json`): reviews are keyed by a hash of
  content + configuration; re-audits only bill for strings that changed.
- Glossary relevance filter: each review now receives only the approved
  terms occurring in that string's source (the deterministic layer
  still checks the full glossary).

## 0.8.0 — 2026-12-08
- On-demand context retrieval: the review schema gains `needs_context` /
  `context_query`. When the model cannot judge a name, reference or
  event, it asks for a lookup; the tool searches the whole string table
  for that term (or character) and re-asks once with the matches as
  context. One retrieval round, only for lines that ask — this replaces
  blind fixed context with the context that is actually missing.

## 0.7.0 — 2026-12-08
- Scene context mode: `--context N` sends N neighbouring lines before
  and after each string (file order) with every Grok review, so voice
  consistency, flow and references are judged across the scene instead
  of one isolated line. The prompt instructs the model to judge only
  the main string. Off by default (context adds tokens per call).

## 0.6.0 — 2026-12-08
- Parallel Grok layer: `--jobs N` (default 4, order-preserving thread
  pool) — sequential review at ~7 s/string made full-game audits
  impractical.
- ICU MessageFormat support in the placeholder check: plural/select
  argument identifiers are compared as multisets, so a dropped ICU
  argument is caught instead of mangled by naive brace matching.
- New deterministic cross-string check: the same source translated in
  more than one way is flagged (`inconsistent_translation`, warning) —
  the mechanical half of term/voice drift.

## 0.5.1 — 2026-12-08
- Deterministic guard: suggestions are blanked on `ok` verdicts (live runs
  showed the model echoing the target as a suggestion on fine strings).

## 0.5.0 — 2026-12-08
- Grok layer generalized beyond EN -> PT-BR: `--source-lang` / `--target-lang`
  (defaults derived from the locale flags; common locales map to names).
- Prompt v2, driven by the first live proof's findings: explicit severity
  rubric (fail / warn / ok), glossary declared MANDATORY (a deviation is a
  fail, never a warn), a configurable units policy (`--units
  flag|convert|keep`), and a consistency rule — the suggestion must fix
  exactly the listed issues and never contradict them.

## 0.4.1 — 2026-12-08
- Security pass: XLIFF loader rejects DOCTYPE declarations; Markdown
  report rendering escapes untrusted string content; SECURITY.md with
  threat model (env-only API key, zero dependencies, advisory LLM layer).

## 0.4.0 — 2026-12-08
- Unity Localization CSV table loader (Key/Id + `Name(code)` locale
  columns), with `--source-locale` / `--target-locale` flags. Format
  verified against the official Unity documentation.

## 0.3.1 — 2026-12-08
- Grok layer reports token usage totals (prompt/completion) alongside
  elapsed time.

## 0.3.0 — 2026-12-08
- XLIFF 1.2 loader (inline tags preserved, namespace noise stripped).
- GitHub Actions CI: unit tests on Python 3.11–3.13 plus a demo-audit
  smoke test that must catch the planted errors.

## 0.2.1 — 2026-12-08
- Grok client rebuilt from the xAI documentation: strict `json_schema`
  structured outputs with `json_object` fallback; parameters grok-4
  rejects are never sent (locked by tests). Development rules and
  verified contracts recorded in docs/DEVELOPMENT.md.

## 0.2.0 — 2026-12-08
- gettext PO loader; Grok batch timing stats.

## 0.1.0 — 2026-12-08
- First release: deterministic checks (placeholder/tag integrity,
  glossary enforcement, untranslated leftovers, length budgets,
  whitespace/punctuation), Grok judgment layer, CSV/JSON inputs,
  JSON/Markdown reports, CI-friendly exit codes.
