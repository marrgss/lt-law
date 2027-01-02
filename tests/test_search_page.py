"""The search page without the search service (D-115): app.js over the small files a build writes, on a tiny site."""
import json
import pathlib
import shutil
import subprocess

import pytest

from ltlaw import fulltext

ROOT = pathlib.Path(__file__).parent.parent
TEMPLATES = ROOT / "src" / "ltlaw" / "templates"
ACTS = [["DK", "Darbo kodeksas", "str.", "DK"], ["", "Tuščias įstatymas", "str.", "Tuščio įstatymo"], ["PVMĮ", "Pridėtinės vertės mokesčio įstatymas", "str.", "PVMĮ"]]
TEXTS = [(0, "52", "Nuotolinis darbas", "Darbuotojas dirba nuotoliniu būdu sutartu laiku."),
         (0, "52-1", "Darbas namuose", "Darbdavys kompensuoja išlaidas."),
         (0, "126", "Kasmetinių atostogų sąvoka", "Kasmetinės atostogos suteikiamos poilsiui."),
         (2, "5", "Paslaugų teikimas", "Suteikiamos paslaugos ir atostogos apmokestinamos.")]


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    items = [[a, n, t, f"https://x.lt/ta/{a}/str/{n}/", n.replace("-1", "¹"), "Galioja šiandien"] for a, n, t, _ in TEXTS]
    full = fulltext.write(out, [fulltext.stems(f"{t} {x}") for _, _, t, x in TEXTS])
    fulltext.write(out, [fulltext.stems(t) for _, _, t, _ in TEXTS], subdir="api/v1/titles")
    (out / "paieska/aktai.json").write_text(json.dumps(fulltext.acts_file(ACTS, items, full["common"], 3)))
    (out / "api/v1/items").mkdir()
    for k in range(0, len(items), 3):
        (out / f"api/v1/items/{k // 3}.json").write_text(json.dumps(items[k:k + 3]))
    shutil.copy(TEMPLATES / "app.js", out)
    return out


@pytest.mark.skipif(not shutil.which("node"), reason="no node")
@pytest.mark.parametrize("q, first, n", [
    ("DK 52", "DK 52 str. Nuotolinis darbas", 2),            # the number itself, then 52¹
    ("dk 52¹", "DK 52¹ str. Darbas namuose", 1),
    ("DK 52 str.", "DK 52 str. Nuotolinis darbas", 2),
    ("darbo kodeksas 126", "DK 126 str.", 1),                # an act by the words of its name
    ("atostogos", "DK 126 str.", 2),                         # in a title before in a text
    ("DK atostogos", "DK 126 str.", 1),
    ("pvm", "PVMĮ 5 str.", 1),                               # a short word: an act by its name
    ("kasmetinių atostogų, poilsiui?", "DK 126 str.", 1),
    ("nerandamas", "", 0),
])
def test_finds_without_the_service(site, q, first, n):
    said = subprocess.run(["node", str(ROOT / "bin/check_search.js"), str(site), q], capture_output=True, text=True, timeout=30).stdout.splitlines()
    assert said[0] == (f"Rasta: {n}." if n else "Nieko nerasta.")
    assert not n or said[1].strip().startswith(first)


@pytest.mark.skipif(not shutil.which("node"), reason="no node")
def test_a_number_alone_asks_for_the_act(site):
    r = subprocess.run(["node", str(ROOT / "bin/check_search.js"), str(site), "52"], capture_output=True, text=True, timeout=30)
    assert "pvz. „DK 52“" in r.stdout


def test_acts_file_refuses_items_out_of_order():
    with pytest.raises(AssertionError):
        fulltext.acts_file(ACTS, [[0, "1"], [2, "1"], [0, "2"]], [], 500)
