"""The check of newly added acts (ltlaw.crosscheck, D-114): each kind of fault, and a sound act that must pass."""
import importlib.util
import json
import pathlib
import types

import pytest

from ltlaw import crosscheck as cc
from ltlaw.parse import parse

ROOT = pathlib.Path(__file__).parents[1]
RULES = """Suvestinė redakcija nuo 2024-12-01
Įsakymas paskelbtas: TAR 2020-01-10, i. k. 2020-00300
LIETUVOS RESPUBLIKOS SVEIKATOS APSAUGOS MINISTRAS
ĮSAKYMAS
DĖL TVARKOS APRAŠO PATVIRTINIMO
2020 m. sausio 9 d. Nr. V-10
Vilnius
1. T v i r t i n u Leidimų išdavimo tvarkos aprašą (pridedama).
Ministras Vardenis Pavardenis
PATVIRTINTA
Lietuvos Respublikos sveikatos apsaugos ministro
2020 m. sausio 9 d. įsakymu Nr. V-10
LEIDIMŲ IŠDAVIMO TVARKOS APRAŠAS
I SKYRIUS
BENDROSIOS NUOSTATOS
1. Aprašas nustato leidimų išdavimo tvarką.
2. Leidimą išduoda įstaiga.
3. Apraše vartojamos sąvokos:
3.1. Leidimas – dokumentas.
3.2. Įstaiga – leidimą išduodanti įstaiga.
Punkto pakeitimai:
Nr. V-744, 2021-09-15, paskelbta TAR 2021-09-20, i. k. 2021-19691
II SKYRIUS
IŠDAVIMAS
4. Leidimas išduodamas per dešimt darbo dienų.
5. Leidimas galioja vienus metus.
III SKYRIUS
BAIGIAMOSIOS NUOSTATOS
6. Sprendimas skundžiamas įstatymų nustatyta tvarka.
Pakeitimai:
1.
Lietuvos Respublikos sveikatos apsaugos ministerija, Įsakymas
Nr. V-744, 2021-09-15, paskelbta TAR 2021-09-20, i. k. 2021-19691
"""


def codes(findings, hold=True):
    return [f.code for f in findings if f.hold == hold]


def article(act, label):
    return next(a for a in act.main.articles if a.label == label)


def block(act, kind, text):
    b = act.main.articles[0].blocks[0]
    return type(b)(**{**vars(b), "kind": kind, "text": text})


# --- the reading: the parse of a sound text is damaged the way old parsers damaged it ---

def test_a_sound_act_passes():
    act = parse(RULES)
    assert [a.label for a in act.main.articles] == ["1", "2", "3", "4", "5", "6"] and len(act.main.headings) == 3
    assert cc.reading(RULES, act) == []


def test_nothing_read():
    act = parse(RULES)
    act.main.articles.clear()
    assert codes(cc.reading(RULES, act)) == ["nothing-read"]


@pytest.mark.parametrize("line", ["II SKYRIUS", "II. PAGRINDINĖS SĄVOKOS", "4 skirsnis. Neteko galios nuo 2017-07-01"])
def test_a_heading_inside_a_point(line):
    act = parse(RULES)
    a = article(act, "3")
    a.blocks.append(block(act, "para", line))
    found = [f for f in cc.reading(RULES, act) if f.code == "heading-inside"]
    assert found and found[0].hold and found[0].where == ["3"]


def test_a_text_cut_short_by_a_false_stamp():  # LRKPKA: "patvirtinta Lietuvos Respublikos Seimo 1996 m. …" hid points 14 to 32 (B113)
    text = RULES.replace("\nPakeitimai:\n", "\nPatvirtinta Seimo nutarimu, kaip numatyta apraše.\n7. Septintas punktas eina toliau.\n8. Aštuntas punktas.\nPakeitimai:\n")
    found = {f.code: f for f in cc.reading(text, parse(text))}
    assert found["cut-short"].hold and "point 7" in found["cut-short"].why
    other = RULES.replace("\nPakeitimai:\n", "\nPATVIRTINTA\nministro 2020 m. sausio 9 d. įsakymu Nr. V-10\nKITOS TAISYKLĖS\n1. Pirmas punktas.\n2. Antras punktas.\nPakeitimai:\n")
    found = {f.code: f for f in cc.reading(other, parse(other))}
    assert "cut-short" not in found and not found["other-document"].hold and "KITOS TAISYKLĖS" in found["other-document"].why


def test_an_article_inside_the_one_before():  # BK 257(1), CPK 393, ABĮ 26¹ (B110): no page of their own until 2026-12-30
    law = """Suvestinė redakcija nuo 2026-01-01
LIETUVOS RESPUBLIKOS
BANDYMO
ĮSTATYMAS
2001 m. sausio 5 d. Nr. IX-1
Vilnius
1 straipsnis. Dalykas
Tekstas.
2 straipsnis. Kita
Tekstas.
"""
    for line, held in (("2(1) straipsnis. Trečia", True), ("3 straipsnis Trečia", True), ("2¹ straipsnis. Trečia", True), ("2 straipsnis, taip pat 3 straipsnis taikomi", False),
                       ("„10 straipsnis. Cituojama“", False), ("21 straipsnis netenka galios 2024-05-01.", False)):
        act = parse(law)
        article(act, "2").blocks.append(block(act, "para", line))
        assert ("article-inside" in codes(cc._inside(act))) == held, line


def test_a_roman_item_in_small_letters_is_no_heading():
    act = parse(RULES)
    article(act, "3").blocks.append(block(act, "para", "II. grupės neįgalumas"))
    assert "heading-inside" not in codes(cc.reading(RULES, act))


def test_a_point_on_no_page():
    act = parse(RULES)
    act.main.articles.remove(article(act, "5"))
    assert {"lost-text", "numbering"} & set(codes(cc.reading(RULES, act)))


def test_a_chapter_missing_from_the_contents():
    act = parse(RULES)
    act.main.headings.pop(1)
    assert "heading-unread" in codes(cc.reading(RULES, act))


def test_a_superscript_point_read_into_the_one_before():
    text = RULES.replace("5. Leidimas galioja", "4¹. Leidimas gali būti pratęstas.\n5. Leidimas galioja")
    act = parse(text)
    extra = [a for a in act.main.articles if a.label == "4-1"]
    for a in extra:
        act.main.articles.remove(a)
    article(act, "4").blocks.append(block(act, "para", "4¹. Leidimas gali būti pratęstas."))
    assert "point-inside" in codes(cc.reading(text, act))


def test_the_orders_own_points_read_as_the_rules():
    act = parse(RULES)
    act.main.articles[:] = act.main.articles[:1]
    act.main.articles[0].blocks[:] = [block(act, "part", "1. T v i r t i n u Leidimų išdavimo tvarkos aprašą (pridedama).")]
    assert "order-read" in codes(cc.reading(RULES, act))


def test_an_ended_wording_beside_the_new_one_but_not_a_coming_one():
    for day, held in (("2023-05-02", True), ("2027-01-01", False)):
        act = parse(RULES)
        article(act, "3").blocks.append(block(act, "para", f"Punkto redakcija nuo {day}."))
        assert ("wordings-mixed" in codes(cc.reading(RULES, act))) is held


def test_roman():
    assert [cc.roman(x) for x in ("IV", "xix", "XL", "A")] == [4, 19, 40, None]


# --- the labels ---

def status(act, **states):
    st = {a.label: types.SimpleNamespace(state="current") for a in act.main.articles}
    for label, s in states.items():
        st[label.lstrip("p")].state = s
    return types.SimpleNamespace(articles=st, unexplained=[], missing=[], added=[], coming=[], expires=None)


def labelled(act, st, row=None, versions=(), official=None, orders=(), recovered=frozenset(), day="2026-12-22", text=RULES, named=frozenset()):
    return cc.labels(text, act, st, row or {}, list(versions), official, list(orders), set(recovered), day, named)


def test_every_amendment_known_passes():
    act = parse(RULES)
    assert labelled(act, status(act), {"pakeista": "2021-09-15"}) == []


def test_an_amending_act_we_do_not_know():
    act = parse(RULES)
    row = {"pakeista": "2021-09-15,2025-10-09"}
    assert codes(labelled(act, status(act), row)) == ["amender-unknown"]
    assert labelled(act, status(act), row, named={"2025-10-09"}) == []  # known by its title: the labels looked through it
    assert labelled(act, status(act), row, day="2025-10-08") == []


def test_a_repealed_point_called_current():
    text = RULES.replace("5. Leidimas galioja vienus metus.", "5. Neteko galios nuo 2023-01-01\nPunkto naikinimas:\nNr. V-744, 2021-09-15, paskelbta TAR 2021-09-20, i. k. 2021-19691")
    act = parse(text)
    found = labelled(act, status(act), text=text)
    assert codes(found) == ["repealed-current"] and found[0].where == ["5"]
    assert labelled(act, status(act, p5="repealed"), text=text) == []


@pytest.mark.parametrize("title,gone", [
    ("Neteko galios nuo 2002-10-23.", True), ("Neteko galios nuo 2000 m. spalio 1 d.", True), ("Neteko galios", True),
    ("Neteko galios nuo 2027-01-01", False), ("Neteko galios nuo 2027 m. sausio 1 d.", False), ("Leidimo galiojimas", False)])
def test_a_repealed_title_with_stray_lines_under_it(title, gone):
    act = parse(RULES)
    a = article(act, "5")
    a.title = title
    a.blocks[:] = [block(act, "para", "Straipsnio pakeitimai:"), block(act, "para", "Nr. VIII-1799, 00.07.04, Žin., 2000, Nr.61-1810")]
    assert ("repealed-current" in codes(labelled(act, status(act)))) is gone


def test_a_later_consolidation_and_no_label_that_says_so():
    act, versions = parse(RULES), [{"galioja_nuo": "2024-12-01"}, {"galioja_nuo": "2026-05-01"}]
    assert codes(labelled(act, status(act), versions=versions)) == ["later-version"]
    assert labelled(act, status(act, p4="outdated"), versions=versions) == []


def test_the_consolidation_of_the_day_differs():
    act = parse(RULES)
    official = parse(RULES.replace("nuo 2024-12-01", "nuo 2026-05-01").replace("dešimt darbo", "penkias darbo"))
    found = labelled(act, status(act), official=official)
    assert codes(found) == ["official-differs"] and found[0].where == ["4"]
    assert labelled(act, status(act, p4="outdated"), official=official) == []


ORDER = "ĮSAKYMAS\n2026 m. gegužės 5 d. Nr. V-99\n1. Pakeičiu Aprašą ir 4 punktą išdėstau taip:\n„4. Leidimas išduodamas per penkias darbo dienas.“\n"


def test_an_order_read_a_second_time():
    act, order = parse(RULES), cc.Order("V-99", ["2026-06-01"], ORDER)
    assert codes(labelled(act, status(act), orders=[order])) == ["order-unread"]
    assert labelled(act, status(act, p4="outdated"), orders=[order]) == []
    assert labelled(act, status(act), orders=[order], day="2026-05-31") == []  # not yet in force
    assert labelled(act, status(act), orders=[cc.Order("V-99", ["2026-06-01"], None)]) == []  # no text: weak evidence, not a hold


def test_an_order_in_stages_holds_only_when_no_label_moved():
    act = parse(RULES)
    text = ORDER + "2. Pakeičiu 5 punktą ir jį išdėstau taip:\n„5. Leidimas galioja dvejus metus.“\n"
    order = cc.Order("V-99", ["2026-06-01", "2027-06-01"], text)
    assert codes(labelled(act, status(act), orders=[order])) == ["order-unread"]
    assert labelled(act, status(act, p4="outdated"), orders=[order]) == []


def test_a_later_stage_of_an_order_the_text_lists():
    act = parse(RULES)
    order = cc.Order("V-744", ["2021-10-01", "2026-06-01"], ORDER, listed=True)
    assert codes(labelled(act, status(act), orders=[order])) == ["stage-unread"]
    assert labelled(act, status(act, p4="outdated"), orders=[order]) == []


def test_an_order_that_adds_a_point():
    act = parse(RULES)
    order = cc.Order("V-99", ["2026-06-01"], "ĮSAKYMAS\n1. Papildau Aprašą 4¹ punktu:\n„4¹. Leidimas gali būti pratęstas.“\n")
    assert codes(labelled(act, status(act), orders=[order])) == ["added-missing"]
    assert labelled(act, status(act), orders=[order], recovered={"4-1"}) == []


def test_a_whole_document_set_out_anew():
    act = parse(RULES)
    text = "ĮSAKYMAS\n1. Pakeičiu Leidimų išdavimo tvarkos aprašą ir jį išdėstau nauja redakcija (pridedama).\n"
    assert codes(labelled(act, status(act), orders=[cc.Order("V-99", ["2026-06-01"], text)])) == ["order-anew"]
    assert cc.sets_out_anew("1 straipsnis. Pagalbinio apvaisinimo įstatymo Nr. XII-2608 nauja redakcija\n")
    assert not cc.sets_out_anew("1. Pakeičiu 4 punktą ir jį išdėstau nauja redakcija:\n")


def test_a_text_that_applies_only_later():
    text = RULES.replace("nuo 2024-12-01", "nuo 2031-01-01")
    act = parse(text)
    assert codes(labelled(act, status(act), text=text)) == ["future-text"]
    assert labelled(act, status(act, p1="unknown", p2="unknown"), text=text) == []


def test_a_document_that_does_not_start_at_point_1():
    act = parse(RULES)
    del act.main.articles[0]
    assert "start" in codes(cc.reading(RULES, act))
    # "1 Aprašas nustato …", "1.Aprašas …": the first point without its dot or space, when point 2 is the next one (B116)
    for slip in ("1 Aprašas", "1.Aprašas"):
        t = RULES.replace("1. Aprašas", slip).replace("tvarka.\nPakeitimai", "tvarka.\n7. Ginčus sprendžia teismas.\n8. Įstaiga saugo dokumentus.\nPakeitimai")
        assert [a.label for a in parse(t).main.articles] == [str(n) for n in range(1, 9)] and codes(cc.reading(t, parse(t))) == []
    gap = parse(t.replace("1.Aprašas", "1 Aprašas").replace("2. Leidimą", "3. Leidimą"))
    assert gap.main.articles[0].label == "3"  # no proof that it is point 1: held, not guessed


def test_a_remark_that_ends_in_priedas_is_no_annex():
    t = RULES.replace("Pakeitimai:\n1.\n", "Leidimų išdavimo tvarkos aprašo\npriedas\nFORMA\nLeidimo forma.\n______________\nPriedo pakeitimai:\nTAR pastaba. priedas\n"
                      "Nr. V-744, 2021-09-15, paskelbta TAR 2021-09-20, i. k. 2021-19691\nPakeitimai:\n1.\n")
    assert [x.header for x in parse(t).main.annexes] == ["Leidimų išdavimo tvarkos aprašo priedas"]


def test_an_annex_named_in_a_table_cell_is_no_annex():
    head = "Leidimų išdavimo tvarkos aprašo\n{} priedas\n{}\n"
    cell = "Eil. Nr.\nPažeidimas\nPunktas\n1.\nAikštelė neįrengta\n1 priedas\nX\n2.\nAikštelės nėra\n5 p.\n"
    own = "Sutarties\n1 priedas\nAPRAŠYMAS\nStovyklos aprašymas.\n"
    t = RULES.replace("Pakeitimai:\n1.\n", "______________\n" + head.format(1, "FORMA") + "Leidimo forma.\n______________\n" + head.format(2, "PAŽEIDIMAI") + "{}______________\nPakeitimai:\n1.\n")
    assert [x.num for x in parse(t.replace("{}", cell)).main.annexes] == ["1", "2"]
    assert [x.num for x in parse(t.replace("{}", own)).main.annexes] == ["1", "2", "1"]  # an annex's own annex keeps its page


def test_an_act_that_ended_or_ends_within_days():
    assert codes(cc.ended({"negalioja": "2024-08-30"}, "2026-12-30")) == ["ended"]
    assert codes(cc.ended({"negalioja": "2027-01-01"}, "2026-12-30")) == ["ended"]
    assert cc.ended({"negalioja": "2027-06-01"}, "2026-12-30") == cc.ended({"negalioja": None}, "2026-12-30") == []


def test_an_amendment_adopted_after_the_text_was_fetched():
    ours = {"D": {"fetched": "2026-12-15T10:00:00", "row": {"priimtas": "2020-01-09", "atv_dok_nr": "V-10", "pakeista": "2026-12-02"}}}
    title = "Dėl Lietuvos Respublikos sveikatos apsaugos ministro 2020 m. sausio 9 d. įsakymo Nr. V-10{} „Dėl …“ pakeitimo"
    row = lambda day, end="": {"pavadinimas": title.format(end), "priimtas": day, "atv_dok_nr": "V-900"}  # noqa: E731
    assert codes(cc.changed_since(ours, [row("2026-12-14")]).get("D", [])) == ["changed-since"]
    assert cc.changed_since(ours, [row("2026-12-02"), row("2021-03-01"), row("2026-12-16", "5")]) == {}  # listed; long before; No. V-105


# --- a batch ---

def test_the_sample_takes_the_weakest_and_draws_the_rest():
    held = cc.Report("H", [cc.Finding("lost-text", "…")])
    reports = [held] + [cc.Report(f"W{k}", [], ["weak"] * k) for k in (1, 2)] + [cc.Report(f"A{k}", []) for k in range(50)]
    weak, drawn = cc.sample(reports, 30)
    assert weak == ["W2", "W1"] and len(drawn) == 30 == len(set(drawn)) and "H" not in weak + drawn
    assert drawn == cc.sample(reports[::-1], 30)[1]  # the same whatever the batch's order


@pytest.fixture
def tool():
    spec = importlib.util.spec_from_file_location("check_new_acts", ROOT / "bin" / "check_new_acts.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_the_command_reads_only_local_files_and_an_unread_act_is_held(tool, tmp_path, monkeypatch, capsys):
    from ltlaw import source
    for name in ("DOWN", "SUVESTINE_DOWN", "SUVESTINE_RETRY_S"):
        monkeypatch.setattr(source, name, getattr(source, name))
    monkeypatch.setattr(source.urllib.request, "urlopen", lambda *a, **k: pytest.fail("a request was made"))
    monkeypatch.setattr(tool, "Laws", lambda fetch: types.SimpleNamespace(meta={}))
    monkeypatch.setattr(tool, "REGISTER", tmp_path)
    scope, out = tmp_path / "batch.yaml", tmp_path / "check.json"
    scope.write_text("acts:\n- {abbr: X, dokumento_id: TAR.NOSUCHACT}\n- {abbr: EU, dokumento_id: EU.32016R0679}\n")
    monkeypatch.setattr("sys.argv", ["check_new_acts.py", str(scope), "--out", str(out)])
    with pytest.raises(SystemExit) as e:
        tool.main()
    got = json.loads(out.read_text())
    assert e.value.code == 1 and list(got["acts"]) == ["X"]  # an EU act is compared with EUR-Lex when it is fetched
    assert got["acts"]["X"]["findings"][0]["code"] == "not-checked" and got["by_hand"] == []
    assert "HOLD X: not-checked" in capsys.readouterr().out


def test_a_section_title_in_small_letters_is_on_its_page():  # STR 2.05.21, before point 566
    body = "I SKYRIUS\nINKARAI\nPIRMASIS SKIRSNIS BENDROSIOS NUOSTATOS\n1. Pirmas punktas.\nantrasis SKIRSNIS aplinkybės, kurios turi būti įvertintos projektuojant ir statant\n" \
           "2. Antras punktas.\n3. Trečias punktas.\n4. Ketvirtas punktas.\n5. Penktas punktas.\n"
    text = "ĮSAKYMAS\nDĖL TAISYKLIŲ PATVIRTINIMO\n2010 m. sausio 31 d. Nr. D1-1\n1. Tvirtinu taisykles (pridedama).\nPATVIRTINTA\n" \
           "Lietuvos Respublikos aplinkos ministro\n2010 m. sausio 31 d. įsakymu Nr. D1-1\nBANDYMO TAISYKLĖS\n" + body
    act = parse(text)
    assert [h.num for h in act.main.headings if h.kind == "skirsnis"] == ["1", "2"]
    assert "lost-text" not in {f.code for f in cc.reading(text, act)}


def test_an_annex_of_another_document_of_the_order():  # ISAK-517: the first document's annex 2 printed after the third
    stamp = "PATVIRTINTA\nLietuvos Respublikos švietimo ir mokslo\nministro 2004 m. balandžio 7 d.\nįsakymu Nr. ISAK-517\n"
    pts = "".join(f"{n}. Punkto tekstas apie vadovėlius ir jų vertinimą.\n" for n in range(1, 10))
    text = "ĮSAKYMAS\nDĖL REIKALAVIMŲ PATVIRTINIMO\n2004 m. balandžio 7 d. Nr. ISAK-517\nTvirtinu pridedamus dokumentus.\n" + \
           stamp + "REIKALAVIMAI PROFESINIO MOKYMO VADOVĖLIUI\nI. BENDROSIOS NUOSTATOS\n" + pts + \
           stamp + "PROFESINIO MOKYMO VADOVĖLIO VERTINIMO EKSPERTŲ KOMISIJOS NUOSTATAI\nI. BENDROSIOS NUOSTATOS\n" + pts.replace("tekstas", "žodžiai") + \
           "______________\n{}2 priedas\nVADOVĖLIO VERTINIMO ANKETA\nKlausimas ir atsakymas.\n"
    ours = "profesinio mokymo vadovėlio vertinimo ekspertų komisijos nuostatai"
    for header, held in (("Reikalavimų profesinio mokymo\nvadovėliui\n", True), ("Profesinio mokymo vadovėlio vertinimo\nekspertų komisijos nuostatų\n", False)):
        act = parse(text.format(header), ours)
        assert act.main.annexes and act.main.articles[0].label == "1"
        assert ("annex-foreign" in {f.code for f in cc.reading(text.format(header), act)}) is held
