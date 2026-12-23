"""A page's day in the sitemap follows what it says, not how it looks (D-100)."""
from types import SimpleNamespace as N

from ltlaw.render import SAID, said_hash


def ctx(text="1. Tekstas.", state="current", **more):
    return {"art": {"title": "Pavadinimas"}, "blocks": [N(text=text, cells=None)], "shown_state": state,
            "status": N(state=state, applies_from=None, part_pending=None, note=None), "future": None, "future_change": None, **more}


def test_design_does_not_change_a_provision():
    h = said_hash("article.html", "<main>senas dizainas</main>", ctx(), ["2026-12-23"])
    assert h.startswith(SAID) and h == said_hash("article.html", "<main>naujas <b>dizainas</b> ir eilutė</main>", ctx(since="Galioja nuo 2003"), ["2026-12-24"])


def test_words_status_and_what_is_coming_do():
    said = {said_hash("article.html", "", c, []) for c in (
        ctx(), ctx("1. Kitas tekstas."), ctx(state="outdated"), ctx(expires="2027-01-01"), ctx(future_change=("2027-01-01", "XV-1", True)),
        ctx(future={"applies_from": "2027-01-01", "blocks": [N(text="Naujas", cells=None)], "changes": []}),
        ctx(explanation={"sentences": ["Paprastai."]}))}
    assert len(said) == 7


def test_other_pages_by_their_words():
    page = '<head>{0}</head><main class="{0}"><p>Straipsniai: 5.</p><div class="box box-unknown"><strong>Atviruose duomenyse naujausi {1}</strong> x</div><p>Tikrinta {1}</p></main>'
    same = said_hash("act.html", page.format("a", "2026-12-22"), {}, ["2026-12-22"])
    assert same == said_hash("act.html", page.format("b", "2026-12-23"), {}, ["2026-12-23"])
    assert same == said_hash("act.html", '<main><p>Straipsniai: 5.</p><p>Tikrinta </p></main>', {}, [])
    assert same != said_hash("act.html", page.format("a", "2026-12-22").replace("5.", "6."), {}, ["2026-12-22"])
