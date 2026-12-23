"""EU directives' deadlines and the acts Lithuania reported (ltlaw.transposition). No network: the source is a function."""
import copy
import json
import re
import types

import pytest

from ltlaw import api, source
from ltlaw import transposition as T
from ltlaw.eu import implemented
from ltlaw.render import env

from test_light_pages import _page

DAY = "2026-12-23"
PLATFORM, WORK, NIS2, HABITATS = "32024L2831", "32019L1152", "32022L2555", "31992L0043"


def rows(dates: dict, measures: list[dict]):
    """A stand-in for the endpoint: the first query of a batch asks for the deadlines, the second for the measures."""
    def ask(query):
        if "directive_date_transposition" in query:
            return [{"c": c, **({"d": d} if d else {})} for c, ds in dates.items() if c in query for d in ds or [None]]
        return [m for m in measures if m["c"] in query]
    return ask


M_LAW = {"c": WORK, "m": "72019L1152LTU_202204883", "n": "2022-15178", "nd": "2022-08-01", "t": "Lietuvos Respublikos darbo kodekso … įstatymas Nr. XIV-1189"}
M_CODE = {"c": WORK, "m": "72019L1152LTU_202204884", "n": "41-1162", "nd": "2022-08-01", "t": "Darbo kodeksas Nr. XII-2603 (suvestinė redakcija nuo 2022-08-01)",
          "l": "https://www.e-tar.lt/portal/lt/legalAct/f6d686707e7011e6b969d7ae07280e89/asr?csrt=1"}
M_OTHER = {"c": WORK, "m": "72019L1152LTU_202204885", "n": "73", "nd": "2004-05-20", "t": "LIETUVOS RESPUBLIKOS ĮSTATYMAS DĖL X"}


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(source, "STATE", tmp_path / "state")
    monkeypatch.setattr(source, "DATA", tmp_path)
    return tmp_path / "state" / T.FILE


def refresh(wanted, day=DAY, ask=None, **kw):
    return T.refresh(wanted, day, ask=ask, pause=0, **kw)


# --- the data step ------------------------------------------------------------------------------------------
def test_every_deadline_is_kept_and_an_act_reported_twice_is_one(state):
    ask = rows({NIS2: ["2024-10-18", "2024-10-17"], WORK: ["2022-08-01"]}, [M_LAW, {**M_LAW, "m": "x", "nd": "2022-09-01"}, M_CODE, M_OTHER])
    log = refresh([NIS2, WORK, "32016R0679"], ask=ask)
    got = T.load()
    assert log["read"] == 2 and log["wanted"] == 3 and log["left"] == 0  # a regulation is not asked about
    assert got[NIS2] == {"checked": DAY, "deadlines": ["2024-10-17", "2024-10-18"], "measures": []}
    assert {(m.get("tar"), m.get("doc"), m["notified"]) for m in got[WORK]["measures"]} == {
        ("2022-15178", None, "2022-08-01"), (None, "f6d686707e7011e6b969d7ae07280e89", "2022-08-01"), (None, None, "2004-05-20")}


def test_a_deadline_without_a_date_is_said_not_dropped(state):
    refresh([NIS2, WORK], ask=rows({NIS2: ["2018-03-31", "1001-01-01"], WORK: ["2022-08-01"]}, []))
    got = T.load()
    assert got[NIS2]["deadlines"] == ["2018-03-31"] and got[NIS2]["undated_deadline"] and "undated_deadline" not in got[WORK]
    t = joined(got)
    assert "2018-03-31 ir dar vienas, kurio datos šaltinis nenurodo." in _act(transposed=t.directive(NIS2))
    item = {"celex": NIS2, "short": "D", "url": "u", "kind": "direktyva", "entry": "e", "transposition": t.in_act(NIS2, "DK")}
    assert "2018-03-31</strong> ir dar vienas, kurio" in _act(eu_list=[item])
    assert T.for_index([item], None)["eu_directives"]["list"][0]["undated_deadline"] is True


def test_source_down_keeps_the_last_answers_with_their_day_and_stops_asking(state):
    refresh([WORK], day="2026-12-01", ask=rows({WORK: ["2022-08-01"]}, [M_LAW]))
    before, asked = state.read_text(), []

    def down(query):
        asked.append(1)
        raise ValueError("Expecting value: line 1 column 1")  # what json says of its error page
    log = refresh([WORK] + [f"32020L{n:04d}" for n in range(1, 200)], ask=down)
    assert state.read_text() == before and T.load()[WORK]["checked"] == "2026-12-01"
    assert len(asked) == T.TRIES_DOWN and log["read"] == 0 and log["oldest"] == "2026-12-01" and "ValueError" in log["error"]


def test_never_read_or_broken_file_says_nothing(state):
    assert T.load() == {}
    assert refresh([WORK], ask=lambda q: 1 / 0)["read"] == 0 and not state.exists()
    state.parent.mkdir()
    for bad in ("", "[]", '{"directives": {"32019L1152": {"checked": "x"}}}', '{"directives": 5}'):
        state.write_text(bad)
        assert T.load() == {}


def test_weekly_and_within_the_budget(state):
    ask = rows({WORK: ["2022-08-01"], NIS2: ["2024-10-17"]}, [])
    refresh([WORK], day="2026-12-20", ask=ask)
    assert refresh([WORK, NIS2], ask=ask)["due"] == 1  # the one read three days ago isn't asked again
    assert refresh([WORK, NIS2], day="2026-12-27", ask=ask)["due"] == 1
    assert refresh([PLATFORM], ask=ask, budget_s=-1)["left"] == 1


def test_an_answer_that_lost_most_is_not_believed_at_once(state):
    full = rows({WORK: ["2022-08-01"]}, [M_LAW, M_CODE, M_OTHER])
    refresh([WORK], day="2026-12-01", ask=full)
    cut = rows({WORK: ["2022-08-01"]}, [M_LAW])
    assert refresh([WORK], day="2026-12-10", ask=cut)["held"] == [WORK] and len(T.load()[WORK]["measures"]) == 3
    assert refresh([WORK], day="2026-12-23", ask=cut)["read"] == 1 and len(T.load()[WORK]["measures"]) == 1
    # a directive the source doesn't know at all isn't stored as "nothing reported"
    refresh([PLATFORM], ask=rows({}, []))
    assert PLATFORM not in T.load()


# --- joined to our acts -------------------------------------------------------------------------------------
SCOPE = [{"abbr": "DK", "name": "Darbo kodeksas", "genitive": "darbo kodekso", "number": "XII-2603", "dokumento_id": "f6d686707e7011e6b969d7ae07280e89"}]
PAGES = {"DK": {"tar": "2016-23709", "doc": SCOPE[0]["dokumento_id"], "title": "Darbo kodekso patvirtinimo, įsigaliojimo ir įgyvendinimo įstatymas",
                "name": "Darbo kodeksas", "number": "XII-2603", "url": "https://x/ta/2016-23709/", "adopted": "2016-09-14", "since": "2017-07-01", "until": None}}


def law(nr, tar, adopted, on, title="Lietuvos Respublikos darbo kodekso 5 straipsnio pakeitimo įstatymas", text=None):
    return {"atv_dok_nr": nr, "tar_kodas": tar, "dokumento_id": "d" + tar, "rusis": "Įstatymas", "priimtas": adopted, "isigalioja": on, "pavadinimas": title}


class Laws:
    """Enough of currency.Laws: the metadata, and one law with staged dates."""
    def __init__(self):
        self.meta = {x["atv_dok_nr"]: x for x in (law("XIV-1189", "2022-15178", "2022-06-28", "2022-08-01"), law("XV-1294", "2026-19684", "2026-12-01", "2027-01-01"),
                                                  law("XII-1616", "2015-05812", "2015-04-14", "2015-04-22"))}
        self.fetch, self._cache = True, {"XV-1294": None}

    def get(self, nr):
        assert not self.fetch, "a page's words must never cause a request"
        return types.SimpleNamespace(default="2027-01-01", own_dates={4: {"2027-09-01"}, 5: {"2027-01-02"}}) if nr == "XV-1294" else None


def joined(stored):
    return T.Transposition(stored, SCOPE, PAGES, Laws(), DAY)


def row(deadlines, *measures):
    return {"checked": DAY, "deadlines": deadlines, "measures": list(measures)}


def test_a_measure_is_joined_by_the_registers_code_or_id_never_by_its_celex():
    stored = {WORK: row(["2022-08-01"], T._measure(M_LAW), T._measure(M_CODE), T._measure({**M_OTHER, "m": "72019L1152LTU_202219684"}))}
    d = joined(stored).directive(WORK)
    by = {x.get("number"): x for x in d["reported_by_lithuania"]}
    assert by["XIV-1189"]["in_force_from"] == "2022-08-01" and by["XIV-1189"]["amends"][0]["url"] == PAGES["DK"]["url"]
    assert by["XII-2603"]["url"] == PAGES["DK"]["url"] and by["XII-2603"]["edition_from"] == "2022-08-01"
    assert "in_force_from" not in by["XII-2603"]  # the law approving a code has a date of its own
    assert set(by) == {"XIV-1189", "XII-2603", None} and "note" not in d


def test_a_law_older_than_the_act_changed_an_earlier_act_of_that_name():
    t = joined({WORK: row(["2022-08-01"], {"tar": "2015-05812", "title": "…"})})
    assert t.amends["XII-1616"] == [] and t.in_act(WORK, "DK")["reported_here"] == []


def test_nothing_reported_is_said_in_one_fixed_sentence_and_only_with_a_deadline():
    t = joined({PLATFORM: row(["2026-12-02"]), HABITATS: row(["1994-06-10"]), "32003L0088": row([])})
    assert t.directive(PLATFORM)["note"] == "Komisijai praneštų Lietuvos teisės aktų šiame šaltinyje nėra" == t.in_act(PLATFORM, "DK")["note"]
    assert "note" not in t.directive(HABITATS) and t.directive("32003L0088") is None and t.directive("32099L0001") is None


def test_the_law_that_added_the_entry_only_if_its_text_names_the_directive(state):
    t = joined({PLATFORM: row(["2026-12-02"])})
    assert t.in_act(PLATFORM, "DK", ["XV-1294"])["added_by"] == []  # no text at hand
    for nr, words in (("XV-1294", "„20. 2024 m. spalio 23 d. Europos Parlamento ir Tarybos direktyva (ES) 2024/2831 dėl …“"), ("XIV-1189", "direktyva (ES) 2019/1152")):
        f = source.DATA / "amending" / t.laws.meta[nr]["dokumento_id"] / "fixed.json"
        f.parent.mkdir(parents=True)
        f.write_text(json.dumps({"row": {"tekstas_lt": words}}))
    t = joined({PLATFORM: row(["2026-12-02"])})
    # a note stays with a list's number when its entry is replaced: XIV-1189 doesn't name this directive
    got = t.in_act(PLATFORM, "DK", ["XV-1294", "XIV-1189", "XX-1"])["added_by"]
    assert got == [{"number": "XV-1294", "kind": "įstatymas", "in_force_from": "2027-01-01", "other_dates": ["2027-01-02", "2027-09-01"]}]


def test_reading_dates_leaves_the_builds_laws_alone():
    laws = Laws()
    t = T.Transposition({PLATFORM: row([], {"tar": "2026-19684"})}, SCOPE, PAGES, laws, DAY)
    assert t.directive(PLATFORM)["reported_by_lithuania"][0]["other_dates"] and laws.fetch and laws._cache == {"XV-1294": None}


def test_an_annex_entry_knows_the_note_under_it():
    note = types.SimpleNamespace(label="Papildyta punktu", refs=["XV-1294"])
    block = types.SimpleNamespace(text="20. Europos Parlamento ir Tarybos direktyva (ES) 2024/2831 dėl darbo platformoje sąlygų gerinimo.", notes=[note])
    other = types.SimpleNamespace(text="19. Direktyva (ES) 2023/970.", notes=[types.SimpleNamespace(label="Priedo pakeitimai", refs=["XIV-457"])])
    ax = types.SimpleNamespace(title="ĮGYVENDINAMI EUROPOS SĄJUNGOS TEISĖS AKTAI", header="", blocks=[other, block])
    got = implemented(types.SimpleNamespace(main=types.SimpleNamespace(annexes=[ax])))
    assert [x.added_by for x in got] == [[], ["XV-1294"]]


def test_a_reported_laws_own_number_links_it_to_our_act_and_nothing_else_does():
    assert T.own_number("Lietuvos Respublikos darbo kodeksas Nr. XII-2603 (suvestinė redakcija nuo 2021-01-01 (XIII-3222))") == "XII-2603"
    assert T.own_number("MAISTO ĮSTATYMAS NR. VIII – 1608") == "VIII-1608"
    for other in ("Lietuvos Respublikos maisto įstatymo Nr. VIII-1608 2 straipsnio pakeitimo įstatymas Nr. XIV-1", "Maisto įstatymo Nr. VIII-1608 2 straipsnio pakeitimo įstatymas",
                  "Vyriausybės nutarimas Nr. VIII-1608 dėl įstatymas", "Įsakymas Nr. V-1608", "Maisto įstatymas", "Maisto įstatymas Nr. VIII-1608 ir Vandens įstatymas Nr. VIII-474",
                  "Maisto įstatymo Nr. VIII-1608 įgyvendinimo įstatymas", None):
        assert T.own_number(other) is None, other
    scope = SCOPE + [{"abbr": "RS", "name": "Radiacinės saugos įstatymas", "genitive": "radiacinės saugos įstatymo", "number": "VIII-1019", "dokumento_id": "rs"},
                     {"abbr": "GyvĮ", "name": "Gyvūnų įstatymas", "genitive": "gyvūnų įstatymo", "number": "I-500", "dokumento_id": "gy"},
                     {"abbr": "Tvarka", "name": "Tvarka", "genitive": "tvarkos", "number": "XI-7", "adopted": "2010-01-01", "dokumento_id": "tv"}]
    pages = {a["abbr"]: {**PAGES["DK"], "tar": a["abbr"], "doc": a["dokumento_id"], "title": a["name"], "name": a["name"], "number": a["number"], "url": a["abbr"]} for a in scope}
    t = T.Transposition({}, scope, pages, Laws(), DAY)
    own = lambda title, **k: t._own({"title": title, **k})  # noqa: E731
    assert own("Radiacinės saugos įstatymas Nr. VIII-1019") == "RS" == own("Senas radiacijos įstatymas Nr. VIII-1019")  # renamed since
    assert own("Gyvūnų įstatymas Nr. I-500") == "GyvĮ" and own("Rinkimų įstatymas Nr. I-500") is None  # "I-…" was given out twice
    assert own("Kitas įstatymas Nr. XI-7") is None  # a resolution's number says nothing
    assert own("Radiacinės saugos įstatymas Nr. VIII-1019", tar="2022-15178") is None  # the register's code says another act


def test_a_page_shows_eight_different_acts_and_how_many_there_are():
    code = [{"tar": "2016-23709", "title": f"Darbo kodeksas (suvestinė redakcija nuo 20{y}-01-01)"} for y in range(18, 23)]
    other = [{"title": "Lietuvos Respublikos ministro įsakymas dėl " + "labai ilgo pavadinimo " * 12 + str(i), "notified": f"2023-01-{i + 1:02d}"} for i in range(10)]
    d = joined({WORK: row(["2022-08-01"], *code, *other)}).directive(WORK)
    page = _act(transposed=d)
    block = page[page.index('id="perkelimas"'):page.index("Šaltinis – ")]
    assert block.count("<li>") == T.SHOWN == 8 and block.count("Darbo kodeksas</a>") == 1 and "redakcija nuo 2022-01-01" in block
    assert "Rodoma 8 iš 15, visi – <a" in block and d["reported_total"] == len(d["reported_by_lithuania"]) == 15
    assert max(len(x) for x in re.findall("<li>(.*?)</li>", block)[1:]) < 130
    assert joined({WORK: row(["2022-08-01"], *code)}).in_act(WORK, "DK")["reported_here"][0]["edition_from"] == "2022-01-01"  # the act itself: said once


LAW_TEXT = """3 straipsnis. Kodekso papildymas VII1 skyriumi
Papildyti Kodekso II dalį VII1 skyriumi:
„VII1 SKYRIUS
1101 straipsnis. Šio skyriaus nuostatų taikymas ir sąvokos
1. Tekstas.“
7 straipsnis. Kodekso priedo pakeitimas
Papildyti Kodekso priedą 20 punktu:

„20. 2024 m. spalio 23 d. Europos Parlamento ir Tarybos direktyva (ES) 2024/2831 dėl darbo platformoje sąlygų gerinimo, kuria keičiama Direktyva 2019/1152.“
8 straipsnis. Įsigaliojimas
"""


def test_what_an_amending_laws_text_adds_to_an_annex():
    assert T.annex_entries(LAW_TEXT) == [PLATFORM]  # not the directive the entry mentions
    assert T.annex_entries(LAW_TEXT.replace("Papildyti Kodekso priedą 20 punktu", "Pakeisti Kodekso priedą ir jį išdėstyti taip")) == []
    assert T.annex_entries(LAW_TEXT.replace("Papildyti Kodekso priedą 20 punktu", "Papildyti Kodekso 5 straipsnį 20 punktu")) == []


def annexing(state):
    """XV-1294 with its text at hand: it adds DK 110-1 and the annex's entry."""
    laws = Laws()
    laws.meta["XV-1294"]["pavadinimas"] = "Lietuvos Respublikos darbo kodekso 27, 32 straipsnių, priedo pakeitimo ir Kodekso papildymo VII1 skyriumi įstatymas"
    laws.get = lambda nr: types.SimpleNamespace(default="2027-01-01", own_dates={}, additions={3}, targets={3: ["1101"]}) if nr == "XV-1294" else None
    f = source.DATA / "amending" / "d2026-19684" / "fixed.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"row": {"tekstas_lt": LAW_TEXT}}))
    return T.Transposition({PLATFORM: row(["2026-12-02"])}, SCOPE, PAGES, laws, DAY)


def art(label, title="", notes=(), block_notes=()):
    ref = lambda n: types.SimpleNamespace(label=n[0], refs=[types.SimpleNamespace(nr=n[1], adopted=n[2])])  # noqa: E731
    return types.SimpleNamespace(label=label, title=title, notes=[ref(n) for n in notes], blocks=[types.SimpleNamespace(notes=[ref(n) for n in block_notes])])


def test_an_article_knows_the_law_that_added_it_and_the_directive_that_law_put_into_the_annex(state):
    t = annexing(state)
    assert t.in_act(PLATFORM, "DK")["added_by"][0]["number"] == "XV-1294"  # no note under the entry: the law's own text says so
    annexed = t.annexed("DK", [(PLATFORM, []), (WORK, []), ("32016R0679", [])])
    assert annexed == {"XV-1294": [PLATFORM]} and t.annexed("PVMĮ", [(PLATFORM, [])]) == {}
    heading, new = "Šio skyriaus nuostatų taikymas ir sąvokos", ("Straipsnio pakeitimai", "XV-1294", "2026-12-01")
    by = lambda *a: t.by_article(annexed, list(a))  # noqa: E731
    assert by(art("110-1", heading), art("110", "Kitas")) == {"110-1": ("XV-1294", "added")}
    assert by(art("110-1", "Kita antraštė")) == {} == by(art("110-1", heading), art("1101", heading))  # another article; two that fit "1101"
    assert by(art("110-1", heading, [("Straipsnio pakeitimai", "XIV-1189", "2022-06-28")])) == {}  # older than the law
    assert by(art("8", "", [new])) == {"8": ("XV-1294", "amended")} == by(art("8", "", [], [new]))
    assert by(art("8", "", [("Papildyta straipsniu", "XV-1294", "2026-12-01")])) == {"8": ("XV-1294", "added")}
    assert by(art("8", "", [new, ("Straipsnio pakeitimai", "XV-2000", "2027-05-01")])) == {}  # changed again since
    assert by(art("45", "", [new])) == {}  # a note under an article the law's text doesn't have
    names = {PLATFORM: {"short": "Direktyva (ES) 2024/2831", "url": "u"}}
    fact = t.article_fact(("XV-1294", "added"), annexed, names)
    assert fact == {"law": "XV-1294", "kind": "įstatymas", "adopted": "2026-12-01", "relation": "added",
                    "directives": [{"celex": PLATFORM, **names[PLATFORM], "transposition_deadlines": ["2026-12-02"]}]}


def test_the_articles_line():
    d = lambda n, **k: {"celex": f"32024L{n}", "short": f"Direktyva (ES) 2024/{n}", "url": "u", **k}  # noqa: E731
    fact = {"law": "XV-1294", "kind": "įstatymas", "relation": "added", "directives": [d(2831, transposition_deadlines=["2026-12-02"])]}
    words = lambda f: re.sub(r"\s+", " ", re.sub("<[^>]+>", "", _page(eu_annex=f, eu_count=20, eu_mentioned=[])))  # noqa: E731
    assert "Šį straipsnį įrašęs įstatymas XV-1294 į DK priedą įtraukė Direktyvą (ES) 2024/2831 (perkėlimo terminas – 2026-12-02)." in words(fact)
    many = {**fact, "relation": "amended", "directives": [d(1, transposition_deadlines=["2018-03-31", "2019-01-01"], undated_deadline=True), d(2), d(3), d(4), d(5)]}
    assert ("Šį straipsnį pakeitęs įstatymas XV-1294 į DK priedą įtraukė Direktyvą (ES) 2024/1 (perkėlimo terminai – 2018-03-31, 2019-01-01 ir dar vienas, kurio datos "
            "šaltinis nenurodo), Direktyvą (ES) 2024/2, Direktyvą (ES) 2024/3 ir dar 2.") in words(many)
    assert "priedą įtraukė" not in words(None)
    x = {"label": "1", "pretty": "1", "title": "", "url": "u", "status": {}, "text": {}, "blocks": [], "notes": []}
    got = api._article({**x, "eu_added_to_annex": fact})["eu_added_to_annex"]
    assert got["law"] == "XV-1294" and "does not say that the article transposes" in got["note"] and "eu_added_to_annex" not in api._article(x)


# --- the words ---------------------------------------------------------------------------------------------
def test_when():
    x = {"in_force_from": "2027-01-01", "other_dates": ["2027-01-02", "2027-09-01"]}
    assert T.when(x, DAY) == "įsigalios 2027-01-01, kai kurios nuostatos – 2027-01-02, 2027-09-01"
    assert T.when({"in_force_from": "2015-04-22", "repealed_from": "2017-07-01"}, DAY) == "įsigaliojo 2015-04-22, neteko galios 2017-07-01"
    assert T.when({}, DAY) == ""


def _act(**over) -> str:
    act = types.SimpleNamespace(name="Darbo kodeksas", full_title="Darbo kodeksas", tag="DK", abbr="DK", eu=False, number="XII-2603", etar_url="https://e", official_site="e-tar.lt",
                                consolidation="Suvestinė redakcija", u={"gen_pl": "straipsnių", "nom": "straipsnis", "short": "str."}, approved_as=None)
    act.u = types.SimpleNamespace(**act.u)
    ctx = dict(root="https://x", canonical="https://x/ta/X/", indexable=True, day=DAY, stale=None, watermark=DAY, register_lag=None, fetched=DAY, eu=False, act=act,
               act_url="https://x/ta/X/", version="", version_from="", counts=dict.fromkeys(("current", "changes_later", "pending", "outdated", "unknown", "repealed"), 0),
               nav={"here": "act", "act": None, "areas": [], "arts": None, "contents": None})
    return env.get_template("act.html").render(**{**ctx, **over})


def test_the_pages_words():
    t = joined({PLATFORM: row(["2026-12-02"]), NIS2: row(["2024-10-17", "2024-10-18"], T._measure(M_LAW)), HABITATS: row(["1994-06-10"], T._measure(M_LAW))})
    item = lambda c, **k: {"celex": c, "short": c, "url": "u", "kind": "direktyva", "entry": "e", "transposition": t.in_act(c, "DK")}  # noqa: E731
    page = _act(eu_list=[item(PLATFORM), item(NIS2), item(HABITATS), {"celex": None, "short": None, "url": None, "kind": None, "entry": "konvencija"}], eu_checked=DAY)
    assert "perkėlimo terminas – 2026-12-02</strong> · Komisijai praneštų Lietuvos teisės aktų šiame šaltinyje nėra (tikrinta 2026-12-23)" in page
    assert "perkėlimo terminai – 2024-10-17, 2024-10-18</strong> · Komisijai pranešta: Nr. XIV-1189 (įsigaliojo 2022-08-01)" in page
    assert "1994-06-10" not in page  # before the accession: not a deadline for Lithuania
    nis = _act(transposed=t.directive(NIS2))
    assert "Perkėlimo terminai (šaltinyje jų 2):</strong> 2024-10-17, 2024-10-18." in nis and "Darbo kodeksas</a>: pakeitimas Nr. XIV-1189, įsigaliojo 2022-08-01" in nis
    assert "1994-06-10 (Lietuva ES narė nuo 2004-05-01)" in _act(transposed=t.directive(HABITATS))
    assert "perkėlim" not in _act().lower() and "perkėlim" not in _act(eu_list=[{"celex": PLATFORM, "short": "D", "url": "u", "kind": "direktyva", "entry": "e"}])
    for page in (page, nis, _act(transposed=t.directive(PLATFORM))):
        assert not any(w in page.lower() for w in ("vėluoja", "neperkėl", "neperkelt", "neįgyvendin", "prieštarauja", "pavėluot"))


def test_the_agents_index_is_short_and_additive():
    t = joined({PLATFORM: row(["2026-12-02"]), WORK: row(["2022-08-01"], T._measure(M_LAW), T._measure(M_CODE))})
    item = lambda c: {"celex": c, "short": c, "url": "u", "transposition": t.in_act(c, "DK")}  # noqa: E731
    got = T.for_index([item(PLATFORM), item(WORK), {"celex": "32016R0679"}], None)["eu_directives"]
    assert got["checked"] == DAY and [x["celex"] for x in got["list"]] == [PLATFORM, WORK]
    assert got["list"][0] == {"celex": PLATFORM, "name": PLATFORM, "deadlines": ["2026-12-02"], "reported_total": 0, "note": T.NOTHING}
    assert got["list"][1]["reported_here"] == [{"number": "XIV-1189", "in_force_from": "2022-08-01"}, {"this_act": True}]
    assert T.for_index([{"celex": "32016R0679"}], None) == {} and T.for_index([], copy.deepcopy(t.directive(WORK)))["transposition"]["reported_total"] == 2
