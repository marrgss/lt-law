"""D-106, D-107: an act's front page says what the act is about in its own words; a short provision's page carries what
stands beside it."""
from ltlaw import definitions, nearby, purpose


def test_quote_is_the_acts_own_words_whole_sentence():
    t = "Psichologinės pagalbos teikimo tvarkos aprašas (toliau – Aprašas) nustato pagalbos teikimo mokykloje tvarką. Antras sakinys."
    assert purpose.says([t]) == t
    long = t + " " + "Trečias sakinys apie kitką, kuris yra ilgas. " * 9
    q = purpose.says([long])
    assert len(q) <= purpose.LIMIT and q.endswith("ilgas.") and long.startswith(q)


def test_a_long_sentence_is_cut_with_an_ellipsis_only_after_the_verb():
    t = "Aprašas nustato " + "tvarką ir sąlygas " * 40
    q = purpose.says([t])
    assert q.endswith("…") and t.startswith(q[:-1]) and len(q) <= purpose.LIMIT + 1
    assert purpose.says(["Labai ilgas pavadinimas " * 20 + "nustato tvarką."]) is None


def test_silent_when_the_first_provision_says_something_else():
    assert purpose.says(["Ekstrasistolija – tai priešlaikiniai širdies susitraukimai, kurių tvarka nustatoma pagal tyrimą."]) is None
    assert purpose.says(["Taisyklės parengtos vadovaujantis 2013 m. gruodžio 18 d. Komisijos reglamentu dėl pagalbos."]) is None
    assert purpose.says(["Nustato."]) is None and purpose.says([]) is None
    assert purpose.says(["Šis įstatymas nustato branduolinės energetikos objekto – Ignalinos elektrinės – nutraukimo pagrindus."])


def test_a_list_after_a_colon_belongs_to_the_quote():
    q = purpose.says(["Šio įstatymo tikslas – sudaryti teisinį pagrindą:", "1) dokumentams valdyti;", "2) prieigai užtikrinti."])
    assert q.endswith("2) prieigai užtikrinti.")


def test_snippet_starts_with_what_the_act_does():
    q = "Psichologinės pagalbos teikimo tvarkos aprašas (toliau – Aprašas) nustato pagalbos teikimo mokykloje tvarką."
    assert purpose.snippet(q, 155) == "Nustato pagalbos teikimo mokykloje tvarką."
    assert purpose.snippet("Šio standarto tikslas – nustatyti apskaitos tvarką.", 155).startswith("Šio standarto tikslas")
    assert len(purpose.snippet("Aprašas nustato " + "tvarką " * 60, 155)) <= 156


def test_neighbours_only_beside_a_short_text():
    a = [("1", "a" * 60), ("2", "b" * 200), ("4", "c" * 900)]
    assert nearby.neighbours("Trumpas tekstas.", a) == [("2", "b" * 200)]
    assert nearby.neighbours("x" * 401, a) == []


def test_an_abbreviation_is_spelled_out_from_the_act():
    texts = {"3": "Savivaldybės visuomenės sveikatos biuras (toliau – SVSB) teikia paslaugas.", "9": "SVSB praneša tėvams."}
    given = nearby.abbreviations(texts)
    assert given == {"SVSB": ("3", "Savivaldybės visuomenės sveikatos biuras")}
    assert nearby.used(texts["9"], "9", given) == [("SVSB", "3", "Savivaldybės visuomenės sveikatos biuras")]
    assert nearby.used(texts["3"], "3", given) == [] and nearby.used("SVSBA praneša.", "9", given) == []


def test_an_abbreviation_with_two_meanings_or_other_words_is_left_out():
    assert nearby.abbreviations({"1": "Asmens sveikatos įstaiga (toliau – ASĮ)", "2": "Atsakingas skyriaus įgaliotinis (toliau – ASĮ)"}) == {}
    assert nearby.abbreviations({"1": "Paslaugas teikianti įstaiga (toliau – XYZ)", "2": "Asmuo (toliau – Aprašas)"}) == {}


def test_a_definition_that_ends_in_a_colon_brings_its_list():
    from types import SimpleNamespace as N
    b = lambda t, k, a: N(text=t, kind=k, anchor=a)  # noqa: E731
    art = N(title="Pagrindinės šio įstatymo sąvokos", blocks=[
        b("1. Naudos gavėjas – fizinis asmuo, kuris yra:", "part", "d1"), b("1) savininkas;", "point", "d1-p1"), b("2) valdytojas.", "point", "d1-p2"),
        b("2. Klientas – asmuo, su kuriuo sudaryta sutartis.", "part", "d2")])
    got = definitions.definitions_in(art)
    assert [d["definition"] for d in got] == ["fizinis asmuo, kuris yra: 1) savininkas; 2) valdytojas.", "asmuo, su kuriuo sudaryta sutartis."]
    point = N(title="", blocks=[b("3. Apraše vartojamos sąvokos:", "point", "p3"), b("3.1. Sistema – atitvara, kuri susideda iš:", "sub", "p3.1"),
                                b("3.1.1. sluoksnio;", "sub", "p3.1.1"), b("3.2. Pastatas – statinys su stogu.", "sub", "p3.2")])
    assert [d["definition"] for d in definitions.definitions_in(point)][:1] == ["atitvara, kuri susideda iš: 3.1.1. sluoksnio;"]


def test_front_page_lines_grow_only_while_the_list_stays_short():
    from ltlaw.parse import Article, Block, Num
    from ltlaw.render import front_line, list_title
    a = Article(Num(0, 1), "", [Block("para", None, "žodis " * 60)])
    assert [front_line([a] * n) for n in (20, 200, 400)] == [140, 140, 88]
    assert 100 < len(list_title(a, 140)) <= 142 and len(list_title(a)) <= 90
    titled = Article(Num(0, 2), "Darbo sutarties sąvoka", [Block("para", None, "žodis " * 60)])
    assert list_title(titled, 200) == "Darbo sutarties sąvoka"
