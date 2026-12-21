"""render.py's post-build insertions go to the template's markers (UX redesign 2026-12), not after the strip."""
import types

from ltlaw.render import Site


def _site(tmp_path):
    return types.SimpleNamespace(**{k: getattr(Site, k) for k in ("REL_STUB", "PAGE_ROLES", "ROLE_TEXT", "REL_CAP", "CHK_MARK", "OBS_MARK", "REL_MARK")},
                                 base="http://x", out=tmp_path)


def test_checks_go_to_the_marker(tmp_path):
    page = ('<main><aside class="ctx"><div class="strip"><p>Šaltinis</p></div><p class="facts">Keistas</p>'
            '<!--ctx:patikrinti--><nav class="onpage"><ul><!--onpage:rel--></ul></nav></aside><div class="law"><p class="part">1.</p></div>'
            '<details class="rel" id="kur-minimas" hidden data-rel-act="DK" data-rel-n="5"><summary>Kur šis straipsnis minimas</summary><div></div></details></main>')
    (tmp_path / "ta/X/str/5").mkdir(parents=True)
    f = tmp_path / "ta/X/str/5/index.html"
    f.write_text(page)
    inc = {"act": "X", "by": [{"label": "", "part": "pagrindas", "url": "http://x/ta/Y/", "title": "Taisyklės", "act": "Y"}], "out": []}
    Site._static_rel(_site(tmp_path), {"http://x/ta/X/str/5/": inc})
    out = f.read_text()
    assert out.index('id="patikrinti"') < out.index("<!--ctx:patikrinti-->") < out.index('<nav class="onpage">')
    assert out.index('<p class="facts">') < out.index('id="patikrinti"')
    assert '<summary>Kur šis straipsnis minimas (1)</summary>' in out and '<li><a href="#kur-minimas">Kur minimas (1)</a></li><!--onpage:rel-->' in out


def test_observations_go_to_the_marker(tmp_path):
    (tmp_path / "ta/X").mkdir(parents=True)
    f = tmp_path / "ta/X/index.html"
    f.write_text('<aside class="ctx"><div class="strip">Redakcija</div></aside><div class="art-warn"><!--act:obs--></div><ul class="toc"></ul>')
    obs = {"x": [{"text": "Pastebėjimas", "evidence": [{"url": "http://x/ta/X/str/1/", "cite": "X", "label": "1"}]}]}
    Site._static_obs(_site(tmp_path), obs, [{"alias": "http://x/x/", "url": "http://x/ta/X/"}])
    out = f.read_text()
    assert out.index('<div class="art-warn">') < out.index('id="pastebejimai"') < out.index("<!--act:obs-->")
    assert out.index('<div class="strip">Redakcija</div></aside>') < out.index('id="pastebejimai"')
