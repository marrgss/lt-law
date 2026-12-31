"""The amendments listed under a provision are notes, never the law's words (B121)."""
from ltlaw.parse import _whole_notes, parse

HEAD = "Suvestinė redakcija nuo 2020-01-01\nLIETUVOS RESPUBLIKOS\nBANDYMO\nĮSTATYMAS\n1999 m. sausio 5 d. Nr. VIII-1000\nVilnius\n"
RULING = "Lietuvos Respublikos Konstitucinis Teismas, Nutarimas\n"
LAST = "2 straipsnis. Pabaiga\nTekstas.\n"


def _one(body):
    a = parse(HEAD + "1 straipsnis. Teisė\n1. Asmuo turi teisę.\n" + body + LAST).main.articles
    assert [x.label for x in a] == ["1", "2"]
    said = [b.text for b in a[0].blocks if b.kind != "editorial"]
    return said, [b.text for b in a[0].blocks if b.kind == "editorial"], [r.nr for r in a[0].all_refs()]


def test_a_ruling_among_the_amendments_does_not_end_the_list():  # CPK 268, CK 3.194, PNTAĮ 15 ("98.10.27")
    for day in ("2006-09-21, Žin., 2006, Nr. 102-3957 (2006-09-26)", "2006 09 21, Žin., 2006, Nr. 102-3957 (2006 09 26)", "98.10.27, Žin., 1998, Nr.95-2642 (98.10.30)"):
        said, aside, refs = _one(f"Straipsnio pakeitimai:\n{RULING}{day}\nNr. XI-1480, 2011-06-21, Žin., 2011, Nr. 85-4126 (2011-07-13)\n")
        assert said == ["1. Asmuo turi teisę."] and refs == ["XI-1480"] and aside == [RULING.strip() + " " + day]
    first, last = "Nr. X-1, 2007-01-11, Žin., 2007, Nr. 8-315 (2007-01-20)\n", "Nr. X-2, 2008-01-11, Žin., 2008, Nr. 8-315 (2008-01-20)\n"
    said, aside, refs = _one(f"Straipsnio pakeitimai:\n{first}{RULING}2007-06-07, Žin., 2007, Nr. 65-2529 (2007-06-12)\n{last}")
    assert said == ["1. Asmuo turi teisę."] and refs == ["X-1", "X-2"] and len(aside) == 1


def test_a_list_with_a_ruling_only_and_a_ruling_without_a_list():
    for label in ("Straipsnio pakeitimai:\n", ""):
        said, aside, refs = _one(f"{label}{RULING}2013-11-15, Žin., 2013, Nr. 119-6005 (2013-11-20)\n")
        assert said == ["1. Asmuo turi teisę."] and refs == [] and len(aside) == 1


def test_an_act_without_a_number_in_the_list():  # the Constitution, 125
    said, aside, refs = _one("Straipsnio pakeitimai:\nNr. X-572, 2006-04-25, Žin., 2006, Nr. 48-1701 (2006-04-29), i. k. 1061010ISTA000X-572\n"
                             "2013-11-13, Žin., 2013, Nr. 118-5946 (2013-11-16), i. k. 113100PPRANRG135946\n"
                             "Nr. KT2-N1/2014, 2014-01-24, paskelbta TAR 2014-01-24, i. k. 2014-00478\n")
    assert said == ["1. Asmuo turi teisę."] and refs == ["X-572", "KT2-N1/2014"] and len(aside) == 1


def test_a_note_cut_over_lines_or_without_its_colon():  # PRVVA, RBTINTAĮ 11, FĮ 24¹, BPK 38 ("pakeitimai:\\")
    whole = ["Punkto pakeitimai:", "Nr. D1-734, 2020-12-03, paskelbta TAR 2020-12-03, i. k. 2020-26008"]
    assert _whole_notes(["Punkto", "pakeitimai:", "Nr.", "D1-734,", "2020-12-03, paskelbta TAR 2020-12-03, i. k. 2020-26008"]) == whole
    assert _whole_notes(["Punkto pakeitimai", whole[1]]) == _whole_notes(["Punkto pakeitimai:\\", whole[1]]) == whole
    assert _whole_notes(["Papildyta punktu", whole[1]])[0] == "Papildyta punktu:"


def test_the_laws_own_words_stay():
    text = ["Punkto", "pakeitimai skelbiami registre.", "Nr.", "Asmuo pateikia dokumentus pagal įsakymą", "Nr. 5 (toliau – Taisyklės), 2020 m.", "Įstatymo pakeitimai", "2. Kita dalis."]
    assert _whole_notes(text) == text
    said, aside, refs = _one("2. Taikomas įstatymas (Žin., 2011, Nr. 38-1805).\n3. Lietuvos Respublikos Konstitucinis Teismas, nagrinėdamas bylą, priima nutarimą.\n")
    assert len(said) == 3 and not aside and not refs


def test_the_second_reading_names_a_note_left_in_the_text():
    from ltlaw import crosscheck
    text = HEAD + "1 straipsnis. Teisė\n1. Asmuo turi teisę.\nNr. XII-912, 2014-06-05, paskelbta TAR 2014-06-16, i. k. 2014-07641\n" + LAST  # ABĮ 25: no label at all
    f = [x for x in crosscheck.reading(text, parse(text)) if x.code == "note-inside"]
    assert len(f) == 1 and f[0].where == ["1"] and not f[0].hold
    text = text.replace("Nr. XII-912, 2014", "Straipsnio pakeitimai:\nNr. XII-912, 2014")
    assert not [x for x in crosscheck.reading(text, parse(text)) if x.code == "note-inside"]


def test_a_registers_note_inside_a_rule_sets_list():  # NTR 10¹, NPVAT 6: laws had this, rule sets did not
    rules = ("Suvestinė redakcija nuo 2026-01-01\nĮsakymas paskelbtas: Žin. 2010, Nr. 15-344, i. k. 1102330ISAK0000D1-1\nLIETUVOS RESPUBLIKOS APLINKOS MINISTRO\nĮSAKYMAS\n"
             "DĖL BANDYMO TAISYKLIŲ PATVIRTINIMO\n2010 m. sausio 31 d. Nr. D1-1\nVilnius\n1. Tvirtinu Bandymo taisykles (pridedama).\nAplinkos ministras Vardenis Pavardenis\nPATVIRTINTA\n"
             "Lietuvos Respublikos aplinkos ministro\n2010 m. sausio 31 d. įsakymu Nr. D1-1\nBANDYMO TAISYKLĖS\n1. Taisyklės nustato tvarką.\n2. Tvarka taikoma visiems.\nPapildyta punktu:\n"
             "TAR pastaba. 2 p. nuostatos įsigalioja nuo 2022 m. sausio 1 d.\nNr. D1-734, 2020-12-03, paskelbta TAR 2020-12-03, i. k. 2020-26008\n3. Kitas punktas.\n"
             "Punkto pakeitimai:\nNr. D1-3, 2016-03-30, paskelbta TAR 2016-03-31, i. k. 2016-06738\nTAR pastaba. Taikoma nuo 2021 m.\nNr. D1-4, 2019-11-20, paskelbta TAR 2019-11-29, i. k. 2019-19120\n4. Pabaiga.\n")
    a = parse(rules).main.articles
    assert [x.label for x in a] == ["1", "2", "3", "4"] and [len(x.all_refs()) for x in a] == [0, 1, 2, 0]
    assert [sum(b.kind != "editorial" for b in x.blocks) for x in a] == [1, 1, 1, 1] and [sum(b.kind == "editorial" for b in x.blocks) for x in a] == [0, 1, 1, 0]
