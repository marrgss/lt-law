"""Raised digits in the text shown (D-104): the real cases in small."""
import importlib.util
import pathlib

from ltlaw import pointed
from ltlaw.parse import Article, Block
from ltlaw.numbers import Num
from ltlaw.raising import Raiser, canonical
from ltlaw.render import _changes, display_text, printed_fingerprint, raise_texts
from ltlaw.xref import Linker

STR = "Statybos techninis reglamentas STR 1.04.04:2017"


def rules(labels, subs=(), name=STR, first=()):
    link = Linker("/ta/x/", "p", {x: set() for x in labels}, points=True)
    r = Raiser(link, pointed.genitives(name), pointed.own_names(name, list(first)), set(subs))
    return lambda t, here="1": r.text(t, here, set())


def law(anchors: dict):
    r = Raiser(Linker("/ta/x/", "str", {k: set(v) for k, v in anchors.items()}))
    return lambda t, here, anchor="": r.text(t, here, set(anchors[here]), anchor)


def test_points_of_the_same_rules():
    t = rules(["42", "42-1", "42-2", "61", "61-2", "162"])
    assert t("projekto pakeitimai, išskyrus 421 ir 42² punktuose nurodytus") == "projekto pakeitimai, išskyrus 42¹ ir 42² punktuose nurodytus"  # /ta/2016-26687/p/43-1/
    assert t("išvardyti šio reglamento 612 punkte, ir") == "išvardyti šio reglamento 61² punkte, ir"
    assert t("Reglamento 42, 421–422 punktų") == "Reglamento 42, 42¹–42² punktų"


def test_sub_points():
    t = rules(["42", "42-1", "42-2"], ["42.1", "42-2.6", "3.2", "3.2-1", "3.21"])
    assert t("Reglamento 422.6 papunktyje ir 421 punkte") == "Reglamento 42².6 papunktyje ir 42¹ punkte"
    assert t("Reglamento 3.21 papunktyje") == "Reglamento 3.21 papunktyje"  # both exist: as the data have it
    assert canonical("42-1", "421.1") == "42-1.1" and canonical("421", "421.1") == "421.1"


def test_what_stays_as_the_data_have_it():
    t = rules(["1", "4", "5", "5-1", "42", "42-1", "45"])
    for x in ("Statybos įstatymo 5 straipsnio 421 punkte", "Konkurso reglamento 421 punkte", "Aprašo 421 punkte",  # another document's
              "2 priedo 421 punkte", "taisyklių patvirtinimo“, 421 punkte", "Reglamento (ES) 2016/679 421 punkte",
              "surinko ne mažiau kaip 51 punktų", "pakeistas taip: „vadovaujantis 421 punktu“"):
        assert t(x) == x
    assert rules(["1", "1-6", "20"])("nurodyta 16 punkte") == "nurodyta 16 punkte"  # 16 of 1–20 may be a removed point
    assert rules(["4", "42", "42-1", "4-21"])("nurodyta 421 punkte") == "nurodyta 421 punkte"  # two readings
    assert rules(["42-1", "421"])("nurodyta 421 punkte") == "nurodyta 421 punkte"


def test_parts_and_points_of_an_article():
    t = law({"40": ["d1", "d1-p4", "d1-p4-1", "d1-p4-2", "d1-p13", "d2", "d2-1", "d2-1-p1"], "52-1": ["d1", "d1-1"], "9": ["p1", "p1-1"]})
    assert t("šio straipsnio 2 ir 21 dalyse", "40") == "šio straipsnio 2 ir 2¹ dalyse"
    assert t("pagal šio Įstatymo 40 straipsnio 1 dalies 41, 42 ar 13 punktą", "9") == "pagal šio Įstatymo 40 straipsnio 1 dalies 4¹, 4² ar 13 punktą"
    assert t("šios dalies 41 punkte", "40", "d1-p13") == "šios dalies 4¹ punkte"
    assert t("šios dalies 41 punkte", "40", "d2") == "šios dalies 41 punkte"  # part 2 has no 4¹
    assert t("šio įstatymo 521 straipsnio 11 dalyje", "9") == "šio įstatymo 52¹ straipsnio 1¹ dalyje"
    assert t("šio straipsnio 11 punkte", "9") == "šio straipsnio 1¹ punkte"
    assert t("Civilinio kodekso 40 straipsnio 21 dalyje", "40") == "Civilinio kodekso 40 straipsnio 21 dalyje"


def art(label, *blocks):
    n, _, s = label.partition("-")
    return Article(num=Num(0, int(n), int(s or 0)), title="", blocks=[Block(k, num, t, anchor=a) for k, num, t, a in blocks])


def test_one_text_for_the_page_the_changes_and_the_fingerprint():
    first, today, coming = (art("42-1", ("part", "42-1", "421. Projektas keičiamas, jei:", ""), ("point", "421.1", "421.1. taip;", "p421.1")),
                            art("43", ("part", "43", "43. Išskyrus 421 ir 442 punktuose nurodytus.", "")),
                            art("43", ("part", "43", "43. Išskyrus 421 ir 442 punktuose nurodytus.", ""), ("para", None, "Naujas 421 punkto atvejis.", "")))
    before = printed_fingerprint(today)
    link = Linker("/ta/x/", "p", {"42": set(), "42-1": {"p421.1"}, "43": set()}, points=True)
    raise_texts(Raiser(link, ("reglamento",), None, {"42-1.1"}), [first, today], [coming])
    assert display_text(first.blocks[1]) == "42¹.1. taip;"
    assert display_text(today.blocks[0]) == "43. Išskyrus 42¹ ir 442 punktuose nurodytus."  # no 44² in the act
    assert today.blocks[0].text.startswith("43. Išskyrus 421")  # the source's own words stay for every comparison with it
    assert [c["html"] for c in _changes(today.blocks, coming.blocks)] == ["<ins>Naujas 42¹ punkto atvejis.</ins>"]
    assert printed_fingerprint(today) == before  # an explanation stays
    assert link.spans("Taisyklių 42¹.1 papunktyje", "43")[0][2] == "/ta/x/p/42-1/#p421.1"


def test_explanations_are_carried_over_only_for_the_same_text():
    spec = importlib.util.spec_from_file_location("c", pathlib.Path(__file__).resolve().parents[1] / "bin/explain_carry.py")
    c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
    a = {"title": "Pavadinimas", "blocks": [{"kind": "part", "text": "42¹. Projektas."}]}
    doc = {"articles": {"42-1": {"fingerprint": c.earlier(a)}, "43": {"fingerprint": "kitas"}}}
    assert c.carry(doc, {"42-1": a, "43": a}) == (1, ["43"])
    assert doc["articles"]["42-1"]["fingerprint"] != c.earlier(a) and doc["articles"]["43"]["fingerprint"] == "kitas"
    assert c.carry(doc, {"42-1": a, "43": a}) == (0, ["43"])


def test_a_points_title_and_snippet_show_its_raised_digits():
    from ltlaw.render import _description, list_title
    a = Article(num=Num(0, 66, 9), title="", blocks=[Block("part", "66-9", "669. Vairuotojams draudžiama:", anchor=""),
                                                     Block("point", "66-9.1", "669.1. važiuoti šaligatviais;", anchor="p669.1")])
    a.blocks[0].shown, a.blocks[1].shown = "66⁹. Vairuotojams draudžiama:", "66⁹.1. važiuoti šaligatviais;"
    assert list_title(a) == _description(a) == "Vairuotojams draudžiama: 66⁹.1. važiuoti šaligatviais;"
