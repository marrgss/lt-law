"""Plain-language explanations (explain.py, D-080): shown only for the text they explain, labelled, audit-gated."""
from ltlaw.explain import for_article, linked, passes
from ltlaw import explain

DOC = {"batches": {"b1": {"written_on": "2026-12-21", "writer": "m", "audit": {"claims": 160, "errors": 0, "full": True, "fixed": True}},
                   "b2": {"written_on": "2026-12-21", "writer": "m", "audit": {"claims": 160, "errors": 1}}},
       "articles": {"52": {"summary": "Taip (1 d.). Ir taip (2 d. 3 p.).", "fingerprint": "abc", "batch": "b1"},
                    "53": {"summary": "X (1 d.).", "fingerprint": "def", "batch": "b2"}}}


def test_the_audit_bound():
    assert passes({"claims": 149, "errors": 0}) and passes({"claims": 313, "errors": 2})
    assert passes({"claims": 399, "errors": 3}) and not passes({"claims": 293, "errors": 4})  # the pilot's two rounds
    assert not passes({"claims": 148, "errors": 0}) and not passes({"claims": 300, "errors": 2}) and not passes(None)


def test_only_for_the_text_it_explains_and_only_in_force():
    ok = {"claims": 160, "errors": 0}
    assert for_article(DOC, "52", "abc", "current", ok)["audited"] is True
    assert for_article(DOC, "52", "changed", "current") is None  # the article changed: no block until rewritten
    assert for_article(DOC, "52", "abc", "pending") is None and for_article(DOC, "52", "abc", "repealed") is None
    assert for_article(DOC, "53", "def", "current", ok)["audited"] is False  # its batch was not checked in full
    assert for_article(None, "52", "abc", "current") is None


def test_basis_links_to_the_parts():
    h = str(linked("Taip <b> (1 d.). Ir (2 d. 3 p.). (3–4 d.)"))
    assert '(<a href="#d1">1 d.</a>)' in h and '(<a href="#d2-p3">2 d. 3 p.</a>)' in h and '(<a href="#d3">3–4 d.</a>)' in h
    assert "&lt;b&gt;" in h


def test_the_mark_rests_on_the_writers_whole_record():
    full = {"claims": 40, "errors": 0, "full": True, "fixed": True}
    dk = {"batches": {"a": {"audit": {"claims": 399, "errors": 3, "full": True, "fixed": True}}, "c": {"audit": {"claims": 90, "errors": 0}}}}
    ck = {"batches": {"b": {"audit": {**full, "errors": 1}}}}
    assert explain.pooled([dk]) == (399, 3) and explain.pooled([dk, ck]) == (439, 4)  # a batch not checked in full: not counted
    assert explain.shown_audited(full, {"claims": 439, "errors": 3})
    assert not explain.shown_audited(full, {"claims": 439, "errors": 4})  # another act's errors lower the mark here too
    assert not explain.shown_audited({"claims": 400, "errors": 0}, {"claims": 439, "errors": 3})  # itself not checked in full


def test_queue_rules():
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("q", pathlib.Path(__file__).resolve().parents[1] / "bin/explain_queue.py")
    q = importlib.util.module_from_spec(spec); spec.loader.exec_module(q)
    short = {"title": "Įstatymo įsigaliojimas", "blocks": [{"anchor": "d1", "text": "Šis įstatymas įsigalioja 2027 m. sausio 1 d."}]}
    assert q.needs_none(short) == "trumpas"
    long_ = {"title": "Įstatymo įsigaliojimas", "blocks": [{"anchor": "d1", "text": "x " * 200}]}
    assert q.needs_none(long_) and not q.needs_none({**long_, "title": "Darbo sutarties nutraukimas"})
    assert q.needs_none({"title": "X", "blocks": [{"kind": "editorial", "text": "y " * 300}, {"text": "trumpai"}]}) == "trumpas"
    d = q.diff([["d1", "Terminas – 5 dienos."], ["d2", "Kita."]], [["d1", "Terminas – 10 dienų."], ["d2", "Kita."]])
    assert d == ["-[d1] Terminas – 5 dienos.", "+[d1] Terminas – 10 dienų."]


def test_queue_looks_in_the_most_read_acts():
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location("q", pathlib.Path(__file__).resolve().parents[1] / "bin/explain_queue.py")
    q = importlib.util.module_from_spec(spec); spec.loader.exec_module(q)
    index = {"a": {"url": "https://x/ta/1%C4%AE/"}, "b": {"url": "https://x/ta/2/"}, "eu": {"url": "https://x/es/3/"}}
    assert q.acts_by_reads({"/ta/1Į/p/4/": 5, "/ta/2/str/1/": 3, "/ta/2/str/2/": 4, "/ta/9/": 99}, index, 5) == ["b", "a"]


def test_basis_forms_link_to_their_part_or_point():
    h = str(linked("A (1 d. 2, 5–6 p.). B (1–2 p.). C (str.). D (3–4 d.)."))
    assert '(<a href="#d1-p2">1 d. 2, 5–6 p.</a>)' in h and '(<a href="#p1">1–2 p.</a>)' in h
    assert "C (str.)." in h and '(<a href="#d3">3–4 d.</a>)' in h
