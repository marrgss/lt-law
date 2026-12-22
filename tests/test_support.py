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
