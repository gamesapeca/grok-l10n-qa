"""Score the Grok judge against the golden set (needs XAI_API_KEY).

Usage: python eval/run_eval.py [--units flag|convert|keep]
Prints verdict accuracy and fail/warn recall. This harness is what turns
'it worked on a sample' into a number that can regress or improve."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grok_l10n_qa.checks import Entry
from grok_l10n_qa.grok_client import review_string

def main() -> int:
    units = "flag"
    if "--units" in sys.argv:
        units = sys.argv[sys.argv.index("--units") + 1]
    import os, datetime
    glossary = {"health potion": "Poção de Vida"}
    print(f"model={os.environ.get('GROK_MODEL', 'grok-4.3')} date={datetime.date.today()} units={units}")
    rows = [json.loads(l) for l in Path(__file__).with_name("golden.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    from grok_l10n_qa.grok_client import compute_verdict
    hits, problems = 0, []
    scored, tin, tout = [], 0, 0
    for r in rows:
        e = Entry(r["key"], r["source"], r["target"], r.get("character", ""))
        rev = review_string(e, glossary, units=units)
        got = rev.get("verdict")
        u = rev.get("usage") or {}
        tin += u.get("prompt_tokens", 0); tout += u.get("completion_tokens", 0)
        scored.append((rev.get("errors", []), r["expect"]))
        print(f"   score={rev.get('score')} errors={len(rev.get('errors', []))}") if got != r["expect"] else None
        ok = got == r["expect"]
        hits += ok
        print(f"{r['key']}: expected {r['expect']:<4} got {got:<4} {'OK' if ok else 'MISS'}  ({r['why']})")
        if not ok:
            problems.append(r["key"])
    print(f"\nAccuracy: {hits}/{len(rows)} = {hits/len(rows):.0%}" + (f"  misses: {problems}" if problems else ""))
    if tin or tout:
        print(f"Tokens: {tin} in / {tout} out")
    if "--sweep" in sys.argv:
        print("\nThreshold sweep (warn_at=-2; accuracy by fail_at):")
        for fa in (-6, -8, -10, -12, -15, -20):
            acc = sum(1 for errs, exp in scored if compute_verdict(errs, fail_at=fa)[0] == exp)
            print(f"  fail_at={fa:>4}: {acc}/{len(scored)} = {acc/len(scored):.0%}")
    return 0 if hits == len(rows) else 1

if __name__ == "__main__":
    raise SystemExit(main())
