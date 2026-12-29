"""A repealed chapter's line stands after the last article before it: not that article's text (DK 84 and 18 more acts, B107)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from ltlaw.parse import parse  # noqa: E402

HEAD = """Suvestinė redakcija nuo 2026-01-01
Įstatymas paskelbtas: Žin. 1995, Nr. 15-344, i. k. 0951010ISTA000I-779
LIETUVOS RESPUBLIKOS
BANDYMO
Į S T A T Y M A S
1995 m. sausio 31 d. Nr. I-779
Vilnius
"""
LAW = HEAD + """I SKYRIUS
BENDROSIOS NUOSTATOS
PIRMASIS SKIRSNIS
PRADŽIA
1 straipsnis. Pirmas
1. Pirma dalis.
2. Antra dalis.
2 skirsnis. Neteko galios nuo 2017-07-01
Skirsnio naikinimas:
Nr. XII-2688, 2016-11-03, paskelbta TAR 2016-11-14, i. k. 2016-26530
TREČIASIS SKIRSNIS
PABAIGA
2 straipsnis. Antras
Antro straipsnio tekstas.
"""


def test_a_repealed_section_is_not_the_text_of_the_article_before_it():
    a = parse(LAW)
    one, two = a.main.articles
    assert [b.text for b in one.blocks] == ["1. Pirma dalis.", "2. Antra dalis."]
    assert [(h.kind, h.num, h.title) for h in one.gone_after] == [("skirsnis", "2", "Neteko galios nuo 2017-07-01")]
    assert [(h.kind, h.num) for h in two.path] == [("skyrius", "I"), ("skirsnis", "3")]
    assert [h.num for h in a.main.headings] == ["I", "1", "2", "3"]


def test_its_note_is_its_own():
    one = parse(LAW).main.articles[0]
    assert [r.nr for r in one.refs_after()] == ["XII-2688"]
    assert one.all_refs() == []             # neither the article's nor its section's
    assert [n for h in one.path for n in h.notes] == [] and [n for b in one.blocks for n in b.notes] == []


def test_a_part_of_an_article_stays_in_it():
    """"3 dalis. Neteko galios …" names a part of the act only where the act has parts (CK book 3), else the article's."""
    line = "3 dalis. Neteko galios nuo 2017-01-01"
    art = parse(LAW.replace("2 skirsnis. Neteko galios nuo 2017-07-01", line)).main.articles[0]
    assert art.blocks[-1].text == line and art.gone_after == []
    parts = HEAD + "II DALIS\nANTROJI\n1 straipsnis. Pirmas\n1. Pirma dalis.\n2. Antra dalis.\n" + line + """
Dalies naikinimas:
Nr. XII-2112, 2015-12-03, paskelbta TAR 2015-12-18, i. k. 2015-19983
"""
    art = parse(parts).main.articles[0]
    assert [b.text for b in art.blocks] == ["1. Pirma dalis.", "2. Antra dalis."] and art.blocks[-1].notes == []
    assert [r.nr for r in art.refs_after()] == ["XII-2112"]
