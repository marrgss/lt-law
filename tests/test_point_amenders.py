"""update_point_amenders: never-searched acts first, then weekly, within a time budget (2026-10-28: 45 minutes)."""
import datetime as dt
import json

from ltlaw import source


def test_rotation(tmp_path, monkeypatch):
    monkeypatch.setattr(source, "STATE", tmp_path)
    acts = [("86", "2001-01-25"), ("1-22", "2012-02-03"), ("O3-75", "2009-05-28")]
    monkeypatch.setattr(source, "POINT_ACTS", acts)
    today = dt.date.today()
    (tmp_path / "point_amenders_checked.json").write_text(json.dumps({
        "86/2001-01-25": today.isoformat(),                                   # checked today: not due
        "1-22/2012-02-03": (today - dt.timedelta(days=8)).isoformat()}))      # a week ago: due, after the new one
    asked = []
    monkeypatch.setattr(source, "query", lambda model, q, **kw: asked.append(q) or [])
    assert source.update_point_amenders() == 0
    # by the last digits: VERT's "O3-75" is cited as O3E-75 too (B84), and titles misprint the letters and the dash (B120)
    assert len(asked) == 2 and 'contains("75")' in asked[0] and 'contains("22")' in asked[1] and "&rusis=" not in asked[0]
    assert 'contains("gegužės")' in asked[0] and 'contains("2009")' in asked[0]  # no spaces: titles have \xa0
    seen = json.loads((tmp_path / "point_amenders_checked.json").read_text())
    assert seen["O3-75/2009-05-28"] == seen["1-22/2012-02-03"] == today.isoformat()
    asked.clear()
    source.update_point_amenders(budget_s=-1)  # over budget at once: nothing asked
    assert asked == []


def test_a_title_with_non_breaking_spaces_is_kept(monkeypatch):
    # NPKR's amenders cite "2010 m. gruodžio 22\xa0d. įsakymo Nr. 1-348/D1-1014/3-742": missed by the exact-phrase search
    monkeypatch.setattr(source, "POINT_ACTS", [("1-348/D1-1014/3-742", "2010-12-22")])
    monkeypatch.setattr(source, "POINT_KIND", {("1-348/D1-1014/3-742", "2010-12-22"): "Įsakymas"})
    r = {"rusis": "Įsakymas", "atv_dok_nr": "1-251/D1-275/3-412",
         "pavadinimas": "Dėl … ministro 2010 m. gruodžio 22\xa0d. įsakymo Nr. 1-348/D1-1014/3-742 „Dėl …“ pakeitimo"}
    assert source.keep_meta(r)
    assert not source.keep_meta(dict(r, pavadinimas=r["pavadinimas"].replace("22\xa0d.", "23 d.")))


def test_awaiting_consolidation(tmp_path, monkeypatch):
    """A law in force for a few days whose act's stored text starts before it: fetched first. Not when the text
    already starts on or after it, nor for a law naming another act."""
    monkeypatch.setattr(source, "STATE", tmp_path / "state")
    monkeypatch.setattr(source, "POINT_ACTS", [])
    (tmp_path / "state").mkdir()
    rows = [{"atv_dok_nr": "XV-1", "isigalioja": "2026-10-20", "pavadinimas": "… įstatymo Nr. XI-242 2 straipsnio pakeitimo įstatymas"},
            {"atv_dok_nr": "XV-2", "isigalioja": "2026-10-20", "pavadinimas": "… įstatymo Nr. XI-2420 pakeitimo įstatymas"}]
    (tmp_path / "state" / "laws.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    root = tmp_path / "dok"
    monkeypatch.setattr(source, "snapshots", lambda d: sorted((root / d).glob("*.json")))
    for d, start in (("OLD", "2026-05-01"), ("NEW", "2026-10-20")):
        (root / d).mkdir(parents=True)
        (root / d / "2026-10-25.json").write_text(json.dumps({"row": {"tekstas_lt": f"Suvestinė redakcija nuo {start}\n…"}}))
    monkeypatch.setattr(source, "latest_snapshot", lambda d: json.loads(sorted((root / d).glob("*.json"))[-1].read_text()))
    scope = [{"dokumento_id": "OLD", "number": "XI-242"}, {"dokumento_id": "NEW", "number": "XI-242"},
             {"dokumento_id": "OLD", "number": "XI-24"}]
    assert source.awaiting_consolidation(scope[:1], "2026-10-28") == {"OLD"}
    assert source.awaiting_consolidation(scope[1:2], "2026-10-28") == set()
    assert source.awaiting_consolidation(scope[2:], "2026-10-28") == set()  # "Nr. XI-242" is not "Nr. XI-24"


def test_chapters_named_by_their_new_numbers_after_a_renumbering():  # D1-188/2026 for RŽNTKŽŠA
    from ltlaw.currency import parse_amending_resolution
    law = parse_amending_resolution("D1-188/2026-10-19", """1. P a k e i č i u aprašą:
1.1. Pakeičiu VI skyrių ir jį išdėstau taip: „tekstas“.
1.2. Buvusius III‒X skyrius laikau atitinkamai IV‒XI skyriais.
1.3. Pakeičiu IV skyriaus antrąjį skirsnį ir jį išdėstau taip: „tekstas“.
1.4. Pakeičiu XI skyrių ir jį išdėstau taip: „tekstas“.
1.5. Pakeičiu II skyrių ir jį išdėstau taip: „tekstas“.
""", "2026-10-20")
    assert sorted(x for v in law.chapters.values() for x in v) == sorted(["VI", "III/2", "X", "II"])



def test_misprinted_citations_are_recognised():  # B120: as the register's titles print them
    names = source.names_points_act
    for title, number, adopted in (
            ("Dėl … ministro 2004 m. gegužės 27 d. įsakymo Nr. V- 396 „Dėl …“ pakeitimo", "V-396", "2004-05-27"),
            ("Dėl … ministro 2014 m. gruodžio 16 d. įsakymo Nr. d1-1038 „Dėl …“ pakeitimo", "D1-1038", "2014-12-16"),
            ("Dėl … ministro 2018 m. balandžio 18 d. įsakymo Nr.V-429 „Dėl …“ pakeitimo", "V-429", "2018-04-18"),
            ("Dėl … ministro 2023 m. liepos 25 d. įsakymo Nr. 3D – 483 „Dėl …“ pakeitimo", "3D-483", "2023-07-25"),
            ("Dėl … ministro 2023 m. liepos 25 d. įsakymo Nr. 3D–483 „Dėl …“ pakeitimo", "3D-483", "2023-07-25"),
            ("Dėl … ministro 2023 m. rugsėjo 18 d. įsakymoNr. V-1218 „Dėl …“ pakeitimo", "V-1218", "2023-09-18"),
            ("Dėl … ministro 2000 m gruodžio 29 d. įsakymo Nr. 382 „Dėl …“ pakeitimo", "382", "2000-12-29"),
            ("Dėl … ministro 2016 m. gruodžio 12d. įsakymo Nr. D1-880 „Dėl …“ pakeitimo", "D1-880", "2016-12-12"),
            ("Dėl … ministro įsakymo 2007 m. kovo 30 d. Nr. V-228 „Dėl …“ pakeitimo", "V-228", "2007-03-30"),
            ("Dėl … ministro 2025 m. liepos 31 d. Lietuvos Respublikos susisiekimo ministro įsakymo Nr. 3-273 „Dėl …“ pakeitimo", "3-273", "2025-07-31"),
            ("Dėl … 2018 m. liepos 27 d. įsakymo Nr. 1T-72(1.12.E) „Dėl …“ pakeitimo", "1T-72(1.12.E)", "2018-07-27")):
        assert names(title, number, adopted, "Įsakymas"), title
    two = "Dėl … ministro 2010 m. kovo 1 d. įsakymo Nr. V-5 „Dėl … nutarimo Nr. 994 nuostatų“ pakeitimo"
    assert names(two, "V-5", "2010-03-01", "Įsakymas") and not names(two, "994", "2010-03-01", "Nutarimas")  # that number has no date of its own
    # an agency's order about ours, amended: the text of ours stays as it is (PVTTRA, KĮPNIPVT)
    for a, b in ("„“", '""'):
        t = f"Dėl … direktoriaus 2015 m. balandžio 1 d. įsakymo Nr. AV-83 {a}Dėl Rekomendacijų … aprašo, patvirtinto … ministro 2014 m. gruodžio 16 d. įsakymu Nr. D1-1038, 2 priede … patvirtinimo{b} pakeitimo"
        assert names(t, "AV-83", "2015-04-01", "Įsakymas") and not names(t, "D1-1038", "2014-12-16", "Įsakymas")
    for t in ("Dėl … tvarkos, patvirtintos 1999 m. gruodžio 20 d. aplinkos ministro įsakymu Nr. 408, pakeitimo",
              "Dėl … 2001 m. kovo 1 d. įsakymo Nr. 5 „Dėl … patvirtinimo“ ir 1999 m. gruodžio 20 d. įsakymu Nr. 408 patvirtintos tvarkos pakeitimo"):
        assert names(t, "408", "1999-12-20", "Įsakymas"), t
    assert not names("Dėl 2010 m. kovo 1 d. įsakymo Nr. V-51 „…“ pakeitimo", "V-5", "2010-03-01", "Įsakymas")
    assert not names("Dėl Vyriausybės 2010 m. kovo 1 d. nutarimo Nr. 5 „…“ pakeitimo", "5", "2010-03-01", "Įsakymas")


def test_the_title_index_keeps_misprinted_numbers():  # D-113's index leaves out only what _names_act refuses (B120)
    from ltlaw.currency import laws_naming, _names_act
    act = {"genitive": "medicinos praktikos licencijavimo taisyklių", "number": "V-396", "adopted": "2004-05-27", "kind": "Įsakymas", "name": "x"}
    rows = {f"V-{i}/2017-01-18": {"rusis": "Įsakymas", "atv_dok_nr": f"V-{i}", "priimtas": "2017-01-18",
                                  "pavadinimas": f"Dėl sveikatos apsaugos ministro 2004 m. gegužės 27 d. įsakymo {n} „Dėl kito“ pakeitimo"}
            for i, n in enumerate(("Nr. V-396", "Nr. V- 396", "Nr.V-396", "Nr. v–396", "Nr. V-39"))}
    assert [nr for nr, _ in laws_naming(rows, act)] == [nr for nr, d in rows.items() if _names_act(d, act)] == [f"V-{i}/2017-01-18" for i in range(4)]


def test_an_order_that_only_carries_ours_out_is_not_its_amendment():  # B126
    names = source.names_points_act
    v962 = ("DĖL ŠVIETIMO, MOKSLO IR SPORTO MINISTRO 2023 M. GRUODŽIO 7 D. ĮSAKYMO NR. v-1547 „DĖL LIETUVOS RESPUBLIKOS VYRIAUSYBĖS 2017 M. "
            "KOVO 1 D. NUTARIMO NR. 149 „DĖL MOKSLO IR STUDIJŲ ĮSTATYMO ĮGYVENDINIMO“ 2.7 PAPUNKČIO ĮGYVENDINIMO“ PAKEITIMO")
    assert names(v962, "V-1547", "2023-12-07", "Įsakymas") and not names(v962, "149", "2017-03-01", "Nutarimas")
    v269 = 'Dėl … ministro 2010 m. kovo 30 d. įsakymo Nr. V-239 „Dėl … Vyriausybės 2005 m. rugsėjo 13 d. nutarimo Nr. 994 nuostatų įgyvendinimo" pakeitimo'
    assert not names(v269, "994", "2005-09-13", "Nutarimas")
    # an amendment of an amendment does concern ours, and a resolution whose own name says "įgyvendinimo" is amended by its name
    r594 = "Dėl … 2026 m. liepos 29 d. nutarimo Nr. 566 „Dėl … 2018 m. liepos 11 d. nutarimo Nr. 679 „Dėl … aprašo patvirtinimo“ pakeitimo“ pakeitimo"
    assert names(r594, "679", "2018-07-11", "Nutarimas")
    r593 = "Dėl … 2020 m. rugsėjo 30 d. nutarimo Nr. 1064 „Dėl … 2017 m. birželio 21 d. nutarimo Nr. 496 „Dėl … darbo kodekso įgyvendinimo“ pakeitimo“ pakeitimo"
    assert names(r593, "496", "2017-06-21", "Nutarimas")
    assert names("Dėl … 2017 m. birželio 21 d. nutarimo Nr. 496 „Dėl … darbo kodekso įgyvendinimo“ pakeitimo", "496", "2017-06-21", "Nutarimas")


def test_only_a_law_changes_a_law():
    """Order I-12 of 2026 amends the Prosecutor General's order No. I-67 of 2019; law No. I-67 is the Constitutional Court's (B131)."""
    from ltlaw.currency import _names_act
    rows = {"I-12/2026-01-21": {"rusis": "Įsakymas", "pavadinimas": "Dėl Lietuvos Respublikos generalinio prokuroro 2019 m. vasario 14 d. įsakymo Nr. I-67 "
                                                                     "„Dėl Dokumentų kopijų parengimo išlaidų“ pakeitimo"},
            "XIII-2328": {"rusis": "Įstatymas", "pavadinimas": "Lietuvos Respublikos Konstitucinio Teismo įstatymo Nr. I-67 7 straipsnio pakeitimo įstatymas"}}
    law = {"genitive": "konstitucinio teismo įstatymo", "number": "I-67"}
    order = {"genitive": "dokumentų kopijų parengimo išlaidų aprašo", "number": "I-67", "adopted": "2019-02-14", "kind": "Įsakymas"}
    assert [nr for nr, d in rows.items() if _names_act(d, law)] == ["XIII-2328"]
    assert [nr for nr, d in rows.items() if _names_act(d, order)] == ["I-12/2026-01-21"]
