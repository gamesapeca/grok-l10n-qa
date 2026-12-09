"""Deterministic localization checks. No network, no API key required.

These mirror the mechanical layer of a professional fan-localization audit:
placeholder/tag integrity, glossary enforcement, untranslated leftovers,
length budgets and punctuation hygiene.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

PLACEHOLDER_RE = re.compile(r"(\{\d+\}|\{[^}]+\}|%[sd]|%[0-9]\$[sd]|</?[a-zA-Z][^>]*>)")

@dataclass
class Issue:
    key: str
    kind: str
    severity: str  # error | warning
    detail: str

@dataclass
class Entry:
    key: str
    source: str
    target: str
    character: str = ""
    max_chars: int | None = None
    reference: str = ""

def _placeholders(text: str) -> list[str]:
    return sorted(PLACEHOLDER_RE.findall(text))

ICU_MARKERS = (", plural,", ", select,", ", selectordinal,")

def _icu_args(text: str) -> list[str] | None:
    """Argument identifiers of an ICU MessageFormat string, at any nesting
    depth (plural/select option bodies included), or None when the text is
    not ICU. Comparing identifier multisets catches a dropped plural/select
    argument that naive brace matching would mangle."""
    if not any(m in text for m in ICU_MARKERS):
        return None
    return sorted(re.findall(r"\{\s*([A-Za-z0-9_]+)\s*[,}]", text))

def check_entry(entry: Entry, glossary: dict[str, str]) -> list[Issue]:
    issues: list[Issue] = []
    src, tgt = entry.source, entry.target

    if not tgt.strip():
        issues.append(Issue(entry.key, "empty", "error", "Target string is empty."))
        return issues

    if tgt == src and re.search(r"[A-Za-z]{3,}", src):
        issues.append(Issue(entry.key, "untranslated", "error",
                            "Target is identical to the source (possible leftover)."))

    s_icu, t_icu = _icu_args(src), _icu_args(tgt)
    if s_icu is not None or t_icu is not None:
        if (s_icu or []) != (t_icu or []):
            issues.append(Issue(entry.key, "placeholder_mismatch", "error",
                                f"ICU arguments differ. Source: {s_icu} Target: {t_icu}"))
    else:
        sp, tp = _placeholders(src), _placeholders(tgt)
        if sp != tp:
            issues.append(Issue(entry.key, "placeholder_mismatch", "error",
                                f"Placeholders/tags differ. Source: {sp} Target: {tp}"))

    for term, approved in glossary.items():
        if re.search(rf"\b{re.escape(term)}\b", src, re.IGNORECASE):
            if approved.lower() not in tgt.lower():
                issues.append(Issue(entry.key, "glossary", "error",
                                    f"Source uses '{term}'; approved translation "
                                    f"'{approved}' not found in target."))

    if entry.max_chars and len(tgt) > entry.max_chars:
        issues.append(Issue(entry.key, "length", "warning",
                            f"Target has {len(tgt)} chars; budget is {entry.max_chars}."))

    if "  " in tgt:
        issues.append(Issue(entry.key, "double_space", "warning", "Double space in target."))
    if tgt != tgt.strip():
        issues.append(Issue(entry.key, "outer_whitespace", "warning",
                            "Leading/trailing whitespace in target."))
    if src.rstrip().endswith(("!", "?", ".")) and not tgt.rstrip().endswith(("!", "?", ".", ":", ";")):
        issues.append(Issue(entry.key, "terminal_punctuation", "warning",
                            "Source ends with punctuation that the target dropped."))
    return issues

CAPS_RE = re.compile(r"\b[A-Z]{3,}\b")

def run_checks(entries: list[Entry], glossary: dict[str, str]) -> list[Issue]:
    out: list[Issue] = []
    for e in entries:
        out.extend(check_entry(e, glossary))
    # Cross-string consistency: the same source translated in more than one
    # way is the mechanical half of voice/term drift (the judgment half is
    # the Grok layer's, reading the aggregated report).
    by_source: dict[str, list[Entry]] = {}
    for e in entries:
        if e.source.strip() and e.target.strip():
            by_source.setdefault(e.source, []).append(e)
    for src, group in by_source.items():
        targets = {e.target for e in group}
        if len(targets) > 1:
            keys = ", ".join(e.key for e in group)
            for e in group:
                out.append(Issue(e.key, "inconsistent_translation", "warning",
                                 f"Same source translated {len(targets)} different ways "
                                 f"across keys: {keys}."))
    # Reverse consistency: different sources collapsed into one identical
    # target (long targets only; short UI labels legitimately converge).
    by_target: dict[str, list[Entry]] = {}
    for e in entries:
        if e.target.strip() and len(e.target.strip()) >= 12:
            by_target.setdefault(e.target, []).append(e)
    for tgt, group in by_target.items():
        if len({e.source for e in group}) > 1:
            keys = ", ".join(e.key for e in group)
            for e in group:
                out.append(Issue(e.key, "collapsed_translation", "warning",
                                 f"Different sources share this identical target "
                                 f"across keys: {keys}."))
    # ALL-CAPS counterpart: a shouted word in the source should stay
    # shouted in the target (Xbench-style counterpart check).
    for e in entries:
        s_caps = set(CAPS_RE.findall(e.source))
        if s_caps and not (set(CAPS_RE.findall(e.target)) & s_caps):
            if not set(CAPS_RE.findall(e.target)):
                out.append(Issue(e.key, "caps_mismatch", "warning",
                                 f"Source has ALL-CAPS word(s) {sorted(s_caps)}; "
                                 f"target has none."))
    return out
