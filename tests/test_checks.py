import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grok_l10n_qa.checks import Entry, check_entry, run_checks

G = {"health potion": "Poção de Vida", "checkpoint": "Ponto de Controle"}

class ChecksTest(unittest.TestCase):
    def kinds(self, e):
        return {i.kind for i in check_entry(e, G)}

    def test_clean(self):
        e = Entry("k", "Meet me at the checkpoint.", "Te encontro no Ponto de Controle.")
        self.assertEqual(self.kinds(e), set())

    def test_glossary_violation(self):
        e = Entry("k", "Take this health potion.", "Pegue esta poção de cura.")
        self.assertIn("glossary", self.kinds(e))

    def test_placeholder_mismatch(self):
        e = Entry("k", "Buy {0} for {1} gold", "Comprar {0} por ouro")
        self.assertIn("placeholder_mismatch", self.kinds(e))

    def test_untranslated(self):
        e = Entry("k", "Saving... Do not turn off.", "Saving... Do not turn off.")
        self.assertIn("untranslated", self.kinds(e))

    def test_empty(self):
        e = Entry("k", "Hello there.", "")
        self.assertIn("empty", self.kinds(e))

    def test_length_budget(self):
        e = Entry("k", "OK", "Confirmar agora", max_chars=8)
        self.assertIn("length", self.kinds(e))

if __name__ == "__main__":
    unittest.main()

import tempfile, os
from grok_l10n_qa.audit import load_entries
from pathlib import Path

class PoLoaderTest(unittest.TestCase):
    def test_po(self):
        entries = load_entries(Path(__file__).resolve().parents[1] / "samples" / "strings.po")
        self.assertEqual(len(entries), 3)
        self.assertEqual(entries[0].character, "Mara")
        self.assertTrue(entries[1].target.startswith("O portão"))

import json as _json
from grok_l10n_qa.checks import Entry as _E
from grok_l10n_qa.grok_client import build_payload, REVIEW_SCHEMA

class GrokPayloadTest(unittest.TestCase):
    def test_strict_schema_payload(self):
        p = build_payload(_E("k", "Hello.", "Olá."), {}, "grok-4")
        self.assertEqual(p["model"], "grok-4")
        rf = p["response_format"]
        self.assertEqual(rf["type"], "json_schema")
        self.assertTrue(rf["json_schema"]["strict"])
        self.assertEqual(rf["json_schema"]["schema"], REVIEW_SCHEMA)
        # grok-4 rejects these parameters; they must never be sent.
        for banned in ("presence_penalty", "frequency_penalty", "stop"):
            self.assertNotIn(banned, p)

    def test_json_object_fallback_payload(self):
        p = build_payload(_E("k", "Hello.", "Olá."), {}, "grok-4", strict_schema=False)
        self.assertEqual(p["response_format"], {"type": "json_object"})

from grok_l10n_qa.audit import load_entries as _le
from pathlib import Path as _P

class XliffLoaderTest(unittest.TestCase):
    def test_xliff(self):
        entries = _le(_P(__file__).resolve().parents[1] / "samples" / "strings.xlf")
        self.assertEqual(len(entries), 3)
        self.assertEqual(entries[0].key, "mara_fuel")
        self.assertEqual(entries[0].character, "Mara")
        self.assertIn("<x", entries[2].source)

class UnityCsvTest(unittest.TestCase):
    def test_unity_csv(self):
        entries = _le(_P(__file__).resolve().parents[1] / "samples" / "unity_table.csv")
        self.assertEqual(len(entries), 4)
        self.assertEqual(entries[0].key, "mara_fuel")
        self.assertTrue(entries[1].target.startswith("O portão"))
        self.assertEqual(entries[3].target, "A ponte está segura agora.")

import tempfile, os
from grok_l10n_qa.audit import to_markdown, load_entries as _le2

class SecurityTest(unittest.TestCase):
    def test_xliff_doctype_rejected(self):
        bad = '<?xml version="1.0"?><!DOCTYPE xliff [<!ENTITY x "boom">]><xliff version="1.2"><file><body><trans-unit id="1"><source>&x;</source><target>y</target></trans-unit></body></file></xliff>'
        with tempfile.NamedTemporaryFile("w", suffix=".xlf", delete=False) as f:
            f.write(bad); name = f.name
        try:
            with self.assertRaises(ValueError):
                _le2(Path(name))
        finally:
            os.unlink(name)

    def test_markdown_cell_escaping(self):
        report = {"summary": {"entries": 1, "deterministic_errors": 1,
                              "deterministic_warnings": 0, "grok_fails": 0,
                              "grok_reviewed": 0},
                  "issues": [{"key": "k|1", "kind": "glossary", "severity": "error",
                              "detail": "bad | pipe\nnewline"}],
                  "grok_reviews": []}
        md = to_markdown(report)
        self.assertIn("k\\|1", md)
        self.assertIn("bad \\| pipe newline", md)


from grok_l10n_qa.grok_client import build_payload, build_system_prompt

class PromptTest(unittest.TestCase):
    def test_default_prompt_is_ptbr_with_rubric(self):
        p = build_system_prompt()
        self.assertIn("Brazilian Portuguese (pt-BR)", p)
        self.assertIn("MANDATORY", p)
        self.assertIn("Consistency:", p)
        self.assertIn("Severity rubric", p)

    def test_language_generalization(self):
        p = build_system_prompt("English", "Spanish")
        self.assertIn("for Spanish", p)
        self.assertIn("naturalness in Spanish", p)

    def test_units_policies(self):
        self.assertIn("acceptable", build_system_prompt(units="convert"))
        self.assertIn("preserved exactly", build_system_prompt(units="keep"))
        payload = build_payload(Entry("k", "s", "t"), {}, "grok-4.3", units="keep")
        self.assertIn("preserved exactly", payload["messages"][0]["content"])


class IcuTest(unittest.TestCase):
    SRC = "{count, plural, one {You have # message} other {You have # messages}}"
    def test_icu_ok(self):
        e = Entry("k", self.SRC, "{count, plural, one {Você tem # mensagem} other {Você tem # mensagens}}")
        self.assertFalse([i for i in check_entry(e, {}) if i.kind == "placeholder_mismatch"])
    def test_icu_dropped(self):
        e = Entry("k", self.SRC, "Você tem mensagens")
        self.assertTrue([i for i in check_entry(e, {}) if i.kind == "placeholder_mismatch"])

class ConsistencyTest(unittest.TestCase):
    def test_inconsistent(self):
        es = [Entry("a", "Open the door", "Abra a porta"),
              Entry("b", "Open the door", "Abre a porta")]
        kinds = [i.kind for i in run_checks(es, {})]
        self.assertIn("inconsistent_translation", kinds)
    def test_consistent(self):
        es = [Entry("a", "Open the door", "Abra a porta"),
              Entry("b", "Open the door", "Abra a porta")]
        kinds = [i.kind for i in run_checks(es, {})]
        self.assertNotIn("inconsistent_translation", kinds)

class ParallelReviewTest(unittest.TestCase):
    def test_order_preserved(self):
        import grok_l10n_qa.audit as audit
        orig = audit.review_string
        audit.review_string = lambda e, g, **kw: {"verdict": "ok", "issues": [], "suggestion": ""}
        try:
            es = [Entry(f"k{i}", "s", "t") for i in range(8)]
            out = audit.review_all(es, {}, jobs=4)
            self.assertEqual([r["key"] for r in out], [f"k{i}" for i in range(8)])
        finally:
            audit.review_string = orig


class ContextTest(unittest.TestCase):
    def test_payload_includes_context(self):
        ctx = [{"key": "prev", "character": "Mara", "source": "Hi.", "target": "Oi."}]
        p = build_payload(Entry("k", "s", "t"), {}, "grok-4.3", context=ctx)
        self.assertIn('"context"', p["messages"][1]["content"])
        self.assertIn("Neighboring lines", p["messages"][0]["content"])
    def test_payload_without_context_unchanged(self):
        p = build_payload(Entry("k", "s", "t"), {}, "grok-4.3")
        self.assertNotIn('"context"', p["messages"][1]["content"])
    def test_review_all_sends_neighbours(self):
        import grok_l10n_qa.audit as audit
        seen = {}
        orig = audit.review_string
        def stub(e, g, **kw):
            seen[e.key] = [c["key"] for c in kw.get("context", [])]
            return {"verdict": "ok", "issues": [], "suggestion": ""}
        audit.review_string = stub
        try:
            es = [Entry(f"k{i}", "s", "t") for i in range(5)]
            audit.review_all(es, {}, jobs=1, context=1)
            self.assertEqual(seen["k0"], ["k1"])
            self.assertEqual(seen["k2"], ["k1", "k3"])
            self.assertEqual(seen["k4"], ["k3"])
        finally:
            audit.review_string = orig


class RetrievalTest(unittest.TestCase):
    def test_find_context(self):
        import grok_l10n_qa.audit as audit
        es = [Entry("a", "Lawrence Chang built the FLOP.", "Lawrence Chang criou o FLOP.", "Narrator"),
              Entry("b", "Who is Chang?", "Quem é Chang?", "Mara"),
              Entry("c", "Unrelated line.", "Linha sem relação.", "Theo")]
        found = audit.find_context(es, "Lawrence Chang", exclude_key="b")
        self.assertEqual([f["key"] for f in found], ["a"])

    def test_second_pass_flow(self):
        import grok_l10n_qa.audit as audit
        calls = []
        orig = audit.review_string
        def stub(e, g, **kw):
            calls.append(e.key)
            if e.key == "x" and not kw.get("context"):
                return {"verdict": "warn", "issues": ["unknown name"], "suggestion": "",
                        "needs_context": True, "context_query": "Chang"}
            return {"verdict": "ok", "issues": [], "suggestion": "",
                    "needs_context": False, "context_query": ""}
        audit.review_string = stub
        try:
            es = [Entry("x", "Chang did it.", "Chang fez isso.", "Mara"),
                  Entry("y", "Lawrence Chang is the founder.", "Lawrence Chang é o fundador.", "Theo")]
            out = audit.review_all(es[:1], {}, jobs=1)
            # review_all searches only within the entries it was given;
            # with both entries the second pass must trigger for x.
            out = audit.review_all(es, {}, jobs=1)
            rx = [r for r in out if r["key"] == "x"][0]["review"]
            self.assertTrue(rx.get("second_pass"))
            self.assertEqual(rx["verdict"], "ok")
        finally:
            audit.review_string = orig


class GlossaryFilterTest(unittest.TestCase):
    def test_relevant_glossary(self):
        import grok_l10n_qa.audit as audit
        g = {"health potion": "Poção de Vida", "checkpoint": "Ponto de Controle"}
        e = Entry("k", "Take this health potion.", "Pegue isto.")
        self.assertEqual(audit.relevant_glossary(e, g), {"health potion": "Poção de Vida"})

class CacheTest(unittest.TestCase):
    def test_cache_hit_skips_api(self):
        import grok_l10n_qa.audit as audit
        calls = []
        orig = audit.review_string
        audit.review_string = lambda e, g, **kw: (calls.append(e.key),
            {"verdict": "ok", "issues": [], "suggestion": ""})[1]
        try:
            es = [Entry("k1", "s", "t")]
            cache = {}
            key = lambda e: "h-" + e.key
            audit.review_all(es, {}, jobs=1, cache=cache, cache_key=key)
            audit.review_all(es, {}, jobs=1, cache=cache, cache_key=key)
            self.assertEqual(calls, ["k1"])
        finally:
            audit.review_string = orig


from grok_l10n_qa.grok_client import compute_verdict

class VerdictMathTest(unittest.TestCase):
    def E(self, sev, cat="accuracy"):
        return {"span": "x", "category": cat, "severity": sev, "detail": "d"}
    def test_mapping(self):
        self.assertEqual(compute_verdict([])[0], "ok")
        self.assertEqual(compute_verdict([self.E("minor")])[0], "ok")
        self.assertEqual(compute_verdict([self.E("minor"), self.E("minor", "style")])[0], "warn")
        self.assertEqual(compute_verdict([self.E("major")])[0], "warn")
        self.assertEqual(compute_verdict([self.E("critical", "terminology")])[0], "fail")
        self.assertEqual(compute_verdict([self.E("major"), self.E("major")])[0], "fail")
        self.assertEqual(compute_verdict([self.E("critical")])[1], -25)

class ReverseConsistencyTest(unittest.TestCase):
    def test_collapsed(self):
        es = [Entry("a", "Delete the file permanently", "Excluir o arquivo agora"),
              Entry("b", "Remove the document forever", "Excluir o arquivo agora")]
        self.assertIn("collapsed_translation", [i.kind for i in run_checks(es, {})])
    def test_caps(self):
        es = [Entry("a", "WARNING: do not touch", "Aviso: não toque")]
        self.assertIn("caps_mismatch", [i.kind for i in run_checks(es, {})])
    def test_caps_kept(self):
        es = [Entry("a", "WARNING: do not touch", "WARNING: não toque")]
        self.assertNotIn("caps_mismatch", [i.kind for i in run_checks(es, {})])

class PrecedentTest(unittest.TestCase):
    def test_find_precedent(self):
        import grok_l10n_qa.audit as audit
        es = [Entry("a", "The FLOP watches the city", "O FLOP vigia a cidade"),
              Entry("b", "The FLOP knows your name", "O FLOP sabe seu nome"),
              Entry("c", "Completely different topic here", "Outro assunto qualquer")]
        found = audit.find_precedent(es, es[0], limit=1)
        self.assertEqual([f["key"] for f in found], ["b"])

class EscalationTest(unittest.TestCase):
    def test_contested(self):
        import grok_l10n_qa.audit as audit
        orig = audit.review_string
        def stub(e, g, **kw):
            if kw.get("model") == "judge-2":
                return {"verdict": "ok", "issues": [], "suggestion": ""}
            return {"verdict": "fail", "issues": ["x"], "suggestion": ""}
        audit.review_string = stub
        try:
            out = audit.review_all([Entry("k", "s", "t")], {}, jobs=1,
                                   precedent=False, escalate_model="judge-2")
            self.assertTrue(out[0]["review"].get("contested"))
            self.assertEqual(out[0]["review"]["verdict"], "fail")
        finally:
            audit.review_string = orig

class PseudoTest(unittest.TestCase):
    def test_pseudo(self):
        import grok_l10n_qa.audit as audit
        p = audit.pseudolocalize("Start Game")
        self.assertTrue(p.startswith("⟦") and p.endswith("⟧"))
        self.assertIn("á", p)
        self.assertGreater(len(p), len("Start Game"))


class ApplyFixesTest(unittest.TestCase):
    def test_apply_csv(self):
        import tempfile, json as _json
        import grok_l10n_qa.audit as audit
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "s.csv"
            src.write_text("key,source,target,character\n"
                           "k1,Hello,Olá,Mara\n"
                           "k2,Bye,Tchau,Mara\n", encoding="utf-8")
            rep = Path(d) / "r.json"
            rep.write_text(_json.dumps({"grok_reviews": [
                {"key": "k1", "review": {"verdict": "fail", "suggestion": "Oi"}},
                {"key": "k2", "review": {"verdict": "ok", "suggestion": ""}},
                {"key": "k3", "review": {"verdict": "fail", "suggestion": "X", "contested": True}},
            ]}), encoding="utf-8")
            out = Path(d) / "fixed.csv"
            changes = audit.apply_fixes(src, rep, out)
            self.assertEqual([c[0] for c in changes], ["k1"])
            self.assertIn("Oi", out.read_text(encoding="utf-8"))
            self.assertIn("Olá", src.read_text(encoding="utf-8"))
    def test_apply_refuses_overwrite(self):
        import tempfile
        import grok_l10n_qa.audit as audit
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "s.csv"
            src.write_text("key,source,target\nk,s,t\n", encoding="utf-8")
            rep = Path(d) / "r.json"; rep.write_text('{"grok_reviews": []}', encoding="utf-8")
            with self.assertRaises(ValueError):
                audit.apply_fixes(src, rep, src)


class ReferenceTest(unittest.TestCase):
    def test_payload_includes_reference_with_authority_note(self):
        e = Entry("k", "pivot en", "alvo", reference="原文中文")
        p = build_payload(e, {}, "grok-4.3")
        self.assertIn("reference_original", p["messages"][1]["content"])
        self.assertIn("ULTIMATE authority", p["messages"][0]["content"])
    def test_no_reference_no_note(self):
        p = build_payload(Entry("k", "s", "t"), {}, "grok-4.3")
        self.assertNotIn("reference_original", p["messages"][1]["content"])
        self.assertNotIn("ULTIMATE authority", p["messages"][0]["content"])
    def test_csv_loader_reads_reference(self):
        import tempfile
        import grok_l10n_qa.audit as audit
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.csv"
            f.write_text("key,source,target,reference\nk1,Hello,Olá,你好\n", encoding="utf-8")
            es = audit.load_entries(f)
            self.assertEqual(es[0].reference, "你好")


class ProviderTest(unittest.TestCase):
    def test_default_is_xai(self):
        import os
        import grok_l10n_qa.grok_client as gc
        old = os.environ.pop("LLM_BASE_URL", None)
        try:
            self.assertEqual(gc.api_url(), "https://api.x.ai/v1/chat/completions")
        finally:
            if old: os.environ["LLM_BASE_URL"] = old
    def test_env_override(self):
        import os
        import grok_l10n_qa.grok_client as gc
        os.environ["LLM_BASE_URL"] = "http://localhost:11434/v1/"
        try:
            self.assertEqual(gc.api_url(), "http://localhost:11434/v1/chat/completions")
        finally:
            del os.environ["LLM_BASE_URL"]


class CacheReferenceTest(unittest.TestCase):
    def test_reference_changes_cache_key(self):
        # Reproduce the closing-test bug shape: same source/target with
        # and without a reference must not share a cache entry.
        import grok_l10n_qa.audit as audit
        calls = []
        orig = audit.review_string
        audit.review_string = lambda e, g, **kw: (calls.append(e.key),
            {"verdict": "ok", "issues": [], "suggestion": ""})[1]
        try:
            import hashlib, json as _json
            config = _json.dumps({"v": "1.0"}, sort_keys=True)
            def key(e, _c=config):
                material = _c + "|" + e.source + "|" + e.target + "|" + (e.reference or "")
                return hashlib.sha256(material.encode("utf-8")).hexdigest()
            cache = {}
            e1 = Entry("k", "src", "tgt")
            e2 = Entry("k", "src", "tgt", reference="原文")
            audit.review_all([e1], {}, jobs=1, cache=cache, cache_key=key, precedent=False)
            audit.review_all([e2], {}, jobs=1, cache=cache, cache_key=key, precedent=False)
            self.assertEqual(len(calls), 2)
        finally:
            audit.review_string = orig


class ThresholdTest(unittest.TestCase):
    def test_custom_thresholds(self):
        from grok_l10n_qa.grok_client import compute_verdict
        errs = [{"severity": "major"}]
        self.assertEqual(compute_verdict(errs)[0], "warn")
        self.assertEqual(compute_verdict(errs, fail_at=-4)[0], "fail")
        # The pure-score fail path: 1 major + 5 minors = -10, no crit,
        # no second major — fail comes from the score alone, so fail_at
        # governs it. (Structural rules — crit, major>=2, minor>=2 —
        # always dominate the score thresholds by design.)
        cuts = [{"severity": "major"}] + [{"severity": "minor"}] * 5
        self.assertEqual(compute_verdict(cuts)[0], "fail")
        self.assertEqual(compute_verdict(cuts, fail_at=-12)[0], "warn")
        one_minor = [{"severity": "minor"}]
        self.assertEqual(compute_verdict(one_minor)[0], "ok")
        self.assertEqual(compute_verdict(one_minor, warn_at=0)[0], "warn")

class BandRepeatTest(unittest.TestCase):
    def _run(self, scripted):
        import grok_l10n_qa.audit as audit
        orig = audit.review_string
        seq = list(scripted)
        audit.review_string = lambda e, g, **kw: seq.pop(0)
        try:
            out = audit.review_all([Entry("k", "s", "t")], {}, jobs=1,
                                   band_repeat=1, precedent=False)
            return out[0]["review"]
        finally:
            audit.review_string = orig
    def test_crossing_the_line_contests(self):
        r = self._run([{"verdict": "warn", "score": -5, "errors": [], "suggestion": ""},
                       {"verdict": "fail", "score": -25, "errors": [], "suggestion": ""}])
        self.assertTrue(r.get("contested"))
        self.assertEqual(r["band_verdicts"], ["warn", "fail"])
    def test_agreement_stands(self):
        r = self._run([{"verdict": "warn", "score": -5, "errors": [], "suggestion": ""},
                       {"verdict": "warn", "score": -6, "errors": [], "suggestion": ""}])
        self.assertFalse(r.get("contested"))

class DecisionsTest(unittest.TestCase):
    def setUp(self):
        from grok_l10n_qa.decisions import load_decisions
        self.decs = [{"key": "k1", "source": "Open the door now",
                      "target": "Abra a porta agora", "decision": "rejected"},
                     {"key": "k2", "source": "Close the window please",
                      "target": "Feche a janela", "decision": "accepted"}]
    def test_exact_exemption(self):
        from grok_l10n_qa.decisions import decision_for
        e = Entry("k1", "Open the door now", "Abra a porta agora")
        self.assertIsNotNone(decision_for(self.decs, e))
        e2 = Entry("k1", "Open the door now", "Abra a porta já")
        self.assertIsNone(decision_for(self.decs, e2))
    def test_similar_injection(self):
        from grok_l10n_qa.decisions import find_similar
        e = Entry("k9", "Open the door please", "Abra a porta por favor")
        found = find_similar(self.decs, e)
        self.assertTrue(found and "WRONG" in found[0])
    def test_review_all_exempts(self):
        import grok_l10n_qa.audit as audit
        orig = audit.review_string
        called = []
        audit.review_string = lambda e, g, **kw: called.append(e.key) or {"verdict": "fail", "errors": [], "suggestion": ""}
        try:
            out = audit.review_all([Entry("k1", "Open the door now", "Abra a porta agora")],
                                   {}, jobs=1, decisions=self.decs, precedent=False)
            self.assertEqual(called, [])
            self.assertTrue(out[0]["review"].get("memory_exempt"))
            self.assertEqual(out[0]["review"]["verdict"], "ok")
        finally:
            audit.review_string = orig


class ReviewStringEndToEndTest(unittest.TestCase):
    """The v1.4.0 verification crash (NameError: fail_at inside _post)
    happened because no test ever called review_string for real. This
    one stubs only the network and walks the whole path:
    build_payload -> _post -> compute_verdict."""
    def _review(self, errors, **kw):
        import io, json as _json
        import urllib.request
        import grok_l10n_qa.grok_client as gc
        body = _json.dumps({"choices": [{"message": {"content": _json.dumps(
            {"errors": errors, "suggestion": "", "needs_context": False,
             "context_query": ""})}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5}}).encode()
        class Resp:
            def read(self): return body
            def __enter__(self): return self
            def __exit__(self, *a): return False
        orig = urllib.request.urlopen
        urllib.request.urlopen = lambda req, timeout=None: Resp()
        try:
            return gc.review_string(Entry("k", "src text", "tgt text"), {},
                                    api_key="test-key", **kw)
        finally:
            urllib.request.urlopen = orig
    def test_default_thresholds(self):
        errs = [{"span": "x", "category": "accuracy", "severity": "major", "detail": "d"}] + \
               [{"span": "y", "category": "style", "severity": "minor", "detail": "d"}] * 5
        r = self._review(errs)
        self.assertEqual(r["verdict"], "fail")   # score -10 via the score path
        self.assertEqual(r["score"], -10)
    def test_custom_thresholds_reach_the_verdict(self):
        errs = [{"span": "x", "category": "accuracy", "severity": "major", "detail": "d"}] + \
               [{"span": "y", "category": "style", "severity": "minor", "detail": "d"}] * 5
        r = self._review(errs, fail_at=-12)
        self.assertEqual(r["verdict"], "warn")
