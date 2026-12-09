# GrokL10n QA

[![CI](https://github.com/gamesapeca/grok-l10n-qa/actions/workflows/ci.yml/badge.svg)](https://github.com/gamesapeca/grok-l10n-qa/actions/workflows/ci.yml)

**Audit game localization the way a professional fan-localization team does —
mechanical checks first, then an AI judgment layer powered by Grok (xAI).**

Born from real PT-BR localization work on narrative games (complete,
zero-residue translations shipped via reverse engineering and runtime
patching), GrokL10n QA turns that audit method into a tool anyone can run —
for any source/target language pair.

## Proven on a real game

The tool was piloted on a complete, already-shipped fan translation of a
narrative game (403 dialogue lines, Chinese → English → PT-BR) that had
already passed two full closure audits. The pilot found **49 real errors
both audits had missed** — lost italic tags, terminology drift, dropped
punctuation, quiet additions — for **≈ US$ 0.56** of API usage.

The pilot also produced the tool's central design finding: **the English
column of a game is an unreliable pivot.** It rewrites, compresses and
occasionally misaligns lines, and a judge reading only the pivot convicts
correct translations. Re-judging the 28 lines the pilot had condemned,
this time with the **original-language column attached**, moved the
verdicts from 2 ok / 14 warn / **12 fail** to 20 ok / 7 warn / **1 fail**.
That is why GrokL10n QA supports a `reference` column: when a table
carries the game's original text, the judge reads *it* as the ultimate
authority — triangulation instead of pivot trust.

## How it works

1. **Deterministic checks** (no API key, no network):
   - Placeholder/tag integrity (`{0}`, `%s`, `<b>…</b>` must survive translation)
   - Glossary enforcement — the canonical term bible: one term, one form
   - Untranslated leftovers, ICU MessageFormat argument drift
   - Same source translated two ways (inconsistency warning)
   - UI length budgets, whitespace and terminal-punctuation hygiene
   - Pseudolocalization export for in-game layout testing

2. **Grok judgment layer** (`--grok`, needs an xAI API key):
   - The model **enumerates errors** (span, category, severity) — the
     **verdict is computed by code** from fixed severity weights
     (AutoMQM/GEMBA-MQM principle: never trust a model-generated score)
   - Retrieved precedent: the most similar already-translated lines ride
     in the prompt, so terminology and voice stay consistent
   - Scene context, per-key context notes, and on-demand retrieval when
     the judge asks for a name or term (`needs_context`)
   - Triangulation via the optional `reference` (original-language) column
   - A blind second judge (`--escalate`) for contested strings —
     disagreement goes to a human queue, never averaged away
   - Boundary-band re-judgment (`--band-repeat`): borderline verdicts are
     re-judged; crossing the fail line both ways marks the string contested
   - Human-decision memory (`--decisions`): strings a reviewer already
     approved are exempted, and past rulings ride in the prompt
   - Accepted suggestions can be applied back into a corrected copy of
     the table (`--apply`), with a full change log — the original file
     is never overwritten

The judge is Grok-first by default (`grok-4.3`); any OpenAI-compatible
endpoint can drive the layer via `LLM_BASE_URL` / `LLM_API_KEY` /
`LLM_MODEL`, which is also how the benchmark below compares judges.

## Benchmark

A public 30-case golden set (planted errors with known verdicts) lives in
[`eval/`](eval/BENCHMARK.md) — to our knowledge the first published
LLM-judge benchmark for game string tables. Current results:

| Judge | Tool | Accuracy |
|---|---|---|
| grok-4.3 | v1.3.2 (frozen) | 24/30 = 80% |
| grok-4.7 | v1.3.2 | 25/30 = 83% |

Full per-run notes, regressions and the freeze criteria are recorded in
[`eval/BENCHMARK.md`](eval/BENCHMARK.md). The misses are not hidden:
register shifts and borderline severity calls are the known hard tail,
and the pipeline is designed so a judge miss does not become a shipped
error (deterministic gate + adjudication against the original).

## Use it as a GitHub Action

```yaml
- uses: gamesapeca/grok-l10n-qa@v1.0.1
  with:
    strings: path/to/your-table.csv
    glossary: path/to/glossary.json   # optional
    grok: "true"                      # optional — judgment layer
    xai-api-key: ${{ secrets.XAI_API_KEY }}
```

The job fails when the audit finds errors (or Grok fails), and the
Markdown + JSON reports are uploaded as a workflow artifact.

## Quickstart

```bash
git clone https://github.com/gamesapeca/grok-l10n-qa
cd grok-l10n-qa
python -m grok_l10n_qa samples/strings.csv --glossary samples/glossary.json --out report
```

Sample output (from `samples/`, fictional strings with planted errors):

```
Audited 9 strings: 3 errors, 0 warnings, 0 Grok fails.
| dlg_mara_02 | glossary             | Source uses 'health potion'; approved translation 'Poção de Vida' not found |
| sys_save    | untranslated         | Target is identical to the source (possible leftover)                    |
| ui_shop     | placeholder_mismatch | Placeholders differ. Source: ['{0}', '{1}'] Target: ['{0}']              |
```

With the Grok layer:

```bash
export XAI_API_KEY=...        # your xAI key
python -m grok_l10n_qa samples/strings.csv --glossary samples/glossary.json --grok --out report
```

Input is CSV, JSON, gettext PO, XLIFF or a Unity Localization CSV export:
`key, source, target, character, max_chars` (+ optional `reference`).
Reports are written as JSON + Markdown. Exit code is non-zero when errors
(or Grok fails) are found, so it drops straight into CI. Verdicts are
cached by content hash (`--cache`) and saved incrementally, so an
interrupted audit of a full game never restarts from zero.

## Design principles

- **Code decides, the model opines.** Scores and verdicts are computed,
  never generated.
- **The original outranks the pivot.** When the table carries the game's
  original language, it is the authority.
- **Uncertainty is routed, not hidden.** Contested strings go to a human;
  accepted findings are baselined, not re-litigated.
- **No silent fixes.** The tool suggests; a human approves; application
  writes a new file with a change log.

## Status

- **1.0.0** is the first public release. Its judge configuration is the
  one verified end-to-end on a real game (benchmark 24/30 = 80% with
  grok-4.3, triangulation proof 12 fail → 1 fail), and it includes the
  verified decision-memory, boundary-band and threshold features. The
  internal development history (0.1.0–1.4.1) — including the runs that
  did *not* pass verification, and why — is preserved in the
  [`CHANGELOG`](CHANGELOG.md) and [`eval/BENCHMARK.md`](eval/BENCHMARK.md).

## Roadmap

- [ ] Character voice sheets as first-class input
- [ ] Vectorized (TF-IDF) precedent retrieval
- [ ] Suspicion-triggered re-judgment of `ok` verdicts (length-expansion)
- [x] GitHub Action

## Tests

```bash
python -m unittest discover -s tests
```

MIT licensed. Built by [@gamesapeca](https://github.com/gamesapeca) from an
ongoing PT-BR game-localization practice.
