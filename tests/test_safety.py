"""Safety rules added after the 2026-10-18 red team: repeals, gates, machine-readable output."""
import importlib.util
import pathlib

from ltlaw.currency import Laws, _article_repealed, assess
from ltlaw.parse import parse
from ltlaw.render import ld_json

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("nightly", ROOT / "bin" / "nightly.py")
nightly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nightly)

ACT = """Įstatymas netenka galios 2027-01-01:
Lietuvos Respublikos Seimas, Įstatymas
Nr. XV-1072, 2026-06-25, paskelbta TAR 2026-07-03, i. k. 2026-11525
Suvestinė redakcija nuo 2024-01-01 iki 2026-12-31
LIETUVOS RESPUBLIKOS BANDOMASIS ĮSTATYMAS
1 straipsnis. Paskirtis
Šis įstatymas nustato tvarką.
2 straipsnis. Neteko galios nuo 2021-02-01
"""


class NoLaws(Laws):
    def __init__(self):
        self.meta, self.fetch, self._cache = {}, False, {}


def test_act_expiry_header_and_repealed_state():
    act = parse(ACT)
    assert act.expires == "2027-01-01"
    sa = {"genitive": "bandomojo įstatymo", "number": "XV-0"}
    before = assess(act, sa, NoLaws(), "2026-10-18")
    assert before.expires == "2027-01-01" and before.articles["1"].state == "current"
    assert before.articles["2"].state == "repealed" and before.articles["2"].applies_from == "2021-02-01"
    after = assess(act, sa, NoLaws(), "2027-01-02")
    assert {s.state for s in after.articles.values()} == {"repealed"}  # never "current" after the act is gone


def test_article_repealed_titles():
    class A:
        def __init__(self, title):
            self.title, self.blocks = title, []
    assert _article_repealed(A("Neteko galios nuo 2021-02-01")) == (True, "2021-02-01")
    assert _article_repealed(A("Neteko galios nuo 2011 m. balandžio 1 d.")) == (True, "2011-04-01")
    assert _article_repealed(A("Neteko galios.")) == (True, None)
    assert _article_repealed(A("Galiojimo terminas"))[0] is False


def test_article_repealed_with_lines_left_after_the_note():
    from ltlaw.parse import Article, Block

    def gone(title, *blocks):
        return _article_repealed(Article(None, title, [Block(k, None, t) for k, t in blocks]))
    # its old list of amendments, an approval stamp, the next chapter's heading: read into the provision, not its text (B106)
    assert gone("Neteko galios nuo 2002-10-23.", ("para", "Straipsnio pakeitimai:"),
                ("para", "Nr. IX-1110, 2002-10-01, Žin., 2002, Nr. 101-4490 (2002-10-23)")) == (True, "2002-10-23")   # SSĮ 39
    assert gone("Neteko galios nuo 2000 m. spalio 1 d.", ("para", "Straipsnio pakeitimai:")) == (True, "2000-10-01")  # PLĮ 53
    assert gone("Neteko galios nuo 2016-03-08", ("para", "SUDERINTA")) == (True, "2016-03-08")                        # CTSNDPPA 48
    # numbered text after the note is text: no claim that it is gone
    assert gone("Neteko galios nuo 2016-03-08", ("part", "1. Darbuotojas turi teisę …"))[0] is False
    assert gone("Neteko galios nuo 2016-03-08", ("para", "SUDERINTA"), ("point", "1) prašymą;"))[0] is False
    # a heading that only ends with the note, or a text with a title of its own: lines after it still count
    assert gone("Gynybos štabas (neteko galios)", ("para", "Gynybos štabas veikia …"))[0] is False
    assert gone("Galiojimo terminas", ("para", "Neteko galios nuo 2016-03-08"))[0] is False


def test_check_act_gate():
    b = {"abbr": "X", "n": 90, "consolidation_valid_from": "2026-11-20", "rewrites": [], "labels": []}
    prev = {"articles": 100, "version_from": "2026-06-01"}
    assert "lost" in nightly.check_act(b, prev, set())
    assert nightly.check_act(dict(b, rewrites=["2026-11-20"]), prev, set()) is None  # whole-act rewrite
    assert nightly.check_act(b, prev, {"X"}) is None                                 # accepted by hand
    # a rule set restated whole by a later order (the stamp above its title; HIN 27 -> 22 points, 2026-12-01)
    assert nightly.check_act(dict(b, restated=["2026-11-20"]), prev, set()) is None
    assert "lost" in nightly.check_act(dict(b, restated=["2022-03-22"]), prev, set())  # an older restatement: no excuse
    assert "backwards" in nightly.check_act(dict(b, n=100, consolidation_valid_from="2026-01-01"), prev, set())
    # a closed slice prepared before the old version is not a step back (CK 2027-01-01..2027-10-31 before 2027-11-01, B62)
    ck_prev = {"articles": 100, "version_from": "2027-11-01"}
    assert nightly.check_act(dict(b, n=100, consolidation_valid_from="2027-01-01", consolidation_valid_to="2027-10-31"), ck_prev, set()) is None
    assert "backwards" in nightly.check_act(dict(b, n=100, consolidation_valid_from="2027-01-01", consolidation_valid_to=None), ck_prev, set())
    assert nightly.check_act(dict(b, n=0), None, set()) == "no articles parsed"
    # one article lost from the same version is rejected however small the share (A8)
    same = {"abbr": "X", "n": 99, "consolidation_valid_from": "2026-06-01", "rewrites": [], "labels": [str(i) for i in range(1, 100)]}
    prev_l = dict(prev, labels=[str(i) for i in range(1, 101)])
    assert "disappeared" in nightly.check_act(same, prev_l, set())
    assert nightly.check_act(dict(same, consolidation_valid_from="2026-07-01"), prev_l, set()) is None  # new version: allowed
    # a rule set whose points start further on lost its start (MPT from 14, 2026-11-09), new act or not
    pts = {"abbr": "P", "n": 20, "unit": "punktas", "consolidation_valid_from": "2024-01-11", "rewrites": [], "labels": [str(i) for i in range(14, 34)]}
    assert "start at 14" in nightly.check_act(pts, None, set())
    assert nightly.check_act(dict(pts, labels=["1-1", "2"]), None, set()) is None
    assert nightly.check_act(dict(pts, unit="straipsnis"), None, set()) is None  # a law may start anywhere (a part of a code)


def test_jsonld_cannot_close_script():
    assert "</script>" not in ld_json({"name": "a</script><script>alert(1)</script>"})


def test_article_repealed_from_an_event():
    class A:
        def __init__(self, title):
            self.title, self.blocks = title, []
    assert _article_repealed(A("Neteko galios nuo Šengeno konvencijos įsigaliojimo Lietuvos Respublikai dienos.")) == (True, None)


STAGED = """1 straipsnis. 29 straipsnio pakeitimas
Pakeisti 29 straipsnį.
2 straipsnis. VII skyriaus pavadinimo pakeitimas
Pakeisti VII skyriaus pavadinimą.
3 straipsnis. VII skyriaus pakeitimas
Pakeisti VII skyrių ir jį išdėstyti taip:
„VII SKYRIUS
ATSAKOMYBĖ
30 straipsnis. Atsakomybė
Naujas tekstas.“
4 straipsnis. Įstatymo įsigaliojimas
1. Šis įstatymas, išskyrus šio įstatymo 3 straipsnį, įsigalioja 2026 m. rugpjūčio 1 d.
2. Šio įstatymo 3 straipsnis įsigalioja 2027 m. sausio 1 d.
"""


def _chapter_act(frm, to):
    return parse(f"""Suvestinė redakcija nuo {frm}{' iki ' + to if to else ''}
LIETUVOS RESPUBLIKOS BANDOMASIS ĮSTATYMAS
VII SKYRIUS
AUTORIŲ TEISIŲ APSAUGA
Pakeistas skyriaus pavadinimas:
Nr. XV-9, 2026-06-25, paskelbta TAR 2026-07-03, i. k. 2026-11526
30 straipsnis. Autorių teisių apsauga
1. Senas tekstas.
""")


def test_a_staged_chapter_law_is_settled_by_the_consolidations_range():
    # GKĮ 30 (XV-1073: 2026-08-01 and 2027-01-01): the consolidation valid 08-01..12-31 holds exactly the first stage
    from ltlaw.currency import parse_amending

    class OneLaw(NoLaws):
        def __init__(self):
            super().__init__()
            self._cache = {"XV-9": parse_amending("XV-9", STAGED, "2026-08-01")}
    sa = {"genitive": "bandomojo įstatymo", "number": "XV-0"}
    state = lambda frm, to: assess(_chapter_act(frm, to), sa, OneLaw(), "2026-11-02").articles["30"].state  # noqa: E731
    assert state("2026-08-01", "2026-12-31") == "current"
    # open-ended from the first stage: the next stage (after today) gets a consolidation of its own, so this text holds
    # the first stage only (RŽNTKŽŠA from 2026-10-20: D1-188's 2027 wording of point 7 is not in it), and the chapter
    # set out anew from 2027-01-01 is a known later change
    assert state("2026-08-01", None) == "current"
    st = assess(_chapter_act("2026-08-01", None), sa, OneLaw(), "2026-11-02").articles["30"]
    assert st.future_change == ("2027-01-01", "XV-9", True) and st.changes_on == "2027-01-01"
    assert state("2026-07-15", "2026-12-31") == "unknown"    # a stage inside the range
    assert state("2026-07-15", None) == "unknown"            # open-ended, but a stage between its start and today


def test_backtest_survives_a_text_it_cannot_read(monkeypatch):
    """2026-11-07: Suvestine down, an act with no cached consolidation: two nightly runs stopped before building."""
    seen = []

    class Led:
        def backtest(self, abbr, act, day):
            seen.append(abbr)
            return {"article_days": 1}

    def act_text(doc):
        if doc == "bad":
            raise TimeoutError("Suvestine skipped for this run (failed earlier: HTTP 500)")
        return "1 straipsnis. Pavadinimas\nTekstas.", {"origin": "Dokumentas"}

    monkeypatch.setattr(nightly.source, "act_text", act_text)
    scope = [{"abbr": "BAD", "dokumento_id": "bad"}, {"abbr": "OK", "dokumento_id": "ok"}, {"abbr": "SAME", "dokumento_id": "same"}]
    warnings = []
    out = nightly.backtest_changed(scope, ["BAD", "OK"], Led(), "2026-11-07", warnings)
    assert list(out) == ["OK"] and seen == ["OK"]                  # the other act is still compared, the unchanged one isn't
    assert len(warnings) == 1 and "BAD" in warnings[0] and "TimeoutError" in warnings[0]



AHEAD_LAW = """1 straipsnis. 10 straipsnio pakeitimas
Pakeisti 10 straipsnio 7 dalį ir ją išdėstyti taip:
„7. Naujas tekstas.“
2 straipsnis. Įstatymo papildymas 11 straipsniu
Papildyti Įstatymą 11 straipsniu:
„11 straipsnis. Naujas
Naujas straipsnis.“
3 straipsnis. 12 straipsnio pakeitimas
1. Pakeisti 12 straipsnio 1 dalį ir ją išdėstyti taip:
„1. Nauja dalis.“
2. Pakeisti 12 straipsnio 2 dalį ir ją išdėstyti taip:
„2. Kita nauja dalis.“
4 straipsnis. Įstatymo įsigaliojimas
1. Šis įstatymas, išskyrus 1, 2 straipsnius ir 3 straipsnio 1 dalį, įsigalioja 2026 m. gegužės 1 d.
2. Šio įstatymo 1, 2 straipsniai ir 3 straipsnio 1 dalis įsigalioja 2030 m. sausio 10 d.
"""


def _ahead_act(frm, to=None, variant=False):
    note = "Nr. XV-851, 2026-04-23, paskelbta TAR 2026-04-28, i. k. 2026-06960"
    return parse(f"""Suvestinė redakcija nuo {frm}{' iki ' + to if to else ''}
LIETUVOS RESPUBLIKOS BANDOMASIS ĮSTATYMAS
10 straipsnis. Vidaus kontrolė
1. Sena dalis.
7. {'Sena septinta dalis.' + chr(10) + 'Straipsnio dalies redakcija nuo 2030-01-10:' + chr(10) + '7. ' if variant else ''}Naujas tekstas.
Straipsnio dalies pakeitimai:
{note}
11 straipsnis. Naujas
Naujas straipsnis.
Papildyta straipsniu:
{note}
12 straipsnis. Dalimis
1. Nauja dalis.
Straipsnio dalies pakeitimai:
{note}
2. Kita nauja dalis.
Straipsnio dalies pakeitimai:
{note}
""")


def test_a_text_holding_a_change_before_it_applies_is_not_current():
    # FKPPĮ 10 d. 7: XV-851 from 2030-01-10, in the register's texts from 2026-04-29 on; STR 2.07.01 32²: a point added
    # from 2026-12-31 in the text from 2026-10-28 ("Įsigalios"); XV-441 8 str.: a law dating one part of its article
    # apart says nothing about the article's other parts (VAĮ 19), so no doubt is raised there
    from ltlaw.currency import AHEAD, parse_amending

    class OneLaw(NoLaws):
        def __init__(self):
            super().__init__()
            self._cache = {"XV-851": parse_amending("XV-851", AHEAD_LAW, "2026-05-01")}
    sa = {"genitive": "bandomojo įstatymo", "number": "IX-0"}
    st = assess(_ahead_act("2026-06-30"), sa, OneLaw(), "2026-12-15").articles
    assert st["10"].state == "unknown" and any(AHEAD in r and "2030-01-10" in r for r in st["10"].reasons)
    assert st["11"].state == "pending" and st["11"].applies_from == "2030-01-10"
    assert st["12"].state == "current"  # 3 str. 1 d. dated apart, 2 d. from the general date: not a whole dating
    # a wording printed with its date beside the old one is fine (JARN 13.12), as is a text whose end lies after the date
    assert assess(_ahead_act("2026-06-30", variant=True), sa, OneLaw(), "2026-12-15").articles["10"].state == "current"
    later = assess(_ahead_act("2030-01-10"), sa, OneLaw(), "2030-02-01").articles
    assert later["10"].state == "current" and later["11"].state == "current"
