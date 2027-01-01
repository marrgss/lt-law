"""A point's number alone on its line belongs to the text under it (B125)."""
from ltlaw.parse import parse
from ltlaw.points import _numbers_alone

HEAD = """Suvestinė redakcija nuo 2026-01-01
Įsakymas paskelbtas: Žin. 2010, Nr. 15-344, i. k. 1102330ISAK0000D1-1
LIETUVOS RESPUBLIKOS APLINKOS MINISTRO
ĮSAKYMAS
DĖL BANDYMO TAISYKLIŲ PATVIRTINIMO
2010 m. sausio 31 d. Nr. D1-1
Vilnius
1. Tvirtinu Bandymo taisykles (pridedama).
Aplinkos ministras Vardenis Pavardenis
PATVIRTINTA
Lietuvos Respublikos aplinkos ministro
2010 m. sausio 31 d. įsakymu Nr. D1-1
BANDYMO TAISYKLĖS
"""


def read(body):
    return {a.label: [b.text for b in a.blocks] for a in parse(HEAD + body).main.articles}


def test_the_next_points_number_alone():  # ĮLRVPJKT 16 / 17, PNDFYDRT 2 / 3
    got = read("1. Taisyklės nustato tvarką.\n2. Tvarka taikoma visiems.\n3.\nPareigūnas patikrina krovinių dokumentus ir lydraščius.\n3.1. pirma, ar jie yra;\n4. Pabaiga.\n")
    assert list(got) == ["1", "2", "3", "4"] and got["2"] == ["2. Tvarka taikoma visiems."]
    assert got["3"] == ["3. Pareigūnas patikrina krovinių dokumentus ir lydraščius.", "3.1. pirma, ar jie yra;"]


def test_its_subpoints_numbers_may_stand_alone_too():  # RSPAT 23
    got = _numbers_alone(["22. Tvarka.", "23.", "Tikrinamas asmuo privalo:", "23.1. sudaryti galimybes;", "23.2.", "pateikti dokumentus;", "24. Kita."])
    assert got[:2] == ["22. Tvarka.", "23. Tikrinamas asmuo privalo:"]


def test_figures_of_tables_and_repeated_or_jumping_numbers_stay():
    for lines in (["2. Tvarka.", "3", "Sukurto naujo produkto įvertinimas"],                          # a table: no dot (RMTEPEKA)
                  ["2. Tvarka.", "7.", "Sukurto naujo produkto įvertinimas"],                         # not the next number
                  ["2. Tvarka.", "3.", "Pirmas skaičiavimas čia", "2. Kita.", "3.", "Antras skaičiavimas čia"],  # counts anew (GAAPT)
                  ["2. Tvarka.", "3.", "Specializuotos priežiūros rodikliai", "3.1.", "Asmenų skaičius"],         # a numbered table (SPPTASCA)
                  ["2. Tvarka.", "8. Eilutė.", "9.", "Mirčių skaičius iš viso", "4. Duomenų teikėjai teikia."],    # a row, then the rules go on
                  ["2. Tvarka.", "3.", "25", "µg/l"], ["2. Tvarka.", "3."]):
        assert _numbers_alone(lines) == lines or [x.strip() for x in _numbers_alone(lines)] == lines


def test_the_list_of_amendments_keeps_its_entries():  # ASPPAA: 51 amendments, 16 left; the text looked as if it lacked V-1106
    entry = "{}.\nLietuvos Respublikos sveikatos apsaugos ministerija, Įsakymas\nNr. V-{}, 2025-12-09, paskelbta TAR 2025-12-09, i. k. 2025-20{}\nDėl įsakymo pakeitimo\n"
    body = "1. Taisyklės nustato tvarką.\n2. Tvarka taikoma visiems.\n3.\nPareigūnas patikrina krovinių dokumentus ir lydraščius.\n4. Pabaiga.\nPakeitimai:\n"
    a = parse(HEAD + body + "".join(entry.format(n, 100 + n, 100 + n) for n in range(1, 9)))
    assert [x.label for x in a.main.articles] == ["1", "2", "3", "4"]
    assert [x["nr"] for x in a.amendments] == [f"V-{100 + n}" for n in range(1, 9)]
