"""ltlaw.reuse (D-113): an act's kept pages are what building it anew would give, or it is built anew."""
import ast
import datetime as dt
import json
import pathlib
import pickle

import pytest

from ltlaw import currency, pool, reuse, source, today
from ltlaw.render import Site

ROOT = pathlib.Path(__file__).parent.parent
SCOPE = [{"abbr": "PavĮ", "name": "Pavyzdžių įstatymas", "genitive": "pavyzdžių įstatymo", "number": "XV-1", "dokumento_id": "docpav"},
         {"abbr": "KitĮ", "name": "Kitų dalykų įstatymas", "genitive": "kitų dalykų įstatymo", "number": "XV-2", "dokumento_id": "dockit"},
         {"abbr": "TolĮ", "name": "Tolimas įstatymas", "genitive": "tolimo įstatymo", "number": "XV-3", "dokumento_id": "doctol"}]
TEXT = {
    "docpav": "Suvestinė redakcija nuo 2026-07-01\n\nLIETUVOS RESPUBLIKOS\nPAVYZDŽIŲ\nĮSTATYMAS\n\n1 straipsnis. Paskirtis\n\nŠis įstatymas nustato pavyzdžius.\n\n"
              "2 straipsnis. Sąvokos\n\nPavyzdys – tai, kuo sekama.\n\n3 straipsnis. Terminas\n\nTerminas yra dešimt dienų.\n",
    "dockit": "Suvestinė redakcija nuo 2026-07-01\n\nLIETUVOS RESPUBLIKOS\nKITŲ DALYKŲ\nĮSTATYMAS\n\n1 straipsnis. Nuoroda\n\n"
              "Taikomas Lietuvos Respublikos pavyzdžių įstatymo 3 straipsnis.\n\n2 straipsnis. Kita\n\nKita nuostata.\n",
    "doctol": "Suvestinė redakcija nuo 2026-07-01\n\nLIETUVOS RESPUBLIKOS\nTOLIMAS\nĮSTATYMAS\n\n1 straipsnis. Atskiras\n\nNieko bendra su kitais.\n",
}
LAW = {"dokumento_id": "keicia", "tar_kodas": "2026-1", "atv_dok_nr": "XV-900", "rusis": "Įstatymas", "galioj_busena": "neįsigaliojęs", "priimtas": "2026-12-01",
       "paskelbta_tar": "2026-12-05", "isigalioja": "2027-01-01", "negalioja": None,
       "pavadinimas": "Lietuvos Respublikos pavyzdžių įstatymo Nr. XV-1 3 straipsnio pakeitimo įstatymas"}
LAW_TEXT = ("LIETUVOS RESPUBLIKOS\nPAVYZDŽIŲ ĮSTATYMO NR. XV-1 3 STRAIPSNIO PAKEITIMO\nĮSTATYMAS\n\n2026 m. gruodžio 1 d. Nr. XV-900\nVilnius\n\n"
            "1 straipsnis. 3 straipsnio pakeitimas\n\nPakeisti 3 straipsnį ir jį išdėstyti taip:\n\n„3 straipsnis. Terminas\n\nTerminas yra dvidešimt dienų.“\n\n"
            "2 straipsnis. Įstatymo įsigaliojimas\n\nŠis įstatymas įsigalioja 2027 m. sausio 1 d.\n")


class World:
    """A folder with the data of three laws; `night` builds the site's act pages from it."""

    def __init__(self, folder: pathlib.Path):
        self.folder, self.n = folder, 0
        (folder / "data/state").mkdir(parents=True)
        for doc, text in TEXT.items():
            self.text(doc, "2026-12-01", text)
        self.laws([])
        (folder / "data/state/suvestine_scope.jsonl").write_text("")
        self.register("2026-12-28")

    def text(self, doc: str, day: str, text: str) -> None:
        d = self.folder / "data/dokumentas" / doc
        d.mkdir(parents=True, exist_ok=True)
        row = {"dokumento_id": doc, "tekstas_lt": text, "tar_kodas": f"TAR-{doc}", "pavadinimas": "", "priimtas": "2020-01-01", "isigalioja": "2020-02-01"}
        (d / f"{day}.json").write_text(json.dumps({"fetched": f"{day}T00:20:00", "row": row}))

    def laws(self, rows: list[dict], text: str = LAW_TEXT) -> None:
        (self.folder / "data/state/laws.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        for r in rows:
            d = self.folder / "data/amending" / r["dokumento_id"]
            d.mkdir(parents=True, exist_ok=True)
            (d / "fixed.json").write_text(json.dumps({"fetched": "2026-12-05T00:20:00", "row": {**r, "tekstas_lt": text}}))

    def register(self, day: str) -> None:
        (self.folder / "data/state/register_watermark.json").write_text(json.dumps({"newest_publication": day, "checked": day}))

    def night(self, day: str, kept: bool, checked: str | None = None, one=None, lastmod: dict | None = None):
        """(the act pages, what the site gathered from them, why acts were built, the notes) of a build on `day`."""
        for doc in TEXT:
            (self.folder / "data/dokumentas" / doc / "checked.txt").write_text((checked or day) + "T00:20:00")
        reuse._SHARED.clear()
        today._CANDS.clear(), today._LATER.clear(), source._SCOPE_ROWS.clear(), currency._BY_TITLE.clear()
        self.n += 1
        out = self.folder / f"out{self.n}"
        site, said, ticks = Site(out, "https://x.lt", day, True, currency.Laws(fetch=False)), [], []
        site.lastmod.update({k: list(v) for k, v in (lastmod or {}).items()})
        site.prepare(SCOPE)
        store = reuse.Store(self.folder / "kept", site, SCOPE, lambda act, r: "failed" not in r) if kept else None
        res = pool.build(site, SCOPE, one(site) if one else site.act, workers=1, tick=ticks.append, note=said.append, store=store)
        files = {str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()}
        gathered = {k: getattr(site, k) for k in (*pool.LISTS, "ledger_today", "sources_today", "aliases", "alias_of", "act_index")}
        return files, pickle.loads(pickle.dumps((res, gathered, dict(site.lastmod)))), " ".join(t for t in ticks if "as they were kept" in t), said

    def same(self, day: str, **k) -> str:
        """Builds the night from the kept acts and anew: byte for byte the same; returns what the kept build said."""
        a, b = self.night(day, True, **k), self.night(day, False, **k)
        assert a[0].keys() == b[0].keys() and a[0]
        assert [n for n in a[0] if a[0][n] != b[0][n]] == []
        assert a[1] == b[1] and a[3] == []
        assert not any(reuse.MARK in x for x in a[0].values())
        return a[2]


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(source.urllib.request, "urlopen", lambda *a, **k: pytest.fail("a test asked the network"))
    monkeypatch.setattr(reuse, "key", lambda site, scope: "same code")
    monkeypatch.setattr(reuse, "AUDIT_NIGHTS", 10**7)  # no act is built twice, unless a test says so
    return World(tmp_path)


def test_another_night_uses_the_kept_pages(world):
    assert "0 of 3 acts" in world.same("2026-12-29")
    assert "3 of 3 acts" in world.same("2026-12-29")
    assert "3 of 3 acts" in world.same("2026-12-30")
    page = world.night("2026-12-31", True)[0]["ta/TAR-docpav/str/1/index.html"].decode()
    assert "2026-12-31" in page and "2026-12-30" not in page


def test_a_label_that_changes_with_the_day(world):
    world.laws([LAW])
    world.same("2026-12-29")
    assert "3 of 3 acts" in world.same("2026-12-31")
    was = world.night("2026-12-31", True)[1][1]["ledger_today"]["PavĮ"]["3"]
    said = world.same("2027-01-01")
    assert "'day': " in said and "3 of 3" not in said
    assert world.night("2027-01-01", True)[1][1]["ledger_today"]["PavĮ"]["3"] != was
    world.same("2027-01-02")  # built on the very day of a date: once more after it
    assert "3 of 3 acts" in world.same("2027-01-03")


def test_a_changed_text_builds_that_act_alone(world):
    world.same("2026-12-29")
    world.text("docpav", "2026-12-30", TEXT["docpav"].replace("dešimt", "penkios"))
    assert "2 of 3 acts" in world.same("2026-12-30")
    # an article the other law links to is gone: that law's page changes too
    world.text("docpav", "2026-12-31", TEXT["docpav"].split("3 straipsnis")[0])
    said = world.same("2026-12-31")
    assert "1 of 3 acts" in said and "'labels': 1" in said


def test_a_new_amending_law_builds_the_act_it_names(world):
    world.same("2026-12-29")
    world.laws([LAW])
    said = world.same("2026-12-30")
    assert "'act:laws': 1" in said and "2 of 3 acts" in said


def test_a_law_text_that_is_missing_is_waited_for(world):
    world.laws([LAW])
    (world.folder / "data/amending/keicia/fixed.json").unlink()
    world.same("2026-12-29")
    assert "2 of 3 acts" in world.same("2026-12-30")
    world.laws([LAW])
    assert "2 of 3 acts" in world.same("2026-12-30")
    assert "3 of 3 acts" in world.same("2026-12-30")


def test_the_warnings_of_a_late_source_come_and_go(world):
    world.same("2026-12-29")
    assert "3 of 3 acts" in world.same("2027-01-20")                          # the register's newest act is weeks old
    page = world.night("2027-01-20", True)[0]["ta/TAR-docpav/str/1/index.html"].decode()
    assert "Atviruose duomenyse naujausi teisės aktai paskelbti 2026-12-28" in page and "9998" not in page
    assert "3 of 3 acts" in world.same("2027-01-20", checked="2027-01-05")    # and the act itself wasn't checked for days
    page = world.night("2027-01-20", True, checked="2027-01-05")[0]["ta/TAR-docpav/str/1/index.html"].decode()
    assert 'class="box box-stale"' in page and "Atviruose duomenyse naujausi" not in page
    world.register("2027-01-20")
    assert "3 of 3 acts" in world.same("2027-01-21")
    assert "box-stale" not in world.night("2027-01-21", True)[0]["ta/TAR-docpav/str/1/index.html"].decode()


def test_other_code_builds_every_act(world, monkeypatch):
    world.same("2026-12-29")
    monkeypatch.setattr(reuse, "key", lambda site, scope: "other code")
    assert "0 of 3 acts" in world.same("2026-12-29")


def test_a_kept_act_that_differs_stops_the_reuse(world, monkeypatch):
    world.same("2026-12-29")
    reuse_put, real = reuse.Store.load, reuse.Store.load

    def load(self, site, act):  # what a read nobody noted would do: the kept page says something else
        kept, why = real(self, site, act)
        if kept and act["abbr"] == "KitĮ":
            kept["files"] = [(n, d.replace(b"Kita nuostata", b"Sena nuostata")) for n, d in kept["files"]]
        return kept, why
    assert reuse_put is real
    monkeypatch.setattr(reuse.Store, "load", load)
    monkeypatch.setattr(reuse, "AUDIT_NIGHTS", 1)
    a, b = world.night("2026-12-30", True), world.night("2026-12-30", False)
    assert a[0] == b[0] and a[1] == b[1]
    assert "KitĮ" in a[3][0] and "built anew" in a[3][0]
    assert not list((world.folder / "kept").iterdir())


def test_two_acts_of_one_document_are_kept_apart(world, monkeypatch):
    """Rules approved by the same order share its document: 71 acts of the site (2026-12-29)."""
    two = [{**SCOPE[0], "docslug": "a"}, {**SCOPE[0], "abbr": "AntrĮ", "name": "Antras įstatymas", "genitive": "antro įstatymo", "number": "XV-9", "docslug": "b"}]
    monkeypatch.setattr("test_reuse.SCOPE", [*two, *SCOPE[1:]])
    world.same("2026-12-29")
    assert len(list((world.folder / "kept").iterdir())) == 4
    assert "4 of 4 acts" in world.same("2026-12-30")


def test_a_kept_file_that_is_damaged_or_cannot_be_written(world):
    world.same("2026-12-29")
    one, two, three = sorted((world.folder / "kept").iterdir())
    one.write_bytes(one.read_bytes()[:-20]), two.write_bytes(b"x")
    assert "'new': 2" in world.same("2026-12-30")
    three.unlink()
    (world.folder / "kept").chmod(0o555)  # as a full disk: the act is built, only not kept
    try:
        assert "2 of 3 acts" in world.same("2026-12-30")
        assert "2 of 3 acts" in world.same("2026-12-31")
    finally:
        (world.folder / "kept").chmod(0o755)


def test_a_failure_while_recorded_is_built_again_plainly(world):
    def one(site):
        def build(act):  # as the nightly does: a failed act is caught, and an older text would take its place
            cp = site.checkpoint()
            try:
                r = site.act(act)
                if act["abbr"] == "KitĮ":
                    site.day[:4]  # refused while the day moves
                return r
            except TypeError:
                site.rollback(cp, site.out / "ta" / f"TAR-{act['dokumento_id']}")
                source.PINNED[act["dokumento_id"]] = pathlib.Path("older")
                return {"failed": True}
        return build
    world.same("2026-12-29", one=one)
    assert not source.PINNED and not list((world.folder / "kept").glob("dockit-*"))
    assert "2 of 3 acts" in world.same("2026-12-30", one=one)


# --- the parts ---------------------------------------------------------------------------------------------------
@pytest.fixture
def recording():
    reads: set = set()
    reuse._STACK.append(reads)
    yield reads
    reuse._STACK.pop()


def test_a_moving_day_answers_as_the_day_and_notes_the_nearest_dates(recording):
    day = reuse.Moving("day", "2026-12-29")
    assert day > "2026-01-01" and day >= "2026-12-20" and "2027-01-01" > day and day != "2027-03-01" and not day < "2026-06-01"
    assert max(["2026-12-28", day]) is day and sorted(["2027-01-01", day, "2026-01-01"])[1] is day
    assert reuse._limits(recording, {"day": "2026-12-29"}) == {("between", "day", "2026-12-28", "2027-01-01")}
    ok = [d for d in ("2026-12-28", "2026-12-29", "2026-12-31", "2027-01-01") if reuse._answer(None, {}, {"day": d}, ("between", "day", "2026-12-28", "2027-01-01")) == "True"]
    assert ok == ["2026-12-29", "2026-12-31"]
    assert day == "2026-12-29" and ("is", "day", "2026-12-29") in reuse._limits(recording, {"day": "2026-12-29"})


def test_a_day_a_year_back_moves_with_the_day(recording):
    then = reuse.back(reuse.Moving("day", "2026-12-29"), 365)
    assert then == "2025-12-29" and then > "2025-06-01" and "0000-00-00" < then
    assert reuse._limits({r for r in recording if r[2] != "2026-12-29"}, {"day": "2026-12-29"}) == {("between", "day", "2026-06-01", None)}
    assert reuse.back("2026-12-29", 365) == "2025-12-29"


@pytest.mark.parametrize("use", [lambda d: d[:4], lambda d: hash(d), lambda d: d.split("-"), lambda d: "2026" in d, lambda d: {d: 1}, lambda d: d.replace("-", "")])
def test_a_moving_day_refuses_what_would_not_be_seen(use):
    with pytest.raises(TypeError):
        use(reuse.Moving("day", "2026-12-29"))


def test_a_shared_table_notes_rows_and_refuses_to_be_read_whole(recording):
    t = reuse.Watched("test_table", {"a": 1, "b": 2})
    assert t.get("a") == 1 and "c" not in t and t["b"] == 2
    assert recording == {("test_table", k) for k in "abc"}
    for whole in (list, lambda x: x.items(), lambda x: x.values(), lambda x: x.keys(), len):
        with pytest.raises(RuntimeError):
            whole(t)
    del reuse.READ["test_table"]


def test_a_value_kept_between_acts_brings_what_it_was_made_from(recording):
    with reuse.unseen():
        with reuse.reading() as mine:
            reuse.saw("file", "x")
    assert mine == {("file", "x")} and recording == set()
    reuse.saw_all(mine)
    assert recording == {("file", "x")}


def test_every_shared_value_an_act_reads_is_accounted_for():
    """A new `self.…` in what Site.act runs: say here how a kept act learns that it changed. In the key of every act
    (reuse.key), noted when read (Watched, Others.labels, Laws), a day that moves, or what the act itself adds (pool.CARRIED)."""
    in_key = {"base", "indexable", "nav_acts", "nav_areas", "eu_on_site", "by_tar", "third_source"}
    from_scope = {"sign_ends", "sign_test", "references", "order_docs"}  # made of the files and names in the key alone
    noted = {"laws", "others", "transposition", "third", "caselaw", "unpublished", "eu_implemented_by", "lagging"}
    moves = {"day", "watermark"}
    tree = ast.parse((ROOT / "src/ltlaw/render.py").read_text())
    methods = {f.name: f for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "Site" for f in c.body if isinstance(f, ast.FunctionDef)}
    todo, seen, used = ["act"], set(), set()
    while todo:
        m = todo.pop()
        if m not in seen:
            seen.add(m)
            names = {n.attr for n in ast.walk(methods[m]) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self"}
            todo += names & methods.keys()
            used |= names - methods.keys()
    assert used - in_key - from_scope - noted - moves - pool.CARRIED == {"out"}


def test_no_text_holds_a_mark():
    for m in reuse.MARKS.values():
        with pytest.raises(ValueError):
            dt.date.fromisoformat(m)


def test_definitions_in_several_files_hold_every_row_once(world, monkeypatch):
    """The host takes files up to 25 MiB (D-115): the first file names the further ones."""
    site = Site(world.folder / "defs", "https://x.lt", "2026-12-29", True, currency.Laws(fetch=False))
    site.prepare(SCOPE)
    built = [site.act(a) for a in SCOPE]
    site.def_rows = [{"term": f"t{k}"} for k in range(5)]
    monkeypatch.setattr("ltlaw.render.DEFS_PER_FILE", 2)
    site.finish(built)
    api = world.folder / "defs/api/v1"
    first = json.loads((api / "definitions.json").read_text())
    assert first["count"] == 5 and first["continued_in"] == ["/api/v1/definitions-2.json", "/api/v1/definitions-3.json"]
    rows = first["definitions"] + [r for f in first["continued_in"] for r in json.loads((world.folder / "defs" / f[1:]).read_text())["definitions"]]
    assert rows == site.def_rows


def test_an_address_written_twice_gets_the_day_a_plain_build_gives_it(world):
    """Two annexes numbered alike share an address (2015-08044, 2026-12-29): the last one stays, and the two pages, each
    unlike the other, make the address new every night. The kept build says the same, right or wrong."""
    def one(site):
        def build(act):
            r = site.act(act)
            for tpl, title in (("404.html", "x"), ("search.html", "y")):
                site.page(tpl, f"/ta/TAR-{act['dokumento_id']}/priedas/3/", page_title=title, description="", jsonld=None)
            return r
        return build
    old = {}  # the days of the night before, as the nightly keeps them
    for day in ("2026-12-29", "2026-12-30", "2026-12-31"):
        a, b = (world.night(day, kept, one=one, lastmod=old) for kept in (True, False))
        assert a[0] == b[0] and a[1] == b[1] and a[3] == []
        assert a[1][2]["/ta/TAR-docpav/priedas/3/"][1] == day
        old = a[1][2]
    assert "3 of 3 acts" in a[2] and old["/ta/TAR-docpav/str/1/"][1] == "2026-12-29"
