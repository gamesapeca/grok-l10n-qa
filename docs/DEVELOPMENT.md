# Development rules

## Research first — never guess an API

This project integrates external APIs (above all the xAI/Grok API). Code
that touches an external contract is written **from documentation and
verified references, not from memory or vibes**:

1. Read the official docs / API reference for the exact endpoint,
   parameters and response shape before writing the call.
2. Record what was verified, and from where, in this file.
3. Encode the verified contract in a unit test (payload shape, banned
   parameters, parsing), so a future change that drifts from the docs
   fails loudly.
4. If the docs and a secondary source disagree, prefer the official docs
   and note the disagreement.

## Verified: xAI Chat Completions (2026-12-08)

Sources: docs.x.ai API reference and model-capability pages (via the
doc-api mirror of docs.x.ai), the ReqLLM xAI provider source, and
community xAI skills summarizing docs.x.ai.

- Base URL `https://api.x.ai/v1`; `POST /chat/completions`; auth header
  `Authorization: Bearer $XAI_API_KEY`. OpenAI-compatible.
- `response_format` accepts `{"type": "json_object"}` and strict
  `{"type": "json_schema", "json_schema": {"name", "strict", "schema"}}`
  on grok-4 / grok-4-fast. JSON Schema constraints are limited (no
  `minLength`/`pattern`-style constraints); keep schemas simple and set
  `additionalProperties: false` on the root object.
- grok-4 does **not** support `presence_penalty`, `frequency_penalty` or
  `stop` — sending them errors. Never add them.
- Model ids are discovered via `GET /v1/language-models`; the client
  default was `grok-4` when this section was verified and is
  `grok-4.3` since v0.4.2 (see "Model choice" below), overridable
  with `GROK_MODEL`.
- Note: xAI positions Chat Completions as the legacy surface and the
  Responses API as where new features land first. Re-evaluate the
  endpoint choice when adding tools/search features.

## Verified: GitHub Actions Python CI (2026-12-08)

Source: GitHub Docs, "Building and testing Python" and the setup-python
action README. Workflow uses `actions/checkout@v4` +
`actions/setup-python@v5` with an explicit Python version matrix,
top-level `permissions: contents: read`, and `fail-fast: false` so one
version's failure does not hide the others. The demo audit runs as a
smoke test: it must exit 1 (planted errors caught) and the report must
mention the expected issue kinds.

## Verified: Unity Localization CSV format (2026-12-08)

Source: Unity Manual, com.unity.localization — "Importing and exporting
CSV files" (docs.unity3d.com/Packages/com.unity.localization@1.2/manual/CSV.html).
An export has `Key` and `Id` columns, then one column per locale headed
`Name(code)` — e.g. `English(en)`, `French(fr)`. The "With Comments"
variant adds `Shared Comments` and per-locale `<header> Comments`
columns; the loader ignores comment columns. Locale columns are matched
by the code in parentheses; `--source-locale` defaults to `en` and
`--target-locale` to `pt-BR`. Unity's built-in JSON collection export
exists but its shape is a different (whole-collection) format; CSV is
the documented translator-exchange format, so it is the one supported.

## Security pass (2026-12-08)

Audited before hardening: API key is env-only and never logged (checked
every use site); `.gitignore` already covered `.env`; stdlib-only means
zero third-party supply chain; urllib keeps default TLS verification.
Hardened: XLIFF loader rejects DOCTYPE (entity expansion), Markdown
report cells/headings escape untrusted string content. Policy and threat
model live in SECURITY.md; both hardenings are locked by tests.

## Model choice (2026-12-08, from xAI's current catalogue)

The bare `grok-4` id is legacy and no longer the right default.
Current text lineup (official pricing page): grok-4.7 flagship
(500K ctx, $2.00/$0.50 cached/$6.00 per 1M), grok-4.6 and grok-4.5 at
the same headline price, grok-4.3 (1M ctx, $1.25/$0.20/$2.50,
reasoning effort none-high, batch -20%), grok-4.20-0309 variants at
the 4.3 price; grok-build-0.1 reached end of life on 2026-11-19.
For this tool's task shape — many small independent per-string
judgments with strict JSON verdicts — the default is **grok-4.3**:
full reasoning available, far cheaper output, and the huge context
window is simply unused headroom. grok-4.7 is the escalation option
for a second pass over failed/disputed strings (set GROK_MODEL).

## Live proof findings -> prompt v2 (2026-12-08)

First live run (grok-4.3, fictional sample): the model caught the
planted semantic drift and a subtle mid-sentence capitalization slip,
but (a) called a glossary deviation a mere warn while the
deterministic layer treats glossary as an error, and (b) flagged the
miles->km conversion as wrong yet kept it in its own suggestion.
Diagnosis: prompt engineering, not model vintage — the prompt had no
severity rubric, no units policy and no consistency requirement.
Prompt v2 adds all three (see grok_client.build_system_prompt).

## v0.6.0 limitation pass

Parallel reviews (bounded pool, order preserved), ICU argument-set
comparison, and a same-source/different-target consistency warning.
Still open by design: arc-level voice review remains the human reading
the aggregated report; the checks above cover its mechanical half.

## v0.7.0 scene context

`--context N` narrows (does not close) the line-by-line gap: reviews
now see neighbouring dialogue. What remains out of reach for any text
audit: whether a line matches what is on screen at that moment. That
is playtest territory and is stated as such.

## v0.8.0 on-demand retrieval

Fixed windows send context whether it is needed or not. The schema
now lets the reviewer request a specific lookup (needs_context /
context_query); find_context searches the table and the line is
re-judged once with the evidence. A fuller agentic variant (the model
calling a search tool mid-review via the Responses API) remains a
possible future step; the two-pass design delivers the same effect
today with predictable cost.

## Roadmap after the v0.9 reflection

Built: eval harness, verdict cache, glossary relevance filtering.
Designed, not yet built (in expected value order):
1. Two-tier cascade — grok-4.3 judges everything; warn/fail verdicts
   are re-judged by grok-4.7 before reaching the report. Spends the
   flagship only where the verdict is contested.
2. Scene-batch calls — one call per scene block with an array schema,
   amortizing the system prompt and giving native dialogue flow;
   needs careful failure isolation per string.
3. PO reference capture (#: file references) for true scene grouping
   instead of file-order neighbourhoods.

## v1.0.0 research pass

A survey of commercial LQA tools (Phrase/Smartling/Lokalise/Crowdin,
Xbench, Weblate, Okapi) and QE research (GEMBA-MQM, AutoMQM, ESA,
xCOMET) drove the 1.0 redesign: enumerated errors with code-computed
verdicts, bidirectional consistency, fuzzy precedent retrieval,
blind cross-model escalation, findings baselines, context sidecars
and pseudolocalization. Noted and rejected for now: verbalized model
confidence (systematically overconfident) and local QE regressors as
a core dependency (heavy weights, no explanations, unproven on game
text). Full survey notes live with the project's research archive.

## Pilot lesson (Minds Beneath Us, 2026-12-08)

403 real lines: the deterministic layer found defects two closure
audits had missed; the Grok layer raised 30 fails, of which ~25 were
absolved against the Chinese original — the game's English data
column is an unreliable pivot. 49 lines were truly wrong and were
fixed through the project pipeline. Tool change (v1.2.0): optional
reference column so the judge triangulates against the original
instead of trusting the pivot. Standing rule for this class of game:
the tool points, the original decides.

## Calibration backlog (measured, 2026-12-08)

v1.3.1 calibration experiment, verified live: 83% vs 80% baseline,
but not strictly better. Targeted fixes that worked: g08 (register,
via the explicit register instruction), g18 (person/gender as
critical), g10, g21 (preserved unit is never an error). Overshoot:
g19 register went warn->fail. Regressions: g04, g15, g26 slipped
fail->warn — all one-grade oscillations at the fail/warn boundary;
g04 had already flipped between runs with no prompt change, so part
of the movement is judge variance, not the prompt. Unmoved: g13
(false friend seen but underestimated, twice).
Implemented in v1.4.0:
1. Boundary-band re-judgment (--band-repeat): scores near the fail
   line are re-judged; disagreement across the line marks the string
   contested instead of silently picking a side. Also shipped:
   human-decision memory (--decisions) and tunable thresholds with
   an eval sweep (--fail-at/--warn-at, run_eval --sweep).
Future-cycle candidates, in order:
2. A deterministic false-friend candidate list per language pair
   (actually/atualmente, pretend/pretender, ...): the code flags
   candidates, the judge decides — recall from code, precision from
   the model, the same split as the glossary route.
3. Name-canon precedent: project name conventions (e.g. Camleon Bai)
   belong in the glossary the tool already enforces.

## Final model test (measured, 2026-12-08)

grok-4.7 on the same 30-case ruler, frozen prompt: 25/30 = 83% —
a tie with the best 4.3 run. The pre-written decision rule (90%+
and no regression -> 4.7 becomes the default judge) was NOT met:
4.7 regressed g09 and g30 against both 4.3 runs. grok-4.3 stays
the default judge.
The profiles are mirror images: 4.3's misses are under-calls (real
errors scored too lightly — the expensive defect); ALL of 4.7's
misses are over-calls, and it caught every real fail, including
the stubborn false friend g13 that 4.3 missed twice. Recorded for
a future cycle: the pair is a natural escalation couple — 4.3 as
the everyday judge, 4.7 via --escalate on contested strings,
where its recall is worth its noise. Also recorded: eval/run_eval
does not log token usage; exact per-model cost reporting needs a
usage counter in the runner before the numbers go in a report.

Measured on the golden set (v1.4.1 verification, 2026-12-08): the
band works as designed — g09, a case both 4.3 baselines had right,
flipped to fail in the band run and the repeats crossed the line,
so it shipped as contested (a human decision) instead of a silent
regression. The sweep settled the threshold question: fail_at -8
through -20 all score identically (80%); the default -10 stands.
Known blind spot, by construction: the band only re-judges warn/
fail verdicts, so a miss the judge never sees (an ok verdict on a
line with an addition, g24) passes untouched. Length-expansion is
the natural suspicion trigger for such a re-judgment; not built.

Freeze verdict (2026-12-08): v1.4.1 does not freeze (see
CHANGELOG). The two band runs together isolated the remaining
structural blind spot precisely: the band re-judges the INDECISIVE
judge (score near the line); it cannot catch the BLIND judge — an
error the model never enumerates is born with score 0, far from
the band, and passes both layers (g24, twice, identically: an
addition of one word, invisible in both runs). First item for any
future cycle: suspicion-triggered re-judgment of ok verdicts whose
target expands notably beyond the source (additions inflate
length; the deterministic layer already measures expansion), so
blind-spot candidates enter the band by evidence, not by verdict.

Next-cycle agenda (owner's direction, 2026-12-08): precise context
by vectorization. Today's retrieval is lexical (token overlap for
precedent and decisions, file order for scene neighbours, substring
for on-demand lookups) — it misses paraphrases and synonyms. Plan:
(1) TF-IDF sparse vectors + cosine similarity, pure stdlib, for
precedent / decision / context-query retrieval — rare terms (names,
terminology) weigh more, which is exactly what precedent needs;
no new dependency and no second API, so the Grok-first judging
layer is untouched. (2) Computed signals as context: corpus counts
(name canon), length-expansion flags — facts the code counts and
hands to the judge, instead of raw text it would have to count
itself. Neural embeddings via an external API are the alternative
if TF-IDF proves too shallow; whether xAI offers an embeddings
endpoint must be checked before assuming one exists.
