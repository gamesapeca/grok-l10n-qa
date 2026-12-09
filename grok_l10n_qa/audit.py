"""Audit orchestration: load strings + glossary, run deterministic checks,
optionally add the Grok judgment layer, and emit JSON/Markdown reports."""
from __future__ import annotations

import argparse
import re
import csv
import json
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

from .checks import Entry, Issue, run_checks
from .grok_client import review_string
from .decisions import decision_for, find_similar, load_decisions

def load_entries(path: Path, source_locale: str = 'en', target_locale: str = 'pt-BR') -> list[Entry]:
    if path.suffix.lower() in (".xlf", ".xliff"):
        return load_xliff(path)
    if path.suffix.lower() == ".po":
        return load_po(path)
    if path.suffix.lower() == ".csv" and is_unity_csv(path):
        return load_unity_csv(path, source_locale, target_locale)
    if path.suffix.lower() == ".json":
        rows = json.loads(path.read_text(encoding="utf-8"))
        return [Entry(**{k: r.get(k) for k in ("key", "source", "target", "character", "max_chars", "reference")}) for r in rows]
    with path.open(encoding="utf-8", newline="") as fh:
        out = []
        for r in csv.DictReader(fh):
            mc = r.get("max_chars") or None
            out.append(Entry(key=r["key"], source=r["source"], target=r["target"],
                             character=r.get("character", ""),
                             max_chars=int(mc) if mc else None,
                             reference=r.get("reference", "")))
        return out


def _po_unquote(tok: str) -> str:
    tok = tok.strip()
    if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"':
        try:
            return json.loads(tok)  # PO literals are C/JSON-style escapes
        except Exception:
            return tok[1:-1]
    return tok

def load_po(path: Path) -> list[Entry]:
    """Minimal gettext .po loader (stdlib only): msgctxt -> character,
    msgid -> source, msgstr -> target. Header entry is skipped."""
    entries: list[Entry] = []
    ctx, msgid, msgstr, state = "", None, None, None

    def flush():
        nonlocal msgid, msgstr, ctx
        if msgid:
            entries.append(Entry(key=f"po_{len(entries)}", source=msgid,
                                 target=msgstr or "", character=ctx))
        msgid, msgstr, ctx = None, None, ""

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("msgctxt"):
            flush(); state = "ctx"; ctx = _po_unquote(line[7:])
        elif line.startswith("msgid_plural"):
            state = None
        elif line.startswith("msgid"):
            if msgid is not None:
                flush()
            msgid, state = _po_unquote(line[5:]), "id"
        elif line.startswith("msgstr"):
            body = line[6:]
            if body.lstrip().startswith("["):
                body = body.split("]", 1)[-1]
            msgstr, state = _po_unquote(body), "str"
        elif line.startswith('"'):
            val = _po_unquote(line)
            if state == "id": msgid = (msgid or "") + val
            elif state == "str": msgstr = (msgstr or "") + val
            elif state == "ctx": ctx += val
    flush()
    return entries


def _inner_text(el) -> str:
    import re
    parts = [el.text or ""]
    for child in el:
        parts.append(ET.tostring(child, encoding="unicode"))
    text = "".join(parts)
    # Strip XML namespace noise from serialized inline tags (<ns0:x ...> -> <x ...>)
    text = re.sub(r' xmlns:ns\d+="[^"]*"', "", text)
    text = re.sub(r"<(/?)ns\d+:", r"<\1", text)
    return text.strip()

def load_xliff(path: Path) -> list[Entry]:
    """XLIFF 1.2 loader (stdlib only): trans-unit resname/id -> key,
    source/target inner content (inline tags preserved as text so the
    placeholder check sees them), note -> character hint."""
    text = path.read_text(encoding="utf-8")
    if "<!doctype" in text.lower():
        raise ValueError("XLIFF: DOCTYPE declarations are rejected (entity-expansion hardening)")
    root = ET.fromstring(text)
    def strip(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]
    entries = []
    for unit in root.iter():
        if strip(unit.tag) != "trans-unit":
            continue
        src = tgt = note = None
        for child in unit:
            name = strip(child.tag)
            if name == "source": src = _inner_text(child)
            elif name == "target": tgt = _inner_text(child)
            elif name == "note": note = (child.text or "").strip()
        if src:
            entries.append(Entry(key=unit.get("resname") or unit.get("id") or f"xliff_{len(entries)}",
                                 source=src, target=tgt or "", character=note or ""))
    return entries


_LOCALE_COL = None
def _locale_code(header: str) -> str | None:
    import re
    m = re.search(r"\(([^()]+)\)\s*$", header.strip())
    return m.group(1) if m else None

def load_unity_csv(path: Path, source_locale: str = "en",
                   target_locale: str = "pt-BR") -> list[Entry]:
    """Unity Localization CSV export loader (format per Unity docs):
    columns Key, Id, one column per locale headed 'Name(code)' — e.g.
    'English(en)', 'Portuguese(pt-BR)' — plus optional comment columns
    in the 'With Comments' variant, which are ignored here."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return []
    headers = list(rows[0].keys())
    def find_col(code: str) -> str | None:
        code = code.lower()
        for h in headers:
            c = _locale_code(h)
            if c and (c.lower() == code or c.lower().startswith(code + "-") or code.startswith(c.lower() + "-")):
                return h
        return None
    src_col, tgt_col = find_col(source_locale), find_col(target_locale)
    if not src_col or not tgt_col:
        raise ValueError(f"Unity CSV: locale columns not found "
                         f"(source={source_locale!r}, target={target_locale!r}); headers={headers}")
    out = []
    for r in rows:
        key = (r.get("Key") or "").strip()
        if key:
            out.append(Entry(key=key, source=r.get(src_col) or "",
                             target=r.get(tgt_col) or ""))
    return out

def is_unity_csv(path: Path) -> bool:
    try:
        with path.open(encoding="utf-8-sig", newline="") as f:
            header = f.readline()
        return "Key" in header and "(" in header and ")" in header
    except Exception:
        return False

LANG_NAMES = {"en": "English", "pt": "Portuguese", "pt-BR": "Brazilian Portuguese (pt-BR)",
              "es": "Spanish", "de": "German", "fr": "French", "it": "Italian",
              "ja": "Japanese", "ko": "Korean", "zh": "Chinese", "ru": "Russian"}

def lang_name(value: str) -> str:
    return LANG_NAMES.get(value) or LANG_NAMES.get(value.split("-")[0]) or value

def load_glossary(path: Path | None) -> dict[str, str]:
    if not path:
        return {}
    return json.loads(path.read_text(encoding="utf-8"))

def _ctx(e):
    return {"key": e.key, "character": e.character, "source": e.source, "target": e.target}

def find_context(entries, query: str, exclude_key: str = "", limit: int = 8):
    """Retrieve table lines that explain a name/term: substring match on
    source/target (terms of 3+ chars) or an exact character match."""
    terms = [t.lower() for t in re.split(r"[^\wÀ-ÿ-]+", query) if len(t) >= 3]
    out = []
    for e in entries:
        if e.key == exclude_key:
            continue
        hay = (e.source + " " + e.target).lower()
        if (query and e.character.lower() == query.lower()) or any(t in hay for t in terms):
            out.append(_ctx(e))
        if len(out) >= limit:
            break
    return out

def relevant_glossary(entry, glossary):
    """Only the approved terms that actually occur in this entry's source.
    The deterministic layer checks the whole glossary separately; sending
    the full book with every string wastes tokens and dilutes focus."""
    src = entry.source.lower()
    return {t: a for t, a in glossary.items()
            if re.search(rf"\b{re.escape(t.lower())}\b", src)}

def find_precedent(entries, entry, limit: int = 2):
    """Top similar lines from the same table (fuzzy source match via a
    word index + SequenceMatcher), used as 'how this game phrases it'
    precedent for the judge. Skipped on very large tables."""
    if len(entries) > 5000:
        return []
    import difflib
    words = {w.lower() for w in re.findall(r"\w{4,}", entry.source)}
    if not words:
        return []
    scored = []
    for e in entries:
        if e.key == entry.key:
            continue
        ew = {w.lower() for w in re.findall(r"\w{4,}", e.source)}
        if words & ew:
            scored.append((difflib.SequenceMatcher(None, entry.source, e.source).ratio(), e))
    scored.sort(key=lambda t: -t[0])
    return [_ctx(e) for _, e in scored[:limit]]

def pseudolocalize(text: str) -> str:
    """Pseudo-localized build text: accented vowels, ~40% expansion and
    bracket markers — surfaces hardcoded strings, missing glyphs and
    layout overflow when run inside the game."""
    table = str.maketrans("aeiouAEIOU", "áéíóúÁÉÍÓÚ")
    body = text.translate(table)
    pad = "·" * max(1, int(len(body) * 0.4))
    return f"⟦{body}{pad}⟧"

def review_all(entries, glossary, jobs: int = 4, context: int = 0,
               cache: dict | None = None, cache_key=None,
               precedent: bool = True, escalate_model: str | None = None,
               sidecar: dict | None = None, on_progress=None,
               band_repeat: int = 0, decisions: list | None = None,
               **review_kwargs):
    """Run the Grok layer with a bounded thread pool, preserving input
    order in the report. Sequential review costs ~7 s per string with
    reasoning on; parallelism is what makes full-game audits feasible.
    With context > 0, each review also receives that many neighbouring
    lines before and after (file order = dialogue order in most exports),
    so the model can judge voice and flow across a scene instead of one
    isolated line."""
    from concurrent.futures import ThreadPoolExecutor
    def one(pair):
        idx, e = pair
        if decisions:
            # Memory exemption: the reviewer already approved this exact
            # string as-is; do not re-judge or re-bill it.
            if decision_for(decisions, e) is not None:
                return {"key": e.key, "review": {"verdict": "ok", "errors": [],
                        "suggestion": "", "score": 0, "memory_exempt": True}}
        ck = cache_key(e) if (cache is not None and cache_key) else None
        if ck is not None and ck in cache:
            hit = dict(cache[ck]); hit["cached"] = True
            return {"key": e.key, "review": hit}
        kwargs = dict(review_kwargs)
        if decisions:
            similar = find_similar(decisions, e)
            if similar:
                kwargs["past_decisions"] = similar
        if precedent:
            found_p = find_precedent(entries, e)
            if found_p:
                kwargs["precedent"] = found_p
        if sidecar and sidecar.get(e.key):
            kwargs["context_note"] = sidecar[e.key]
        if context > 0:
            lo, hi = max(0, idx - context), min(len(entries), idx + context + 1)
            kwargs["context"] = [_ctx(x) for j, x in enumerate(entries[lo:hi]) if lo + j != idx]
        review = review_string(e, relevant_glossary(e, glossary), **kwargs)
        if review.get("needs_context") and review.get("context_query"):
            # On-demand retrieval: the model asked for a name/term; search
            # the whole table for it and re-ask once with the matches.
            found = find_context(entries, review["context_query"], exclude_key=e.key)
            if found:
                kwargs["context"] = found
                second = review_string(e, relevant_glossary(e, glossary), **kwargs)
                second["second_pass"] = True
                second["retrieved"] = len(found)
                review = second
        if band_repeat > 0 and review.get("verdict") in ("warn", "fail") \
                and review.get("score", 0) >= -15:
            # Boundary-band re-judgment (GEMBA-MQM V2 aggregates repeated
            # judgments for a reason): borderline verdicts are re-judged
            # fresh; if the repeats cross the fail line both ways, the
            # string is contested for a human — never silently averaged.
            verdicts = [review["verdict"]]
            for _ in range(band_repeat):
                again = review_string(e, relevant_glossary(e, glossary), **kwargs)
                verdicts.append(again.get("verdict"))
            review["band_verdicts"] = verdicts
            if "fail" in verdicts and any(v != "fail" for v in verdicts):
                review["contested"] = True
        if escalate_model and review.get("verdict") in ("warn", "fail"):
            # Blind second judge (ideally another model family): it never
            # sees the first verdict. Disagreement goes to the human queue
            # as contested — verdicts are never averaged.
            esc = review_string(e, relevant_glossary(e, glossary),
                                model=escalate_model, **kwargs)
            review["escalation"] = {"model": escalate_model,
                                     "verdict": esc.get("verdict")}
            if esc.get("verdict") != review.get("verdict"):
                review["contested"] = True
        if ck is not None:
            cache[ck] = review
        return {"key": e.key, "review": review}
    pairs = list(enumerate(entries))
    if jobs <= 1:
        out = []
        for p in pairs:
            r = one(p)
            out.append(r)
            if on_progress:
                on_progress(r)
        return out
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = [pool.submit(one, p) for p in pairs]
        out = []
        for f in futures:
            r = f.result()
            out.append(r)
            if on_progress:
                on_progress(r)
        return out

def build_report(entries, issues, grok_reviews):
    errors = sum(1 for i in issues if i.severity == "error")
    warnings = sum(1 for i in issues if i.severity == "warning")
    fails = sum(1 for r in grok_reviews
                if r["review"].get("verdict") == "fail" and not r["review"].get("suppressed"))
    return {
        "summary": {"entries": len(entries), "deterministic_errors": errors,
                    "deterministic_warnings": warnings, "grok_fails": fails,
                    "grok_reviewed": len(grok_reviews)},
        "issues": [vars(i) for i in issues],
        "grok_reviews": grok_reviews,
    }

def _md_cell(value) -> str:
    """Escape untrusted string content for a Markdown table cell."""
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ").replace("\r", " ")

def _md_heading(value) -> str:
    return str(value).replace("\n", " ").replace("\r", " ")

def to_markdown(report) -> str:
    s = report["summary"]
    lines = ["# GrokL10n QA — audit report", "",
             f"- Strings audited: {s['entries']}",
             f"- Deterministic errors: {s['deterministic_errors']}",
             f"- Deterministic warnings: {s['deterministic_warnings']}",
             f"- Grok-reviewed strings: {s['grok_reviewed']} (fails: {s['grok_fails']})", ""]
    if report["issues"]:
        lines += ["## Deterministic issues", "",
                  "| Key | Kind | Severity | Detail |", "|---|---|---|---|"]
        lines += [f"| {_md_cell(i['key'])} | {_md_cell(i['kind'])} | {_md_cell(i['severity'])} | {_md_cell(i['detail'])} |"
                  for i in report["issues"]]
        lines.append("")
    if report["grok_reviews"]:
        lines += ["## Grok reviews", ""]
        for r in report["grok_reviews"]:
            rev = r["review"]
            lines.append(f"### {_md_heading(r['key'])} — {rev.get('verdict', '?')}")
            for iss in rev.get("issues", []):
                lines.append(f"- {iss}")
            if rev.get("suggestion"):
                lines.append(f"- Suggestion: {rev['suggestion']}")
            lines.append("")
    return "\n".join(lines)

def collect_fixes(report: dict) -> dict[str, str]:
    """key -> suggested replacement, from Grok reviews that are actionable:
    verdict warn/fail, has a suggestion, not suppressed, not contested
    (contested goes to the human queue, never auto-applied)."""
    fixes = {}
    for r in report.get("grok_reviews", []):
        rev = r["review"]
        if (rev.get("verdict") in ("warn", "fail") and rev.get("suggestion")
                and not rev.get("suppressed") and not rev.get("contested")):
            fixes[r["key"]] = rev["suggestion"]
    return fixes

def apply_fixes(strings_path: Path, report_path: Path, out_path: Path,
                target_locale: str = "pt-BR") -> list[tuple[str, str, str]]:
    """Write a corrected copy of the string table with the report's
    accepted suggestions applied. The input file is never modified.
    Returns [(key, old, new)]. Supports CSV, JSON, PO and Unity CSV;
    XLIFF is refused (round-tripping XML safely is separate work)."""
    if strings_path.resolve() == out_path.resolve():
        raise ValueError("Refusing to overwrite the input file; choose a different --fixed-out")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    fixes = collect_fixes(report)
    if not fixes:
        return []
    entries = {e.key: e for e in load_entries(strings_path, target_locale=target_locale)}
    changes = [(k, entries[k].target, v) for k, v in fixes.items() if k in entries]
    suffix = strings_path.suffix.lower()
    if suffix in (".xlf", ".xliff"):
        raise ValueError("XLIFF apply is not supported yet; export to CSV to apply fixes")
    if suffix == ".json":
        rows = json.loads(strings_path.read_text(encoding="utf-8"))
        for row in rows:
            if row.get("key") in fixes:
                row["target"] = fixes[row["key"]]
        out_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    elif suffix == ".po":
        lines = []
        for e in load_entries(strings_path, target_locale=target_locale):
            tgt = fixes.get(e.key, e.target)
            if e.character:
                lines.append(f"msgctxt {json.dumps(e.character, ensure_ascii=False)}")
            lines.append(f"msgid {json.dumps(e.source, ensure_ascii=False)}")
            lines.append(f"msgstr {json.dumps(tgt, ensure_ascii=False)}")
            lines.append("")
        out_path.write_text("\n".join(lines), encoding="utf-8")
    else:  # CSV (generic or Unity)
        with strings_path.open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh))
        header = rows[0]
        if "Key" in header and "(" in " ".join(header):  # Unity table
            key_idx = header.index("Key")
            tgt_idx = next((i for i, h in enumerate(header)
                            if (_locale_code(h) or "").lower() == target_locale.lower()), None)
            if tgt_idx is None:
                raise ValueError(f"Unity CSV: target locale column {target_locale!r} not found")
            for row in rows[1:]:
                if row and row[key_idx] in fixes:
                    row[tgt_idx] = fixes[row[key_idx]]
        else:
            key_idx, tgt_idx = header.index("key"), header.index("target")
            for row in rows[1:]:
                if row and row[key_idx] in fixes:
                    row[tgt_idx] = fixes[row[key_idx]]
        with out_path.open("w", encoding="utf-8", newline="") as fh:
            csv.writer(fh).writerows(rows)
    changes_md = ["# Applied fixes", ""]
    for k, old, new in changes:
        changes_md += [f"## {k}", f"- Before: {old}", f"- After: {new}", ""]
    Path(str(out_path) + ".changes.md").write_text("\n".join(changes_md), encoding="utf-8")
    return changes

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="grok-l10n-qa",
                                 description="Audit game localization with deterministic checks + Grok review.")
    ap.add_argument("strings", help="CSV, JSON, PO or XLIFF with key,source,target[,character,max_chars]")
    ap.add_argument("--glossary", help="JSON mapping source term -> approved translation")
    ap.add_argument("--grok", action="store_true", help="Add the Grok judgment layer (needs XAI_API_KEY)")
    ap.add_argument("--source-locale", default="en", help="Unity CSV: source locale code (default en)")
    ap.add_argument("--source-lang", help="Source language name for the Grok prompt (default: from locale)")
    ap.add_argument("--target-lang", help="Target language name for the Grok prompt (default: from locale)")
    ap.add_argument("--cache", help="JSON file caching Grok verdicts by content hash; unchanged strings are not re-billed")
    ap.add_argument("--escalate", metavar="MODEL", help="Blind second judge for warn/fail verdicts (ideally another model family); disagreement is flagged contested")
    ap.add_argument("--baseline", help="JSON list of accepted findings [{key, kind}] to suppress (grok kinds: grok_ok/grok_warn/grok_fail)")
    ap.add_argument("--context-file", help="JSON map key -> context note (where the string appears), injected into Grok reviews")
    ap.add_argument("--no-precedent", action="store_true", help="Disable retrieved-precedent lines in Grok reviews")
    ap.add_argument("--pseudo-out", help="Write a pseudolocalized CSV (key,source,target) for in-game testing and exit")
    ap.add_argument("--apply", metavar="REPORT", help="Apply a report's accepted Grok suggestions into a corrected copy (needs --fixed-out)")
    ap.add_argument("--fixed-out", help="Output path for the corrected string table (input is never overwritten)")
    ap.add_argument("--context", type=int, default=0,
                    help="Neighbouring lines sent as scene context to each Grok review (default 0 = off; 2 recommended)")
    ap.add_argument("--jobs", type=int, default=4,
                    help="Parallel Grok reviews (default 4; 1 = sequential)")
    ap.add_argument("--units", choices=["flag", "convert", "keep"], default="flag",
                    help="Grok layer unit policy: flag silent conversions, allow faithful ones, or require exact preservation")
    ap.add_argument("--target-locale", default="pt-BR", help="Unity CSV: target locale code (default pt-BR)")
    ap.add_argument("--band-repeat", type=int, default=0,
                    help="Re-judge borderline (warn/fail, score >= -15) strings N extra times; disagreement across the fail line marks them contested")
    ap.add_argument("--decisions", help="JSONL of past human decisions (see grok_l10n_qa.decisions): approved strings are exempted, similar rulings ride in the prompt")
    ap.add_argument("--fail-at", type=int, default=-10, help="Score at or below which the computed verdict is fail (default -10; tune with eval/run_eval.py --sweep)")
    ap.add_argument("--warn-at", type=int, default=-2, help="Score at or below which the computed verdict is warn (default -2)")
    ap.add_argument("--out", default="report", help="Output basename (writes .json and .md)")
    args = ap.parse_args(argv)

    entries = load_entries(Path(args.strings), args.source_locale, args.target_locale)
    if args.apply:
        if not args.fixed_out:
            print("--apply requires --fixed-out"); return 2
        changes = apply_fixes(Path(args.strings), Path(args.apply), Path(args.fixed_out),
                              target_locale=args.target_locale)
        for k, old_t, new_t in changes:
            print(f"{k}: {old_t!r} -> {new_t!r}")
        print(f"Applied {len(changes)} fixes -> {args.fixed_out} (log: {args.fixed_out}.changes.md)")
        return 0
    if args.pseudo_out:
        with open(args.pseudo_out, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["key", "source", "target"])
            for e in entries:
                w.writerow([e.key, e.source, pseudolocalize(e.source)])
        print(f"Pseudolocalized {len(entries)} strings -> {args.pseudo_out}")
        return 0
    glossary = load_glossary(Path(args.glossary) if args.glossary else None)
    issues = run_checks(entries, glossary)
    suppressed = 0
    baseline = set()
    if args.baseline:
        baseline = {(b["key"], b["kind"]) for b in json.loads(Path(args.baseline).read_text(encoding="utf-8"))}
        kept = []
        for i in issues:
            if (i.key, i.kind) in baseline:
                suppressed += 1
            else:
                kept.append(i)
        issues = kept

    grok_reviews = []
    if args.grok:
        import hashlib, time
        t0 = time.perf_counter()
        cache, cache_path = None, None
        cache_key = None
        if args.cache:
            cache_path = Path(args.cache)
            cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
            _dec_hash = ""
            if args.decisions and Path(args.decisions).exists():
                _dec_hash = hashlib.sha256(Path(args.decisions).read_bytes()).hexdigest()[:12]
            config = json.dumps({"v": "1.1", "glossary": glossary, "units": args.units,
                                 "src": args.source_lang or args.source_locale,
                                 "tgt": args.target_lang or args.target_locale,
                                 "fail_at": args.fail_at, "warn_at": args.warn_at,
                                 "band": args.band_repeat, "decisions": _dec_hash},
                                sort_keys=True, ensure_ascii=False)
            def cache_key(e, _c=config):
                # The reference column is part of the judged content: the
                # closing test caught the cache reusing pivot-only verdicts
                # for triangulation runs (27/28 silent hits). Glossary and
                # configuration already ride in _c.
                material = _c + "|" + e.source + "|" + e.target + "|" + (e.reference or "")
                return hashlib.sha256(material.encode("utf-8")).hexdigest()
        sidecar = json.loads(Path(args.context_file).read_text(encoding="utf-8")) if args.context_file else None
        progress = {"n": 0, "reviews": []}
        def on_progress(r, _p=progress):
            _p["n"] += 1
            _p["reviews"].append(r)
            if _p["n"] % 10 == 0:
                # Streaming saves: an interrupted run loses at most the
                # last few reviews, never the whole audit.
                if cache_path is not None:
                    cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
                Path(args.out + ".partial.json").write_text(
                    json.dumps({"grok_reviews": _p["reviews"]}, ensure_ascii=False, indent=2),
                    encoding="utf-8")
        decisions = load_decisions(args.decisions) if args.decisions else None
        grok_reviews = review_all(
            entries, glossary, jobs=args.jobs, context=args.context,
            cache=cache, cache_key=cache_key,
            precedent=not args.no_precedent, escalate_model=args.escalate,
            sidecar=sidecar, on_progress=on_progress,
            band_repeat=args.band_repeat, decisions=decisions,
            fail_at=args.fail_at, warn_at=args.warn_at,
            source_lang=args.source_lang or lang_name(args.source_locale),
            target_lang=args.target_lang or lang_name(args.target_locale),
            units=args.units)
        if cache_path is not None:
            cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
            hits = sum(1 for r in grok_reviews if r["review"].get("cached"))
            print(f"Verdict cache: {hits}/{len(grok_reviews)} reviews reused from {cache_path}")
        dt = time.perf_counter() - t0
        usage = [r["review"].get("usage", {}) for r in grok_reviews]
        pt = sum(u.get("prompt_tokens", 0) for u in usage)
        ct = sum(u.get("completion_tokens", 0) for u in usage)
        print(f"Grok layer: {len(grok_reviews)} strings reviewed in {dt:.1f}s"
              + (f" — tokens: {pt} in / {ct} out" if (pt or ct) else ""))

    if baseline:
        for r in grok_reviews:
            if (r["key"], "grok_" + str(r["review"].get("verdict"))) in baseline:
                r["review"]["suppressed"] = True
                suppressed += 1
    report = build_report(entries, issues, grok_reviews)
    report["summary"]["suppressed"] = suppressed
    Path(args.out + ".json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.out + ".md").write_text(to_markdown(report), encoding="utf-8")
    s = report["summary"]
    print(f"Audited {s['entries']} strings: {s['deterministic_errors']} errors, "
          f"{s['deterministic_warnings']} warnings, {s['grok_fails']} Grok fails. "
          f"Reports: {args.out}.json / {args.out}.md")
    return 1 if s["deterministic_errors"] or s["grok_fails"] else 0

if __name__ == "__main__":
    sys.exit(main())
