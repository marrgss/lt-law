"""An area's pages name some of its provisions opened more often than others, only those in force tonight."""
import json
import pathlib

import yaml

from ltlaw import picked
from ltlaw.render import AREAS, STATE_LABEL, Site

NOW = STATE_LABEL["current"]
ACTS = [["DK", "Darbo kodeksas", "str.", "DK"], ["", "Medžioklės taisyklės", "p.", "Medžioklės taisyklių"]]
ITEMS = [[1, "3", "Žodis " * 40, "https://x/ta/2/p/3/", "3", NOW],
         [0, "57", "Darbo sutarties nutraukimas", "https://x/ta/1/str/57/", "57", NOW],
         [0, "58", "Nutraukimas dėl kaltės", "https://x/ta/1/str/58/", "58", "Įsigalios 2027-01-01"],
         [0, "59", "Nutraukimas darbdavio valia", "https://x/ta/1/str/59/", "59", NOW]]


def test_only_named_provisions_that_exist_and_are_in_force():
    got = picked.standing(["/ta/2/p/3/", "/ta/1/str/57/", "/ta/1/str/58/", "/ta/1/str/999/"], ITEMS, ACTS, "https://x", NOW)
    assert [(a["name"], [i["n"] for i in a["items"]]) for a in got] == [("DK – Darbo kodeksas", ["57 str."]), ("Medžioklės taisyklės", ["3 p."])]
    assert got[0]["items"][0]["url"] == "https://x/ta/1/str/57/"
    assert len(got[1]["items"][0]["title"]) <= picked.LONGEST and got[1]["items"][0]["title"].endswith("…")
    assert picked.standing([], ITEMS, ACTS, "https://x", NOW) == []


def test_the_list_is_on_its_areas_page_of_changes_and_nowhere_else(tmp_path, monkeypatch):
    monkeypatch.setattr(picked, "load", lambda: {"darbas": ["/ta/1/str/57/", "/ta/1/str/58/"]})
    site = Site(tmp_path, "https://x", "2026-12-27", False, None)
    site.search_items, site.search_acts = ITEMS, ACTS
    site.changes_pages([], [], [{"name": "Darbas", "slug": "darbas", "acts": []}, {"name": "Aplinka", "slug": "aplinka", "acts": []}])
    page = lambda p: (tmp_path / p / "index.html").read_text()  # noqa: E731
    mine = page("sritis/darbas/pakeitimai")
    assert "Dažniau atveriami" in mine and 'href="https://x/ta/1/str/57/"' in mine and "/str/58/" not in mine
    assert "Dažniau atveriami" not in page("sritis/aplinka/pakeitimai") + page("pakeitimai")


def test_the_areas_page_has_the_list(tmp_path):
    from ltlaw.render import env
    html = env.get_template("area.html").render(root="https://x", canonical="https://x/sritis/darbas/", day="2026-12-27", fetched="2026-12-27", nav={"here": "area"},
                                                group={"name": "Darbas", "slug": "darbas", "acts": []}, n_arts=1, n_eu=0, acts_count="1", page_title="", description="",
                                                picked=picked.standing(["/ta/1/str/57/"], ITEMS, ACTS, "https://x", NOW))
    assert 'href="https://x/ta/1/str/57/"' in html and "Darbo sutarties nutraukimas" in html
    assert '<details class="rel"' not in html  # app.js hides such a block when it isn't a provision's own


def test_the_file_names_known_areas_and_each_provision_once():
    areas = picked.load()
    assert set(areas) <= {g["slug"] for g in yaml.safe_load(pathlib.Path(AREAS).read_text())["areas"]}
    every = [p for v in areas.values() for p in v]
    assert len(every) == len(set(every)) and all(len(v) <= picked.MOST for v in areas.values())
    assert all(p.startswith("/ta/") and p.endswith("/") for p in every)
    assert set(json.loads(picked.FILE.read_text())) == {"areas"}
