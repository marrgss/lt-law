"""The amending laws' own rules on how their change applies stand on the articles they name, word for word (D-110)."""
import json

from ltlaw import applies, currency

TITLE = "Lietuvos Respublikos darbo kodekso 23, 59, 148 ir 76-2 straipsnių pakeitimo įstatymas"
LAW = """1 straipsnis. 23 straipsnio pakeitimas
Pakeisti 23 straipsnį ir jį išdėstyti taip:
„23 straipsnis. Informavimas
Šis straipsnis taikomas visiems.“
2 straipsnis. 148 straipsnio pakeitimas
Papildyti 148 straipsnį 4 dalimi.
3 straipsnis. 59 straipsnio pakeitimas
Pakeisti 59 straipsnį.
4 straipsnis. 76-2 straipsnio pakeitimas
Pakeisti 762 straipsnį.
5 straipsnis. Įstatymo įsigaliojimas, įgyvendinimas ir taikymas
1. Šis įstatymas, išskyrus šio įstatymo 2 straipsnį, įsigalioja 2026 m. birželio 7 d.
2. Šio įstatymo 2 straipsnis įsigalioja 2027 m. sausio 1 d.
3. Socialinės apsaugos ir darbo ministras iki 2026 m. liepos 31 d. priima šio įstatymo įgyvendinamuosius teisės aktus.
4. Darbdaviai šio įstatymo 2 straipsnyje išdėstytoje Darbo kodekso 148 straipsnio 4 dalyje nurodytus duomenis pradeda teikti po to, kai šiuos duomenis jiems pateikia Fondo valdyba.
5. Darbo sutarčių nutraukimo procedūroms, kurios pagal Darbo kodekso 59 straipsnio nuostatas buvo pradėtos iki 2026 m. spalio 31 d., taikomos iki tol galiojusios nuostatos.
6. Šio įstatymo 4 straipsnyje išdėstyto Darbo kodekso 762 straipsnio nuostatos taikomos 2027 metų ir vėlesniems laikotarpiams.
7. Civilinio kodekso 23 straipsnio nuostatos taikomos sutartims, sudarytoms iki 2026 m. sausio 1 d.
Skelbiu šį Lietuvos Respublikos Seimo priimtą įstatymą.
Respublikos Prezidentas"""


def read(text=LAW, title=TITLE):
    law = currency.parse_amending("XV-1", text, "2026-06-07", title)
    rs = applies.rules(text, law, title, "2026-12-27")
    return law, [{**r, "where": f"{r['own']} str. {r['par']} d."} for r in rs]


ACT = {"23", "59", "60", "148", "76-2"}


def on(label, law, rs, labels=ACT):
    return [r["where"] for r in rs if label in applies.places(r, law, labels)]


def test_a_rule_stands_on_the_article_it_names():
    law, rs = read()
    assert on("148", law, rs) == ["5 str. 4 d."]
    assert on("59", law, rs) == ["5 str. 5 d."]  # named directly, not through the amending law's article
    assert on("76-2", law, rs) == ["5 str. 6 d."]
    assert on("23", law, rs) == []  # another code's article 23 is not this one's
    assert next(r["text"] for r in rs if r["where"] == "5 str. 4 d.").startswith("Darbdaviai šio įstatymo 2 straipsnyje išdėstytoje")


def test_dates_and_tasks_for_institutions_are_not_rules():
    _, rs = read()
    assert not {"5 str. 1 d.", "5 str. 2 d.", "5 str. 3 d."} & {r["where"] for r in rs}


def test_a_rule_about_the_whole_law_stands_on_every_article_it_changes():
    t = LAW.replace("7. Civilinio kodekso 23 straipsnio nuostatos taikomos sutartims, sudarytoms iki 2026 m. sausio 1 d.",
                    "7. Šio įstatymo nuostatos netaikomos iki 2026 m. birželio 6 d. sudarytoms sutartims.")
    law, rs = read(t)
    assert all("5 str. 7 d." in on(x, law, rs) for x in ("23", "59", "148", "76-2")) and on("60", law, rs) == []


def test_a_new_wording_that_speaks_of_applying_is_not_the_laws_own_rule():
    _, rs = read()
    assert not any("taikomas visiems" in r["text"] for r in rs)


def test_a_rule_too_long_is_left_out_not_cut():
    law, rs = read(LAW.replace("kai šiuos duomenis", "kai " + "labai " * 300 + "šiuos duomenis"))
    assert on("148", law, rs) == []


def test_raised_digits_come_back_only_when_sure():
    law = currency.AmendingLaw("XV-1", None)
    law.title_targets = ["76-2", "77"]
    f = lambda t, labels={"76-2", "77", "9"}: applies.raised(t, law, TITLE, labels, {"9": {"d1", "d17", "d17-1", "d1-p6", "d1-p6-1"}})  # noqa: E731
    assert f("Darbo kodekso 762 ir 77 straipsnių") == "Darbo kodekso 76² ir 77 straipsnių"
    assert f("Darbo kodekso 9 straipsnio 171 dalies ir 17 dalies") == "Darbo kodekso 9 straipsnio 17¹ dalies ir 17 dalies"
    assert f("Darbo kodekso 9 straipsnio 1 dalies 61 punkto") == "Darbo kodekso 9 straipsnio 1 dalies 6¹ punkto"
    assert f("Darbo kodekso 762 straipsnio", {"76-2", "762"}) == "Darbo kodekso 76² straipsnio"  # the law's title says 76-2
    for same in ("šio įstatymo 762 straipsnyje", "Civilinio kodekso 762 straipsnio", "Darbo kodekso 77 straipsnio 171 dalies", "2026 m. sausio 1 d."):
        assert f(same) == same


def test_for_act_takes_recent_laws_of_this_act_only(tmp_path, monkeypatch):
    monkeypatch.setattr(applies.source, "DATA", tmp_path)
    meta = {}
    for nr, day, title in (("XV-1", "2026-05-21", TITLE), ("XIII-1", "2019-05-21", TITLE),
                           ("XV-2", "2026-05-22", TITLE.replace("darbo kodekso", "civilinio kodekso"))):
        (tmp_path / "amending" / nr).mkdir(parents=True)
        (tmp_path / "amending" / nr / "fixed.json").write_text(json.dumps({"fetched": "2026-06-01", "row": {"tekstas_lt": LAW}}))
        meta[nr] = {"dokumento_id": nr, "atv_dok_nr": nr, "rusis": "Įstatymas", "priimtas": day, "paskelbta_tar": day, "isigalioja": "2026-06-07", "pavadinimas": title}

    class Fake:
        def __init__(self):
            self.meta = meta

        def get(self, nr):
            return currency.parse_amending(nr, LAW, "2026-06-07", meta[nr]["pavadinimas"])
    got = applies.for_act(Fake(), {"abbr": "DK", "name": "Darbo kodeksas", "genitive": "darbo kodekso", "number": "XII-2603"}, "2026-12-27",
                          {"23", "59", "148", "76-2"}, {})
    assert set(got) == {"59", "148", "76-2"} and [x["law"] for x in got["148"]] == ["XV-1"]
    assert got["148"][0]["applies_from"] == "2027-01-01" and "76² straipsnio" in got["76-2"][0]["text"]


def test_the_start_is_that_of_the_change_the_rule_speaks_of():
    t = LAW.replace("3 straipsnis. 59 straipsnio pakeitimas\nPakeisti 59 straipsnį.", "3 straipsnis. 148 straipsnio pakeitimas\nPakeisti 148 straipsnio 1 dalį.")
    law, rs = read(t)
    r = next(r for r in rs if r["where"] == "5 str. 4 d.")
    assert min(law.dates_for("148")) == "2026-06-07" and applies.begins(r, law, "148", ACT) == "2027-01-01"


def seven(words):
    """LAW with its 7th paragraph replaced."""
    return LAW.replace("7. Civilinio kodekso 23 straipsnio nuostatos taikomos sutartims, sudarytoms iki 2026 m. sausio 1 d.", "7. " + words)


def test_an_exception_does_not_place_a_rule_on_the_excepted_article_alone():
    law, rs = read(seven("Šio įstatymo nuostatos, išskyrus šio įstatymo 3 straipsnyje išdėstytą Darbo kodekso 59 straipsnio 3 dalį, taikomos 2027 metais."))
    assert all("5 str. 7 d." in on(x, law, rs) for x in ("23", "59", "148", "76-2"))


def test_an_act_is_known_by_its_whole_name():
    law, rs = read(seven("Valstybės tarnautojų darbo kodekso 59 straipsnio nuostatos taikomos toliau ir šiems asmenims."))
    assert "5 str. 7 d." not in on("59", law, rs)
    t = "Lietuvos Respublikos įstatymo „Dėl užsieniečių teisinės padėties“ Nr. IX-2206 44-1 straipsnio pakeitimo įstatymas"
    assert applies.act_name(t) == "įstatymo „Dėl užsieniečių teisinės padėties“"
    assert applies.named("pagal Lietuvos Respublikos įstatymo „Dėl užsieniečių teisinės padėties“ 441 straipsnį", applies.act_name(t))


def test_numbers_in_another_laws_title_name_nothing():
    law, rs = read(seven("Nuostatos taikomos sąlygoms, išduotoms pagal Darbo kodekso 23, 59 straipsnių pakeitimo ir papildymo įstatymą Nr. XIV-1."))
    assert "5 str. 7 d." not in on("59", law, rs) + on("23", law, rs)


def test_a_list_of_articles_is_read_whole():
    law, rs = read(seven("Šio įstatymo 1 straipsnio 1 dalis, 3 straipsnio 2 dalis ir 4 straipsnis taikomi 2027 metais."))
    assert [x for x in sorted(ACT) if "5 str. 7 d." in on(x, law, rs)] == ["23", "59", "76-2"]


def test_the_acts_own_article_decides_where_the_law_miscounts_itself():
    law, rs = read(seven("Šio įstatymo 1 straipsnyje išdėstyto Darbo kodekso 59 straipsnio nuostatos taikomos 2027 metais."))
    assert "5 str. 7 d." in on("59", law, rs) and "5 str. 7 d." not in on("23", law, rs)


def test_a_day_inside_the_sentence_does_not_end_it():
    law, rs = read(seven("Išbandymo terminas, nustatytas pagal Darbo kodekso 59 straipsnį iki 2026 m. spalio 31 d. sudarytose sutartyse, baigiasi sutartą dieną."))
    assert "5 str. 7 d." in on("59", law, rs)


def test_the_paragraphs_a_rule_leans_on_come_with_it():
    t = seven("Šio straipsnio 4 dalyje nurodyti duomenys pagal Darbo kodekso 59 straipsnį taikomi vėliau.")
    law, rs = read(t)
    assert [r["par"] for r in applies.with_referred([r for r in rs if r["par"] == "7"], t)] == ["4", "7"]


def test_a_law_on_an_amending_law_and_a_law_changed_since_are_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(applies.source, "DATA", tmp_path)
    of_law = "Lietuvos Respublikos darbo kodekso 23 straipsnio pakeitimo ir Kodekso papildymo 171, 481, 482, 483 ir 484 straipsniais įstatymo Nr. XV-1 5 straipsnio pakeitimo įstatymas"
    meta = {nr: {"dokumento_id": nr, "atv_dok_nr": nr, "rusis": "Įstatymas", "priimtas": "2026-05-21", "pavadinimas": t} for nr, t in (("XV-1", TITLE), ("XV-9", of_law))}

    def run(text):
        for nr in meta:
            (tmp_path / "amending" / nr).mkdir(parents=True, exist_ok=True)
            (tmp_path / "amending" / nr / "fixed.json").write_text(json.dumps({"row": {"tekstas_lt": text}}))
        return set(applies.recent(type("L", (), {"meta": meta, "get": lambda self, nr: currency.parse_amending(nr, text, "2026-06-07", meta[nr]["pavadinimas"])})(), "2026-12-27"))
    assert run(LAW) == set()  # our copy of XV-1 doesn't know XV-9 yet
    assert run(LAW.replace("Skelbiu", "Nr. XV-9\nSkelbiu")) == {"XV-1"}


def test_no_day_when_the_changes_parts_start_on_different_days():
    law, rs = read()
    r = next(r for r in rs if r["par"] == "4")
    assert applies.begins(r, law, "148", ACT) == "2027-01-01"
    law.own_dates[2] = {"2027-01-01", "2028-01-01"}
    assert applies.begins(r, law, "148", ACT) is None
    law.own_dates[2], law.whole, law.exceptions = {"2027-01-01"}, set(), set()  # a part from its own day, the rest with the law
    assert applies.begins(r, law, "148", ACT) is None


def test_the_acts_article_called_this_laws_is_not_the_amending_laws():
    law, rs = read(seven("Asmenims, kaip numatyta Darbo kodekso 59 straipsnio 2 dalyje ir šio įstatymo 59 straipsnio 3 dalyje bei 1 straipsnyje, taikoma ankstesnė tvarka."))
    assert [x for x in sorted(ACT) if "5 str. 7 d." in on(x, law, rs)] == ["59"]


def test_people_with_a_right_from_before_a_day_are_not_an_expired_task():
    law, rs = read(seven("Asmenims, turintiems pagal Darbo kodekso 59 straipsnį iki 2026 m. sausio 1 d. paskirtas išmokas, jos mokamos iki nustatyto termino pabaigos."))
    assert "5 str. 7 d." in on("59", law, rs)


def test_a_rewritten_acts_list_goes_on_without_its_name():
    text = """1 straipsnis. Lietuvos Respublikos pašto įstatymo Nr. VIII-1141 nauja redakcija
Pakeisti Lietuvos Respublikos pašto įstatymą Nr. VIII-1141 ir jį išdėstyti taip:
„LIETUVOS RESPUBLIKOS PAŠTO ĮSTATYMAS“
2 straipsnis. Įstatymo įsigaliojimas ir įgyvendinimas
1. Šis įstatymas įsigalioja 2026 m. liepos 15 d.
2. Šio įstatymo 1 straipsnyje išdėstyto Pašto įstatymo 6 straipsnio 1 dalis, 8 straipsnis, 12 straipsnio 1 dalis ir 14–16 straipsniai teikėjams taikomi nuo 2027 m. sausio 1 d.
"""
    title = "Lietuvos Respublikos pašto įstatymo Nr. VIII-1141 pakeitimo įstatymas"
    law = currency.parse_amending("XV-3", text, "2026-07-15", title)
    labels = {str(n) for n in range(1, 20)}
    r = applies.rules(text, law, title, "2026-12-27")[0]
    assert applies.places(r, law, labels) == {"6", "8", "12", "14", "15", "16"} and applies.begins(r, law, "8", labels) == "2026-07-15"


def test_the_api_says_what_the_rules_are():
    from ltlaw import api
    x = {"label": "148", "pretty": "148", "title": "", "url": "u", "status": {"state": "current"}, "application_rules": [{"law": "XV-1", "text": "t"}]}
    assert api._article(x)["application_rules"]["rules"] == [{"law": "XV-1", "text": "t"}]
    assert "application_rules" not in api._article({**x, "application_rules": None})
