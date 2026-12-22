"""The law's own sentence travels with a reference (D-093): word for word, whole when short, marked where cut."""
import re

from ltlaw import api, citerole
from ltlaw.xref import raised
from test_refs_api import ACTS, B, ITEMS, SEARCH_ACTS

DK61 = ("3. Su darbuotojais, auginančiais vaiką iki trejų metų, darbo sutartis negali būti nutraukta darbdavio iniciatyva, jeigu nėra "
        "darbuotojo kaltės (šio kodekso 57 straipsnio 1 dalies 1–3 punktai). Su darbuotojais, esančiais atostogose, sutartis nenutraukiama.")


def q(text, ref, **kw):
    s = text.index(ref)
    return citerole.quote(text, s, s + len(ref), **kw)


def test_whole_sentence_without_the_part_number():
    got = q(DK61, "šio kodekso 57 straipsnio 1 dalies")
    assert got.startswith("Su darbuotojais, auginančiais") and got.endswith("1–3 punktai).") and "…" not in got
    assert citerole.LIMITS.search(got)


def test_abbreviations_and_numbers_do_not_end_a_sentence():
    t = "Įmonė, nurodyta 5 str. Nr. 7 sąraše, moka pagal 9 straipsnį. Kitas sakinys."
    assert q(t, "9 straipsnį") == "Įmonė, nurodyta 5 str. Nr. 7 sąraše, moka pagal 9 straipsnį."


def test_a_long_sentence_is_cut_at_words_and_stays_verbatim():
    words = " ".join(f"žodis{i}" for i in range(200))
    for ref in ("žodis0 ", "žodis100", "žodis199"):
        got = q(words, ref.strip() if ref != "žodis0 " else "žodis0", cap=120)
        core = got.strip("… ")
        assert ref.strip() in core and core in words and len(core) <= 120
        assert all(re.fullmatch(r"žodis\d+", w) for w in core.split()) and " " + core + " " in " " + words + " "
        assert got.startswith("… ") == (ref != "žodis0 ") and got.endswith(" …") == (ref != "žodis199")


def test_the_limiting_sentence_is_the_one_shown():
    refs = [(f"{B}/ta/R/p/1/#d1", f"{B}/ta/L/str/5/", "scope", "Asmenys, nurodyti 5 straipsnyje."),
            (f"{B}/ta/R/p/1/#d3", f"{B}/ta/L/str/5/", "scope", "Atleisti negalima 5 straipsnio atvejais.")]
    files = {}
    x = api.write_refs(files.__setitem__, B, ACTS, ITEMS, SEARCH_ACTS, refs, {})[f"{B}/ta/L/str/5/"]["by"]
    assert len(x) == 1 and x[0]["quote"].startswith("Atleisti") and x[0]["part"] == "d3" and x[0]["limits"]
    assert not any("quote" in v or "negalima" in v for v in files.values())  # the API files keep their size


def test_a_flat_superscript_is_raised_only_where_its_link_says_so():
    t = "nurodytų šio Įstatymo 42 straipsnio 1 dalyje ir 42 punkte"
    assert raised(t, ["https://x/ta/P/str/4-2/#d1"]) == "nurodytų šio Įstatymo 4² straipsnio 1 dalyje ir 42 punkte"
    assert raised(t, ["https://x/ta/P/str/42/"]) == t
