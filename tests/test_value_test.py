"""/apie/bandymas/: the page's figures are counted from the public file, and its limits stand beside the result."""
import json
import pathlib
import re

from ltlaw import source, valuetest
from ltlaw.render import Site, env

ROOT = pathlib.Path(__file__).resolve().parents[1]
D = json.loads(valuetest.FILE.read_text())


def _page(tmp_path, monkeypatch) -> tuple[str, Site]:
    monkeypatch.setattr(source, "STATE", tmp_path / "state")
    site = Site(tmp_path / "out", "https://x", "2026-12-28", False, None)
    site.page("value_test.html", "/apie/bandymas/", page_title="Bandymas", description="", jsonld=None, nav=site.nav("about"),
              t=valuetest.results(), file=valuetest.FILE.name)
    html = (tmp_path / "out/apie/bandymas/index.html").read_text()
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html[html.index("<main"):html.index("</main>")])), site


def test_the_file_is_whole():
    qs = D["questions"]
    assert len({q["id"] for q in qs}) == len(qs) == 50
    for q in qs:
        assert set(q["verdicts"]) == set(valuetest.ARMS) == set(D["arms"]), q["id"]
        assert q["question"] and q["expected"] and q["quote"] and q["url"].startswith("https://atviri-teises-aktai.lt/"), q["id"]
        for v in q["verdicts"].values():
            assert v["verdict"] in valuetest.VERDICTS and v["source"] in ("right", "act_only", "wrong", "none"), q["id"]
            assert set(v) <= {"verdict", "source", "why", "judges", "answer", "answer_source", "answer_sure"} and v["answer"], q["id"]
        if "doubt_for_web" in q:
            assert q["doubt_for_web"] in D["doubt_for_web"] and q["verdicts"]["web"]["verdict"] != "right", q["id"]


def test_the_counts():
    t = valuetest.results()
    assert {a: tuple(t["arms"][a][k] for k in (*valuetest.VERDICTS, "source")) for a in valuetest.ARMS} == {
        "memory": (13, 11, 11, 15, 9), "web": (37, 2, 5, 6, 25), "our_search": (49, 1, 0, 0, 49), "our_page": (45, 5, 0, 0, 49)}
    pick = lambda c: (c["web"], c["ours"], c["n"], c["only_web"], c["only_ours"], c["p"])  # noqa: E731
    assert pick(t["plain"]) == (37, 49, 50, 1, 13, "0,002")
    assert pick(t["lenient"]) == (44, 49, 50, 1, 6, "0,13")
    assert pick(t["most_lenient"]) == (45, 49, 50, 1, 5, "0,22")
    assert pick(t["known"]) == (31, 38, 39, 1, 8, "0,04")
    assert t["split"] == 3 and t["skipped"] == (40, 91)


def test_the_sign_test():
    assert valuetest.sign_test(0, 0) == 1 and valuetest.sign_test(5, 5) == 1
    assert valuetest.sign_test(1, 6) == valuetest.sign_test(6, 1) == 0.125 and valuetest.lt(0.125) == "0,13"


def test_the_page_says_the_result_and_its_limits_together(tmp_path, monkeypatch):
    text, site = _page(tmp_path, monkeypatch)
    lead = text[:text.index("Ko klausėme")]
    for must in ("49", "37", "13", "mūsų pačių bandymas", "sąlygos mums palankios", "44 ir 49", "atsitiktinis"):
        assert must in lead, must
    limits = text[text.index("Ko šis bandymas neįrodo"):]
    for must in ("aktų, kuriuos turime", "e-tar.lt ir e-seimas.lrs.lt", "Vienas modelis, vienas kartas", "įvertinome patys", "teisininkas jų neperžiūrėjo",
                 "44 ir 49", "p = 0,13", "45 ir 49", "31 ir 38 iš 39", "performulavo"):
        assert must in limits, must
    assert site.sitemap == ["https://x/apie/bandymas/"]


def test_linked_from_the_about_page_and_from_nothing_machines_read():
    about = env.loader.get_source(env, "about.html")[0]
    assert about.count("/apie/bandymas/") == 1 and "{% if trial %}" in about
    assert (ROOT / "src/ltlaw/render.py").read_text().count("bandymas/") == 1  # the page itself: not llms.txt, not index.json
    for p in ("worker-mcp/index.js", "src/ltlaw/api.py", "src/ltlaw/templates/skill/SKILL.md", "README.md"):
        assert "bandymas" not in (ROOT / p).read_text(), p


def test_without_the_file_there_is_no_page(tmp_path):
    assert valuetest.results(tmp_path / "none.json") is None
