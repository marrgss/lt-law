"""The header of a law's annex when the law's name has a name in it (LKTKPLKĮ, Lietuvos banko įstatymas; B118, 2026-12-31)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from ltlaw.parse import _named_header, parse  # noqa: E402

LAW = """LIETUVOS RESPUBLIKOS
LIETUVOS BANKO
ĮSTATYMAS
1994 m. gruodžio 1 d. Nr. I-678
Vilnius
1 straipsnis. Paskirtis
Šis įstatymas nustato Lietuvos banko uždavinius.
2 straipsnis. Uždaviniai
Lietuvos banko uždaviniai yra šie.
RESPUBLIKOS PREZIDENTAS ALGIRDAS BRAZAUSKAS
Lietuvos Respublikos
Lietuvos banko
įstatymo
1 priedas
PRIESAIKOS TEKSTAS
Prisiekiu Lietuvos Respublikai.
Lietuvos Respublikos
Lietuvos banko
įstatymo
2 priedas
ĮGYVENDINAMI TEISĖS AKTAI
Reglamentas.
"""


def test_the_whole_header_goes_to_its_annex():
    main = parse(LAW).main
    assert [(a.num, a.header) for a in main.annexes] == [("1", "Lietuvos Respublikos Lietuvos banko įstatymo 1 priedas"),
                                                         ("2", "Lietuvos Respublikos Lietuvos banko įstatymo 2 priedas")]
    assert [b.text for b in main.annexes[0].blocks] == ["Prisiekiu Lietuvos Respublikai."]
    assert main.signature == ["RESPUBLIKOS PREZIDENTAS ALGIRDAS BRAZAUSKAS"]


def test_text_that_only_names_a_law_is_no_header():
    assert _named_header(["Lietuvos Respublikos", "Vyriausybė tvirtina tvarką.", "pagal įstatymo"]) == 0
    assert _named_header(["Kitas tekstas", "banko įstatymo"]) == 0
    assert _named_header(["1. Punktas.", "Lietuvos Respublikos", "Lietuvos banko", "įstatymo"]) == 3
