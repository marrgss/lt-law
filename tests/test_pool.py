"""ltlaw.pool: acts built in forks leave the Site as one process building them in scope order would (D-070)."""
from ltlaw import pool
from ltlaw.render import UndoDict


class FakeSite:
    def __init__(self):
        for k in pool.LISTS:
            setattr(self, k, [])
        self.aliases, self.alias_of, self.ledger_today, self.eu_implemented_by, self.sources_today = {}, {}, {}, {}, {}
        self.lastmod = UndoDict({"old/": ["h0", "2026-01-01"], "gone/": ["h1", "2026-01-01"]})

    def act(self, sa: dict) -> dict:
        abbr = sa["abbr"]
        self.search_acts.append([abbr])
        i = len(self.search_acts) - 1
        for n in (1, 2):
            self.search_items.append([i, f"{abbr}-{n}"])
            self.search_stems.append([abbr.lower()])
        self.aliases[abbr.lower()] = abbr
        self.alias_of[abbr] = abbr.lower()
        self.ledger_today[abbr] = {"1": ["current", abbr]}
        self.sources_today[abbr] = {"from": abbr}
        self.lastmod[f"{abbr}/"] = ["h", "2026-12-15"]
        self.terms_total = getattr(self, "terms_total", 0) + 1
        if sa["dokumento_id"].startswith("EU."):
            return {"abbr": abbr, "implemented_by": [x["url"] for x in self.eu_implemented_by.get(sa["celex"], [])]}
        if sa.get("celex"):
            self.eu_implemented_by.setdefault(sa["celex"], []).append({"url": abbr})
        if abbr == "B":
            self.lastmod.pop("gone/")  # not journaled: dict.pop is no page write
            self.lastmod["old/"] = ["h2", "2026-12-15"]
        return {"abbr": abbr}


SCOPE = [{"abbr": "A", "dokumento_id": "a", "celex": "X"},
         {"abbr": "EUX", "dokumento_id": "EU.X", "celex": "X"},
         {"abbr": "B", "dokumento_id": "b"},
         {"abbr": "C", "dokumento_id": "c", "celex": "X"},
         {"abbr": "D", "dokumento_id": "d"}]


def test_forked_build_applies_every_act_in_scope_order():
    site, notes = FakeSite(), []
    res = pool.build(site, SCOPE, site.act, workers=2, tick=lambda *_: None, note=notes.append)
    assert [r["abbr"] for r in res] == ["A", "EUX", "B", "C", "D"]
    assert [a[0] for a in site.search_acts] == ["A", "EUX", "B", "C", "D"]
    assert all(site.search_acts[i][0] == label.split("-")[0] for i, label in site.search_items)
    assert len(site.search_items) == len(site.search_stems) == 10
    assert site.aliases == {"a": "A", "eux": "EUX", "b": "B", "c": "C", "d": "D"}
    assert set(site.ledger_today) == set(site.sources_today) == {"A", "EUX", "B", "C", "D"}
    assert site.terms_total == 5
    assert site.lastmod["old/"] == ["h2", "2026-12-15"] and site.lastmod["D/"] == ["h", "2026-12-15"]
    assert notes == []


def test_an_eu_act_lists_the_lithuanian_acts_built_after_it_in_scope():
    site = FakeSite()
    res = pool.build(site, SCOPE, site.act, workers=2, tick=lambda *_: None)
    assert res[1]["implemented_by"] == ["A", "C"]
    assert [x["url"] for x in site.eu_implemented_by["X"]] == ["A", "C"]


def test_a_worker_that_dies_has_its_acts_built_again(tmp_path):
    site, flag, notes = FakeSite(), tmp_path / "died", []

    def one(sa):
        if sa["abbr"] == "B" and not flag.exists():
            flag.write_text("x")
            import os
            os._exit(3)
        return site.act(sa)

    res = pool.build(site, SCOPE, one, workers=2, tick=lambda *_: None, note=notes.append)
    assert [r["abbr"] for r in res] == ["A", "EUX", "B", "C", "D"]
    assert [a[0] for a in site.search_acts] == ["A", "EUX", "B", "C", "D"]
    assert any("stopped" in n for n in notes)


def test_state_the_pool_does_not_carry_is_reported():
    site, notes = FakeSite(), []
    site.extra = []

    def one(sa):
        site.extra.append(sa["abbr"])
        return site.act(sa)

    pool.build(site, SCOPE, one, workers=2, tick=lambda *_: None, note=notes.append)
    assert any("['extra']" in n for n in notes)


def test_what_a_fork_could_not_fetch_is_counted(monkeypatch):  # the night's warnings: the texts given up on were lost with the fork
    from ltlaw import source, today
    monkeypatch.setattr(today, "_FETCH", {"spent": 0.0, "skipped": 0})
    monkeypatch.setattr(source, "RATE_LIMITED", [0])
    site = FakeSite()

    def one(sa):
        today._FETCH["skipped"] += 1
        source.RATE_LIMITED[0] += 2
        return site.act(sa)

    pool.build(site, SCOPE, one, workers=2, tick=lambda *_: None)
    assert today._FETCH["skipped"] == len(SCOPE) and source.RATE_LIMITED == [2 * len(SCOPE)]
