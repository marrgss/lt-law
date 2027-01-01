"""One order, several approved documents: an amendment is set aside only when it clearly names another one (D-027, B130)."""
import pytest

from ltlaw import crosscheck as cc
from ltlaw.currency import for_document, parse_amending_resolution
from ltlaw.parse import parse

HEAD = ("Suvestinė redakcija nuo 2022-07-01\n\nLietuvos Respublikos Vyriausybė\nNUTARIMAS\nDĖL ŽEMĖS PAĖMIMO TAISYKLIŲ PATVIRTINIMO\n"
        "2005 m. rugpjūčio 25 d. Nr. 924\nVilnius\nLietuvos Respublikos Vyriausybė nutaria:\n1. Patvirtinti pridedamas taisykles.\n"
        "2. Nustatyti, kad jos taikomos valstybei.\nMinistras Pirmininkas Algirdas Brazauskas\n")
STAMP = "PATVIRTINTA\nLietuvos Respublikos Vyriausybės\n2005 m. rugpjūčio 25 d. nutarimu Nr. 924\n"
A, B = "žemės paėmimo visuomenės poreikiams taisyklės", "žemės paėmimo visuomenės poreikiams projektų rengimo ir įgyvendinimo taisyklės"
POINTS = "I SKYRIUS\nBENDROSIOS NUOSTATOS\n1. Pirmas punktas nustato tvarką.\n2. Antras punktas nustato tvarką.\n3. Trečias punktas nustato tvarką.\n"
TEXT = (HEAD + STAMP + "ŽEMĖS PAĖMIMO VISUOMENĖS POREIKIAMS TAISYKLĖS\n" + POINTS
        + STAMP + "ŽEMĖS PAĖMIMO VISUOMENĖS POREIKIAMS PROJEKTŲ\nRENGIMO IR ĮGYVENDINIMO TAISYKLĖS\n" + POINTS)
ORDER = ("Lietuvos Respublikos Vyriausybė nutaria:\n"
         "Pakeisti Lietuvos Respublikos Vyriausybės 2005 m. rugpjūčio 25 d. nutarimą Nr. 924 „Dėl Žemės paėmimo taisyklių patvirtinimo“:\n"
         "1. Pakeisti 2 punktą ir jį išdėstyti taip:\n„2. Nustatyti, kad jos taikomos savivaldybei.“\n"
         "2. Pakeisti nurodytu nutarimu patvirtintas Žemės paėmimo visuomenės poreikiams taisykles:\n"
         "2.1. Pakeisti 1 punktą ir jį išdėstyti taip:\n„1. Naujas.“\n"
         "3. Pakeisti nurodytu nutarimu patvirtintas Žemės paėmimo visuomenės poreikiams projektų rengimo ir įgyvendinimo taisykles:\n"
         "3.1. Pakeisti 3 punktą ir jį išdėstyti taip:\n„3. Naujas.“\n")


def read(order: str, ours: str, text: str = TEXT):
    act = parse(text, ours)
    own = {a.label for s in act.segments if s is not act.main for a in s.articles}
    return for_document(parse_amending_resolution("105/2025-02-26", order, "2025-03-04", "2025-03-03"), act.documents, ours, own)


def points(law) -> list[str]:
    return sorted({x for ts in law.targets.values() for x in ts}, key=int)


def test_a_title_on_two_lines_is_read_whole():
    assert [t.lower() for t in parse(TEXT, B).documents] == [A, B]


@pytest.mark.parametrize("ours, changed", [(A, ["1"]), (B, ["3"])])
def test_two_documents_that_begin_alike_and_the_orders_own_point(ours, changed):
    law = read(ORDER, ours)
    assert points(law) == changed and not law.other_doc


def test_our_title_not_among_those_read_keeps_everything():
    law = parse_amending_resolution("105/2025-02-26", ORDER, "2025-03-04", "2025-03-03")
    assert points(for_document(law, ["VIENA TVARKA", "KITA TVARKA"], B)) == ["1", "2", "3"]


def test_an_order_about_another_document_only():
    order = ORDER[:ORDER.index("3. Pakeisti nurodytu")]
    assert read(order, B).other_doc and points(read(order, A)) == ["1"]


def test_an_item_that_names_no_document_stays_when_the_order_is_not_named_above_it():
    order = ("Lietuvos Respublikos Vyriausybė nutaria:\n1. Pakeisti 3 punktą ir jį išdėstyti taip:\n„3. Naujas.“\n"
             "2. Pakeisti nurodytu nutarimu patvirtintas Žemės paėmimo visuomenės poreikiams taisykles:\n2.1. Pakeisti 1 punktą ir jį išdėstyti taip:\n„1. Naujas.“\n")
    assert points(read(order, B)) == ["3"]


def test_the_opening_sentence_names_the_document():
    order = ("Lietuvos Respublikos Vyriausybė nutaria:\nPakeisti Žemės paėmimo visuomenės poreikiams projektų rengimo ir įgyvendinimo taisykles, "
             "patvirtintas Lietuvos Respublikos Vyriausybės 2005 m. rugpjūčio 25 d. nutarimu Nr. 924 „Dėl taisyklių patvirtinimo“:\n"
             "1. Pakeisti 3 punktą ir jį išdėstyti taip:\n„3. Naujas.“\n2. Pripažinti netekusiu galios 2 punktą.\n")
    assert points(read(order, B)) == ["2", "3"] and read(order, A).other_doc


def test_an_order_set_out_anew_but_for_one_of_its_documents():
    order = ("Lietuvos Respublikos Vyriausybė nutaria:\n1. Pakeisti Lietuvos Respublikos Vyriausybės 2005 m. rugpjūčio 25 d. nutarimą Nr. 924 „Dėl taisyklių“ "
             "ir jį išdėstyti nauja redakcija (Žemės paėmimo visuomenės poreikiams taisyklės {}).\n")
    for said in ("nauja redakcija nedėstomos", "nekeičiamos"):
        assert read(order.format(said), A).rewrite_own is None and read(order.format(said), B).rewrite_own == 1
    whole = order.replace(" (Žemės paėmimo visuomenės poreikiams taisyklės {})", "")
    assert read(whole, A).rewrite_own == 1 == read(whole, B).rewrite_own
    assert read(whole.replace("redakcija.", "redakcija (1 priedas nekeičiamas)."), A).rewrite_own == 1


def test_two_documents_set_out_anew_by_one_order():
    one = "{}. Pakeisti nurodytu nutarimu patvirtintas {} ir jas išdėstyti nauja redakcija (pridedama).\n"
    order = ("Lietuvos Respublikos Vyriausybė nutaria:\n" + one.format(1, "Žemės paėmimo visuomenės poreikiams taisykles")
             + one.format(2, "Žemės paėmimo visuomenės poreikiams projektų rengimo ir įgyvendinimo taisykles"))
    assert (read(order, A).rewrite_own, read(order, B).rewrite_own) == (1, 2)


def test_a_list_set_out_anew():
    law = parse_amending_resolution("290/2023-04-19", "Lietuvos Respublikos Vyriausybė nutaria:\n1. Pakeisti nurodytu nutarimu patvirtintą Mobilizacinių "
                                    "užduočių sąrašą ir jį išdėstyti nauja redakcija (pridedama).\n", "2023-04-22", "2023-04-21")
    assert law.rewrite_own == 1


def test_titles_told_apart_by_their_codes():
    docs = [f"ELEKTRONINIO MEDICINOS DOKUMENTO {c} „{n}“ DUOMENŲ RINKINIO APRAŠAS" for c, n in (("E025", "APSILANKYMAS"), ("E027", "SIUNTIMAS"))]
    law = parse_amending_resolution("V-616/2026-06-23", "ĮSAKYMAS\n1. Pakeičiu nurodytu įsakymu patvirtintą Elektroninio medicinos dokumento E025 „Apsilankymas“ "
                                    "duomenų rinkinio aprašą:\n1.1. Pakeičiu 6 punktą ir jį išdėstau taip:\n„6. Naujas.“\n", "2026-06-24", "2026-06-23")
    ours = [for_document(law, docs, d.lower()) for d in docs]
    assert points(ours[0]) == ["6"] and ours[1].other_doc


# --- the second reading ---

@pytest.mark.parametrize("ours, changed", [(A, ["1"]), (B, ["3"])])
def test_the_second_reading_takes_only_our_part(ours, changed):
    part, touched = cc.our_part(TEXT, ORDER, parse(TEXT, ours))
    assert touched and cc.crude_targets(part)[0] == changed


def test_the_second_reading_of_an_order_about_the_other_document():
    order = ORDER[:ORDER.index("1. Pakeisti 2 punktą")] + ORDER[ORDER.index("3. Pakeisti nurodytu"):]
    assert not cc.our_part(TEXT, order, parse(TEXT, A))[1]
    annex = order[:order.index("3.1.")].replace("projektų rengimo ir įgyvendinimo taisykles:", "taisykles ir priedą išdėstyti nauja redakcija.")
    assert cc.our_part(TEXT, annex, parse(TEXT, A))[1]  # an annex of ours: no point named, and still ours


def test_the_second_reading_when_our_title_is_not_in_capitals():
    text = TEXT.replace("ŽEMĖS PAĖMIMO VISUOMENĖS POREIKIAMS PROJEKTŲ\nRENGIMO IR ĮGYVENDINIMO TAISYKLĖS", "TARNAUTOJŲ pareigybių vertinimo METODIKA")
    order = ORDER.replace("Žemės paėmimo visuomenės poreikiams projektų rengimo ir įgyvendinimo taisykles", "Tarnautojų pareigybių vertinimo metodiką")
    assert cc.crude_targets(cc.our_part(text, order, parse(text, "tarnautojų pareigybių vertinimo metodika"))[0])[0] == ["3"]


def test_the_second_reading_leaves_a_single_document_alone():
    single = HEAD + STAMP + "ŽEMĖS PAĖMIMO VISUOMENĖS POREIKIAMS TAISYKLĖS\n" + POINTS
    assert cc.our_part(single, ORDER, parse(single)) == (ORDER, True)


def test_a_registers_note_takes_the_act_it_names_with_it():
    note = "TAR pastaba. Nauja redakcija\nNr. 786, 2024-07-31, paskelbta TAR 2024-07-31, i. k. 2024-13965\n"
    act = parse(TEXT.replace("jos taikomos valstybei.\n", "jos taikomos valstybei.\n" + note, 1), A)
    two = next(a for s in act.segments if s is not act.main for a in s.articles if a.label == "2")
    assert [(b.kind, b.text) for b in two.blocks[1:]] == [("editorial", note.strip().replace("\n", " "))]


def test_the_registers_list_of_annex_files_is_no_law_text():
    """Before the act's amendments the register lists its annexes' files; 63 rule sets had it as their last point's or annex's text."""
    listed = "Priedų pakeitimai:\n1 priedas (nauja redakcija pagal V-1483)\n2 priedas Paraiška T-2(2024)\n"
    single = HEAD + STAMP + "ŽEMĖS PAĖMIMO VISUOMENĖS POREIKIAMS TAISYKLĖS\n" + POINTS
    note = ("editorial", " ".join(listed.split("\n")).strip())
    last = parse(single.rstrip() + "\n" + listed).main.articles[-1]
    assert (last.blocks[-1].kind, last.blocks[-1].text) == note and not any("pakeitimai" in b.text for b in last.blocks[:-1])
    annex = parse(single.rstrip() + "\nTaisyklių\n1 priedas\nPARAIŠKOS FORMA\nPareiškėjo vardas\n" + listed).main.annexes
    assert len(annex) == 1 and [(b.kind, b.text) for b in annex[0].blocks][-2:] == [("para", "Pareiškėjo vardas"), note]


def test_annex_headers_that_name_the_document_another_way():
    """"… / priežiūros taisyklės 1 priedas" (TTSVPT) and "Statybos techninio reglamento / STR 1.01.08:2002 2 priedas"."""
    single = HEAD + STAMP + "ŽEMĖS PAĖMIMO VISUOMENĖS POREIKIAMS TAISYKLĖS\n" + POINTS.rstrip()
    a = parse(single + "\n______________\nŽemės paėmimo projektų ir jų\npriežiūros taisyklės 1 priedas\n(Paraiškos forma)\nVardas\nPavardė\n"
              "Statybos techninio reglamento\nSTR 1.01.08:2002 2 priedas\nKITI DOKUMENTAI\nĮstatymas\n").main
    assert [(x.num, x.title, [b.text for b in x.blocks]) for x in a.annexes] == [
        ("1", "(Paraiškos forma)", ["Vardas", "Pavardė"]), ("2", "KITI DOKUMENTAI", ["Įstatymas"])]
    assert a.annexes[0].header == "Žemės paėmimo projektų ir jų priežiūros taisyklės 1 priedas"
    law = parse("LIETUVOS RESPUBLIKOS\nAUGALŲ VEISLIŲ APSAUGOS\nĮSTATYMAS\n2001 m. lapkričio 22 d. Nr. IX-618\nVilnius\n1 straipsnis. Paskirtis\nĮstatymas nustato tvarką.\n"
                "Skelbiu šį Lietuvos Respublikos Seimo priimtą įstatymą.\nRESPUBLIKOS PREZIDENTAS VALDAS ADAMKUS\nLietuvos Respublikos augalų veislių\n"
                "apsaugos įstatymo priedas\nĮGYVENDINAMI EUROPOS SĄJUNGOS TEISĖS AKTAI\n1994 m. liepos 27 d. Tarybos reglamentas (EB) Nr. 2100/94.\n").main
    assert [(x.header, x.title) for x in law.annexes] == [("Lietuvos Respublikos augalų veislių apsaugos įstatymo priedas", "ĮGYVENDINAMI EUROPOS SĄJUNGOS TEISĖS AKTAI")]
