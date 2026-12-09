# GrokL10n QA — audit report

- Strings audited: 9
- Deterministic errors: 3
- Deterministic warnings: 0
- Grok-reviewed strings: 0 (fails: 0)

## Deterministic issues

| Key | Kind | Severity | Detail |
|---|---|---|---|
| dlg_mara_02 | glossary | error | Source uses 'health potion'; approved translation 'Poção de Vida' not found in target. |
| sys_save | untranslated | error | Target is identical to the source (possible leftover). |
| ui_shop | placeholder_mismatch | error | Placeholders/tags differ. Source: ['{0}', '{1}'] Target: ['{0}'] |
