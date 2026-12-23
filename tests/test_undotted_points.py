"""Points whose raised digit was lost together with the closing dot (D-103): "162.1 Kai …" after 162.10 is point 162¹."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from ltlaw.parse import parse  # noqa: E402
from ltlaw.render import display_text, list_title  # noqa: E402

ADDED = "Papildyta punktu:\nNr. 1-136, 2017-05-22, paskelbta TAR 2017-05-25, i. k. 2017-08779\n"


def rules(body: str):
    act = parse("Suvestinė redakcija nuo 2024-01-01\nĮsakymas paskelbtas: Žin. 2012, Nr. 2-58\nLIETUVOS RESPUBLIKOS ENERGETIKOS MINISTRO\n"
                "ĮSAKYMAS\nDĖL TAISYKLIŲ PATVIRTINIMO\n1. Tvirtinu Taisykles (pridedama).\nEnergetikos ministras Vardenis Pavardenis\n"
                "PATVIRTINTA\nLietuvos Respublikos energetikos ministro\n2011 m. gruodžio 20 d. įsakymu Nr. 1-309\nĮRENGIMO TAISYKLĖS\n"
                "I SKYRIUS\nBENDROSIOS NUOSTATOS\n1. Pirmas.\n2. Antras.\n" + body)
    return {a.label: a for a in act.main.articles}


def test_a_raised_point_without_its_dot_is_a_point_of_its_own():
    """ELIĮT 162¹ (order 1-309), read as text of 162 with a second "162.1" in it until 2026-12-23."""
    a = rules("3. Atstumas turi būti:\n3.1. 0,1 m – tarp kabelių.\n3.2. 0,25 m – tarp kitų kabelių.\n"
              "3.1 Kai kabeliai klojami vamzdyje, gali būti klojami ir ryšių kabeliai.\n" + ADDED + "4. Ketvirtas.\n")
    assert list(a) == ["1", "2", "3", "3-1", "4"]
    assert [b.text for b in a["3"].blocks][-1] == "3.2. 0,25 m – tarp kitų kabelių." and not a["3"].notes
    assert a["3-1"].notes and [b.text for b in a["3-1"].blocks] == ["3.1 Kai kabeliai klojami vamzdyje, gali būti klojami ir ryšių kabeliai."]
    assert display_text(a["3-1"].blocks[0]).startswith("3.¹ Kai kabeliai")  # the same characters, the digit raised
    assert list_title(a["3-1"]).startswith("Kai kabeliai")


def test_its_own_sub_points_prove_it_too():
    """PMA 29¹ (order V-69): "29.1 Privalomojo …:" / "291.1. …"; and 8¹ of order V-997, "81 Jeigu …" with a note between."""
    a = rules("3. Pažymėjimas išduodamas, jeigu:\n3.1. išklausė programą.\n3.1 Kitiems dalyviams išduodamas, jeigu:\n31.1. išklausė kitą;\n"
              "31.2. atliko užduotį.\n" + ADDED + "4. Ketvirtas.\n41 Jeigu lovų mažiau:\nPunkto pakeitimai:\n"
              "Nr. V-2294, 2021-10-14, paskelbta TAR 2021-10-14, i. k. 2021-21510\n41.1. mokama A;\n42. Kitas.\n")
    assert list(a) == ["1", "2", "3", "3-1", "4", "4-1", "4-2"]
    assert [b.text for b in a["3-1"].blocks][1:] == ["31.1. išklausė kitą;", "31.2. atliko užduotį."]
    assert display_text(a["4-1"].blocks[0]) == "4¹ Jeigu lovų mažiau:"


def test_with_its_dot_only_when_the_point_has_that_sub_point_already():
    """SGGTPPTR 22¹ (order 3D-139): "22.1. Gėrimų …" after 22.3, added as a point."""
    a = rules("3. Aprašoma:\n3.1. rodikliai;\n3.2. kiekis.\n3.1. Taip pat gali būti nurodomas terminas.\n" + ADDED
              + "4. Ketvirtas.\n4.1. Papunktis.\n" + ADDED + "5. Penktas.\n")
    assert list(a) == ["1", "2", "3", "3-1", "4", "5"]
    assert display_text(a["3-1"].blocks[0]) == "3.¹. Taip pat gali būti nurodomas terminas."
    assert a["4"].blocks[1].num == "4.1"


def test_a_sub_point_typed_without_its_dot_stays_where_it_was():
    a = rules("3. Sąvokos:\n3.1 Asmuo – fizinis asmuo.\n3.2. Ženklas – ženklas.\n3.3 Kitos sąvokos – kaip įstatyme.\n" + ADDED
              + "4. Taikoma. \n4.1 Regioniniai centrai derina kainas.\n4.2. Taryba tvirtina.\n5. Penktas.\n5.1 lentelė\n6. Šeštas.\n")
    assert list(a) == ["1", "2", "3", "4", "5", "6"]
    assert display_text(a["3"].blocks[1]) == "3.1 Asmuo – fizinis asmuo."


def test_the_next_point_with_an_odd_dot():
    """STR 2.02.09 "12.* Bendruoju atveju …:" / "12.1. kambario;": read as text of point 11 until 2026-12-23."""
    a = rules("3.* Butas susideda iš:\n3.1. kambario;\n3.2. virtuvės.\n4 Inventorizacija atliekama:\n4.1. sveriant.\n5 Eilutė be punktų.\n5. Penktas.\n")
    assert list(a) == ["1", "2", "3", "4", "5"]
    assert a["3"].blocks[0].text == "3.* Butas susideda iš:" and list_title(a["3"]).startswith("Butas susideda")
    assert a["4"].blocks[-1].text == "5 Eilutė be punktų."
