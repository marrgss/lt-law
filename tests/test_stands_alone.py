"""A provision's page has to answer by itself (D-099): from when the act applies, what the provisions it points to say,
terms defined outside the definitions article, and where a provision went in a coming new wording."""
import types

from ltlaw import definitions, moved, pointed, starts
from ltlaw.parse import Article, Block, Num
from ltlaw.xref import Linker
from test_light_pages import _page, _text


def B(anchor, text, kind="part"):
    return Block(kind, None, text, anchor=anchor)


# --- from when the act applies ---
def _act(*entry, rewrites=(), restated=(), approval=()):
    seg = lambda kind, texts: types.SimpleNamespace(kind=kind, articles=[types.SimpleNamespace(title="Įsigaliojimas", blocks=[B("", t) for t in texts])])
    main = seg("main", entry)
    return types.SimpleNamespace(main=main, segments=[*([seg("approval", approval)] if approval else []), main], rewrites=list(rewrites), restated=list(restated))


def _says(act, day_in_register, name="Pavyzdžio įstatymas", note="", adopted="1996-01-01", title="Pavyzdžio įstatymas", today="2026-12-23", **scope):
    row = {"isigalioja": day_in_register, "priimtas": adopted, "isigal_sal_lt": note, "pavadinimas": title}
    return starts.words(starts.of_act(act, row, {"name": name, **scope}, today))


def test_the_acts_own_first_day_is_said_with_its_later_whole_wording():
    assert _says(_act(), "2024-08-01") == "Įstatymas galioja nuo 2024-08-01"
    assert _says(_act("1. Šis įstatymas, išskyrus 5 straipsnį, įsigalioja 2024 m. rugpjūčio 1 d."), "2024-08-01") == "Įstatymas galioja nuo 2024-08-01"
    # the clause of a later whole wording explains the difference
    a = _act("Šis įstatymas įsigalioja 2017 m. liepos 1 d.", rewrites=[("2017-07-01", "XIII-1")])
    assert _says(a, "1997-01-01") == "Įstatymas galioja nuo 1997-01-01, nauja redakcija – nuo 2017-07-01"


def test_a_day_that_something_speaks_against_is_not_said():
    assert _says(_act("Šis įstatymas įsigalioja 2012 m. sausio 1 d."), "2012-03-17") == ""  # the register typed another day
    assert _says(_act("Šis įstatymas įsigalioja Lietuvai tapus Europos Sąjungos nare."), "2004-05-01") == ""
    assert _says(_act(), "1995-12-31") == ""  # before it was adopted
    assert _says(_act(), "2027-01-01") == ""  # not yet in force: other lines say it
    assert _says(_act(), "") == "" and _says(_act(), None) == ""
    assert _says(_act(), "2017-02-01", note="Įstatymo įsigaliojimo data pakeista įstatymu Nr. XIII-599") == ""


def test_provisions_that_start_later_are_mentioned_earlier_ones_not():
    later = "Įstatymo 7 straipsnis įsigalioja 2024 m. rugpjūčio 1 d."
    assert _says(_act(), "2024-07-25", note=later).endswith("2024-07-25 (kai kurios nuostatos – nuo kitos dienos)")
    assert _says(_act(), "2024-09-01", note=later) == "Įstatymas galioja nuo 2024-09-01"


def test_a_code_has_its_own_day_not_its_approval_laws():
    kw = dict(name="Civilinis kodeksas", title="Civilinio kodekso patvirtinimo, įsigaliojimo ir įgyvendinimo įstatymas")
    assert _says(_act(), "2000-09-06", note="Civilinis kodeksas įsigalioja nuo 2001 m. liepos 1 d.", **kw) == "Kodeksas galioja nuo 2001-07-01"
    assert _says(_act(), "2000-09-06", **kw) == ""


def test_rules_name_the_order_and_keep_silent_when_they_start_on_another_day():
    kw = dict(name="Pavyzdžio taisyklės", adopted="2011-01-01", kind="Įsakymas")
    row = lambda act, note="": starts.words(starts.of_act(act, {"isigalioja": "2012-01-08", "priimtas": "2011-12-30", "isigal_sal_lt": note}, kw, "2026-12-23"))
    assert row(_act()) == "Tvirtinantis įsakymas galioja nuo 2012-01-08"
    assert row(_act(), "Nutarimo 1 punktu patvirtinta tvarka įsigalioja 2012 m. spalio 1 d.") == ""
    assert row(_act(approval=["2. Nustatyti, kad 1 punktu patvirtintos taisyklės įsigalioja 2012 m. gegužės 1 d."])) == ""
    assert row(_act(restated=["2015-01-01"])) == ""


def test_an_eu_act_has_two_days():
    row = {"isigalioja": "2024-08-01", "priimtas": "2024-06-13", "priemusi_inst": "Europos Sąjunga"}
    say = lambda t: starts.words(starts.of_act(_act(t), row, {"name": "X", "kind": "Reglamentas"}, "2026-12-23"))
    entry = "Šis reglamentas įsigalioja dvidešimtą dieną po jo paskelbimo. "
    assert say(entry + "Jis taikomas nuo 2026 m. rugpjūčio 2 d.") == "Reglamentas įsigaliojo 2024-08-01, taikomas nuo 2026-08-02"
    assert say(entry + "Jis tiesiogiai taikomas visose valstybėse narėse.") == "Reglamentas įsigaliojo 2024-08-01"
    assert say("Nieko.") == ""


# --- what the provisions a text points to say ---
LAW = {"5": [B("d1", "1. Leidimas išduodamas, išskyrus šio įstatymo 7 straipsnio 2 dalyje nurodytus atvejus.")],
       "7": [B("d1", "1. Kita."), B("d2", "2. Leidimas neišduodamas:"), B("d2-p1", "1) skolininkui;", "point"), B("d2-p2", "2) nepilnamečiui.", "point")],
       "9": [B("d1", "1. Tvarka nustatyta šio įstatymo 7 straipsnio 2 dalyje.")]}


def _law(**more):
    shown = {**LAW, **more}
    link = Linker("/ta/X/", "str", {k: {b.anchor for b in v} for k, v in shown.items()})
    return lambda here: pointed.Quoter(link, shown).quotes(here, shown[here])


def test_an_exception_is_quoted_whole_an_ordinary_reference_is_not():
    q = _law()("5")
    assert [(x["label"], x["anchor"], x["text"]) for x in q] == [("7", "d2", "Leidimas neišduodamas: 1) skolininkui; 2) nepilnamečiui.")]
    assert pointed.named("7", "d2", False) == "7 straipsnio 2 dalis" and pointed.named("7-1", "d2-p1", False) == "7¹ straipsnio 2 dalies 1 punktas"
    assert _law()("9") == []


def test_a_lists_item_keeps_the_lists_opening_words():
    q = _law(**{"8": [B("d1", "1. Šio įstatymo 7 straipsnio 2 dalies 2 punkte nurodytu atveju kreipiamasi į teismą.")]})
    assert q("8")[0]["text"] == "Leidimas neišduodamas: […] nepilnamečiui."


def test_too_long_missing_or_unrelated_targets_are_left_to_the_link():
    long = _law(**{"7": [B("d2", "2. " + "Ilgas sąrašas " * 60)]})
    assert long("5") == []
    assert _law(**{"7": [B("d1", "1. Kita.")]})("5") == []  # the part is not there: never the whole article instead
    other = "1. Šio įstatymo 7 straipsnio 2 dalyje nurodytą sprendimą, kitu atveju – atsakymą, priima vadovas."
    assert _law(**{"8": [B("d1", other)]})("8") == []
    assert _law(**{"8": [B("d1", "1. Taikomos šio įstatymo 7 straipsnio 2 dalyje nurodytose pirkimo sąlygose nustatytos taisyklės.")]})("8") == []


def test_a_list_read_only_in_part_is_not_quoted():
    text = "1. Bauda skiriama, išskyrus šio įstatymo 7 straipsnio 2 dalyje, 127 straipsnio 1, 2 dalyse nurodytus atvejus."
    assert _law(**{"8": [B("d1", text)]})("8") == []


def test_at_most_three_quotes_and_each_once():
    many = {str(n): [B("", f"{n}. Atvejis {n}.")] for n in range(20, 26)}
    text = "1. Išduodama, išskyrus šio įstatymo 20 straipsnyje nurodytus atvejus. " + " ".join(
        f"Šio įstatymo {n} straipsnyje nurodytais atvejais neišduodama." for n in (20, 21, 22, 23, 24))
    assert [x["label"] for x in _law(**many, **{"8": [B("d1", text)]})("8")] == ["20", "21", "22"]


def test_rules_are_quoted_only_when_the_text_names_this_document():
    shown = {"1": [B("", "1. Statybos techninis reglamentas (toliau – Reglamentas) nustato reikalavimus.")],
             "39": [B("", "39. Sprendimą priima statytojas, išskyrus Reglamento 391 punkte nurodytus atvejus.")],
             "39-1": [B("", "39¹. Kitais atvejais sprendžia projektuotojas.")],
             "40": [B("", "40. Pagal kito reglamento 1 punkte nurodytus atvejus.")]}
    link = Linker("/ta/X/", "p", {k: set() for k in shown}, points=True)
    own = pointed.own_names("Statybos techninis reglamentas STR 1", [shown["1"][0].text])
    q = pointed.Quoter(link, shown, own)
    assert [(x["label"], x["text"]) for x in q.quotes("39", shown["39"])] == [("39-1", "Kitais atvejais sprendžia projektuotojas.")]
    assert q.quotes("40", shown["40"]) == []
    assert pointed.named("39-1", "", True) == "39¹ punktas" and pointed.named("56-2", "p562.3", True) == "56².3 papunktis"
    two = pointed.own_names("Reglamentas", ["X reglamentas (toliau – Reglamentas) ir Y reglamentas (toliau – Kitas reglamentas)"])
    assert not two.search("Reglamento 3 punkte") and two.search("šio reglamento 3 punkte")
    assert pointed.own_names("Kažkas", []) is None


# --- terms defined in the article about them ---
def _art(label, title, *texts):
    return Article(Num(0, int(label)), title, [B(f"d{i}", t) for i, t in enumerate(texts, 1)])


def _opened(title, text):
    return [t.term for t in definitions.terms_opened([_art("103", title, text)])]


def test_a_term_defined_in_the_article_about_it_is_found_where_it_is_used():
    agit = _art("103", "Suinteresuotųjų asmenų vykdoma rinkimų agitacija", "1. Suinteresuotasis asmuo – teisę rinkti turintis fizinis asmuo ar jų grupė.")
    terms = definitions.terms_opened([agit])
    assert [(t.term, t.label, t.anchor) for t in terms] == [("Suinteresuotasis asmuo", "103", "d1")]
    texts = {str(n): "Nieko bendra." for n in range(1, 9)} | {"95": "Už reklamą gali mokėti suinteresuotieji asmenys.", "103": agit.blocks[0].text}
    f = definitions.Finder([], texts, terms)
    assert [t.label for t in f.found("95", texts["95"])] == ["103"] and f.found("103", texts["103"]) == []
    assert definitions.Finder([], {"1": texts["95"], "103": texts["103"]}, terms).opened == []  # on most pages: no


def test_what_only_looks_like_a_definition_is_not_one():
    assert _opened("Mokesčio tarifas", "1. Mokesčio tarifas – nuo 0,01 procento iki 4 procentų vertės per metus.") == []
    assert _opened("Įstatymo tikslas", "1. Įstatymo tikslas – nustatyti visuomeninius santykius toje srityje.") == []
    assert _opened("Atliekų turėtojai", "1. Atliekų turėtojai – fiziniai asmenys privalo atliekas perduoti tvarkytojams.") == []
    assert _opened("Kitas pavadinimas", "1. Viešas aukcionas – pardavimo būdas, kai pirkėjų skaičius neribojamas.") == []
    assert _opened("Sąvokos", "1. Viešas aukcionas – pardavimo būdas, kai pirkėjų skaičius neribojamas.") == []


# --- where a provision went ---
OLD = "99. Laikytojas per septynias dienas praneša tarnybai apie kiekvieną gyvūno perkėlimą į kitą bandą ir nurodo jo numerį."


def test_the_new_wordings_provision_with_the_same_words_is_named():
    new = moved.NewWording({"90": ["90. Visai kitas dalykas apie ženklinimo priemonių gamintojus."], "96": [OLD.replace("99.", "96.")]})
    assert new.find([OLD]) == {"label": "96", "same": True}
    near = moved.NewWording({"96": [OLD.replace("septynias dienas", "tris darbo dienas").replace("ir nurodo jo numerį", "elektroniniu būdu")], "90": ["90. Kita."]})
    assert near.find([OLD]) == {"label": "96", "same": False}


def test_none_is_said_only_when_nothing_is_near_and_nothing_when_unsure():
    far = {"1": ["1. Visai kitas dalykas apie ženklinimo priemonių gamintojus."]}
    assert moved.NewWording(far).find([OLD]) == {"label": None}
    assert moved.NewWording(far, annexes=[OLD]).find([OLD]) is None  # its words went to an annex
    assert moved.NewWording({"5": [OLD], "6": [OLD]}).find([OLD]) is None  # two equally near
    assert moved.NewWording(far).find(["99. Trumpas punktas."]) is None
    assert moved.NewWording({}).find([OLD]) is None
    same_subject = moved.NewWording(far, titles=["Draudimas diskriminuoti skelbimuose"])
    assert same_subject.find([OLD], "Diskriminaciniai skelbimai") is None and same_subject.find([OLD], "Kontrolė") == {"label": None}


# --- on the page ---
def test_the_page_shows_them():
    text = _text(_page(since="Įstatymas galioja nuo 2024-08-01", gone_from="2027-01-01", moved={"label": "96", "same": True, "pretty": "96", "url": "/x/"},
                       pointed=[{"url": "/y/", "name": "39¹ punktas", "text": "Kitais atvejais."}]))
    assert "Įstatymas galioja nuo 2024-08-01." in text and "arba pernumeruojamas" not in text
    assert "tekstas naujoje redakcijoje – 96 straipsnis" in text and "39¹ punktas „Kitais atvejais.“" in text
    assert "neradome (palyginti žodžiai;" in _text(_page(gone_from="2027-01-01", moved={"label": None}))
    plain = _text(_page(gone_from="2027-01-01"))
    assert "(jis panaikinamas arba pernumeruojamas)" in plain and "Ką sako nurodytos nuostatos" not in plain and "galioja nuo" not in plain
