"""Others' open findings (D-081): the import's provision parsing and our check."""
import importlib.util
import pathlib

from ltlaw.thirdparty import for_article, our_check

spec = importlib.util.spec_from_file_location("import_ltlaw", pathlib.Path(__file__).parents[1] / "bin" / "import_ltlaw.py")
imp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(imp)


def test_provision_to_article_label():
    assert imp.label_of("140<sup>8</sup> str. 2 d.") == ("140-8", "d2")
    assert imp.label_of("3.38 str. 5 d.") == ("3.38", "d5")
    assert imp.label_of("11 str. 11<sup>1</sup> d.") == ("11", "d11-1")
    assert imp.label_of("13 str. 7 ir 9 d.") == ("13", None)
    assert imp.label_of("16, 17 ir 18 str.") == (None, None) and imp.label_of("2 skyrius, 3 skirsnis") == (None, None)
    assert imp.plain("nurodo 140<sup>16</sup> straipsnį <b>x</b>") == "nurodo 140¹⁶ straipsnį x"


def row(expl, cls="ref", label="3.38"):
    return {"class": cls, "secondary": False, "explanation": expl, "label": label, "tier": "patikrinta",
            "provision": "3.38 str. 5 d.", "part": "d5"}


def test_our_check_confirms_only_what_our_text_shows():
    labels, gone = {"3.21", "3.38", "140-16", "5"}, {"3.21", "140-16"}
    assert our_check(row("Tačiau 3.21 straipsnis neteko galios nuo 2017 m."), labels, gone) == \
        "patikrinta mūsų duomenimis: 3.21 str. šiame akte neteko galios"
    assert our_check(row("2 ir 8 dalys nurodo 140¹⁶ straipsnį, kuris neteko galios 2025-01-01."), labels, gone).endswith("140¹⁶ str. šiame akte neteko galios")
    assert our_check(row("5 straipsnis neteko galios"), labels, gone) is None  # our text has 5 in force: not confirmed
    assert our_check(row("Sprendimų priėmimo tvarka – 3 dalyje, ne „šioje“."), labels, gone) is None
    assert our_check(row("3.21 straipsnis neteko galios", cls="text"), labels, gone) is None
    [f] = for_article([row("x"), row("y", label="9")], "3.38", labels, gone, {"name": "ltlaw", "repository": "https://r"})
    assert f["our_check"] == "nepatikrinta" and f["class_name"] == "Bloga nuoroda" and f["source_url"] == "https://r"
