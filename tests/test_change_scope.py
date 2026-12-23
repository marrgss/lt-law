"""What an amending act changes, and when: a doubt about one of its sentences must not reach provisions it leaves alone,
and no provision it does change may lose its warning."""
import json

import pytest

from ltlaw import source
from ltlaw.currency import ActStatus, Status, apply_register_state, assess, parse_amending, parse_amending_resolution
from ltlaw.parse import parse
from test_new_articles import CODE, DAY, ON, laws, note, version

TITLE = "Lietuvos Respublikos bandomojo kodekso Nr. XII-1 pakeitimo įstatymas"
PAST = "2026-10-01"  # the consolidation held: every stage before it is in the text


# XV-444 of 2025 (ATĮ), its entry article word for word but for fewer articles
WASTE = """1 straipsnis. 1 straipsnio pakeitimas
Pakeisti 1 straipsnio 1 dalį.
2 straipsnis. 347 straipsnio pakeitimas
1. Pakeisti 347 straipsnio 1 dalies 2 punktą.
3. Pakeisti 347 straipsnio 3 dalį.
3 straipsnis. 3435 straipsnio pakeitimas
Pakeisti 3435 straipsnį.
4 straipsnis. Įstatymo įsigaliojimas, įgyvendinimas ir taikymas
1. Šio įstatymo 3 straipsnis įsigalioja 2025 m. gruodžio 31 d.
8. Šio įstatymo 2 straipsnio 3 ir 4 dalys įsigalioja 2027 m. sausio 1 d.
23. Šio įstatymo 3 straipsnis taikomas kompensuojant išlaidas nuo pirmųjų metų, kuriais įsigaliojo Atliekų tvarkymo įstatymo 3432 straipsnio 1 dalies nuostatos.
24. Pirmasis 3 kalendorinių metų laikotarpis, kuriam aplinkos ministras nustato tabako gaminių su filtrais ir (ar) filtrų, parduodamų naudoti kartu su tabako gaminiais, referencinius skaičius, prasideda nuo metų, kuriais įsigalioja Atliekų tvarkymo įstatymo 3432 straipsnio 1 dalies nuostatos.
25. Šio įstatymo 3 straipsnis taikomas kompensuojant išlaidas nuo pirmųjų metų, kuriais įsigalioja Atliekų tvarkymo įstatymo 3435 straipsnio 1 dalies nuostatos.
Skelbiu šį Lietuvos Respublikos Seimo priimtą įstatymą.
"""


def waste(text: str = WASTE):
    return "XV-9", TITLE, text, "2025-10-06", "2025-10-07"


def held(*changed: str) -> str:
    """Articles 1–34 and the superscripted ones, the law noted under those it changes."""
    mark = note("Straipsnio dalies pakeitimai", when="2025-09-25")
    every = [str(n) for n in range(1, 35)] + [a for a in changed if int(a) > 34]
    return version(PAST, "2026-12-31", *(f"{a} straipsnis. Antraštė\nTekstas.\n{mark if a in changed else ''}" for a in every))


def test_a_period_counted_from_a_start_year_dates_nothing():
    """ATĮ: 41 articles were to turn "outdated" on 2027-01-01, of which XV-444 changes 5 that day."""
    x = laws(waste())
    w = x.get("XV-9")
    assert not w.unresolved and not w.conditional and w.dates_for("34-35") == {"2025-12-31"} and w.dates_for("1") == {"2025-10-07"}
    text = held("1", "347", "3435")
    before, on = (assess(parse(text), CODE, x, day).articles for day in (DAY, ON))
    assert [l for l, s in on.items() if s.state != "current"] == ["34-7"] and on["34-7"].state == "outdated"
    assert before["34-7"].future_change == (ON, "XV-9", True) and before["1"].future_change is None


@pytest.mark.parametrize("old,new", [
    ("prasideda nuo metų, kuriais įsigalioja", "įsigalioja tais metais, kuriais įsigalioja"),  # it does say when something starts
    ("prasideda nuo metų, kuriais įsigalioja", "prasideda 2028 m. sausio 1 d., nuo metų, kuriais įsigalioja"),
    ("prasideda nuo metų, kuriais įsigalioja", "prasideda nuo dienos, kurią įsigalioja")])
def test_other_sentences_we_cannot_place_leave_every_date_possible(old, new):
    assert old in WASTE
    w = laws(waste(WASTE.replace(old, new))).get("XV-9")
    assert w.unresolved and ON in w.dates_for("1")


# XV-1066 of 2026 (NTKadĮ), its entry article word for word; the source's heading has two spaces before "Nr."
CADASTRE = """1 straipsnis. 2 straipsnio pakeitimas
Papildyti 2 straipsnį nauja 21 dalimi.
5 straipsnis. Lietuvos Respublikos bandomojo kodekso  Nr. XII-1 nauja redakcija
Pakeisti Lietuvos Respublikos bandomąjį kodeksą Nr. XII-1 ir jį išdėstyti taip:
„1 straipsnis. Paskirtis
Šis įstatymas nustato matavimus.“
6 straipsnis. Įstatymo įsigaliojimas, įgyvendinimas ir taikymas
1. Šis įstatymas, išskyrus šio straipsnio 3, 4 ir 8 dalis ir šio įstatymo 5 straipsnį, įsigalioja 2026 m. rugpjūčio 1 d.
2. Šio straipsnio 8 dalis ir šio įstatymo 5 straipsnis įsigalioja 2027 m. sausio 1 d.
8. Kituose teisės aktuose pateiktos nuorodos į Lietuvos Respublikos nekilnojamojo turto kadastro įstatymą reiškia nuorodas į Lietuvos Respublikos nekilnojamųjų daiktų kadastrinių matavimų įstatymą.
"""


def test_a_closing_part_named_beside_an_article_dates_the_article():
    w = laws(("XV-9", TITLE, CADASTRE, "2026-07-03", "2026-08-01")).get("XV-9")
    assert not w.unresolved and (w.dates_for("2"), w.rewrite_date()) == ({"2026-08-01"}, ON)
    other = CADASTRE.replace("Šio straipsnio 8 dalis ir šio įstatymo 5 straipsnis", "Bandomojo kodekso 8 ir 9 straipsniai")
    assert laws(("XV-9", TITLE, other, "2026-07-03", "2026-08-01")).get("XV-9").unresolved  # not its own articles: any date


RULES = {"genitive": "turto arešto aktų registro nuostatų", "number": "314", "adopted": "2002-03-05", "abbr": "TN", "unit": "punktas"}
REG = "2002 m. kovo 5 d. nutarim{} Nr. 314 „Dėl Turto arešto aktų registro nuostatų patvirtinimo“"
# No. 901 of 2026 (TAARN), word for word
END_OF_ACT = f"""Lietuvos Respublikos Vyriausybė nutaria:
1. Pripažinti netekusiu galios Lietuvos Respublikos Vyriausybės {REG.format('ą')} su visais pakeitimais ir papildymais.
2. Nustatyti, kad šis nutarimas įsigalioja 2027 m. sausio 1 d.

Ministras Pirmininkas
"""


def order(text: str, nr: str = "901/2026-11-25"):
    return nr, f"Dėl Lietuvos Respublikos Vyriausybės {REG.format('o')} pripažinimo netekusiu galios", text, nr[-10:], ON


def points(*nums: str) -> str:
    return "Suvestinė redakcija nuo 2024-05-03\nPATVIRTINTA\nLietuvos Respublikos Vyriausybės\n2002 m. kovo 5 d. nutarimu Nr. 314\n" \
        "TURTO AREŠTO AKTŲ REGISTRO NUOSTATAI\n" + "".join(f"{n}. Punkto tekstas.\n" for n in nums)


def test_an_act_ended_as_a_whole_by_a_later_resolution_is_repealed_not_unclear():
    """TAARN's 85 points, MAPVRN's 52 and PRPIT's 13 were to turn "Neaišku" on the day the act ends."""
    act = parse(points("1", "2", "3"))
    before, on = (assess(act, RULES, laws(order(END_OF_ACT)), day) for day in (DAY, ON))
    assert before.expires == on.expires == ON and not on.act_level_flags
    assert {s.state for s in before.articles.values()} == {"current"} and {s.state for s in on.articles.values()} == {"repealed"}
    assert on.notices == [f"Šis teisės aktas neteko galios {ON}: jį pripažino netekusiu galios nutarimas 901/2026-11-25"]


@pytest.mark.parametrize("old,new", [
    ("nutarimą Nr. 314", "nutarimą Nr. 315"),  # another resolution
    ("2002 m. kovo 5 d.", "2003 m. kovo 5 d."),  # numbers repeat every year
    ("nutarimą Nr. 314 „Dėl Turto arešto aktų registro nuostatų patvirtinimo“ su visais pakeitimais ir papildymais",
     "nutarimo Nr. 314 „Dėl Turto arešto aktų registro nuostatų patvirtinimo“ 2 punktą"),  # a part of it
    ("sausio 1 d.", "sausio 1 d., jeigu iki tos dienos pradeda veikti nauja informacinė sistema")])
def test_a_repeal_that_is_not_surely_of_the_whole_act_keeps_the_doubt(old, new):
    assert old in END_OF_ACT
    st = assess(parse(points("1", "2", "3")), RULES, laws(order(END_OF_ACT.replace(old, new))), ON)
    assert st.expires is None and st.articles["2"].state in ("unknown", "outdated")


def test_a_repeal_whose_own_resolution_was_amended_later_keeps_the_doubt():
    moved = ("950/2026-12-20", f"Dėl Lietuvos Respublikos Vyriausybės 2026 m. lapkričio 25 d. nutarimo Nr. 901 „Dėl {REG.format('o')} "
             "pripažinimo netekusiu galios“ pakeitimo", "1. Pakeisti 2 punktą ir jį išdėstyti taip: „2. Nustatyti, kad šis nutarimas "
             "įsigalioja 2028 m. sausio 1 d.“", "2026-12-20", "2026-12-21")
    x = laws(order(END_OF_ACT), moved)
    for nr in list(x._cache):
        x._resolution_of_resolution(x._cache[nr], x.meta[nr]["pavadinimas"])
    assert assess(parse(points("1", "2", "3")), RULES, x, ON).expires is None


CHAPTERS = """I SKYRIUS
BENDROSIOS NUOSTATOS
1. Pirmas.
2. Antras.
II SKYRIUS
PAGALBOS PINIGAI
3. Trečias.
4. Ketvirtas.
III SKYRIUS
BAIGIAMOSIOS NUOSTATOS
5. Penktas.
"""
PAYMENT = {"genitive": "mokėjimo už socialines paslaugas tvarkos aprašo", "number": "A1-397", "adopted": "2024-06-11", "abbr": "MA",
           "unit": "punktas", "kind": "Įsakymas"}
A1_397 = "2024 m. birželio 11 d. įsakym{} Nr. A1-397 „Dėl Mokėjimo už socialines paslaugas tvarkos aprašo patvirtinimo“"
# A1-698 of 2026 (MSPA), word for word but for the chapter's number and wording
ONE_CHAPTER = f"""1. Pakeičiu Mokėjimo už socialines paslaugas tvarkos aprašą, patvirtintą Lietuvos Respublikos socialinės apsaugos ir darbo ministro {A1_397.format('u')}, ir II skyrių išdėstau taip:
„II SKYRIUS
PAGALBOS PINIGŲ DYDŽIO NUSTATYMAS IR JŲ MOKĖJIMAS
3. Pagalbos pinigai mokami Socialinių paslaugų įstatymo 11 straipsnio 1 dalyje nustatytais atvejais ir sąlygomis.
41. Savivaldybių taryboms rekomenduojama nustatyti teisę į pagalbos pinigus.“
2. Nustatau, kad :
2.1. Šis įsakymas įsigalioja 2027 m. sausio 1 d.
2.3. Iki 2026 m. gruodžio 31 d. pateikti prašymai skirti pagalbos pinigus nagrinėjami nuo 2027 m. sausio 1 d. galiojančio teisinio reguliavimo nustatyta tvarka.
"""


def rules(*notes: str, body: str = CHAPTERS, start: str = "2026-01-01") -> str:
    return f"Suvestinė redakcija nuo {start}\nPATVIRTINTA\nLietuvos Respublikos socialinės apsaugos ir darbo ministro\n" \
        f"2024 m. birželio 11 d. įsakymu Nr. A1-397\nMOKĖJIMO UŽ SOCIALINES PASLAUGAS TVARKOS APRAŠAS\n{body}"


def amending(text: str, nr: str = "A1-698/2026-11-23", on: str = ON):
    return nr, f"Dėl Lietuvos Respublikos socialinės apsaugos ir darbo ministro {A1_397.format('o')} pakeitimo", text, nr[-10:], on


def orders(*items):
    x = laws(*items)
    for d in x.meta.values():
        d["rusis"] = "Įsakymas"
    return x


def test_an_order_setting_out_one_chapter_leaves_the_others_current():
    """MSPA: all 67 points were to turn "Neaišku" on 2027-01-01; A1-698 sets out chapter VII, 5 points, anew."""
    x, act = orders(amending(ONE_CHAPTER)), parse(rules())
    before, on = (assess(act, PAYMENT, x, day) for day in (DAY, ON))
    assert {l: s.state for l, s in on.articles.items()} == {"1": "current", "2": "current", "3": "outdated", "4": "outdated", "5": "current"}
    assert {l: s.future_change for l, s in before.articles.items() if s.future_change} == dict.fromkeys("34", (ON, "A1-698/2026-11-23", True))


@pytest.mark.parametrize("old,new", [
    ("ir II skyrių", "ir VI skyrių"),  # no such chapter in the text held
    ("ir II skyrių išdėstau", "ir jo dalį dėl pagalbos pinigų išdėstau"),
    ("2. Nustatau", "2. Pakeičiu aprašo dalį dėl mokėjimo tvarkos ir ją išdėstau taip: „Mokama kas mėnesį.“\n3. Nustatau")])
def test_an_order_not_wholly_read_leaves_the_whole_act_unclear(old, new):
    assert old in ONE_CHAPTER
    st = assess(parse(rules()), PAYMENT, orders(amending(ONE_CHAPTER.replace(old, new))), ON)
    assert st.act_level_flags and st.articles["5"].state == st.articles["1"].state == "unknown"


# D1-188 of 2026 (RŽNTKŽŠA), its instructions word for word but for the numbers of points and chapters and shorter wordings:
# the new chapter III opens its quote twice and closes it once, "2.10. .Pakeičiu" has a stray dot
STAGED_ORDER = f"""1. P a k e i č i u Mokėjimo už socialines paslaugas tvarkos aprašą, patvirtintą {A1_397.format('u')}:
1.1. Pakeičiu I skyrių ir jį išdėstau taip:
„I SKYRIUS
1. Pirmas nuo spalio. 2. Antras.“
1.2. Pakeičiu I skyrių ir jį išdėstau taip:
„I SKYRIUS
1. Pirmas nuo sausio. 2. Antras.“
1.3. Pakeičiu II skyriaus pavadinimą ir jį išdėstau taip:
„II SKYRIUS
RIBŲ PRIORITETAI“.
1.4. Papildau nauju III skyriumi ir jį išdėstau taip:
„III SKYRIUS
ŽEMĖS SKLYPO RIBŲ ŽYMĖJIMAS
„5. Ribos sutapdinamos, jeigu nesutapimai neviršija nurodytų Aprašo 1 punkte arba apskaičiuotų pagal Aprašo 4 punkte nurodytą formulę.
6. Ribos nežymimos.“
1.5. Buvusį III skyrių laikau atitinkamai IV skyriumi.
1.6. Pakeičiu 3 punktą ir jį išdėstau taip:
„3. Trečias.“
1.7. Pakeičiu 7 punktą ir jį išdėstau taip:
„7. Septintas.“
1.8. .Pakeičiu 8 punktą ir jį išdėstau taip:
„8. Aštuntas.“
2. N u s t a t a u, kad šio įsakymo 1.2, 1.3, 1.6 ir 1.8 papunkčiai įsigalioja 2027 m. sausio 1 d.
"""
STAGED_KEY = "D1-188/2026-10-19"


def staged_text(start: str = "2026-10-20") -> str:
    by = f"Nr. D1-188, 2026-10-19, paskelbta TAR 2026-10-19, i. k. 2026-16475\n"
    chapter = "Skyriaus pakeitimai:\n" + by
    return rules(start=start, body=f"I SKYRIUS\nBENDROSIOS NUOSTATOS\n1. Pirmas.\n2. Antras.\n{chapter}II SKYRIUS\nRIBŲ NESUTAPIMAI\n"
                 f"3. Trečias.\n4. Ketvirtas.\n{chapter}III SKYRIUS\nRIBŲ ŽYMĖJIMAS\n5. Penktas.\n6. Šeštas.\nPapildyta skyriumi:\n{by}"
                 f"IV SKYRIUS\nBAIGIAMOSIOS NUOSTATOS\n7. Septintas.\nPunkto pakeitimai:\n{by}8. Aštuntas.\n9. Devintas.\n{chapter}")


def test_a_quote_never_closed_does_not_swallow_the_next_instructions():
    w = parse_amending_resolution(STAGED_KEY, STAGED_ORDER, "2026-10-20", "2026-10-19")
    assert sorted(t for ts in w.targets.values() for t in ts) == ["3", "7", "8"]  # not points 1 and 4, which the new chapter cites
    assert [w.dates_for(p) for p in "378"] == [{ON}, {"2026-10-20"}, {ON}]
    assert not w.unread and not w.unresolved


def test_an_order_in_stages_dates_each_point_by_its_own_item_or_chapter():
    """RŽNTKŽŠA: 70 points were to turn "outdated" on 2027-01-01; the order changes 38, and three of those (1, 3 and 86)
    were to stay "Galioja"."""
    x, act = orders(amending(STAGED_ORDER, STAGED_KEY, "2026-10-20")), parse(staged_text())
    before, on = (assess(act, PAYMENT, x, day).articles for day in (DAY, ON))
    ended_text = parse(staged_text("2026-10-20 iki 2026-10-31"))  # another order took effect since (D1-217, 2026-12-09)
    for st in (before, assess(ended_text, PAYMENT, x, DAY).articles):
        assert {s.state for s in st.values()} == {"current"}
        assert [l for l, s in st.items() if s.future_change == (ON, STAGED_KEY, True)] == ["1", "2", "3", "8"]
    assert {l: s.state for l, s in on.items() if s.state != "current"} == dict.fromkeys(("1", "2", "3", "8"), "outdated")


def test_an_order_in_stages_with_an_item_we_cannot_read_keeps_the_doubt():
    odd = STAGED_ORDER.replace("1.7. Pakeičiu 7 punktą", "1.7. Pakeičiu formulės paaiškinimą").replace("1.2, 1.3,", "1.2, 1.3, 1.7,")
    x = orders(amending(odd, STAGED_KEY, "2026-10-20"))
    assert x.get(STAGED_KEY).unread == ["1.7"]
    assert assess(parse(staged_text()), PAYMENT, x, ON).articles["4"].state == "outdated"


# 1-273/1V-543 of 2023 and 3D-522/D1-157 of 2025, two ministers' orders ("Pakeičiame", not "Pakeičiu"), word for word but
# for the act they name
JOINT_CHAPTER = f"""1. P a k e i č i a m e Lietuvos Respublikos socialinės apsaugos ir darbo ministro {A1_397.format('ą')}:
1.1. Pakeičiame preambulę ir ją išdėstome taip:
„Vadovaudamiesi Lietuvos Respublikos akcizų įstatymo 44 straipsnio 2 dalimi:“.
1.2. Pakeičiame II skyrių ir jį išdėstome taip:
„II SKYRIUS
3. Trečias.“
1.3. Pripažįstame netekusiu galios III skyrių.
"""
JOINT_REWRITE = f"P a k e i č i a m e Mokėjimo už socialines paslaugas tvarkos aprašą, patvirtintą {A1_397.format('u')}, ir jį išdėstome nauja redakcija (pridedama)."


def test_a_joint_orders_plural_verbs_are_read():
    chapter = parse_amending_resolution("1-273/1V-543/2023-08-22", JOINT_CHAPTER, ON, "2023-08-22")
    assert sorted(c for cs in chapter.chapters.values() for c in cs) == ["II", "III"] and not chapter.unread
    assert parse_amending_resolution("3D-522/D1-157/2025-10-22", JOINT_REWRITE, ON, "2025-10-22").rewrite_own is not None


# A1-726 of 2026, word for word: it rewords the entry item of A1-698 and nothing else
ENTRY_REWORDED = ("A1-726/2026-12-02", f"Dėl Lietuvos Respublikos socialinės apsaugos ir darbo ministro 2026 m. lapkričio 23 d. įsakymo Nr. A1-698 „Dėl "
                  f"Lietuvos Respublikos socialinės apsaugos ir darbo ministro {A1_397.format('o')} pakeitimo“ pakeitimo",
                  f"""Pakeičiu Lietuvos Respublikos socialinės apsaugos ir darbo ministro 2026 m. lapkričio 23 d. įsakymą Nr. A1-698 „Dėl Lietuvos Respublikos socialinės apsaugos ir darbo ministro {A1_397.format('o')} pakeitimo“ ir 2.1 papunktį išdėstau taip:
„2.1. Šis įsakymas, išskyrus 2.2 papunktį, įsigalioja 2027 m. sausio 1 d.“
""", "2026-12-02", "2026-12-03")


def amended(later):
    x = orders(amending(ONE_CHAPTER), later)
    x._resolution_of_resolution(x.get(later[0]), later[1])
    return assess(parse(rules()), PAYMENT, x, DAY)


def test_an_order_rewording_only_another_orders_entry_item_changes_no_point():
    """MSPA's points 1 and 2 said "Gali būti pasenęs" since 2026-12-03: "Nr. A1-698" and "2.1 papunktį" were read as points."""
    st = amended(ENTRY_REWORDED)
    assert {s.state for s in st.articles.values()} == {"current"} and not st.act_level_flags
    assert [l for l, s in st.articles.items() if s.future_change] == ["3", "4"]


@pytest.mark.parametrize("old,new", [
    ("2027 m. sausio 1 d.“", "2027 m. birželio 1 d.“"),  # a date our copy of A1-698 does not have
    ("2.1 papunktį išdėstau taip:\n„2.1. Šis įsakymas, išskyrus 2.2 papunktį, įsigalioja 2027 m. sausio 1 d.“",  # content (3D-636 of 2025)
     "juo išdėstyto aprašo 2 punktą išdėstau taip:\n„2. Pagalbos pinigai mokami kas mėnesį.“")])
def test_an_order_changing_more_than_an_entry_item_keeps_its_warning(old, new):
    nr, title, text, *dates = ENTRY_REWORDED
    assert old in text
    assert amended((nr, title, text.replace(old, new), *dates)).articles["2"].state == "outdated"


# --- acts that end as a whole -------------------------------------------------------------------------------------------
# the first lines of STR 2.03.02:2005 as published, and of a resolution
ENDING = """Įsakymas netenka galios 2027-01-01:
Lietuvos Respublikos aplinkos ministerija, Įsakymas
Nr. D1-129, 2026-07-08, paskelbta TAR 2026-07-08, i. k. 2026-11645
Dėl statybos techninio reglamento STR 2.02.12:2026 „Pastatai“ patvirtinimo
"""


def test_a_consolidation_that_says_when_its_order_ends_is_repealed_from_that_day():
    """19 acts say it in their first lines ("Įsakymas netenka galios D:"); only "Įstatymas …" was read. On 2027-01-01 the
    STRs, four registers and KPŽPDRIT (707 provisions) were to stay "Galioja" while the register is not answering."""
    act = parse(ENDING + rules())
    assert act.expires == ON and act.version_from == "2026-01-01" and [a.label for a in act.main.articles] == list("12345")
    assert act.header_notes == [" ".join(ENDING.split("\n")).strip()]  # the act page names the order
    before, on = (assess(act, PAYMENT, orders(), day) for day in (DAY, ON))
    assert before.expires == ON and {s.state for s in before.articles.values()} == {"current"}
    assert {s.state for s in on.articles.values()} == {"repealed"} and on.articles["1"].applies_from == ON
    assert parse(rules()).expires is None and parse(rules()).header_notes == []


def test_the_scopes_own_end_date_goes_before_the_headers():
    """VTPPMMT's header says 2010-05-23, the repealing order's item takes effect 2012-12-22 (the scope's `repealed`)."""
    sa = {**PAYMENT, "repealed": {"from": "2028-01-01", "by": "įsakymo Nr. D1-416 5.3 papunktį"}}
    st = assess(parse(ENDING + rules()), sa, orders(), ON)
    assert st.expires is None and st.articles["1"].state == "current"


@pytest.mark.parametrize("copies,gone,state", [
    ({"2026-11-04": ON}, ON, "repealed"),                # STR 2.02.11: no consolidation, the end known ahead from the register
    ({"2026-11-28": ON, ON: ON}, ON, "repealed"),        # read again on the day (00:10), another text, still "galioja"
    ({ON: ON}, ON, "repealed"),
    ({"2026-10-18": "2026-06-25"}, "2026-06-25", "current"),  # NTRĮ: the repealing law's adoption, written after it
    ({"2026-06-01": None, "2026-10-18": "2026-06-25"}, "2026-06-25", "current"),
    ({}, ON, "current")])
def test_an_end_the_register_gave_ahead_has_come_though_it_still_says_in_force(tmp_path, monkeypatch, copies, gone, state):
    for d, end in copies.items():
        (tmp_path / f"{d}.json").write_text(json.dumps({"row": {"galioj_busena": "galioja", "negalioja": end}}))
    monkeypatch.setattr(source, "snapshots", lambda doc: sorted(tmp_path.glob("*.json")))
    st = ActStatus(ON, "current", articles={"1": Status("current", [])})
    apply_register_state(st, {"galioj_busena": "galioja", "negalioja": gone}, ON, {"dokumento_id": "X"})
    assert st.articles["1"].state == state


def test_an_end_the_register_adds_later_is_kept(tmp_path, monkeypatch):
    row = {"tekstas_lt": "Tekstas", "galioj_busena": "galioja", "negalioja": None}
    monkeypatch.setattr(source, "fetch_dokumentas", lambda doc: dict(row))
    source.snapshot("X", tmp_path, "2026-10-01")
    row["negalioja"] = ON
    assert source.snapshot("X", tmp_path, "2026-10-02").stem == "2026-10-02"
    assert source.snapshot("X", tmp_path, "2026-10-03").stem == "2026-10-02"  # unchanged


def ended(text: str, sa: dict = PAYMENT, nr: str = "A1-719/2026-11-27", on: str = ON):
    x = orders((nr, f"Dėl Lietuvos Respublikos socialinės apsaugos ir darbo ministro {A1_397.format('o')} pripažinimo netekusiu galios", text, nr[-10:], on))
    return assess(parse(rules()), sa, x, DAY)


A1_719 = f"""1.  P r i p a ž į s t u netekusiu galios Lietuvos Respublikos socialinės apsaugos ir darbo ministro {A1_397.format('ą')} su visais pakeitimais ir papildymais.
2.  N u s t a t a u, kad šis įsakymas įsigalioja 2027 m. sausio 1 d.
Socialinės apsaugos ir darbo ministrė                      Inga Ruginienė
"""


@pytest.mark.parametrize("text", [
    A1_719,  # (PRPIT)
    # 1-292 (VNTPŠAVM) and 4-469 (ŽPT): no items, the signature follows; the verb after a preamble, spaced out
    f"Pripažįstu netekusiu galios Lietuvos Respublikos energetikos ministro {A1_397.format('ą')} su visais pakeitimais ir papildymais.\n\nEnergetikos ministras      Lukas Savickas",
    f"Atsižvelgdamas į 2023 m. gegužės 10 d. Europos Parlamento ir Tarybos reglamentą (ES) 2023/988 dėl bendros gaminių saugos, su visais pakeitimais,\np r i p a ž į s t u netekusiu galios Lietuvos Respublikos ūkio ministro {A1_397.format('ą')} su visais pakeitimais ir papildymais.\nEkonomikos ir inovacijų ministras   Edvinas Grikšas"])
def test_before_its_end_an_act_says_when_and_by_which_order_it_ends(text):
    st = ended(text)
    assert st.expires == ON and {s.state for s in st.articles.values()} == {"current"}
    assert st.notices == [f"Šis teisės aktas netenka galios {ON}: jį pripažįsta netekusiu galios įsakymas A1-719/2026-11-27"]


@pytest.mark.parametrize("old,new", [
    ("įsakymą Nr. A1-397 „Dėl Mokėjimo už socialines paslaugas tvarkos aprašo patvirtinimo“ su visais pakeitimais ir papildymais",
     "įsakymo Nr. A1-397 „Dėl Mokėjimo už socialines paslaugas tvarkos aprašo patvirtinimo“ 1.2 papunktį"),  # a part
    ("Lietuvos Respublikos socialinės apsaugos ir darbo ministro 2024 m. birželio 11 d. įsakymą Nr. A1-397",  # what the order approves
     "Mokėjimo tvarkos aprašą, patvirtintą Lietuvos Respublikos socialinės apsaugos ir darbo ministro 2024 m. birželio 11 d. įsakymu Nr. A1-397"),
    ("„Dėl Mokėjimo už socialines paslaugas tvarkos aprašo", "„Dėl Paramos būstui teikimo tvarkos aprašo"),  # another title
    ("įsakymą Nr.", "nutarimą Nr."),  # another kind of act
    ("2027 m. sausio 1 d.", "2027 m. sausio 1 d., jeigu iki tos dienos įsigalioja Socialinių paslaugų įstatymo pakeitimas")])
def test_a_repeal_that_does_not_plainly_name_this_act_says_nothing(old, new):
    assert old in A1_719
    assert ended(A1_719.replace(old, new)).expires is None
