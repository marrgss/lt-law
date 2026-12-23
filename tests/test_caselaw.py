"""Court practice citations (caselaw.py, VISION §4)."""
from ltlaw.caselaw import Extractor, label, numbers_from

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


def test_block_counts_and_flags_by_dates_only():
    from ltlaw.caselaw import block, by_label
    rs = [{"id": str(i), "court": c, "kind": k, "date": d, "case": "Nr. X"} for i, (c, k, d) in enumerate(
        [("LAT", "Nutartis", "2020-01-01"), ("LVAT", "Nutartis", "2025-01-01"), ("LAT", "atranka", "2024-01-01")])]
    got = by_label({"1471": rs[:1], "147-1": rs[1:2], "999": rs[2:]}, {"147-1", "52"})
    assert list(got) == ["147-1"] and [r["id"] for r in got["147-1"]] == ["1", "0"]  # flattened 147¹ joined, newest first
    b = block(sorted(rs, key=lambda r: r["date"], reverse=True), ["2022-06-28"])
    assert (b["n"], b["lat"], b["lvat"], b["before_last_change"]) == (3, 2, 1, 1)
    assert [(r["id"], r["before_change"]) for r in b["shown"]] == [("1", False), ("0", True)]  # selection rulings not listed
    assert block([], []) is None and block(rs[:1], [])["before_last_change"] == 0


def test_a_whole_new_wording_renumbers_the_act():
    since = {"from": "1999-07-30", "text": "Įstatymas galioja nuo 1999-07-30, nauja redakcija – nuo 2024-01-01"}
    assert numbers_from(since) == "2024-01-01" and numbers_from({"from": "2017-07-01", "text": "Kodeksas galioja nuo 2017-07-01"}) == "2017-07-01"
    assert numbers_from(None) is None
    x = Extractor([{"key": "vti", "abbr": "VTĮ", "genitive": "valstybės tarnybos įstatymo", "numbers_from": numbers_from(since)}])
    t = "Lietuvos Respublikos valstybės tarnybos įstatymo 15 straipsnio 1 dalies"
    assert x.cites(t, "2016-11-03") == [] and keys(x.cites(t, "2024-05-01")) == [("vti", "15", "1", None, "name")]
