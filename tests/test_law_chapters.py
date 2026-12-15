"""Laws whose chapters are "II. TITLE" lines (VKalbĮ, ŽMĮ, DNSBĮ, VPensĮ … : 8 laws, 2026-12-15)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from ltlaw.parse import parse  # noqa: E402

LAW = """Suvestinė redakcija nuo 2026-01-01
Įstatymas paskelbtas: Žin. 1995, Nr. 15-344, i. k. 0951010ISTA000I-779
LIETUVOS RESPUBLIKOS
VALSTYBINĖS KALBOS
Į S T A T Y M A S
1995 m. sausio 31 d. Nr. I-779
Vilnius
I. BENDRIEJI NUOSTATAI
1 straipsnis.
Šis įstatymas nustato valstybinės kalbos vartojimą.
2 straipsnis.
Lietuvos Respublikos valstybinė kalba yra lietuvių kalba.
II. LIETUVOS RESPUBLIKOS PIRMOJO IR ANTROJO
LAIPSNIO VALSTYBINĖS PENSIJOS
3 straipsnis.
Įstatymai skelbiami valstybine kalba.
III. TEISMAI
4 straipsnis.
Teismo procesas vyksta valstybine kalba.
"""


def test_roman_chapter_lines_before_articles_are_chapters():
    a = parse(LAW)
    assert "BENDRIEJI" not in a.main.title
    assert [(h.kind, h.num, h.title) for h in a.main.headings] == [
        ("skyrius", "I", "BENDRIEJI NUOSTATAI"),
        ("skyrius", "II", "LIETUVOS RESPUBLIKOS PIRMOJO IR ANTROJO LAIPSNIO VALSTYBINĖS PENSIJOS"),
        ("skyrius", "III", "TEISMAI")]
    arts = {x.label: x for x in a.main.articles}
    assert [b.text for b in arts["2"].blocks] == ["Lietuvos Respublikos valstybinė kalba yra lietuvių kalba."]
    assert [h.num for h in arts["4"].path] == ["III"]
