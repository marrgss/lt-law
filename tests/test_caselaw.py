"""Court practice citations (caselaw.py, VISION §4)."""
from ltlaw.caselaw import Extractor, label

ACTS = [{"key": "dk", "abbr": "DK", "genitive": "darbo kodekso"},
        {"key": "cpk", "abbr": "CPK", "genitive": "civilinio proceso kodekso"},
        {"key": "pi", "abbr": "PI", "genitive": "pensijų įstatymo"},
        {"key": "lvi", "abbr": "LobVĮ", "genitive": "lobistinės veiklos įstatymo"}]
X = Extractor(ACTS)


def keys(cs):
    return [(c["act"], c["article"], c["part"], c["point"], c["how"]) for c in cs]


def test_names_aliases_and_common_abbreviations():
    t = ("Lietuvos Respublikos civilinio proceso kodekso (toliau – ir CPK) 346 straipsnio 2 dalies 1 punkte. "
         "Pagal CPK 347 straipsnio 1 dalį ir DK 57 straipsnio 1 dalį …")
    assert keys(X.cites(t, "2024-01-10")) == [("cpk", "346", "2", "1", "name"), ("cpk", "347", "1", None, "alias"),
                                              ("dk", "57", "1", None, "abbr")]


def test_old_act_by_date_and_uncommon_abbreviation():
    assert X.cites("pagal DK 57 straipsnio 1 dalį", "2016-05-01") == []  # the Labour Code of 2002 then
    assert X.cites("pagal PI 5 straipsnį", "2024-01-01") == []  # uncommon, the act never named: may mean another act
    t = "Lietuvos Respublikos pensijų įstatymo 3 straipsnis … PI 5 straipsnio 2 dalis"
    assert keys(X.cites(t, "2024-01-01")) == [("pi", "3", None, None, "name"), ("pi", "5", "2", None, "abbr")]


def test_labels_markers_and_duplicates():
    assert label("45¹") == "45-1" and label("5(1)") == "5-1" and label("6.271") == "6.271"
    t = "CPK 346 straipsnio 2 dalis (redakcija, galiojusi iki 2020 m.) … CPK 346 straipsnio 2 dalis"
    [c] = X.cites(t, "2021-01-01")
    assert c["marker"] and c["article"] == "346"
    assert X.cites("CPKX 346 straipsnio", "2021-01-01") == [] and X.cites("ACPK 346 straipsnio", "2021-01-01") == []
