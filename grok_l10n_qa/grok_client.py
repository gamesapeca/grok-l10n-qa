"""LLM judge client (OpenAI-compatible chat completions).

Defaults to the xAI Grok API (XAI_API_KEY; model via GROK_MODEL,
default grok-4.3) — the tool is built Grok-first. Any other
OpenAI-compatible endpoint works via LLM_BASE_URL / LLM_API_KEY /
LLM_MODEL, which is also how the golden benchmark can score judges
from different providers against each other. Standard library only.

Contract verified against xAI documentation and API references on
2026-12-08 (see docs/DEVELOPMENT.md): base URL https://api.x.ai/v1,
Bearer auth, response_format supports json_object and strict json_schema
on grok-4/grok-4-fast; grok-4 rejects presence/frequency penalties and
stop, so none are sent.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

DEFAULT_BASE_URL = "https://api.x.ai/v1"

def api_base() -> str:
    """Provider endpoint. Defaults to xAI; any OpenAI-compatible API can
    be used by setting LLM_BASE_URL (and LLM_API_KEY / LLM_MODEL). The
    deterministic half of the tool never touches the network at all."""
    return os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/")

def api_url() -> str:
    return api_base() + "/chat/completions"

UNITS_POLICIES = {
    "flag": ("Units and numbers: if the target silently changes a unit or a "
             "number from the source (e.g. miles -> kilometres, two -> three), "
             "report it as a warn naming both values, even when hedged; a human "
             "decides whether the adaptation is acceptable."),
    "convert": ("Units and numbers: converting measurements to the target "
                "locale's system is acceptable when numerically faithful "
                "(hedges such as 'about' are fine). Flag only conversions "
                "that are numerically wrong or misleading."),
    "keep": ("Units and numbers: units and numbers must be preserved exactly "
             "as in the source; any change is a fail."),
}

def build_system_prompt(source_lang: str = "English",
                        target_lang: str = "Brazilian Portuguese (pt-BR)",
                        units: str = "flag", context_note: bool = False) -> str:
    return (
        f"You are a senior game-localization QA reviewer for {target_lang}. "
        f"You receive one string at a time: key, source ({source_lang}), "
        f"target ({target_lang}), the speaking character and the approved "
        "glossary. Judge fidelity to the source, character voice, "
        f"naturalness in {target_lang}, and glossary compliance. "
        "Do not give a score or a verdict. Enumerate every error you find "
        "as {span, category, severity, detail}: span is the short offending "
        "excerpt, category is one of accuracy|terminology|fluency|style|"
        "locale|other, severity is minor|major|critical. Severity rubric - "
        "critical: the meaning is wrong, the string is untranslated, a "
        "mandatory glossary term is violated, or a placeholder/tag is "
        "broken; major: a value (number/unit) changed, or an omission/"
        "addition that shifts nuance; minor: register shifts, style or "
        "capitalization slips, hedged adaptations. An empty errors "
        "list means the string is fine. Examples: a clean string -> "
        "errors: []. 'two miles' rendered as 'tres quilometros' with no "
        "hedge -> one major accuracy error. "
        "The approved glossary is MANDATORY: any deviation from an approved "
        "term is a fail, never a warn. "
        + UNITS_POLICIES[units] + " "
        + ("Neighboring lines are included as context: use them to judge "
           "voice consistency, flow and references across the scene, but "
           "judge only the main string. " if context_note else "")
        + "If you cannot judge confidently because a name, reference or event "
        "is unexplained, set needs_context to true and put in context_query "
        "the name or term to look up elsewhere in this game's string table; "
        "your verdict is then provisional and you will be re-asked with the "
        "matches. Otherwise needs_context is false and context_query is "
        "empty. "
        "Fragments of one or two words are marked fragment=true; judge "
        "their fluency leniently and prefer needs_context over guessing. "
        + "Consistency: your suggestion must fix exactly the issues you list "
        "and must not contradict them - if you flag a value as wrong, your "
        "suggestion must not keep it. Be specific; do not rewrite strings "
        "that are fine."
    )

SYSTEM_PROMPT = build_system_prompt()

ERROR_CATEGORIES = ["accuracy", "terminology", "fluency", "style", "locale", "other"]
ERROR_SEVERITIES = ["minor", "major", "critical"]
SEVERITY_WEIGHTS = {"critical": 25, "major": 5, "minor": 1}

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "errors": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "span": {"type": "string"},
                "category": {"type": "string", "enum": ERROR_CATEGORIES},
                "severity": {"type": "string", "enum": ERROR_SEVERITIES},
                "detail": {"type": "string"},
            },
            "required": ["span", "category", "severity", "detail"],
            "additionalProperties": False,
        }},
        "suggestion": {"type": "string"},
        "needs_context": {"type": "boolean"},
        "context_query": {"type": "string"},
    },
    "required": ["errors", "suggestion", "needs_context", "context_query"],
    "additionalProperties": False,
}

def compute_verdict(errors: list, fail_at: int = -10, warn_at: int = -2) -> tuple[str, int]:
    """The verdict is computed by code from the enumerated errors
    (AutoMQM/GEMBA-MQM principle: never trust a model-generated score).
    Weights: critical 25, major 5, minor 1. The score thresholds are
    parameters so they can be tuned on labelled data (eval/run_eval.py
    --sweep) instead of being folklore."""
    crit = sum(1 for e in errors if e.get("severity") == "critical")
    major = sum(1 for e in errors if e.get("severity") == "major")
    minor = sum(1 for e in errors if e.get("severity") == "minor")
    score = -(25 * crit + 5 * major + 1 * minor)
    if crit >= 1 or major >= 2 or score <= fail_at:
        return "fail", score
    if major >= 1 or minor >= 2 or score <= warn_at:
        return "warn", score
    return "ok", score

def build_payload(entry, glossary: dict[str, str], model: str, strict_schema: bool = True,
                  source_lang: str = "English",
                  target_lang: str = "Brazilian Portuguese (pt-BR)",
                  units: str = "flag", context: list | None = None,
                  precedent: list | None = None, context_note: str = "",
                  past_decisions: list | None = None) -> dict:
    user_obj = {
        "key": entry.key, "source": entry.source, "target": entry.target,
        "character": entry.character, "glossary": glossary,
        "fragment": len(entry.source.split()) <= 2,
    }
    if getattr(entry, "reference", ""):
        user_obj["reference_original"] = entry.reference
    if context:
        user_obj["context"] = context
    if precedent:
        user_obj["precedent"] = precedent
    if context_note:
        user_obj["context_note"] = context_note
    if past_decisions:
        user_obj["past_human_decisions"] = past_decisions
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": build_system_prompt(
                source_lang, target_lang, units, context_note=bool(context))
                + (" Precedent lines show how this game phrases similar "
                   "content; align terminology and voice with them."
                   if precedent else "")
                + (" A context_note describes where this string appears; "
                   "use it to resolve ambiguity." if context_note else "")
                + (" past_human_decisions record how this project's "
                   "reviewer ruled on similar lines before; weigh them "
                   "heavily - they are the project's memory."
                   if past_decisions else "")
                + (" A reference_original (the game's original language) is "
                   "included: it is the ULTIMATE authority. The source "
                   "column may be an imperfect pivot translation that "
                   "rewrites or compresses the original; if the target "
                   "faithfully matches the reference, do not flag it for "
                   "diverging from the source."
                   if getattr(entry, "reference", "") else "")},
            {"role": "user", "content": json.dumps(user_obj, ensure_ascii=False)},
        ],
        "temperature": 0.2,
    }
    if strict_schema:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "l10n_review", "strict": True, "schema": REVIEW_SCHEMA},
        }
    else:
        payload["response_format"] = {"type": "json_object"}
    return payload

def _post(payload: dict, api_key: str, timeout: int,
          fail_at: int = -10, warn_at: int = -2) -> dict:
    req = urllib.request.Request(
        api_url(), data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    verdict = json.loads(data["choices"][0]["message"]["content"])
    if isinstance(verdict.get("errors"), list):
        v, score = compute_verdict(verdict["errors"], fail_at=fail_at, warn_at=warn_at)
        verdict["verdict"] = v
        verdict["score"] = score
        verdict["issues"] = [
            f"[{e.get('severity', '?')}/{e.get('category', '?')}] {e.get('detail', '')}"
            for e in verdict["errors"]]
    if verdict.get("verdict") == "ok":
        # An ok string needs no rewrite; drop echo suggestions (prompt rule,
        # enforced deterministically after live runs showed models echoing
        # the target back as a "suggestion" on ok verdicts).
        verdict["suggestion"] = ""
    if isinstance(data.get("usage"), dict):
        verdict["usage"] = data["usage"]
    return verdict

def review_string(entry, glossary: dict[str, str], model: str | None = None,
                  api_key: str | None = None, timeout: int = 60,
                  source_lang: str = "English",
                  target_lang: str = "Brazilian Portuguese (pt-BR)",
                  units: str = "flag", context: list | None = None,
                  precedent: list | None = None, context_note: str = "",
                  past_decisions: list | None = None,
                  fail_at: int = -10, warn_at: int = -2) -> dict:
    api_key = api_key or os.environ.get("LLM_API_KEY") or os.environ.get("XAI_API_KEY")
    if not api_key:
        raise RuntimeError("No API key: set LLM_API_KEY (any compatible provider) or XAI_API_KEY")
    model = model or os.environ.get("LLM_MODEL") or os.environ.get("GROK_MODEL", "grok-4.3")
    try:
        return _post(build_payload(entry, glossary, model, True, source_lang, target_lang, units, context, precedent, context_note, past_decisions), api_key, timeout, fail_at, warn_at)
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        # Fallback for models/accounts without strict json_schema support.
        return _post(build_payload(entry, glossary, model, False, source_lang, target_lang, units, context, precedent, context_note, past_decisions), api_key, timeout, fail_at, warn_at)
