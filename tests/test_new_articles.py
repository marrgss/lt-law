"""Articles that start on a coming day: a new one has no text today to look for, a rewritten or returning one does."""
import pytest

from ltlaw import today
from ltlaw.currency import Laws, assess, parse_amending, parse_amending_resolution
from ltlaw.parse import parse
from ltlaw.render import env

DAY, ON = "2026-12-22", "2027-01-01"
CODE = {"genitive": "bandomojo kodekso", "number": "XII-1", "abbr": "BK"}
RULES = {"genitive": "bandomųjų taisyklių", "number": "7", "abbr": "BT", "unit": "punktas", "adopted": "2015-01-01"}
NOTE = "Nr. {}, {}, paskelbta TAR {}, i. k. 2026-00001"


def note(kind: str, nr: str = "XV-9", when: str = "2026-06-01") -> str:
    return f"{kind}:\n{NOTE.format(nr, when, when)}\n"


def laws(*items) -> Laws:
    """(number, title, text, published, in force)"""
    x = Laws.__new__(Laws)
    x.fetch, x._cache, x.meta = False, {}, {}
    for nr, title, text, published, on in items:
        kind = "Nutarimas" if "/" in nr else "Įstatymas"
        x.meta[nr] = {"atv_dok_nr": nr, "dokumento_id": nr, "pavadinimas": title, "priimtas": published, "paskelbta_tar": published,
                      "isigalioja": on, "rusis": kind}
        x._cache[nr] = parse_amending_resolution(nr, text, on, published) if "/" in nr else parse_amending(nr, text, on, title, published)
    return x


def law(title: str, *articles: str, nr: str = "XV-9", published: str = "2026-06-01", on: str = ON):
    body = "\n".join(f"{i} straipsnis. {a}" for i, a in enumerate(articles, 1))
    y, m, d = on.split("-")
    months = {"01": "sausio", "06": "birželio"}
    return nr, f"Lietuvos Respublikos bandomojo kodekso {title} įstatymas", \
        f"{body}\n{len(articles) + 1} straipsnis. Įstatymo įsigaliojimas\nŠis įstatymas įsigalioja {y} m. {months[m]} {int(d)} d.\n", published, on


OLD = law("1 straipsnio pakeitimo", "1 straipsnio pakeitimas\nPakeisti 1 straipsnį.", nr="XIV-1", published="2021-05-01", on="2021-06-01")
CODE_TEXT = "LIETUVOS RESPUBLIKOS BANDOMASIS KODEKSAS\n{}"


def state(stored: str, current: str | None, all_laws: Laws, scope: dict, monkeypatch, label: str):
    act = parse(stored)
    st = assess(act, scope, all_laws, DAY)
    found = [] if current is None else [("Suvestine", "S1", o := parse(current), assess(o, scope, all_laws, DAY), "2026-10-01")]
    monkeypatch.setattr(today, "candidates_for", lambda *a: found)
    today.mark_new(act, st, {}, "DOC", scope, all_laws, DAY)
    return st.articles[label]


def version(day: str, until: str | None, *articles: str) -> str:
    return f"Suvestinė redakcija nuo {day}{f' iki {until}' if until else ''}\n" + CODE_TEXT.format("".join(articles))


A1 = "1 straipsnis. Pirmas\nPirmo tekstas.\n"
A2 = "2 straipsnis. Antras\nAntro tekstas.\n"
NOW = version("2026-07-01", "2026-12-31", A1, A2)


def test_an_article_added_by_a_law_is_new(monkeypatch):
    x = laws(law("papildymo 1-1 straipsniu", "Kodekso papildymas 11 straipsniu\nPapildyti Kodeksą 11 straipsniu:"))
    stored = version(ON, None, A1, "11 straipsnis. Naujas\nNaujas tekstas.\n", note("Papildyta straipsniu"), A2)
    for current in (NOW, None):  # the note alone is enough
        s = state(stored, current, x, CODE, monkeypatch, "1-1")
        assert (s.state, s.new, s.changes_on) == ("pending", "added", ON)
        assert s.reasons == [f"naujas straipsnis: iki {ON} jo nėra"]
    held = version("2026-07-01", "2026-12-31", A1, "11 straipsnis. Kitas\nSenas tekstas.\n", A2)
    assert state(stored, held, x, CODE, monkeypatch, "1-1").new is None  # today's consolidation has it


CHAPTER = law("1 straipsnio pakeitimo ir kodekso papildymo I-1 skyriumi", "1 straipsnio pakeitimas\nPakeisti 1 straipsnį.",
              "Kodekso papildymas I1 skyriumi\nPapildyti Kodeksą I1 skyriumi:\n„I1 SKYRIUS\nPLATFORMOS\n11 straipsnis. Taikymas\nTekstas.\n"
              "12 straipsnis. Atsakomybė\nTekstas.“")
IN_CHAPTER = ("I SKYRIUS\nBENDROSIOS NUOSTATOS\n", A1, "I1 SKYRIUS\nPLATFORMOS\n", "11 straipsnis. Taikymas\nTekstas.\n",
              "12 straipsnis. Atsakomybė\nTekstas.\n", note("Papildyta skyriumi"), "II SKYRIUS\nKITA\n", A2)


def test_articles_of_an_added_chapter_are_new_though_only_the_chapter_has_the_note(monkeypatch):
    """The Labour Code's chapter VII¹ (XV-1294), articles 110¹–110¹¹."""
    stored = version(ON, None, *IN_CHAPTER)
    act = parse(stored)
    a = next(x for x in act.main.articles if x.label == "1-1")
    assert not a.notes and [n.label for n in a.path[-1].notes] == ["Papildyta skyriumi"]
    current = version("2026-07-01", "2026-12-31", "I SKYRIUS\nBENDROSIOS NUOSTATOS\n", A1, "II SKYRIUS\nKITA\n", A2)
    for label in ("1-1", "1-2"):
        assert state(stored, current, laws(CHAPTER), CODE, monkeypatch, label).new == "added"
    assert state(stored, None, laws(CHAPTER), CODE, monkeypatch, "1-1").new is None  # it may hold articles moved from elsewhere


def test_a_rewritten_article_is_not_new(monkeypatch):
    x = laws(law("1 straipsnio pakeitimo", "1 straipsnio pakeitimas\nPakeisti 1 straipsnį."))
    stored = version(ON, None, A1, note("Straipsnio pakeitimai"), A2)
    for current in (NOW, None):
        s = state(stored, current, x, CODE, monkeypatch, "1")
        assert (s.state, s.new) == ("pending", None) and s.reasons == [f"keičiama nuo {ON}"]


def test_an_article_put_back_after_a_repeal_is_not_new(monkeypatch):
    x = laws(OLD, law("papildymo 1-1 straipsniu", "Kodekso papildymas 11 straipsniu\nPapildyti Kodeksą 11 straipsniu:"))
    again = "11 straipsnis. Grįžęs\nTekstas.\n"
    gone = version("2026-07-01", "2026-12-31", A1, "11 straipsnis. Neteko galios nuo 2021-06-01\n", A2)
    assert state(version(ON, None, A1, again, note("Papildyta straipsniu"), A2), gone, x, CODE, monkeypatch, "1-1").new is None
    older = version(ON, None, A1, again, note("Straipsnio naikinimas", "XIV-1", "2021-05-01"), note("Papildyta straipsniu"), A2)
    assert state(older, None, x, CODE, monkeypatch, "1-1").new is None  # an older note tells of it


def test_a_renumbered_article_is_not_new(monkeypatch):
    x = laws(law("papildymo 1-1 straipsniu", "Kodekso papildymas 11 straipsniu\nPapildyti Kodeksą 11 straipsniu:"))
    stored = version(ON, None, A1, "11 straipsnis. Buvęs kitas\nTekstas.\n", note("Straipsnio numeracijos pakeitimas"), note("Papildyta straipsniu"), A2)
    assert state(stored, NOW, x, CODE, monkeypatch, "1-1").new is None


def test_a_number_that_only_the_acts_new_wording_has(monkeypatch):
    """Its words may stand under another number today (GKĮ 35 is today's 32): no such number, not a new article."""
    x = laws(law("pakeitimo", "Lietuvos Respublikos bandomojo kodekso Nr. XII-1 nauja redakcija\nPakeisti ir jį išdėstyti taip:"))
    stored = f"Suvestinė redakcija nuo {ON}\nLIETUVOS RESPUBLIKOS BANDOMASIS KODEKSAS\nNauja įstatymo redakcija nuo {ON}:\n{NOTE.format('XV-9', '2026-06-01', '2026-06-01')}\n" \
        + A1 + A2 + "3 straipsnis. Trečias\nTrečio tekstas.\n"
    s = state(stored, NOW, x, CODE, monkeypatch, "3")
    assert s.new == "number" and "3 straipsnio nėra" in s.reasons[0]
    assert state(stored, NOW, x, CODE, monkeypatch, "2").new is None
    assert state(stored, None, x, CODE, monkeypatch, "3").new is None  # nothing shows what today's text holds


ORDER = ("9/2026-12-04", "Dėl Lietuvos Respublikos Vyriausybės 2015 m. sausio 1 d. nutarimo Nr. 7 „Dėl bandomųjų taisyklių patvirtinimo“ pakeitimo",
         "1. Pakeisti bandomąsias taisykles, patvirtintas nutarimu Nr. 7:\n1.1. Papildyti 21 punktu:\n„21. Naujas.“\n1.2. Papildyti 4 lentelę 31 punktu:\n„31. Eilutė.“\n"
         "2. Šis nutarimas įsigalioja 2027 m. sausio 1 d.\n", "2026-12-04", ON)
POINTS = "Suvestinė redakcija nuo {}\nPATVIRTINTA\nLietuvos Respublikos Vyriausybės\n2015 m. sausio 1 d. nutarimu Nr. 7\nBANDOMOSIOS TAISYKLĖS\n1. Pirmas.\n2. Antras.\n{}3. Trečias.\n"


def test_an_added_point_is_new_and_says_so_in_its_own_words(monkeypatch):
    stored = POINTS.format(ON, "21. Naujas.\n" + "Papildyta punktu:\nNr. 9, 2026-12-04, paskelbta TAR 2026-12-04, i. k. 2026-00002\n")
    s = state(stored, POINTS.format("2026-07-01 iki 2026-12-31", ""), laws(ORDER), RULES, monkeypatch, "2-1")
    assert s.new == "added" and s.reasons == [f"naujas punktas: iki {ON} jo nėra"]


def test_an_article_a_coming_law_adds_and_the_text_lacks_is_announced():
    """RadSĮ 5¹ (XV-598), VV4Į 2¹ (XV-431, published more than a year before the text): only their acts' pages can tell."""
    title, body = "1 straipsnio pakeitimo ir Kodekso papildymo 1-1 straipsniu", \
        ("1 straipsnio pakeitimas\nPakeisti 1 straipsnį.", "Kodekso papildymas 11 straipsniu\nPapildyti Kodeksą 11 straipsniu:")
    for published in ("2026-06-01", "2025-05-01"):
        st = assess(parse(NOW), CODE, laws(law(title, *body, published=published)), DAY)
        assert st.coming == [{"label": "1-1", "law": "XV-9", "from": ON}] and not st.added
        assert st.notices == [f"Nuo {ON} šis teisės aktas papildomas 1¹ straipsniu (įstatymas Nr. XV-9); jo teksto šioje svetainėje dar nėra"]
    have = version("2026-07-01", None, A1, "11 straipsnis. Naujas\nTekstas.\n", A2)
    assert not assess(parse(have), CODE, laws(law(title, *body)), DAY).coming
    st = assess(parse(NOW), CODE, laws(CHAPTER), DAY)
    assert st.notices == [f"Nuo {ON} šis teisės aktas papildomas 1¹ ir 1² straipsniais (įstatymas Nr. XV-9); jų teksto šioje svetainėje dar nėra"]


def test_a_coming_point_is_announced_but_not_a_row_of_a_table():
    st = assess(parse(POINTS.format("2026-07-01 iki 2026-12-31", "")), RULES, laws(ORDER), DAY)
    assert [n["label"] for n in st.coming] == ["2-1"] and "2¹ punktu (nutarimas 9/2026-12-04)" in st.notices[0]


@pytest.mark.parametrize("unit,new,words", [
    ("straipsnis", "added", f"Tai naujas straipsnis: iki {ON} jo nėra."),
    ("punktas", "added", f"Tai naujas punktas: iki {ON} jo nėra."),
    ("straipsnis", "number", f"Iki {ON} šiame teisės akte 1¹ straipsnio nėra."),
    ("punktas", "number", f"Iki {ON} šiame teisės akte 1¹ punkto nėra."),
    ("straipsnis", None, "galiojančio teksto atviruose duomenyse nėra")])
def test_the_page_sends_nobody_to_look_for_a_text_that_does_not_exist(unit, new, words):
    from types import SimpleNamespace as N
    from ltlaw.currency import Status
    from ltlaw.render import UNITS
    src = env.loader.get_source(env, "article.html")[0]
    box = env.from_string(src[src.index('{% if status.state == "repealed" %}'):src.index('</div>\n<aside class="ctx"')])
    html = box.render(status=Status("pending", ["x"], changes_on=ON, applies_from=ON, new=new), act=N(u=UNITS[unit], official_site="e-tar.lt", etar_url="u"),
                      art={"pretty": "1¹"}, day=DAY)
    assert words in html and ("galiojančio teksto" in html) == (new is None) and f"nuo {ON}" in html


def older(*articles: str, on: str = ON):
    """A law adopted more than a year before the stored version starts: too old for the label's checks, but ahead."""
    return law("1 straipsnio pakeitimo", *(articles or ("1 straipsnio pakeitimas\nPakeisti 1 straipsnį.",)), published="2025-05-01", on=on)


def test_an_older_law_still_ahead_gives_a_notice_and_nothing_else():
    plain, st = (assess(parse(NOW), CODE, laws(*x), DAY) for x in ((), (older(),)))
    s = st.articles["1"]
    assert (s.state, s.reasons, s.note) == ("current", plain.articles["1"].reasons, plain.articles["1"].note)
    assert (s.future_change, s.changes_on) == ((ON, "XV-9", True), ON)
    assert st.articles["2"] == plain.articles["2"] and st.articles["2"].future_change is None
    assert (st.unexplained, st.act_level_flags, st.missing) == (plain.unexplained, plain.act_level_flags, plain.missing)


def test_the_earliest_of_two_coming_changes_is_shown():
    newer = law("1 straipsnio pakeitimo", "1 straipsnio pakeitimas\nPakeisti 1 straipsnį.", nr="XV-10", on="2027-06-01")
    assert assess(parse(NOW), CODE, laws(older(), newer), DAY).articles["1"].future_change == (ON, "XV-9", True)


def test_an_older_law_on_its_day_makes_the_text_outdated():
    s = assess(parse(NOW), CODE, laws(older()), ON).articles["1"]
    assert (s.state, s.future_change) == ("outdated", None) and "XV-9" in s.reasons[0]


def test_an_older_law_the_text_holds_gives_no_notice():
    changed = note("Straipsnio pakeitimai", when="2025-05-01")
    ahead = assess(parse(version(ON, None, A1, changed, A2)), CODE, laws(older()), DAY).articles["1"]
    assert (ahead.state, ahead.future_change) == ("pending", None)  # the stored text is the one from that day
    gone = assess(parse(version("2026-07-01", None, A1, changed, A2)), CODE, laws(older(on="2025-06-01")), DAY).articles["1"]
    assert (gone.state, gone.future_change) == ("current", None)  # in force long ago


def test_a_later_part_of_an_older_law_already_named_in_the_text_gives_a_notice():
    two = older("1 straipsnio pakeitimas\nPakeisti 1 straipsnio 1 dalį.", "1 straipsnio pakeitimas\nPakeisti 1 straipsnio 2 dalį.")
    text = two[2].replace("Šis įstatymas įsigalioja 2027 m. sausio 1 d.",
                          "1. Šis įstatymas, išskyrus 2 straipsnį, įsigalioja 2025 m. birželio 1 d.\n2. Šio įstatymo 2 straipsnis įsigalioja 2027 m. sausio 1 d.")
    stored = version("2026-07-01", "2026-12-31", A1, note("Straipsnio dalies pakeitimai", when="2025-05-01"), A2)
    s = assess(parse(stored), CODE, laws((*two[:2], text, two[3], "2025-06-01")), DAY).articles["1"]
    assert (s.state, s.future_change) == ("current", (ON, "XV-9", True))


# XV-1002 of 2026 (KVCSĮ), its entry article word for word but for the act's name and shorter quoted wordings
STAGES = """1 straipsnis. 2 straipsnio pakeitimas
Pakeisti 2 straipsnį.
2 straipsnis. Įstatymo papildymas 161 straipsniu
Papildyti Įstatymą 161 straipsniu:
„161 straipsnis. Jungtinės komandos
1. Jungtinės komandos atlieka paieškos, gelbėjimo ir neatidėliotinus darbus.“
3 straipsnis. Įstatymo papildymas 311 straipsniu
Papildyti Įstatymą 311 straipsniu:
„311 straipsnis. Pasirengimas gyventojų evakavimui
3. Savivaldybėse turi būti pasirengta priimti ne mažiau kaip 25 procentus gyventojų.“
4 straipsnis. Įstatymo įsigaliojimas ir įgyvendinimas
1. Šis įstatymas, išskyrus šio straipsnio 2 dalį, įsigalioja 2027 m. sausio 1 d.
2. Lietuvos Respublikos Vyriausybė ar jos įgaliota institucija iki 2026 m. gruodžio 31 d. priima šio įstatymo įgyvendinamuosius teisės aktus.
3. 2028 m. sausio 1 d. įsigalioja tokia šio įstatymo 3 straipsnyje išdėstyto Lietuvos Respublikos bandomojo kodekso 311 straipsnio 3 dalies redakcija:
„3. Savivaldybėse turi būti pasirengta priimti tokį evakuojamų gyventojų skaičių, kuris yra ne mažesnis kaip 30 procentų tos savivaldybės nuolatinių gyventojų skaičiaus.“
4. 2029 m. sausio 1 d. įsigalioja tokia šio įstatymo 3 straipsnyje išdėstyto Bandomojo kodekso 311 straipsnio 3 dalies redakcija:
„3. Savivaldybėse turi būti pasirengta priimti tokį evakuojamų gyventojų skaičių, kuris yra ne mažesnis kaip 35 procentai tos savivaldybės nuolatinių gyventojų skaičiaus.“
5. 2030 m. sausio 1 d. įsigalioja tokia šio įstatymo 3 straipsnyje išdėstyto Bandomojo kodekso 311 straipsnio 3 dalies redakcija:
„3. Savivaldybėse turi būti pasirengta priimti tokį evakuojamų gyventojų skaičių, kuris yra ne mažesnis kaip 40 procentų tos savivaldybės nuolatinių gyventojų skaičiaus.“
Skelbiu šį Lietuvos Respublikos Seimo priimtą įstatymą.
"""
STAGES_TITLE = "Lietuvos Respublikos bandomojo kodekso 2 straipsnio pakeitimo ir Kodekso papildymo 16-1 ir 31-1 straipsniais įstatymas"
LAST = "2030-01-01"


def staged(text: str = STAGES):
    return "XV-9", STAGES_TITLE, text, "2026-06-01", ON


def test_later_wordings_of_one_article_date_only_that_article(monkeypatch):
    """KVCSĮ 16¹ was listed under 2030-01-01: only 31¹ part 3 has wordings from 2028, 2029 and 2030 (XV-1002)."""
    x = laws(staged())
    w = x.get("XV-9")
    assert not w.unresolved and [w.dates_for(l) for l in ("2", "16-1")] == [{ON}, {ON}]
    assert w.dates_for("31-1") == {ON, "2028-01-01", "2029-01-01", LAST}
    changed, added = note("Straipsnio pakeitimai"), note("Papildyta straipsniu")
    stored = version(LAST, None, A1, A2, changed, "161 straipsnis. Jungtinės komandos\nTekstas.\n", added,
                     "311 straipsnis. Pasirengimas\n3. Ne mažesnis kaip 40 procentų.\n", note("Straipsnio dalies pakeitimai"), added)
    for label, until in (("2", ON), ("16-1", ON), ("31-1", LAST)):
        s = state(stored, None, x, CODE, monkeypatch, label)
        assert (s.state, s.changes_on, s.applies_from) == ("pending", ON, until)
    st = assess(parse(stored), CODE, x, ON)  # on the day itself
    assert [st.articles[l].state for l in ("2", "16-1")] == ["current", "current"]
    s = st.articles["31-1"]  # the text held is its last wording
    assert (s.state, s.changes_on, s.applies_from) == ("pending", "2028-01-01", LAST)


@pytest.mark.parametrize("old,new", [
    ("3 straipsnyje išdėstyto Bandomojo kodekso 311 straipsnio", "3 straipsnyje išdėstyto Bandomojo kodekso 32 straipsnio"),  # not what its article 3 changes
    ("2029 m. sausio 1 d. įsigalioja tokia", "2029 m. sausio 1 d. arba vėliau, kai bus patvirtinta tvarka, įsigalioja tokia"),
    ("išskyrus šio straipsnio 2 dalį", "išskyrus 3 straipsnį ir šio straipsnio 2 dalį"),  # when 31¹ itself starts isn't said
    ("5. 2030 m. sausio 1 d. įsigalioja tokia šio įstatymo 3 straipsnyje išdėstyto", "5. 2030 m. sausio 1 d. įsigalioja tokia")])
def test_a_later_wording_not_surely_tied_to_an_article_leaves_every_date_possible(old, new):
    assert old in STAGES
    w = laws(staged(STAGES.replace(old, new))).get("XV-9")
    assert w.unresolved and w.dates_for("16-1") == w.all_dates >= {ON, "2029-01-01", LAST}
