# GrokL10n QA

[![CI](https://github.com/gamesapeca/grok-l10n-qa/actions/workflows/ci.yml/badge.svg)](https://github.com/gamesapeca/grok-l10n-qa/actions/workflows/ci.yml)


**Audit game localization the way a professional fan-localization team does —
mechanical checks first, then an AI judgment layer powered by Grok (xAI).**

Born from real PT-BR localization work on narrative games (complete,
zero-residue translations shipped via reverse engineering and runtime
patching), GrokL10n QA turns that audit method into a tool anyone can run.

## Two layers

1. **Deterministic checks** (no API key, no network):
   - Placeholder/tag integrity (`{0}`, `%s`, `<b>…</b>` must survive translation)
   - Glossary enforcement — the canonical term bible: one term, one form
   - Untranslated leftovers (target identical to source)
   - UI length budgets, whitespace and terminal-punctuation hygiene

2. **Grok judgment layer** (`--grok`, needs `XAI_API_KEY`):
   - Fidelity: meaning drift the mechanical layer cannot see
     (the sample data plants one: *"two miles ahead"* became
     *"três quilômetros daqui"* — wrong distance, perfect grammar)
   - Character voice consistency, PT-BR naturalness, glossary compliance
   - Structured JSON verdicts (`ok | warn | fail`) with concrete suggestions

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
export GROK_MODEL=grok-4      # optional
python -m grok_l10n_qa samples/strings.csv --glossary samples/glossary.json --grok --out report
```

Input is CSV, JSON, gettext PO, XLIFF or a Unity Localization CSV export: `key, source, target, character, max_chars`.
Reports are written as JSON + Markdown. Exit code is non-zero when errors
(or Grok fails) are found, so it drops straight into CI.

## Why

Fan localization fails in predictable places: a dropped placeholder crashes
a dialog, a glossary drift breaks immersion, a "translated" string is still
English. Teams catch these with a *complete-mapping* audit — every string
inventoried, every rule checked. This tool automates that audit and adds the
one thing checklists can't do: reading for meaning, with Grok.

## Roadmap

- [x] Deterministic checks + CLI + reports
- [x] Grok judgment layer (per-string structured verdicts)
- [x] Batch Grok review with elapsed-time stats (feedback for the Grok team)
- [x] gettext PO loader (CSV/JSON/PO inputs)
- [x] XLIFF 1.2 loader (CSV/JSON/PO/XLIFF inputs)
- [x] Unity Localization CSV table loader (`--source-locale` / `--target-locale`)
- [ ] Character voice sheets as first-class input
- [ ] GitHub Action

## Tests

```bash
python -m unittest discover -s tests
```

MIT licensed. Built by [@gamesapeca](https://github.com/gamesapeca) as part of
an ongoing PT-BR game-localization practice.

## Example output

Running the bundled demo (`samples/strings.csv`, with planted errors)
produces a Markdown report like:

| Key | Kind | Severity | Detail |
|---|---|---|---|
| dlg_mara_02 | glossary | error | Source uses 'health potion'; approved translation 'Poção de Vida' not found in target. |
| sys_save | untranslated | error | Target is identical to the source (possible leftover). |
| ui_shop | placeholder_mismatch | error | Placeholders/tags differ. Source: ['{0}', '{1}'] Target: ['{0}'] |

The semantic error planted in the demo (a distance quietly changed
from "two miles" to "três quilômetros") is exactly the class only the
Grok layer can judge — run with `--grok` to see its verdict.
