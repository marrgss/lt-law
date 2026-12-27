"""Laws the Seimas adopted that the register's open data lack (D-108)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from ltlaw import unpublished as up  # noqa: E402

DK = {"dokumento_id": "d1", "abbr": "DK", "genitive": "darbo kodekso", "number": "XII-2603"}
UT = {"dokumento_id": "d2", "abbr": "UTPĮ", "genitive": "įstatymo „dėl užsieniečių teisinės padėties“", "number": "IX-2206"}


def vote(day, item, q="dėl šio įstatymo priėmimo", verdict="pritarta"):
    return {"balsavimo_pradzia": day + "T12:00:00", "darb_klausimas": item, "balsavimo_klausimas": q, "verdiktas": verdict,
            "suvestine": "https://www.lrs.lt/sip/portal.show?p_kl_stad_id=-9"}


def law(day, title):
    return {"rusis": "Įstatymas", "priimtas": day, "pavadinimas": "Lietuvos Respublikos " + title}


MED = {"dokumento_id": "d3", "abbr": "MedPĮ", "genitive": "medicinos praktikos įstatymo", "number": "I-1555"}
ST = {"dokumento_id": "d4", "abbr": "Statutas", "genitive": "seimo statuto", "number": "I-399"}


ITEM = "Darbo kodekso 185 straipsnio pakeitimo įstatymo projektas (Nr. XVP-1665(2))"


def test_a_law_adopted_and_not_in_the_data():
    x, = up.find([vote("2026-12-22", ITEM)], {}, [DK, UT], "2026-12-17")["DK"]
    assert (x["adopted"], x["articles"], x["whole_act"], x["draft"]) == ("2026-12-22", ["185"], False, "XVP-1665(2)")
    assert x["title"] == "Darbo kodekso 185 straipsnio pakeitimo įstatymas" and x["vote"].endswith("=-9")
    assert up.touching([x], "185") and not up.touching([x], "18") and not up.touching([x], "185-1")


def test_the_register_has_it_however_the_title_is_typed():
    v = [vote("2026-12-22", "Darbo kodekso 15(2) ir 46 straipsnių pakeitimo įstatymo projektas (Nr. XVP-1(2))")]
    assert not up.find(v, {"a": law("2026-12-22", "darbo kodekso 15-2, 46\xa0straipsnių pakeitimo įstatymas")}, [DK], "2026-12-23")
    assert up.find(v, {"a": law("2026-12-21", "darbo kodekso 15-2, 46 straipsnių pakeitimo įstatymas")}, [DK], "2026-12-23")
    # a like title: the article was renumbered in editing, no law is missing
    assert not up.find(v, {"a": law("2026-12-22", "darbo kodekso 15-3 ir 46 straipsnių pakeitimo įstatymas")}, [DK], "2026-12-23")


def test_two_laws_one_day_one_missing():
    v = [vote("2026-12-22", ITEM), vote("2026-12-22", "Darbo kodekso 139 straipsnio pakeitimo įstatymo projektas (Nr. XVP-1650(2))")]
    x, = up.find(v, {"a": law("2026-12-22", "darbo kodekso 139 straipsnio pakeitimo įstatymas")}, [DK], "2026-12-23")["DK"]
    assert x["articles"] == ["185"]


def test_not_an_adoption():
    assert not up.find([vote("2026-12-22", ITEM, "pasiūlymui paskirti šio projekto priėmimo datą - 2026-12-23"), vote("2026-12-22", ITEM, verdict="nepritarta"),
                        vote("2026-12-22", ITEM, "po pateikimo")], {}, [DK], "2026-12-17")


def test_a_veto_goes_away_by_itself():
    assert up.find([vote("2026-12-22", ITEM)], {}, [DK], "2027-01-11")
    assert not up.find([vote("2026-12-22", ITEM)], {}, [DK], "2027-01-12")


def test_targets():
    assert up.targets("Darbo kodekso 2.46, 2. 57 straipsnių pakeitimo įstatymo projektas")[1] is False
    assert up.targets("Akcizų įstatymo Nr. IX-569 3, 5 ir 8 straipsnių ir trečiojo skirsnio pakeitimo įstatymo projektas")[1] is True
    assert up.targets("Akcizų įstatymo Nr. IX-569 3 straipsnio, trečiojo skirsnio pavadinimo pakeitimo įstatymo projektas")[:2] == (["3"], False)
    assert up.targets("Įstatymo „Dėl užsieniečių teisinės padėties“ Nr. IX-2206  pakeitimo įstatymo projektas (Nr. XVP-1636(3))")[:2] == ([], True)
    assert up.targets("Valstybės tarnybos įstatymo Nr. VIII-1316 1 priedo pakeitimo įstatymo projektas")[:2] == ([], False)
    assert up.targets("Sveikatos priežiūros įstaigų įstatymo Nr. I-1367 papildymo 15-4 straipsniu įstatymo projektas")[1] is False
    assert up.targets("Ūkininko ūkio įstatymo Nr. VIII-1159 pakeitimo įstatymo Nr. XV-422 1 ir 2 straipsnių pakeitimo įstatymo projektas") == ([], False, "XV-422")


def test_the_label_doubts_only_while_the_data_lag():
    x = {"adopted": "2026-12-22"}
    assert not up.doubtful(x, "2026-12-28", True) and up.doubtful(x, "2026-12-29", True) and not up.doubtful(x, "2026-12-29", False)


def test_the_act_named_in_quotes():
    assert "UTPĮ" in up.find([vote("2026-12-17", "Įstatymo „Dėl užsieniečių teisinės padėties“ Nr. IX-2206  pakeitimo įstatymo projektas (Nr. XVP-1636(3))")], {}, [DK, UT], "2026-12-17")


def test_one_notice_for_all_laws():
    v = [vote("2026-12-22", ITEM), vote("2026-12-17", "Darbo kodekso 139 straipsnio pakeitimo įstatymo projektas (Nr. XVP-1650(2))")]
    line, = up.notices(up.find(v, {}, [DK], "2026-12-17")["DK"])
    assert line.endswith("2026-12-22 – Darbo kodekso 185 straipsnio pakeitimo įstatymas (projektas Nr. XVP-1665(2)); "
                         "2026-12-17 – Darbo kodekso 139 straipsnio pakeitimo įstatymas (projektas Nr. XVP-1650(2))")
    assert up.notices([]) == []


def test_a_law_on_other_articles_answers_no_vote():
    # one law and one vote that day, not the same: the count alone said nothing was missing
    assert up.find([vote("2026-12-22", ITEM)], {"a": law("2026-12-22", "darbo kodekso 139 straipsnio pakeitimo įstatymas")}, [DK], "2026-12-23")


def test_two_drafts_on_one_article():
    v = [vote("2026-12-22", "Darbo kodekso 6 straipsnio ir priedo pakeitimo įstatymo projektas (Nr. XVP-1(2))"),
         vote("2026-12-22", "Darbo kodekso 6 straipsnio pakeitimo įstatymo  projektas (Nr. XVP-2(2))")]
    assert len(up.find(v, {}, [DK], "2026-12-17")["DK"]) == 2
    assert len(up.find(v, {"a": law("2026-12-22", "darbo kodekso 6 straipsnio pakeitimo įstatymas")}, [DK], "2026-12-23")["DK"]) == 1


def test_a_law_amending_an_amending_law_reaches_its_articles():
    v = [vote("2026-12-22", "Medicinos praktikos įstatymo Nr. I-1555 3 straipsnio pakeitimo įstatymo Nr. XV-1051 1 ir 2 straipsnių pakeitimo įstatymo projektas (Nr. XVP-2132(2))")]
    meta = {"XV-1051": law("2026-06-16", "medicinos praktikos įstatymo Nr. I-1555 3 straipsnio pakeitimo įstatymas")}
    x, = up.find(v, meta, [MED], "2026-12-17", lambda nr: {"2027-01-01"})["MedPĮ"]
    assert (x["articles"], x["of_law"]) == (["3"], "XV-1051") and "ankstesnį šio straipsnio pakeitimą (Nr. XV-1051)" in up.reason(x, "straipsnį")
    x, = up.find(v, meta, [MED], "2026-12-17", lambda nr: {"2024-07-01"})["MedPĮ"]  # long in force: only the act's own page says it
    assert not x["articles"] and not x["whole_act"]


def test_the_seimas_statute():
    v = [vote("2026-12-22", "Seimo statuto „Dėl Lietuvos Respublikos Seimo statuto Nr. I-399 135 straipsnio pakeitimo“ projektas (Nr. XVP-1956(2))")]
    assert up.find(v, {}, [ST], "2026-12-17")["Statutas"][0]["articles"] == ["135"]


def test_no_votes_file(tmp_path):
    (tmp_path / "10").mkdir()
    assert up.load(tmp_path, None, [DK], "2026-12-17") == {}
