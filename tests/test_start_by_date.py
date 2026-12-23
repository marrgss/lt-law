"""What we know ahead though nobody tells us on the day: an act's own start before the register's open data reach it, wordings
an order sets for a later day, a point added inside a rewritten chapter."""
import datetime as dt

import pytest

from ltlaw import source
from ltlaw.api import _article
from ltlaw.currency import apply_register_state, assess, parse_amending_resolution
from ltlaw.parse import parse
from test_change_scope import A1_397, PAYMENT, orders, rules
from test_new_articles import CODE, DAY, ON, law, laws, version

READ, REACH = "2026-12-22", "2026-12-17"
# NTRgĮ's last article, word for word but for its other paragraphs
CODE_ENDS = "2 straipsnis. Įstatymo įsigaliojimas, įgyvendinimas ir taikymas\n1. Šis įstatymas, išskyrus šio straipsnio 2 dalį, įsigalioja " \
    "2027 m. sausio 1 d.\n2. Vyriausybė iki 2026 m. gruodžio 31 d. priima šio įstatymo įgyvendinamuosius teisės aktus.\n" \
    "3. Įsigaliojus šiam įstatymui, kituose teisės aktuose vartojamas pavadinimas reiškia šį registrą.\n"
NEW_CODE = version("2026-06-01", None, "1 straipsnis. Pirmas\nPirmo tekstas.\n", CODE_ENDS)
ROW = {"galioj_busena": "neįsigaliojęs", "isigalioja": ON}


def on_day(day: str, monkeypatch, text: str = NEW_CODE, read: str = READ, reach: str | None = REACH, row: dict = ROW, x=None,
           sa: dict = CODE):
    monkeypatch.setattr(source, "last_checked", lambda doc: f"{read}T00:10:46+02:00")
    monkeypatch.setattr(source, "register_watermark", lambda: reach)
    st = assess(parse(text), sa, x or laws(), day)
    apply_register_state(st, row, day, {**sa, "dokumento_id": "X"})
    return st


def states(st) -> set[str]:
    return {s.state for s in st.articles.values()}


@pytest.mark.parametrize("day,read,reach", [
    (ON, READ, REACH), (ON, ON, REACH), (ON, ON, ON), ("2027-01-05", "2027-01-05", "2026-12-31"), ("2027-01-15", "2027-01-15", REACH)])
def test_an_act_starts_on_its_day_though_the_register_does_not_say_so_yet(monkeypatch, day, read, reach):
    st = on_day(day, monkeypatch, read=read, reach=reach)
    assert states(st) == {"current"}
    assert st.notices == [f"Šis teisės aktas įsigaliojo {ON}; Teisės aktų registro atviri duomenys kol kas siekia {reach}"]
    assert st.started == {"from": ON, "register_last_checked": read, "register_newest_publication": reach, "note": st.notices[0]}


def test_before_its_day_it_is_still_to_come(monkeypatch):
    before = on_day(DAY, monkeypatch)
    assert states(before) == {"pending"} and before.started is None


@pytest.mark.parametrize("day,reach", [("2027-01-16", REACH), ("2027-01-06", "2027-01-02"), (ON, None)])
def test_after_two_weeks_or_once_the_open_data_reach_past_its_day_the_register_counts(monkeypatch, day, reach):
    st = on_day(day, monkeypatch, read=day, reach=reach)
    assert states(st) == {"unknown"} and st.started is None
    assert st.notices == ["Teisės aktų registre šio akto būsena: „neįsigaliojęs“"]


@pytest.mark.parametrize("old,new", [
    ("2027 m. sausio 1 d.\n2.", "2027 m. sausio 1 d., jeigu įsigalioja Europos Sąjungos reglamentas.\n2."),
    ("2027 m. sausio 1 d.\n2.", "2027 m. vasario 1 d.\n2."),  # not the day the register gives
    ("išskyrus šio straipsnio 2 dalį", "išskyrus šio įstatymo 1 straipsnį"),
    ("3. Įsigaliojus", "3. Šio įstatymo 1 straipsnis įsigalioja 2027 m. liepos 1 d.\n4. Įsigaliojus"),
    ("1. Šis įstatymas, išskyrus šio straipsnio 2 dalį, įsigalioja 2027 m. sausio 1 d.", "1. Nustatoma pereinamoji tvarka.")])
def test_a_start_not_plainly_stated_stays_unclear(monkeypatch, old, new):
    assert old in NEW_CODE
    assert states(on_day(ON, monkeypatch, NEW_CODE.replace(old, new))) == {"unknown"}


def test_a_law_that_may_move_the_start_keeps_the_doubt(monkeypatch):
    moved = laws(law("2 straipsnio pakeitimo", "2 straipsnio pakeitimas\nPakeisti 2 straipsnio 1 dalį ir ją išdėstyti taip:\n"
                     "„1. Šis įstatymas įsigalioja 2027 m. liepos 1 d.“", published="2026-12-10", on=ON))
    assert on_day(ON, monkeypatch, x=moved).articles["1"].state == "unknown"
    other = laws(law("1 straipsnio pakeitimo", "1 straipsnio pakeitimas\nPakeisti 1 straipsnį.", published="2026-12-10", on=ON))
    st = on_day(ON, monkeypatch, x=other)
    assert (st.articles["1"].state, st.articles["2"].state) == ("outdated", "current")


def test_rules_start_with_the_order_approving_them(monkeypatch):  # STR 2.02.12, D1-129/2026
    text = "LIETUVOS RESPUBLIKOS APLINKOS MINISTRAS\nĮSAKYMAS\nDĖL STATYBOS TECHNINIO REGLAMENTO PATVIRTINIMO\n2026 m. liepos 8 d. Nr. D1-129\nVilnius\n" \
        "1. T v i r t i n u Statybos techninį reglamentą (pridedama).\n3. N u s t a t a u, kad:\n3.1. šis įsakymas įsigalioja 2027 m. sausio 1 d.\n" \
        "Aplinkos ministras    Vardas Pavardė\nPATVIRTINTA\nLietuvos Respublikos aplinkos ministro\n2026 m. liepos 8 d. įsakymu Nr. D1-129\n" \
        "STATYBOS TECHNINIS REGLAMENTAS\nI SKYRIUS\nBENDROSIOS NUOSTATOS\n1. Reglamentas taikomas statiniams.\n2. Sąvokos.\n3. Reikalavimai.\n"
    sa = {"genitive": "statybos techninio reglamento", "number": "D1-129", "adopted": "2026-07-08", "abbr": "STR", "unit": "punktas", "kind": "Įsakymas"}
    assert states(on_day(ON, monkeypatch, text, sa=sa)) == {"current"}


def test_a_start_the_register_moves_is_kept(tmp_path, monkeypatch):
    row = {"tekstas_lt": "Tekstas", "galioj_busena": "neįsigaliojęs", "isigalioja": ON, "negalioja": None}
    monkeypatch.setattr(source, "fetch_dokumentas", lambda doc: dict(row))
    source.snapshot("X", tmp_path, "2026-12-01")
    row["isigalioja"] = "2027-07-01"
    assert source.snapshot("X", tmp_path, "2026-12-20").stem == "2026-12-20"


def test_programs_get_the_same_fact():
    fact = {"from": ON, "register_last_checked": READ, "register_newest_publication": REACH, "note": "…"}
    x = {"label": "1", "pretty": "1", "title": "", "url": "u", "status": {"state": "current", "label": "Galioja šiandien", "day": ON}}
    assert "in_force_by_date" not in _article(x)["status"]
    assert _article({**x, "status": {**x["status"], "in_force_by_date": fact}})["status"]["in_force_by_date"] == fact


# --- wordings set for a later day -------------------------------------------------------------------------------------
V_700 = """1. Pakeičiu Receptų rašymo taisykles, patvirtintas įsakymu Nr. 112, ir jas išdėstau nauja redakcija (pridedama).
2. N u s t a t a u, kad:
2.1. šis įsakymas įsigalioja 2025 m. lapkričio 8 d.;
2.3. 2026 m. gegužės 4 d. įsigalioja tokia šio įsakymo 1.1 papunkčiu nauja redakcija išdėstytų Taisyklių:
2.3.1. 51 punkto redakcija:
„51. Farmacijos specialistas, išdavęs vaistinius preparatus pagal popierinį receptą, įrašo žymą „Išdavimas“.“
2.3.2. 6 priedo 3 punkto redakcija:
„3. Vaistiniai preparatai.“
2.5. 2029 m. kovo 30 d. įsigalioja tokia šio įsakymo 1.1 papunkčiu nauja redakcija išdėstytų Taisyklių:
2.5.1. 10.3.2 papunkčio redakcija:
„10.3.2. vaistinius preparatus;“
2.6. 2027 m. lapkričio 3 d. įsigalioja tokia šio įsakymo 1.1 papunkčiu nauja redakcija išdėstytų Taisyklių 51 punkto redakcija:
„51. Farmacijos specialistas:
51.4. turi parengti dokumentą;
2.61. 2028 m. lapkričio 8 d. įsigalioja tokia šio įsakymo 1.1 papunkčiu nauja redakcija išdėstytų Taisyklių 51 punkto redakcija:
„51. Farmacijos specialistas:
51.4. turi parengti kitą dokumentą.“
"""


def test_each_wording_set_for_a_later_day_has_its_own_day():  # (V-700/2025, two of its quotes never closed)
    x = parse_amending_resolution("V-700/2025-07-29", V_700, "2025-11-08", "2025-07-29")
    assert x.staged == {"51": {"2026-05-04", "2027-11-03", "2028-11-08"}, "10": {"2029-03-30"}}


@pytest.mark.parametrize("clause,points", [
    ("2. N u s t a t a u, kad 2027 m. sausio 1 d. įsigalioja tokia šiuo įsakymu nauja redakcija išdėstyto Tvarkos aprašo 8.7.1 papunkčio redakcija:", {"8"}),
    ("2.2. 2028 m. sausio 1 d. įsigalioja tokia šiuo įsakymu nauja redakcija išdėstytos Lietuvos higienos normos HN 33:2026 „Triukšmas“ 9 punkto redakcija:", {"9"}),
    ("2.2. 2026 m. sausio 1 d. įsigalioja tokia šiuo įsakymu nauja redakcija išdėstyto Tvarkos aprašo 4 punkto antrosios pastraipos redakcija:", {"4"}),
    ("2.5. 2029 m. sausio 1 d. įsigalioja tokia šiuo įsakymu nauja redakcija išdėstyto Socialinės globos normų aprašo 1 priedo 13 punkto redakcija:", set()),
    ("2.5. 2026 m. liepos 1 d. įsigalioja tokia šiuo įsakymu patvirtinto Tvarkos aprašo 1 priedo lentelės 4.2 papunkčio redakcija:", set()),
    ("4. 2024 m. sausio 1 d. įsigalioja tokia šio įsakymo 3 punkto redakcija:", set())])
def test_whose_point_a_later_wording_replaces(clause, points):
    x = parse_amending_resolution("V-1/2025-07-29", f"1. Pakeičiu Tvarkos aprašą ir jį išdėstau nauja redakcija (pridedama).\n{clause}\n„9. Tekstas.“\n",
                                  "2025-11-08", "2025-07-29")
    assert set(x.staged) == points


def staged_rules():
    text = f"""1. Pakeičiu Mokėjimo už socialines paslaugas tvarkos aprašą, patvirtintą {A1_397.format('u')}, ir jį išdėstau nauja redakcija (pridedama).
2. N u s t a t a u, kad:
2.1. šis įsakymas įsigalioja 2026 m. sausio 1 d.;
2.2. 2027 m. sausio 1 d. įsigalioja tokia šio įsakymo 1 punktu nauja redakcija išdėstyto Aprašo 2 punkto redakcija:
„2. Naujas tekstas.“
"""
    return orders(("A1-1/2025-12-01", f"Dėl {A1_397.format('o')} pakeitimo", text, "2025-12-01", "2026-01-01"))


def test_a_later_wording_is_announced_and_then_warns():
    x = staged_rules()
    before, after = (assess(parse(rules()), PAYMENT, x, d).articles for d in (DAY, ON))
    assert {l for l, s in before.items() if s.future_change == (ON, "A1-1/2025-12-01", True)} == {"2"}
    assert {l for l, s in after.items() if s.state == "outdated"} == {"2"}
    assert {s.state for l, s in after.items() if l != "2"} == {"current"}


def test_a_later_wording_the_text_already_prints_needs_no_warning():  # TRĮRSEPA 6.2, V-550/2025
    text = rules().replace("2. Antras.\n", f"2. Antras.\nTAR pastaba. 2 punkto redakcija nuo {ON}:\nNaujas tekstas.\n")
    for day in (DAY, ON):
        s = assess(parse(text), PAYMENT, staged_rules(), day).articles["2"]
        assert s.state == "current" and s.future_change is None and s.note


# --- a point added inside a chapter set out anew ----------------------------------------------------------------------
def rewritten(wording: str):
    text = f"""1. Pakeičiu Mokėjimo už socialines paslaugas tvarkos aprašą, patvirtintą {A1_397.format('u')}, ir II skyrių išdėstau taip:
„II SKYRIUS
PAGALBOS PINIGŲ DYDŽIO NUSTATYMAS
{wording}“
2. Nustatau, kad :
2.1. Šis įsakymas įsigalioja 2027 m. sausio 1 d.
"""
    return orders(("A1-698/2026-11-23", f"Dėl {A1_397.format('o')} pakeitimo", text, "2026-11-23", ON))


def chapter_two() -> list[str]:
    return [a.label for a in parse(rules()).main.articles if a.path and a.path[0].num == "II"]


def test_a_point_added_inside_a_rewritten_chapter_is_announced():  # MSPA 36¹, A1-698/2026
    held = chapter_two()
    x = rewritten("\n".join([f"{held[0]}. Tekstas.", f"{held[0]}1. Savivaldybių taryboms rekomenduojama."] + [f"{n}. Tekstas." for n in held[1:]]))
    before, after = (assess(parse(rules()), PAYMENT, x, d) for d in (DAY, ON))
    new = f"{held[0]}-1"
    assert before.coming == [{"label": new, "law": "A1-698/2026-11-23", "from": ON}]
    assert after.added == [{"label": new, "law": "A1-698/2026-11-23", "from": ON}]
    assert after.notices == [f"A1-698/2026-11-23 (galioja nuo {ON}) papildo {held[0]}¹ punktu, kurio šiame tekste dar nėra"]


def test_a_renumbered_chapter_names_no_new_point():
    held = chapter_two()
    x = rewritten("\n".join(f"{n}. Tekstas." for n in [held[0], "71", *held[1:]]))
    assert assess(parse(rules()), PAYMENT, x, DAY).coming == []
