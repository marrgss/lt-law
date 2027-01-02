"""An article page is read whole and paid for by the word: what may not be cut from it, and what stays off it (2026-12-22)."""
import re
import types

from ltlaw.render import UNITS, Site, contents_order, contents_pages, env, heading_ids, toc_path

ROOT = "https://x"


def _page(n_chars: int = 200, tag: str | None = "DK", state: str = "current", eu: bool = False, **over) -> str:
    act = types.SimpleNamespace(name="Darbo kodeksas", paren=" (DK)" if tag else "", tag=tag, genitive_cap="Darbo kodekso", abbr="DK", eu=eu,
                                u=UNITS["straipsnis"], consolidation="Suvestinė redakcija", official_site="e-tar.lt",
                                etar_url="https://www.e-tar.lt/portal/lt/legalAct/TAR.X/asr")
    near = [{"pretty": str(n), "title": f"Straipsnis {n}", "url": f"{ROOT}/ta/X/str/{n}/", "current": n == 5, "state": "current", "state_label": ""}
            for n in (4, 5, 6)]
    ctx = dict(root=ROOT, canonical=f"{ROOT}/ta/X/str/5/", indexable=True, day="2026-12-22", stale=None, watermark="2026-12-21", register_lag=None,
               fetched="2026-12-22", eu=eu, page_title="DK 5 straipsnis", act=act, act_url=f"{ROOT}/ta/X/", version="nuo 2026-11-01",
               version_from="2026-11-01", art={"pretty": "5", "title": "Pavadinimas", "label": "5"},
               status=types.SimpleNamespace(state=state, reasons=["pakeitė įstatymas Nr. XV-1"], part_pending=None, note=None, applies_from=None,
                                            changes_on=None, new=None),
               shown_state=state, status_label="Galioja šiandien" if state == "current" else "Gali būti pasenęs", crumbs=["I skyrius Bendrosios"],
               blocks=[{"kind": "part", "text": "1. " + "a" * n_chars, "anchor": "d1", "notes": []}], cite="DK 5 straipsnis.",
               explanation={"sentences": ["Paprastai."], "written_on": "2026-12-20", "audited": True,
                            "audit": {"full": True, "second": True, "errors": 0, "fixed": 0}},
               prev={"pretty": "4", "title": "Straipsnis 4", "url": f"{ROOT}/ta/X/str/4/"}, next={"pretty": "6", "title": "Straipsnis 6", "url": f"{ROOT}/ta/X/str/6/"},
               nav={"here": "article", "act": {"tag": tag, "name": "Darbo kodeksas", "url": f"{ROOT}/ta/X/"}, "act_tag": tag, "arts": near,
                    "contents": f"{ROOT}/ta/X/#h1", "areas": [{"name": "Energetika", "url": f"{ROOT}/sritis/energetika/", "slug": "energetika"}]})
    return env.get_template("article.html").render(**{**ctx, **over})


def _text(page: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", " ", page[page.index("<body"):], flags=re.S)))


def test_what_an_article_page_may_never_lose():
    page = _page(state="outdated")
    text = _text(page)
    for must in ("Gali būti pasenęs", "XV-1",                                         # the label and its reason
                 "Suvestinė redakcija nuo 2026-11-01", "Žymos nustatytos 2026-12-22", "duomenys tikrinti 2026-12-22",  # version and dates
                 "Oficialus tekstas e-tar.lt",
                 "Neoficialus tekstas, ne teisinė konsultacija.", "už sprendimus atsakote jūs",
                 "Lietuvos Respublikos Seimo kanceliarijos Teisės aktų registro atviri duomenys", "CC BY 4.0", "tekstas nekeistas",
                 "pastebėjote klaidą?", env.globals["contact"],
                 "DI / AI – sugeneruota", "klaidų nerasta", "Tai ne oficialus tekstas ir ne teisinė konsultacija"):
        assert must in text, must
    for href in ("https://www.e-tar.lt/portal/lt/legalAct/TAR.X/asr", "https://creativecommons.org/licenses/by/4.0/deed.lt", "https://data.gov.lt/datasets/2613/",
                 f"mailto:{env.globals['contact']}", f"{ROOT}/ta/X/", f"{ROOT}/ta/X/#h1", f"{ROOT}/ta/X/str/4/", f"{ROOT}/ta/X/str/6/", f"{ROOT}/visi/"):
        assert f'href="{href}"' in page, href
    assert (f'href="{ROOT}/apie/#parama"' in page) == bool(env.globals["support_url"])
    eu = _text(_page(eu=True))
    assert "Autentiškas tik Europos Sąjungos oficialiajame leidinyje" in eu and "© Europos Sąjunga" in eu and "2011/833/ES" in eu


def test_what_stays_off_an_article_page():
    page = _page()
    assert "/sritis/" not in page  # the areas: on the front page, act pages and /visi/
    assert _text(page).count("Neoficialus tekstas, ne teisinė konsultacija") == 1
    assert "Šiame puslapyje" not in page and "Šiame puslapyje" in _page(n_chars=2000)  # a list of what follows at once, on a long page only
    assert "Darbo kodekso 5 straipsnis" in page and "Darbo kodekso 5 straipsnis" not in _page(tag=None)  # there it repeats the line above the heading


def test_the_link_to_the_chapter_lands_on_its_heading():
    h = [types.SimpleNamespace(kind="skyrius", num=n, title="") for n in ("I", "II", "III")]
    art = lambda n, *path: types.SimpleNamespace(label=str(n), path=list(path))  # noqa: E731
    arts = [art(0)] + [art(n, h[0]) for n in range(1, 200)] + [art(200, h[1], h[2]), art(201, h[1], h[2])]
    assert len(contents_pages(arts)) == 1
    ids = {a.label: i for a, i in heading_ids(arts)}
    listed = [(x.num, i) for _, new in contents_order(arts) for _, x, i in new]
    assert ids["0"] is None and listed == [("I", ids["1"]), ("II", "h202"), ("III", ids["201"])] and ids["1"] == ids["199"]
    long = [art(n, h[0]) for n in range(200)] + [art(n, h[1]) for n in range(200, 400)]
    assert [toc_path("/ta/X/", p) for p, _ in contents_pages(long)] == ["/ta/X/skyrius/I/", "/ta/X/skyrius/II/"]


def test_an_act_adopted_under_the_article_is_named_once_and_every_sentence_stays(tmp_path):
    site = types.SimpleNamespace(**{k: getattr(Site, k) for k in ("REL_STUB", "PAGE_ROLES", "ROLE_TEXT", "REL_CAP", "CHK_MARK", "OBS_MARK", "REL_MARK")},
                                 base=ROOT, out=tmp_path)
    f = tmp_path / "ta/X/str/5/index.html"
    f.parent.mkdir(parents=True)
    basis = lambda n, **k: {"label": "", "part": "pagrindas", "url": f"{ROOT}/ta/R{n}/", "title": f"Taisyklės {n}", "act": f"R{n}", **k}  # noqa: E731
    cites = {"act": "Y", "cite": "YĮ", "label": "7", "url": f"{ROOT}/ta/Y/str/7/", "title": "Išimtis", "quote": "Netaikoma 5 straipsnio atveju.", "part": "d2"}
    for by, n in (([basis(1), basis(2, status="Neteko galios nuo 2026-01-01"), cites], 2), ([basis(i) for i in range(1, 8)] + [cites], 7)):
        f.write_text(_page())
        Site._static_rel(site, {f"{ROOT}/ta/X/str/5/": {"act": "X", "by": by, "out": []}})
        page = f.read_text()
        top, low = page[page.index('id="patikrinti"'):page.index('id="tekstas"')], page[page.index('id="kur-minimas"'):]
        assert "„Netaikoma 5 straipsnio atveju.“" in low and f"{ROOT}/ta/Y/str/7/#d2" in low
        assert f"straipsniu ({n})" in low and 'href="#patikrinti"' in low
        shown = [x["url"] for x in by if x["url"] in top], [x["url"] for x in by[:-1] if x["url"] in low]
        assert set(shown[0]) | set(shown[1]) == {x["url"] for x in by[:-1]}
        assert (shown[1] == [f"{ROOT}/ta/R2/"] and "(neteko galios nuo 2026-01-01)" in low) if n == 2 else shown[1] == [f"{ROOT}/ta/R6/", f"{ROOT}/ta/R7/"]


def test_the_notice_that_the_register_is_silent_is_no_change_of_a_page():
    # 2026-12-30: "patikrinti 2026-12-27" on a site built that day puzzled a reader, and it marked every act's page as changed
    from ltlaw.render import env, said_hash
    page = '<main id="turinys">{}<h1>Aktas</h1><p>Turinys</p></main>'
    src = env.loader.get_source(env, "base.html")[0]
    box = src[src.index('<div class="box box-stale"'):].split("{{ box.end }}")[0]
    assert "Svetainė atnaujinta {{ day }}, bet registro duomenis" in box
    shown = box.replace("{{ day }}", "2026-12-30").replace("{{ stale }}", "2026-12-27")
    assert said_hash("act.html", page.format(shown), {}, []) == said_hash("act.html", page.format(""), {}, [])
    assert said_hash("act.html", page.format("<p>Kitas</p>"), {}, []) != said_hash("act.html", page.format(""), {}, [])
