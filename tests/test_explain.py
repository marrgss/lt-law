"""Plain-language explanations (explain.py, D-080): shown only for the text they explain, labelled, audit-gated."""
from ltlaw.explain import for_article, linked, passes
from ltlaw import explain

DOC = {"batches": {"b1": {"written_on": "2026-12-21", "writer": "m", "audit": {"claims": 160, "errors": 0, "full": True, "fixed": True, "second": {"claims": 160, "errors": 0}}},
                   "b2": {"written_on": "2026-12-21", "writer": "m", "audit": {"claims": 160, "errors": 1}}},
       "articles": {"52": {"summary": "Taip (1 d.). Ir taip (2 d. 3 p.).", "fingerprint": "abc", "batch": "b1"},
                    "53": {"summary": "X (1 d.).", "fingerprint": "def", "batch": "b2"}}}


def test_the_audit_bound():
    assert passes({"claims": 149, "errors": 0}) and passes({"claims": 313, "errors": 2})
    assert passes({"claims": 399, "errors": 3}) and not passes({"claims": 293, "errors": 4})  # the pilot's two rounds
    assert not passes({"claims": 148, "errors": 0}) and not passes({"claims": 300, "errors": 2}) and not passes(None)


def test_only_for_the_text_it_explains_and_only_in_force():
    ok = {"m": {"claims": 160, "errors": 0}}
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
    dk = {"batches": {"a": {"writer": "S", "audit": {"claims": 399, "errors": 3, "full": True, "fixed": True}},
                      "c": {"writer": "S", "audit": {"claims": 90, "errors": 0}}}}
    ck = {"batches": {"b": {"writer": "S", "audit": {**full, "errors": 1}}, "d": {"writer": "O", "audit": full}}}
    assert explain.pooled([dk]) == {"S": {"claims": 399, "errors": 3}}  # a batch not checked in full: not counted
    dropped = {"writer": "S", "why": "another draft was used", "audit": {**full, "errors": 5}}
    assert explain.pooled([dk, ck, dropped]) == {"S": {"claims": 479, "errors": 9}, "O": {"claims": 40, "errors": 0}}
    assert not explain.shown_audited(full, {"claims": 439, "errors": 3})  # not checked a second time (D-090)
    full["second"] = {"claims": 40, "errors": 0}
    assert explain.shown_audited(full, {"claims": 439, "errors": 3})
    assert not explain.shown_audited(full, {"claims": 439, "errors": 4})  # another act's errors lower the mark here too
    assert not explain.shown_audited({"claims": 400, "errors": 0}, {"claims": 439, "errors": 3})  # itself not checked in full
    assert not explain.shown_audited(full, None)


def test_the_bar_judges_the_corrected_text_writer_by_writer():
    """D-090: the second audits, each batch once however many acts it covers, never one writer's for another's."""
    b = {"writer": "O", "audit": {"claims": 290, "errors": 8, "second": {"claims": 332, "errors": 3}}}
    s = {"writer": "S", "audit": {"claims": 399, "errors": 11, "second": {"claims": 451, "errors": 8}}}
    docs = [{"batches": {"d": b}}, {"batches": {"d": b, "k": s}}, {"batches": {"old": {"writer": "S", "audit": {"claims": 9, "errors": 0}}}}]
    assert explain.second_checks(docs) == {"O": {"claims": 332, "errors": 3}, "S": {"claims": 451, "errors": 8}}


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
    assert '(<a href="#d8">8, 10 d.</a>)' in str(linked("X (8, 10 d.)."))
    assert "C (str.)." in h and '(<a href="#d3">3–4 d.</a>)' in h


def test_basis_in_a_rules_point_links_to_its_sub_point():
    h = str(linked("A (42.1 p.). B (42¹.1–42¹.2 p.). C (61.1, 61.3 p.). D (punktas). E (3 p.)."))
    assert '(<a href="#p42.1">42.1 p.</a>)' in h and '(<a href="#p421.1">42¹.1–42¹.2 p.</a>)' in h
    assert '(<a href="#p61.1">61.1, 61.3 p.</a>)' in h and "D (punktas)." in h and '(<a href="#p3">3 p.</a>)' in h


def test_basis_links_only_to_places_on_the_page():
    here = {"d1", "d1-p1", "d3", "d3-1", "d4", "p42.1"}
    h = str(linked("A (1 d. 1–6 p., 4 d.). B (3¹–3² d.). C (1 d. 9 p.). D (43.1 p.). E (punktas, 42.1 p.). F (3 d., 6 d.). G (2027 m.).", here))
    assert '(<a href="#d1-p1">1 d. 1–6 p., 4 d.</a>)' in h and '(<a href="#d3-1">3¹–3² d.</a>)' in h
    assert '(<a href="#d1">1 d. 9 p.</a>)' in h and "D (43.1 p.)." in h and "G (2027 m.)." in h
    assert '(<a href="#p42.1">punktas, 42.1 p.</a>)' in h and '(<a href="#d3">3 d., 6 d.</a>)' in h


def test_an_explanation_attaches_to_the_text_as_printed():
    """42¹ on the site is 421 in the data: the queue reads the printed text, so the build compares the printed text too
    (2026-12-22: explanations of two such provisions never showed)."""
    import importlib.util, pathlib
    from ltlaw.ledger import fingerprint
    from ltlaw.parse import Article, Block
    from ltlaw.render import display_text, printed_fingerprint
    spec = importlib.util.spec_from_file_location("q", pathlib.Path(__file__).resolve().parents[1] / "bin/explain_queue.py")
    q = importlib.util.module_from_spec(spec); spec.loader.exec_module(q)
    for blocks in ([Block("part", "42-1", "421. Projektas keičiamas, jei:"), Block("point", "1", "1) taip;", anchor="p1")],
                   [Block("part", "3", "3. Be viršutinių.")]):
        a = Article(num=None, title="", blocks=blocks)
        published = {"title": None, "blocks": [{"kind": b.kind, "anchor": b.anchor, "text": display_text(b)} for b in blocks]}
        assert printed_fingerprint(a) == q.fp(published)
        assert printed_fingerprint(a) == fingerprint(a)  # 42¹ and 421 are one text: raised digits hide nothing (D-104)


def test_an_explanation_is_hidden_when_a_wording_dated_in_the_text_starts_to_apply():
    """Statybos įst. 27 prints 1 d. 7 p. in three wordings, two from 2027-01-01 and -02: same text, another rule."""
    doc = {"articles": {"27": {"summary": "Taisyklė (1 d.).", "fingerprint": "x", "batch": "b",
                               "text": [["d1", "1. A"], ["", "27 straipsnio 1 dalies 7 punkto redakcija, įsigaliojanti 2027-01-01:"]]}},
           "batches": {"b": {"written_on": "2026-12-22"}}}
    assert for_article(doc, "27", "x", "current", {}, "2026-12-31") is not None
    assert for_article(doc, "27", "x", "current", {}, "2027-01-01") is None
    doc["batches"]["b"]["written_on"] = "2027-01-02"  # rewritten after it: shown
    assert for_article(doc, "27", "x", "current", {}, "2027-01-05") is not None


def test_a_sentence_starting_with_a_number_gets_its_own_line():
    from ltlaw.explain import sentences
    assert sentences("Straipsnis nustato tvarką (str.). 1 dalyje išvardyti darbai (1 d.). Leidimo nereikia (1¹ d.).") == \
        ["Straipsnis nustato tvarką (str.).", "1 dalyje išvardyti darbai (1 d.).", "Leidimo nereikia (1¹ d.)."]


def test_a_phone_reader_is_told_about_the_explanation_above_a_long_text():
    """"Šiame puslapyje" is one line on narrow screens, the explanation's; Statybos įst. 27's guide began 57 screens down with no link to it."""
    from ltlaw.render import env
    art, css = (env.loader.get_source(env, n)[0] for n in ("article.html", "site.css"))
    assert art.index('class="jump"') < art.index('id="tekstas"') and ".onpage.jumps{display:block" in css.split("@media (max-width:959px)")[1]
