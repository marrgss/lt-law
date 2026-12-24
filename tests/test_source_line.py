"""The source line of a page shown as "in force today" whose text was read from a consolidation that starts later:
it must not read as if the text itself were a future one (Claude's search summed it up so, 2026-12-24)."""
import re

from ltlaw import render


def line(consolidation, frm="2027-01-01", today_src=None, state="current"):
    src = render.env.loader.get_source(render.env, "article.html")[0]
    part = src[src.index("{% set fut"):src.index("{% if since %}")]
    t = render.env.from_string(part).render(
        act={"consolidation": consolidation, "u": {"gen": "straipsnio"}}, version=render.version_words(frm, frm), version_from=frm,
        day="2026-12-24", today_src=today_src, status={"state": state}, source_note=None)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).strip()


def test_a_later_consolidation_is_named_by_the_day_it_starts():
    t = line("Seimo kanceliarijos suvestinė redakcija")
    assert t == ("Šaltinis: Seimo kanceliarijos suvestinė redakcija, kuri įsigalios 2027-01-01 "
                 "(šio straipsnio tekstas joje toks pat, koks galioja šiandien)")
    assert ", kuris įsigalios 2027-01-01" in line("Oficialiajame leidinyje paskelbtas tekstas")


def test_other_source_lines_stay():
    assert line("Seimo kanceliarijos suvestinė redakcija", "2026-11-01") == "Šaltinis: Seimo kanceliarijos suvestinė redakcija nuo 2026-11-01 iki 2026-11-01"
    assert line("X redakcija", today_src="Kitas šaltinis") == "Šaltinis: Kitas šaltinis"
    assert "nuo 2027-01-01" in line("X redakcija", state="pending")


def test_an_ended_consolidation_is_explained_to_people_and_programs():
    from ltlaw import api
    assert render.NO_NEWER == "naujesnės redakcijos čia dar nėra; "
    src = {"consolidation_valid_from": "2027-01-01", "consolidation_valid_to": "2027-01-01"}
    assert "newer one is not in our data yet" in api._source(src, {"state": "current", "day": "2027-01-11"})["note"]
    assert api._source(src, {"state": "current", "day": "2027-01-01"}) == src
    assert api._source(src, {"state": "outdated", "day": "2027-01-11"}) == src
    assert api._source({**src, "consolidation_valid_to": None}, {"state": "current", "day": "2027-01-11"})["consolidation_valid_to"] is None
    assert "from the consolidation valid from 2027-01-01" in api._source(src, {"state": "current", "day": "2026-12-24"})["note"]
