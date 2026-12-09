"""Human-decision memory (LQA-Memory-lite).

Commercial LQA systems (Smartling's LQA Memory) learn from the
reviewer's past rulings. This module is the CLI-scale version: a
JSONL store of human decisions on past findings, recorded from real
reports, then used two ways:

1. Exemption — a string the reviewer already approved as-is (same
   key + source + target) is not re-judged or re-billed.
2. Injection — the most similar past decisions ride in the judge's
   payload as the project's memory, so rulings stay consistent.

Record decisions from a finished audit:

    python3 -m grok_l10n_qa.decisions --strings table.csv \
        --report report.json --out decisions.jsonl \
        --accept key1,key2 --reject key3

--accept: the finding was right (the string was wrong).
--reject: the finding was wrong (the string is fine as-is).
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
from pathlib import Path


def load_decisions(path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def _tokens(text: str) -> set:
    return set(re.findall(r"\w+", (text or "").lower()))


def decision_for(decisions: list[dict], entry) -> dict | None:
    """Exact exemption match: same key, source and target, ruled fine."""
    for d in decisions:
        if (d.get("decision") == "rejected" and d.get("key") == entry.key
                and d.get("source") == entry.source and d.get("target") == entry.target):
            return d
    return None


def find_similar(decisions: list[dict], entry, limit: int = 2) -> list[str]:
    """Most similar past decisions, formatted for the judge payload."""
    mine = _tokens(entry.source)
    if not mine:
        return []
    scored = []
    for d in decisions:
        theirs = _tokens(d.get("source", ""))
        if not theirs:
            continue
        sim = len(mine & theirs) / len(mine | theirs)
        if sim >= 0.3:
            scored.append((sim, d))
    scored.sort(key=lambda x: -x[0])
    out = []
    for _, d in scored[:limit]:
        ruling = ("the finding was WRONG; the string is fine as-is"
                  if d.get("decision") == "rejected"
                  else "the finding was RIGHT; the string was wrong")
        out.append(f"On a similar line (source: {d.get('source', '')!r} -> "
                   f"target: {d.get('target', '')!r}) the reviewer ruled: {ruling}.")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Record human decisions on audit findings.")
    ap.add_argument("--strings", required=True, help="The audited string table (for source/target text)")
    ap.add_argument("--report", required=True, help="The audit report JSON")
    ap.add_argument("--out", required=True, help="Decisions JSONL (appended to)")
    ap.add_argument("--accept", default="", help="Comma-separated keys whose findings were right")
    ap.add_argument("--reject", default="", help="Comma-separated keys whose findings were wrong")
    args = ap.parse_args(argv)
    from .loaders import load_any
    entries = {e.key: e for e in load_any(args.strings)}
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    flagged = {r["key"] for r in report.get("grok_reviews", [])
               if r["review"].get("verdict") in ("warn", "fail")}
    rows = []
    for keys, label in ((args.accept, "accepted"), (args.reject, "rejected")):
        for key in [k.strip() for k in keys.split(",") if k.strip()]:
            e = entries.get(key)
            if e is None:
                print(f"warning: key {key} not in the string table, skipped")
                continue
            if key not in flagged:
                print(f"warning: key {key} had no warn/fail finding, skipped")
                continue
            rows.append({"key": key, "source": e.source, "target": e.target,
                         "decision": label,
                         "when": datetime.date.today().isoformat()})
    with open(args.out, "a", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"recorded {len(rows)} decision(s) into {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
