"""An amendment the provision's own list names (B122), a condition only told of (B123), a page of an act without a consolidation (B124)."""
from ltlaw.currency import Laws, assess, parse_amending
from ltlaw.parse import parse
from ltlaw.render import env

CODE = {"genitive": "bandomojo įstatymo", "number": "IX-1", "abbr": "BĮ"}
DAY = "2026-12-31"


def laws(nr, text, on, published):
    x = Laws.__new__(Laws)
    title = f"Lietuvos Respublikos bandomojo įstatymo 11 straipsnio pakeitimo įstatymas"
    x.fetch, x._cache = False, {nr: parse_amending(nr, text, on, title, published)}
    x.meta = {nr: {"atv_dok_nr": nr, "dokumento_id": nr, "pavadinimas": title, "priimtas": published, "paskelbta_tar": published, "isigalioja": on, "rusis": "Įstatymas"}}
    return x


def act(start, nr, adopted, end="", listed=True):
    notes = f"Straipsnio pakeitimai:\nNr. {nr}, {adopted}, Žin., 2002, Nr. 74-3138 ({adopted})\n" if listed else ""
    return parse(f"Suvestinė redakcija nuo {start}{' iki ' + end if end else ''}\nLIETUVOS RESPUBLIKOS\nBANDOMASIS\nĮSTATYMAS\n11 straipsnis. Teisė\nAsmuo turi teisę.\n{notes}12 straipsnis. Kita\nTekstas.\n")


ONE = "1 straipsnis. 11 straipsnio pakeitimas\nPakeisti 11 straipsnį.\n2 straipsnis. Įsigaliojimas\nŠis įstatymas įsigalioja 2002 m. liepos 24 d.\n"


def state(a, x):
    return next(v for k, v in zip(a.main.articles, assess(a, CODE, x, DAY).articles.values()) if k.label == "11").state


def test_the_last_text_dated_by_the_amendments_adoption_holds_it():  # RBTINTAĮ 11: text from 2002-07-04, IX-1035 from 07-24
    x = laws("IX-1035", ONE, "2002-07-24", "2002-07-04")
    assert state(act("2002-07-04", "IX-1035", "2002-07-04"), x) == "current"
    assert state(act("2002-07-04", "IX-1035", "2002-07-04", listed=False), x) == "outdated"  # not in the list: not in the text


def test_a_later_stage_of_an_amendment_already_applying_stays_flagged():  # AntĮ 2, HN 75
    two = ONE.replace("Šis įstatymas įsigalioja 2002 m. liepos 24 d.", "1. Šis įstatymas įsigalioja 2002 m. liepos 1 d.\n2. Šio įstatymo 1 straipsnis įsigalioja 2003 m. sausio 1 d.")
    assert state(act("2002-07-04", "IX-1035", "2002-06-20"), laws("IX-1035", two, "2002-07-01", "2002-06-20")) == "outdated"


def test_a_condition_only_told_of_is_none_of_the_laws_own():  # SDĮ 8, XV-824
    text = """1 straipsnis. 8 straipsnio pakeitimas
Pakeisti 8 straipsnį.
2 straipsnis. Įstatymo įsigaliojimas, įgyvendinimas ir taikymas
1. Šis įstatymas, išskyrus šio straipsnio 2 dalį, įsigalioja 2026 m. liepos 1 d.
2. Vyriausybė iki 2026 m. birželio 30 d. priima šio įstatymo įgyvendinamuosius teisės aktus.
3. Šio įstatymo 1 straipsnyje išdėstyto įstatymo 8 straipsnio 2 dalies 2 punkto nuostata, numatanti, kad asmenų draudimas įsigalioja tik sumokėjus visas įmokas, netaikoma asmenims, kurie buvo išvykę.
"""
    law = parse_amending("XV-824", text, "2026-07-01")
    assert not law.conditional_for("8") and law.dates_for("8") == {"2026-07-01"}
    own = text.replace("nuostata, numatanti, kad asmenų draudimas įsigalioja tik sumokėjus visas įmokas, netaikoma asmenims, kurie buvo išvykę",
                       "nuostata įsigalioja tą dieną, kai įsigalioja kitas įstatymas")
    assert parse_amending("XV-824", own, "2026-07-01").conditional_for("8")


def test_an_act_without_a_consolidation_and_points_only_in_todays_text():  # ASKTRA: the page of the act stopped the act's build
    src = env.loader.get_source(env, "act.html")[0]
    assert "{% if future_from > day %}" not in src and "{% if future_from and future_from > day %}" in src
