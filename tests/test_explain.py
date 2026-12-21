"""Plain-language explanations (explain.py, D-080): shown only for the text they explain, labelled, audit-gated."""
from ltlaw.explain import for_article, linked, passes

DOC = {"batches": {"b1": {"written_on": "2026-12-21", "writer": "m", "audit": {"claims": 160, "errors": 0}},
                   "b2": {"written_on": "2026-12-21", "writer": "m", "audit": {"claims": 160, "errors": 1}}},
       "articles": {"52": {"summary": "Taip (1 d.). Ir taip (2 d. 3 p.).", "fingerprint": "abc", "batch": "b1"},
                    "53": {"summary": "X (1 d.).", "fingerprint": "def", "batch": "b2"}}}


def test_the_audit_bound():
    assert passes({"claims": 149, "errors": 0}) and passes({"claims": 313, "errors": 2})
    assert passes({"claims": 399, "errors": 3}) and not passes({"claims": 293, "errors": 4})  # the pilot's two rounds
    assert not passes({"claims": 148, "errors": 0}) and not passes({"claims": 300, "errors": 2}) and not passes(None)


def test_only_for_the_text_it_explains_and_only_in_force():
    assert for_article(DOC, "52", "abc", "current")["audited"] is True
    assert for_article(DOC, "52", "changed", "current") is None  # the article changed: no block until rewritten
    assert for_article(DOC, "52", "abc", "pending") is None and for_article(DOC, "52", "abc", "repealed") is None
    assert for_article(DOC, "53", "def", "current")["audited"] is False  # batch audit not passed: "neįvertinta"
    assert for_article(None, "52", "abc", "current") is None


def test_basis_links_to_the_parts():
    h = str(linked("Taip <b> (1 d.). Ir (2 d. 3 p.). (3–4 d.)"))
    assert '(<a href="#d1">1 d.</a>)' in h and '(<a href="#d2-p3">2 d. 3 p.</a>)' in h and '(<a href="#d3">3–4 d.</a>)' in h
    assert "&lt;b&gt;" in h
