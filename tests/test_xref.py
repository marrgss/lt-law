"""Cross-reference links inside one act (xref.py)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from ltlaw.xref import Linker  # noqa: E402

ANCH = {"52": {"d1", "d2", "d2-p3"}, "21": set(), "21-1": {"d1"}, "211": set(), "5": {"d1"}, "7": set()}


def links(text, here="5", **kw):
    return str(Linker("/ta/X/", "str", ANCH, **kw).html(text, here))


def test_same_act_article_part_and_point():
    assert links("pagal šio kodekso 52 straipsnio 2 dalį") == \
        'pagal <a class="xref" href="/ta/X/str/52/#d2">šio kodekso 52 straipsnio 2 dalį</a>'
    assert '/ta/X/str/52/#d2-p3"' in links("šio Kodekso 52 straipsnio 2 dalies 3 punkte")
    assert '/ta/X/str/52/"' in links("šio įstatymo 52 straipsnio 9 dalyje")   # no part 9: the article only
    assert "href" not in links("šio kodekso 99 straipsnyje")                # no such article: plain text


def test_flattened_superscripts_only_when_unambiguous():
    # "211" could be 21¹ or 211: both are articles here, so no link
    assert "href" not in links("šio įstatymo 211 straipsnyje")
    only = Linker("/ta/X/", "str", {"21": set(), "21-1": {"d1"}})
    assert '/ta/X/str/21-1/#d1"' in str(only.html("šio įstatymo 211 straipsnio 1 dalyje", "21"))


def test_same_article_and_escaping():
    assert links("kaip nurodyta šio straipsnio 1 dalyje <b>") == \
        'kaip nurodyta <a class="xref" href="#d1">šio straipsnio 1 dalyje</a> &lt;b&gt;'
    assert "href" not in links("šio straipsnio 4 dalyje")                   # article 5 has no part 4


def test_rules_points():
    ket = Linker("/ta/K/", "p", {"66": set(), "66-3": set(), "3": {"p3.2-1"}}, points=True)
    assert '/ta/K/p/3/#p3.2-1"' in str(ket.html("Taisyklių 3.2-1 papunktyje", "1"))
    assert '/ta/K/p/66-3/"' in str(ket.html("išskyrus Taisyklių 663 punkte nustatytus atvejus", "1"))
    assert "href" not in str(ket.html("šio kodekso 66 straipsnyje", "1"))    # not an article act


def test_other_acts_need_their_full_or_capitalised_name():
    from ltlaw.xref import Others
    others = Others([{"genitive": "energetikos įstatymo", "url": "/ta/E/", "seg": "str", "labels": {"5"}},
                     {"genitive": "darbo kodekso", "url": "/ta/DK/", "seg": "str", "labels": {"52", "21", "21-1", "211"}},
                     {"genitive": "kelių eismo taisyklių", "url": "/ta/K/", "seg": "p", "labels": {"5"}}])
    l = Linker("/ta/X/", "str", ANCH, others=others)
    assert '/ta/DK/str/52/"' in str(l.html("pagal Lietuvos Respublikos darbo kodekso 52 straipsnį", "5"))
    assert '/ta/DK/str/52/"' in str(l.html("Lietuvos Respublikos darbo kodekso (Nr. XII-2603) 52 straipsnio", "5"))
    # "energetikos įstatymo" inside "elektros energetikos įstatymo" is another law: no link
    assert "href" not in str(l.html("Lietuvos Respublikos elektros energetikos įstatymo 5 straipsnyje", "5"))
    assert "href" not in str(l.html("darbo kodekso 52 straipsnyje", "5"))            # without "Lietuvos Respublikos"
    assert "href" not in str(l.html("Lietuvos Respublikos darbo kodekso 211 straipsnyje", "5"))  # ambiguous there
    # the usual form in rules after the first mention: the name alone, capitalised (D-036)
    assert '/ta/E/str/5/"' in str(l.html("nustatytos Energetikos įstatymo 5 straipsnio 1 dalyje", "5"))
    assert '/ta/DK/str/52/"' in str(l.html("pagal Darbo kodekso 52 straipsnį", "5"))
    # lower case inside another law's name is never it
    assert "href" not in str(l.html("pagal Atominės energetikos įstatymo 5 straipsnį", "5"))


def test_links_to_other_articles_are_recorded_for_related():
    from ltlaw.xref import Others
    others = Others([{"genitive": "darbo kodekso", "url": "/ta/DK/", "seg": "str", "labels": {"52"}}])
    sink: list = []
    l = Linker("/ta/X/", "str", ANCH, others=others, sink=sink)
    l.html("pagal Darbo kodekso 52 straipsnį ir šio straipsnio 2 dalį, šio kodekso 52 straipsnio 1 dalyje", "5", "d3", record=True)
    assert [x[:2] for x in sink] == [("/ta/X/str/5/#d3", "/ta/DK/str/52/"), ("/ta/X/str/5/#d3", "/ta/X/str/52/#d1")]  # not "#d2" (own part)
    assert [x[2] for x in sink] == ["basis", "mention"]  # "pagal …": the basis; the role travels with the link (citerole)
    l.html("pagal Darbo kodekso 52 straipsnį", "5")  # an older wording shown below: not recorded
    assert len(sink) == 2


def test_lists_and_ranges_link_each_number():
    out = links("pagal šio kodekso 52 ir 5 straipsniuose bei šio įstatymo 5–7 straipsnių nuostatas")
    assert out.count('class="xref"') == 4 and '>52</a>' in out and '>7</a>' in out    # 52, 5; range ends 5 and 7
    assert "href" not in links("šio kodekso 98 ir 99 straipsniuose")                   # neither exists


def test_lists_of_parts():
    out = links("šio straipsnio 1 ir 2 dalyse", here="52")
    assert out == 'šio straipsnio <a class="xref" href="#d1">1</a> ir <a class="xref" href="#d2">2</a> dalyse'
    out = links("pagal šio kodekso 52 straipsnio 1–2 dalis")
    assert '<a class="xref" href="/ta/X/str/52/">šio kodekso 52 straipsnio</a>' in out
    assert 'href="/ta/X/str/52/#d1">1</a>–<a class="xref" href="/ta/X/str/52/#d2">2</a> dalis' in out
    assert links("šio straipsnio 1 ir 4 dalyse", here="52").count("href") == 1   # no part 4: that number stays text


def test_references_to_eu_acts_by_number_in_any_case():
    from ltlaw.xref import Others
    others = Others([{"genitive": "Reglamento (ES) 2016/679", "url": "/es/32016R0679/", "seg": "str", "labels": {"6", "4a"},
                      "eu_names": ["Reglamento (ES) 2016/679", "reglamento (ES) 2016/679"]},
                     {"genitive": "darbo kodekso", "url": "/ta/DK/", "seg": "str", "labels": {"52"}}])
    l = Linker("/ta/X/", "str", ANCH, others=others)
    assert '/es/32016R0679/str/6/"' in str(l.html("pagal Reglamento (ES) 2016/679 6 straipsnio 1 dalį", "5"))
    assert '/es/32016R0679/str/6/"' in str(l.html("Europos Parlamento ir Tarybos reglamento (ES) 2016/679 6 straipsnyje", "5"))
    assert '/es/32016R0679/str/4a/"' in str(l.html("Reglamento (ES) 2016/679 4a straipsnis", "5"))
    assert "href" not in str(l.html("Reglamento (ES) 2016/680 6 straipsnio", "5"))  # another act
    assert '/ta/DK/str/52/"' in str(l.html("Darbo kodekso 52 straipsnio", "5"))
    assert '/es/32016R0679/str/6/"' in str(l.html("Reglamento (ES) 2016/679 (Bendrasis duomenų apsaugos reglamentas) 6 straipsnio", "5"))


def test_an_eu_acts_bare_references_are_its_own_articles():
    l = Linker("/es/X/", "str", {"6": {"d1"}, "28": set(), "5": set()}, eu=True)
    assert 'href="/es/X/str/6/#d1"' in str(l.html("kaip nurodyta 6 straipsnio 1 dalyje", "5"))
    assert 'href="/es/X/str/28/"' in str(l.html("pagal 28 straipsnį", "5"))
    assert "href" not in str(l.html("Reglamento (ES) 2019/1020 6 straipsnio", "5"))      # another act's
    assert "href" not in str(l.html("pagal Direktyvos 2014/53/ES 6 straipsnį", "5"))
    assert "href" not in str(l.html("SESV 28 straipsnį", "5"))
    assert "href" not in str(Linker("/ta/X/", "str", {"6": set()}).html("pagal 6 straipsnį", "5"))  # Lithuanian acts: never
    l = Linker("/es/X/", "str", {"2": {"d1"}, "5": set()}, eu=True)
    assert 'href="/es/X/str/2/#d1"' in str(l.html("4. 2 straipsnio 1 dalyje išvardyti subjektai", "5"))  # "4." is the part
    assert "href" not in str(l.html("2 straipsnis pakeičiamas taip: „Pagal 2 straipsnį …“", "5").split("„", 1)[1])


def test_a_flattened_superscript_is_settled_by_the_point_it_names():
    l = Linker("/ta/X/", "str", {"42": {"d1", "d1-p5"}, "4-2": {"d1"}, "5": set()})
    assert 'href="/ta/X/str/42/#d1-p5"' in l.html("nustatytą šio Įstatymo 42 straipsnio 1 dalies 5 punkte", "5")
    assert "href" not in l.html("nustatytą šio Įstatymo 42 straipsnio 1 dalyje", "5")  # both have part 1: not settled


def test_a_superscript_the_text_shows_names_exactly_that_article():
    # the open data prints most superscripts flattened ("42" for 4²), but a few texts keep them: "45¹" (ABĮ), and older
    # wordings "5(1)" (PVMĮ). The words stay as they are; only the link is added (D-002).
    l = Linker("/ta/X/", "str", {"45": {"d1"}, "45-1": {"d1", "d1-p1"}, "451": set(), "4-2": {"d2"}, "42": set(),
                                 "5": {"d10-1"}})
    out = l.html("už šio Įstatymo 45¹ straipsnio 1 dalies 1 punkte", "5")
    assert out == 'už <a class="xref" href="/ta/X/str/45-1/#d1-p1">šio Įstatymo 45¹ straipsnio 1 dalies 1 punkte</a>'
    assert 'href="/ta/X/str/4-2/#d2"' in l.html("atitinka šio Įstatymo 4(2) straipsnio 2 dalies sąlygas", "5")
    assert 'href="/ta/X/str/4-2/"' in l.html("šio Įstatymo 45 ir 4² straipsniuose", "5")
    assert "href" not in l.html("šio Įstatymo 4³ straipsnyje", "5")                    # no 4³ here: never 43
    assert 'href="#d10-1"' in l.html("šio straipsnio 10¹ dalyje", "5")                  # a part, too
    assert "href" not in l.html("šio įstatymo 451 straipsnyje", "5")                  # flattened: 451 or 45¹, both exist


def test_a_dotted_number_is_ambiguous_like_any_other():
    # the CK approval law cites "šio kodekso 2.101 straipsnyje" for 2.10¹ (e-tar shows the <sup>): 2.101 exists too
    l = Linker("/ta/X/", "str", {"2.10": set(), "2.10-1": set(), "2.101": set(), "6.228": set(), "5": set()})
    assert "href" not in l.html("šio kodekso 2.101 straipsnyje", "5")
    assert 'href="/ta/X/str/6.228/"' in l.html("šio kodekso 6.228 straipsnyje", "5")
    assert 'href="/ta/X/str/2.10-1/"' in l.html("šio kodekso 2.10¹ straipsnyje", "5")


def test_explicit_superscripts_in_other_acts_and_rules():
    from ltlaw.xref import Others
    others = Others([{"genitive": "pelno mokesčio įstatymo", "url": "/ta/P/", "seg": "str", "labels": {"38", "38-1", "381"}}])
    l = Linker("/ta/X/", "str", ANCH, others=others)
    assert '/ta/P/str/38-1/"' in l.html("Lietuvos Respublikos pelno mokesčio įstatymo 38(1) straipsnyje", "5")
    assert '/ta/P/str/38-1/"' in l.html("pagal Pelno mokesčio įstatymo 38¹ straipsnį", "5")
    assert "href" not in l.html("pagal Pelno mokesčio įstatymo 381 straipsnį", "5")
    ket = Linker("/ta/K/", "p", {"65": set(), "65-1": set(), "30": {"p30.8-1"}}, points=True)
    assert '/ta/K/p/65-1/"' in ket.html("šių Taisyklių 65¹ punktas", "1")
    assert '/ta/K/p/30/#p30.8-1"' in ket.html("pagal Taisyklių 30.8¹ papunktį", "1")


def test_flattened_superscript_in_a_resolved_link_is_raised():
    from ltlaw.xref import sup
    assert sup("Šio kodekso 5651 straipsnio 1 punkte", "https://x/ta/A/str/565-1/") == "Šio kodekso 565<sup>1</sup> straipsnio 1 punkte"
    assert sup("Šio kodekso 5651 straipsnio", "https://x/ta/A/str/5651/") == "Šio kodekso 5651 straipsnio"  # really 5651
    assert sup("21 straipsnio 2 dalyje", "https://x/ta/A/str/21-1/#d2") == "21 straipsnio 2 dalyje"            # shown unflattened


def test_this_regulation_in_a_law_is_the_eu_act_just_named():
    """B115: "šio reglamento 22 straipsnio" in the Election Code led to the code's own article 22."""
    from ltlaw.xref import Others
    others = Others([{"url": "/es/R/", "seg": "str", "labels": {"9", "22"}, "eu_names": ["reglamento (ES) 2016/679"]},
                     {"url": "/ta/BK/", "seg": "str", "labels": {"38", "40", "75"}, "genitive": "baudžiamojo kodekso"}])
    law = Linker("/ta/X/", "str", {"9": {"d2"}, "22": set(), "38": set(), "75": set()}, others=others, name="Reklamos įstatymas")
    hrefs = lambda t: [h for *_, h in sorted(law.spans(t, "1"))]  # noqa: E731
    assert hrefs("pagal Reglamento (ES) 2016/679 6 straipsnį ir šio reglamento 9 straipsnio 2 dalį") == ["/es/R/str/9/"]
    assert hrefs("Reglamente (ES) 2024/900 nurodyta; pagal šio reglamento 22 straipsnį") == []  # not on the site
    assert hrefs("pagal Reglamentą (ES) 2016/679 ir Audito reglamentą, šio reglamento 9 straipsnį") == []  # which one?
    assert hrefs("pagal šio reglamento 9 straipsnį") == []
    assert hrefs("Baudžiamojo kodekso 7 straipsnyje, šio kodekso 38 ir 40 straipsniuose") == ["/ta/BK/str/38/", "/ta/BK/str/40/"]
    assert hrefs("Sąjungos muitinės kodekso 5 straipsnyje, šio kodekso 75 straipsnyje") == []
    assert hrefs("šio įstatymo 9 straipsnio 2 dalyje") == ["/ta/X/str/9/#d2"]


def test_a_directive_names_its_own_articles_and_an_amended_acts():
    """B115: "šios direktyvos 5 straipsnyje" had no link; in an article that rewrites another act "šio reglamento" is that act's."""
    from ltlaw.xref import quoted_blocks
    rewritten = ["2 straipsnis pakeičiamas taip:", "„2 straipsnis. Dydžiai", "1. Pagal šios direktyvos 5 straipsnį.“;", "Nuorodos laikomos nuorodomis į šios direktyvos 5 straipsnį.",
                 "įterpiama: „2a. Pagal šios direktyvos 5 straipsnį"]
    d = Linker("/es/D/", "str", {"5": {"d1"}, "59": set(), "71": set()}, eu=True, name="Direktyva direktyvos (ES) 2019/944",
               quoted=quoted_blocks(rewritten))
    hrefs = lambda t, here="1": [h for *_, h in sorted(d.spans(t, here))]  # noqa: E731
    assert hrefs("turi atitikti šios direktyvos 5 straipsnio 1 dalį") == ["/es/D/str/5/#d1"]
    assert hrefs("šios direktyvos 5 ir 59 straipsniuose") == ["/es/D/str/5/", "/es/D/str/59/"]
    assert [hrefs(x, "71") for x in rewritten] == [[], [], [], ["/es/D/str/5/"], []]
    # a stray mark that never closes is no quotation: the article's own references keep their links
    assert quoted_blocks(["Leidžia tiems asmenims„ tęsti veiklą", "Pagal šios direktyvos 5 straipsnį."]) == {}


def test_the_name_of_an_old_amending_law_is_no_reference():
    from ltlaw.xref import Others
    l = Linker("/ta/X/", "str", {"1": set()}, others=Others([{"url": "/ta/P/", "seg": "str", "labels": {"13"}, "genitive": "pridėtinės vertės mokesčio įstatymo"}]))
    t = "Lietuvos Respublikos pridėtinės vertės mokesčio įstatymo 13 straipsnio"
    assert [h for *_, h in l.spans(f"laikantis {t} nuostatų", "1")] == ["/ta/P/str/13/"]
    assert l.spans(f"38) {t} papildymo įstatymas (Žin., 2001, Nr. 43-1491);", "1") == []
