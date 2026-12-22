"""The support link (D-086): nothing when no address is set; a plain link for people, never in what machines read."""
import pathlib

from ltlaw.render import env

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_shown_only_with_an_address_and_only_to_people():
    for name in ("base.html", "about.html"):
        src = env.loader.get_source(env, name)[0]
        for i in range(len(src)):
            if src.startswith(("#parama", 'id="parama"'), i):
                assert "{% if support_url %}" in src[max(0, i - 120):i], name
    machine = [ROOT / "worker-mcp/index.js", ROOT / "src/ltlaw/api.py", ROOT / "src/ltlaw/templates/skill/SKILL.md"]
    assert not any("support_url" in p.read_text() or "parama" in p.read_text() for p in machine)


def test_the_about_page_stays_short_and_its_sections_keep_their_text():
    """One row an act made it 292 KB and 155,000 px on a phone (2026-12-22): the table has its own page."""
    src = env.loader.get_source(env, "about.html")[0]
    assert "validation.rows" not in src and "/apie/patikrinimai/" in src
    assert "in rows" in env.loader.get_source(env, "checks.html")[0]
    assert src.index('id="parama"') < src.index('id="kontaktai"') < src.index("Pastebėjote klaidingą žymą")


def test_the_approving_act_is_named_by_its_own_kind_and_issuer():
    """2,160 act pages called a minister's order or a regulator's decision "Vyriausybės nutarimas" (2026-12-22)."""
    for name in ("act.html", "resolution.html"):
        assert "Vyriausybės nutarim" not in env.loader.get_source(env, name)[0], name
    assert "act.approved_as[1]" in env.loader.get_source(env, "act.html")[0]
