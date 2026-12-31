"""Chapter lines written oddly in rule sets, and provisions repealed and then added anew (B108, B109; 2026-12-30)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from ltlaw.currency import _article_repealed  # noqa: E402
from ltlaw.parse import parse  # noqa: E402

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
NOTE = "Nr. D1-2, 2015-02-03, paskelbta TAR 2015-02-04, i. k. 2015-01234\n"


def rules(body: str):
    main = parse(HEAD + body).main
    return main, [(h.kind, h.num, h.title) for h in main.headings], {a.label: [b.text for b in a.blocks] for a in main.articles}


def test_a_full_stop_after_the_word_chapter():  # the STR family
    main, heads, arts = rules("I SKYRIUS. BENDROSIOS nuostatos\n1. Vienas.\nII skyrius. Nuorodos\n2. Du.\nIII SKYRIUS. Pagrindinės sąvokos\n"
                              "I skirsnis. Betonas\n3. Trys.\nII skirsnis. Armatūra\n4. Keturi.\n")
    assert heads == [("skyrius", "I", "BENDROSIOS nuostatos"), ("skyrius", "II", "Nuorodos"), ("skyrius", "III", "Pagrindinės sąvokos"),
                     ("skirsnis", "I", "Betonas"), ("skirsnis", "II", "Armatūra")]
    assert arts == {"1": ["1. Vienas."], "2": ["2. Du."], "3": ["3. Trys."], "4": ["4. Keturi."]}
    assert [h.num for h in main.articles[3].path] == ["III", "II"]


def test_figures_in_mixed_and_small_letters():
    _, heads, arts = rules("i. BENDROSIOS NUOSTATOS\n1. Vienas.\nIi. SUTARties ŠALYS\n2. Du.\niii. Pretenzijų pateikimo tvarka\n3. Trys.\n"
                           "IV . BAIGIAMOSIOS NUOSTATOS\n4. Keturi.\n")
    assert [h[1:] for h in heads] == [("I", "BENDROSIOS NUOSTATOS"), ("II", "SUTARties ŠALYS"), ("III", "Pretenzijų pateikimo tvarka"),
                                      ("IV", "BAIGIAMOSIOS NUOSTATOS")]
    assert all(len(v) == 1 for v in arts.values())


def test_chapters_go_on_when_an_amended_one_is_written_another_way():  # PRTPASKA, KBAT
    _, heads, arts = rules("I. BENDROSIOS NUOSTATOS\n1. Vienas.\nII SKYRIUS\nREIKALAVIMAI\n2. Du.\nIII. LAIKYMAS\n3. Trys.\n"
                           "PIRMASIS SKIRSNIS\nPRIĖMIMAS\n4. Keturi.\nIV. BAIGIAMOSIOS NUOSTATOS\n5. Penki.\n")
    assert [h[:2] for h in heads] == [("skyrius", "I"), ("skyrius", "II"), ("skyrius", "III"), ("skirsnis", "1"), ("skyrius", "IV")]
    assert arts["4"] == ["4. Keturi."]


def test_the_registers_note_on_a_title_makes_the_line_above_it_a_heading():  # VMIAMN, ANGANKKA
    main, heads, _ = rules("I. BENDROSIOS NUOSTATOS\n1. Vienas.\nII. Miškų inventorizacijos informacinė sistema ir jos duomenys\n"
                           "Pakeistas skyriaus pavadinimas:\n" + NOTE + "2. Du.\n3. Trys.\n")
    assert heads[1] == ("skyrius", "II", "Miškų inventorizacijos informacinė sistema ir jos duomenys")
    assert [n.label for n in main.headings[1].notes] == ["Pakeistas skyriaus pavadinimas"]


def test_what_is_no_heading_stays_as_printed():
    body = ("I. BENDROSIOS NUOSTATOS\n1. Prašyme nurodoma:\ni. vardas;\nii. adresas.\n2. Klasės\nvi. Didelės rizikos objektai\n3. Trys.\n"
            "II. SĄVOKOS\n4. Keturi.\n")
    _, heads, arts = rules(body)
    assert [h[1] for h in heads] == ["I", "II"]
    assert arts["1"] == ["1. Prašyme nurodoma:", "i. vardas;", "ii. adresas."]
    assert arts["2"] == ["2. Klasės", "vi. Didelės rizikos objektai"]  # tidied, taken by no heading: put back


def test_an_annex_keeps_its_lines():
    main, heads, _ = rules("I. BENDROSIOS NUOSTATOS\n1. Vienas.\n2. Du.\n3. Trys.\nBandymo taisyklių\n1 priedas\nFORMA\n"
                           "I skyrius. Duomenys\n1. Vardas\nii. ADRESAS\n2. Data\n")
    assert len(heads) == 1
    assert [b.text for b in main.annexes[0].blocks] == ["I skyrius. Duomenys", "1. Vardas", "ii. ADRESAS", "2. Data"]


def test_a_lost_digit_after_a_chapter_line():  # STR 2.05.15: 47, "8. 1 % …", 49
    points = "".join(f"{n}. Punktas {n}.\n" for n in range(1, 48))
    _, _, arts = rules("I. BENDROSIOS NUOSTATOS\n" + points + "II. BANGOS\n8. 1 % tikimybės bangų aukštis.\n49. Kitas.\n")
    assert arts["48"] == ["8. 1 % tikimybės bangų aukštis."] and arts["8"] == ["8. Punktas 8."]


GONE = "2. Neteko galios nuo {}\nPunkto naikinimas:\n" + NOTE


def test_a_point_repealed_and_added_anew_is_in_force():  # KET 76; SGGTPPTR 1¹, with the next chapter's line between
    for between in ("", "II. SĄVOKOS\n"):
        main, _, arts = rules("I. BENDROSIOS NUOSTATOS\n1. Vienas.\n" + GONE.format("2020-01-01") + between + "2. Naujas tekstas.\nPapildyta punktu:\n"
                              + NOTE.replace("D1-2", "D1-3") + "3. Trys.\n")
        two = main.articles[1]
        assert arts["2"] == ["2. Naujas tekstas."] and not two.duplicates and not _article_repealed(two)[0]
        assert two.notes[0].label == "Ankstesnis to paties numerio punktas neteko galios nuo 2020-01-01"
        assert len(two.all_refs()) == 2


def test_a_repeal_still_to_come_is_left_uncertain():
    two = rules("I. BENDROSIOS NUOSTATOS\n1. Vienas.\n" + GONE.format("2026-07-01") + "2. Kitas tekstas.\n3. Trys.\n")[0].articles[1]
    assert len(two.duplicates) == 1


LAW = """Suvestinė redakcija nuo 2026-10-01
Įstatymas paskelbtas: Žin. 1998, Nr. 61-1726, i. k. 0981010ISTAVIII-787
LIETUVOS RESPUBLIKOS
BANDYMO
Į S T A T Y M A S
1998 m. birželio 16 d. Nr. VIII-787
Vilnius
III SKYRIUS. PAGRINDINĖS TEISENOS TAISYKLĖS
1 SKIRSNIS. BENDROSIOS TAISYKLĖS
1 straipsnis. Pirmas
Tekstas.
2 straipsnis. Neteko galios nuo 2026-01-01
Straipsnio naikinimas:
Nr. XV-444, 2025-09-25, paskelbta TAR 2025-10-06, i. k. 2025-16796
2 straipsnis. Individualus tvarkymo organizavimas
1. Vykdydami pareigas, gamintojai:
1) privalo sudaryti sutartis.
Papildyta straipsniu:
Nr. XV-1031, 2026-06-11, paskelbta TAR 2026-06-20, i. k. 2026-11111
2 SKIRSNIS. TEISMINIS NAGRINĖJIMAS
3 straipsnis. Trečias
Tekstas.
"""


def test_an_article_repealed_and_added_anew_is_in_force():  # ATĮ 34⁶, GTK 25¹
    two = parse(LAW).main.articles[1]
    assert two.title == "Individualus tvarkymo organizavimas" and not two.duplicates and not _article_repealed(two)[0]
    assert [b.kind for b in two.blocks] == ["part", "point"]
    assert two.notes[0].label == "Ankstesnis to paties numerio straipsnis neteko galios nuo 2026-01-01"
    assert {r.nr for r in two.all_refs()} == {"XV-444", "XV-1031"}


def test_sections_numbered_in_figures_with_their_titles():  # KTĮ
    main = parse(LAW).main
    assert [(h.kind, h.num, h.title) for h in main.headings] == [
        ("skyrius", "III", "PAGRINDINĖS TEISENOS TAISYKLĖS"), ("skirsnis", "1", "BENDROSIOS TAISYKLĖS"),
        ("skirsnis", "2", "TEISMINIS NAGRINĖJIMAS")]
    assert main.articles[1].blocks[-1].text == "1) privalo sudaryti sutartis."


def test_a_repealed_sections_raised_figure():  # STR 1.05.01: "41 skirsnis" after section 4 is 4-1; UTPĮ: "91 skyrius" after IX
    _, heads, arts = rules("I SKYRIUS\nBENDROSIOS NUOSTATOS\nKETVIRTASIS SKIRSNIS\nLEIDIMAI\n1. Vienas.\n2. Du.\n41 skirsnis. Neteko galios nuo 2025-11-01\n"
                           "PENKTASIS SKIRSNIS\nTĘSIMAS\n3. Trys.\n")
    assert ("skirsnis", "4-1", "Neteko galios nuo 2025-11-01") in heads and list(arts) == ["1", "2", "3"]
    from ltlaw.parse import Heading, stub_number
    nine = [Heading("skyrius", "IX", "IŠVYKIMAS")]
    assert stub_number("91", "skyrius", nine) == "9-1"
    assert stub_number("10", "skyrius", nine) == "10" and stub_number("8", "skyrius", [Heading("skyrius", "VII", "")]) == "8"
    assert stub_number("30", "skyrius", [Heading("skyrius", "XXIX", "")]) == "30"


def test_a_chapter_whose_first_section_is_written_in_small_letters():  # PNPT
    _, heads, arts = rules("I. BENDROSIOS NUOSTATOS\n1. Vienas.\nII. PARDAVĖJO teisės ir PAREIGOS\nI. Bendrieji reikalavimai\n2. Du.\n"
                           "II. KITI REIKALAVIMAI\n3. Trys.\nIII. BAIGIAMOSIOS NUOSTATOS\n4. Keturi.\n")
    assert ("skyrius", "II", "PARDAVĖJO teisės ir PAREIGOS") in heads and ("skirsnis", "I", "Bendrieji reikalavimai") in heads
    assert arts == {"1": ["1. Vienas."], "2": ["2. Du."], "3": ["3. Trys."], "4": ["4. Keturi."]}


def test_a_section_line_in_a_hard_wrapped_text_stands_alone():  # PSĮ: "Nr. … (2013-06-28)" / "I skirsnis."
    from ltlaw.parse import _unwrap
    lines = ["Nr. XII-364, 2013-06-13, Žin., 2013, Nr. 68-3405 (2013-06-28)", "I skirsnis.", "Bendrieji nuostatai", "1", "straipsnis. Teisė jungtis",
             "Fiziniai asmenys turi teisę", "laisvai steigti sąjungas", "ir į jas stoti.", "IV skirsnis.", "Institucijos", "IV",
             "skirsnio pavadinimo pakeitimai:", "2", "straipsnis. Kita", "Kiti asmenys gali", "tai daryti", "taip pat."]
    assert _unwrap(lines) == ["Nr. XII-364, 2013-06-13, Žin., 2013, Nr. 68-3405 (2013-06-28)", "I skirsnis.", "Bendrieji nuostatai",
                              "1 straipsnis. Teisė jungtis", "Fiziniai asmenys turi teisę laisvai steigti sąjungas ir į jas stoti.", "IV skirsnis.",
                              "Institucijos", "IV skirsnio pavadinimo pakeitimai:", "2 straipsnis. Kita", "Kiti asmenys gali tai daryti taip pat."]


def test_a_hard_wrapped_reference_is_one_line():  # PSĮ: 13 articles read "Gali būti pasenęs", the law of 2013 in their text
    from ltlaw.parse import REF, _unwrap
    lines = ["1", "straipsnis. Teisė", "Asmenys turi teisę", "steigti sąjungas", "laisvai ir savo nuožiūra.", "Straipsnio pakeitimai:", "Nr.", "IX-1803,",
             "2003-11-03, Žin., 2003, Nr. 108-4816 (2003-11-19)", "Nr.", "XII-364, 2013-06-13,", "Žin., 2013, Nr. 68-3405 (2013-06-28)",
             "2", "straipsnis. Kita", "pagal", "šį", "įstatymą."]
    refs = [l for l in _unwrap(lines) if l.startswith("Nr.")]
    assert refs == ["Nr. IX-1803, 2003-11-03, Žin., 2003, Nr. 108-4816 (2003-11-19)", "Nr. XII-364, 2013-06-13, Žin., 2013, Nr. 68-3405 (2013-06-28)"]
    assert all(REF.match(r) for r in refs)


def test_a_reference_of_the_nineties_is_a_note_not_text():  # NotĮ, AAĮ and 10 more: "94.09.22" stood in 182 provisions' text
    from ltlaw.parse import REF, ref_day
    for line, nr, day in (("Nr. I-597, 94.09.22, Žin., 1994, Nr. 78-1463 (94.10.07)", "I-597", "1994-09-22"), ("Nr. I-640, 94.11.08., Žin., 1994, Nr.91-1764", "I-640", "1994-11-08"),
                          ("Nr. VIII-1900, 00.08.29, Žin., 2000, Nr.75-2267 (00.09.07)", "VIII-1900", "2000-08-29"), ("Nr. VIII-946, 1998.12.01, Žin., 1998, Nr.112-3099", "VIII-946", "1998-12-01"),
                          ("Nr. IX-230, 2001 03 27, Žin., 2001, Nr. 28-901", "IX-230", "2001-03-27")):
        m = REF.match(line)
        assert (m.group(1), ref_day(m.group(2))) == (nr, day)


def test_an_article_numbered_in_brackets_stands_alone():  # BK 9(1) beside 91; 33 articles of 15 laws were text of the one before
    act = parse("""Suvestinė redakcija nuo 2026-01-01
LIETUVOS RESPUBLIKOS
BANDYMO
ĮSTATYMAS
2001 m. sausio 5 d. Nr. IX-1
Vilnius
9 straipsnis. Išdavimas
1. Vienas.
9(1) straipsnis. Perdavimas pagal Europos arešto orderį
1. Asmuo perduodamas.
1(1). Neteko galios nuo 2013-01-01.
2. Kitas perduodamas pagal 9(1) straipsnį.
10 straipsnis. Kita
Tekstas.
""")
    assert [(a.label, a.title) for a in act.main.articles] == [("9", "Išdavimas"), ("9-1", "Perdavimas pagal Europos arešto orderį"), ("10", "Kita")]
    assert [b.num for b in act.main.articles[1].blocks] == ["1", "1-1", "2"]
    assert act.main.articles[1].blocks[2].text == "2. Kitas perduodamas pagal 9(1) straipsnį."


def test_an_article_line_with_a_slip_is_still_an_article():  # CPK 393, CK 1.101 and 6.354, ABĮ 26¹, ATĮ 7¹
    from ltlaw.parse import _slipped_articles as fix
    assert fix(["392 straipsnis. Sprendimas", "393 straipsnis Motinystės nustatymas"])[1] == "393 straipsnis. Motinystės nustatymas"
    assert fix(["1.100 straipsnis. Daiktai", "1. 101 straipsnis. Vertybiniai popieriai"])[1] == "1.101 straipsnis. Vertybiniai popieriai"
    assert fix(["6.353 straipsnis. A", "6.354 straipsnis Neteko galios nuo 2014-06-13."])[1] == "6.354 straipsnis. Neteko galios nuo 2014-06-13."
    assert fix(["26 straipsnis. A", "26¹ straipsnis. B", "26² straipsnis. C"])[1:] == ["26-1 straipsnis. B", "26-2 straipsnis. C"]
    assert fix(["152 straipsnis. A", "15³ straipsnis. B"])[1] == "15-3 straipsnis. B"
    assert fix(["7 straipsnis. A", "71 straipsnis Atliekų sąrašas"])[1] == "71 straipsnis. Atliekų sąrašas"
    for l in ("20 straipsnis Kita", "8 straipsnis Taikomas visiems.", "8 straipsnis ir kiti", "„8 straipsnis Kita", "81¹ straipsnis. Kita"):
        assert fix(["7 straipsnis. A", l])[1] == l  # not the next number, or a sentence, or quoted


def test_a_points_number_with_a_slip_is_still_a_point():  # LTŪGVPIT4 27, EĮPTA 56¹, LRGPPŠNA 15; 20 points stood under the one before
    _, _, arts = rules("1. Vienas.\n2. Antras.\n21.Papildytas punktas.\n3. Trečias.\n4..Jeigu yra ketvirtas.\n5. Penktas:\n9.Ne eilės tvarka.\n6.a) mažoji raidė.\n")
    assert list(arts) == ["1", "2", "2-1", "3", "4", "5"]
    assert list(rules("1. A a.\n2. B b.\n21. C c.\n22. D d.\n3.Trečias punktas.\n4. E e.\n")[2]) == ["1", "2", "2-1", "2-2", "3", "4"]  # PSNDBDPA 33 after 32²
    assert arts["4"] == ["4..Jeigu yra ketvirtas."] and arts["5"] == ["5. Penktas:", "9.Ne eilės tvarka.", "6.a) mažoji raidė."]


def test_a_hard_wrapped_title_ends_where_the_text_begins():  # VGTDĮ 4(1), a page without text; PSĮ 9
    from ltlaw.parse import _lines
    text = ("1\nstraipsnis. Paskirtis\nŠis įstatymas nustato\nturto\ndeklaravimą\nir kitą.\n4\nstraipsnis. Deklaracija\nDeklaraciją pateikia\ngyventojas.\n"
            "4(1)\nstraipsnis. Pažymų parengimas ir\nišdavimas\nBankai, kitos\nkredito įstaigos\nišduoda pažymas.\n")
    assert _lines(text) == ["1 straipsnis. Paskirtis", "Šis įstatymas nustato turto deklaravimą ir kitą.", "4 straipsnis. Deklaracija",
                            "Deklaraciją pateikia gyventojas.", "4-1 straipsnis. Pažymų parengimas ir išdavimas", "Bankai, kitos kredito įstaigos išduoda pažymas."]


def test_more_slips_in_a_points_number():  # PVMDKŠMA 80, STR 2.02.09 14 and 70
    _, _, arts = rules("1. Vienas.\n2. Du.\n3 . 12A laukelis „PVM suma“.\n4.* Patalpų aukščiai.\n5. Penki.\n")
    assert list(arts) == ["1", "2", "3", "4", "5"] and arts["4"] == ["4.* Patalpų aukščiai."]


def test_a_sentence_going_on_with_patvirtinta_is_no_stamp():  # LRKPKA: everything after point 13 was lost (points 14 to 31)
    _, _, arts = rules("1. Vienas.\n2. Stiprybės:\n2.1. Valstybinė strategija,\npatvirtinta Lietuvos Respublikos Seimo 1996 m. rugsėjo 25 d.\nnutarimu Nr. I-1550.\n3. Silpnybės.\n4. Galimybės.\n")
    assert list(arts) == ["1", "2", "3", "4"]


def test_an_annex_header_split_before_the_documents_own_word():  # 23 rule sets; their annexes had no page, 21 points read "Neaišku"
    body = "1. Vienas.\n2. Du.\n__________\nGeriamojo vandens tiekimo grandinės\nrizikos vertinimo ir valdymo reikalavimų\naprašo 1 priedas\nPASTATŲ SISTEMOS\n1. Ataskaita.\nTekstas.\n"
    main, _, arts = rules(body + "Geriamojo vandens tiekimo grandinės\nrizikos vertinimo ir valdymo reikalavimų\naprašo 2 priedas\nKITOS SISTEMOS\nEilutė.\n")
    assert arts == {"1": ["1. Vienas."], "2": ["2. Du."]} and not any(a.duplicates for a in main.articles)
    assert [(x.num, x.header, x.title) for x in main.annexes] == [
        ("1", "Geriamojo vandens tiekimo grandinės rizikos vertinimo ir valdymo reikalavimų aprašo 1 priedas", "PASTATŲ SISTEMOS"),
        ("2", "Geriamojo vandens tiekimo grandinės rizikos vertinimo ir valdymo reikalavimų aprašo 2 priedas", "KITOS SISTEMOS")]


def test_the_word_priedas_alone_is_an_annex_only_under_its_header():  # KTVLT; not an attached file's name or a form's field
    main, _, _ = rules("1. Vienas.\n2. Du.\n3. Trys.\nKelių transporto veiklos licencijavimo taisyklių\nPriedas\n(Ataskaitos forma)\nEilutė.\n")
    assert [x.header for x in main.annexes] == ["Kelių transporto veiklos licencijavimo taisyklių Priedas"]
    main, _, _ = rules("1. Vienas.\n2. Du.\n3. Trys.\nPridedama\nPriedas\nTeikiamas\n")
    assert main.annexes == [] and len(main.articles) == 3
    main, _, _ = rules("1. Vienas.\n2. Du.\n3. Trys.\nGyventojams išmokėtų išmokų, pažymos FR0471 formos užpildymo ir pateikimo taisyklių 2 priedas\nVALSTYBIŲ KODAI\nLT\n")
    assert [x.num for x in main.annexes] == ["2"]


def test_slips_in_a_series_of_sections():  # STR 2.05.21, STR 2.05.08: read as the text of the point before until 2026-12-31
    _, heads, arts = rules("I SKYRIUS\nBENDROSIOS NUOSTATOS\nPIRMASIS SKIRSNIS TIKSLAS\n1. Pirmas.\nantrasis SKIRSNIS TAIKYMO SRITIs\n2. Antras.\n"
                           "TREČIASIS SKIRSNIS. PROJEKTAVIMO METODAI\n3. Trečias.\nketvirtasis SKIRSNIS aplinkybės, kurios turi būti įvertintos\n4. Ketvirtas.\n5. Penktas.\n6. Šeštas.\n7. Septintas.\n8. Aštuntas.\n")
    assert [h[:2] for h in heads if h[0] == "skirsnis"] == [("skirsnis", "1"), ("skirsnis", "2"), ("skirsnis", "3"), ("skirsnis", "4")]
    assert arts["1"] == ["1. Pirmas."] and arts["2"] == ["2. Antras."]
    _, heads, arts = rules("I SKYRIUS. NUOSTATOS\nI SKIRSNIS. PLIENAS\n1. Pirmas.\n2. Antras.\nII. JUNGTYS SIJOSE\n3. Trečias.\nIII SKIRSNIS. KOLONOS\n4. Ketvirtas.\n"
                           "5. Penktas.\n6. Šeštas.\n7. Septintas.\n8. Aštuntas.\n")
    assert [h[1] for h in heads if h[0] == "skirsnis"] == ["I", "II", "III"] and arts["2"] == ["2. Antras."]


def test_a_chapter_after_a_repealed_one_or_after_a_colon():  # SRNA VII after V; ĮSEEBTDM IV after a line that lost its formula
    body = "I SKYRIUS\nBENDROSIOS NUOSTATOS\n1. Pirmas.\nII. SĄVOKOS\n2. Antras.\nIV. MOKSLO DARBAI\n3. Trečias.\n4. Ketvirtas.\n5. Penktas.\n6. Šeštas.\n7. Septintas.\n8. Aštuntas.\n"
    _, heads, arts = rules(body)
    assert [h[1] for h in heads] == ["I", "II", "IV"] and arts["2"] == ["2. Antras."]
    _, heads, arts = rules("I. BENDROSIOS NUOSTATOS\n1. Pirmas.\nII. ĮMOKOS\n2. Įmoka apskaičiuojama taip:\nIII. LIFTAI\n3. Trečias.\n4. Ketvirtas.\n5. Penktas.\n"
                           "6. Šeštas.\n7. Septintas.\n8. Aštuntas.\n")
    assert [h[1] for h in heads] == ["I", "II", "III"] and arts["2"] == ["2. Įmoka apskaičiuojama taip:"]


def test_a_stamp_with_its_edition_takes_ten_lines():  # EIDPPKET, KRSAŠPVA: short rules read as none
    stamp = "(Lietuvos Respublikos\naplinkos ministro\n2016 m. spalio 11 d.\nįsakymo Nr. D1-822\nredakcija)\n"
    text = HEAD.replace("BANDYMO TAISYKLĖS\n", stamp + "BANDYMO TAISYKLIŲ, TAIKOMŲ\nVISOMS ĮSTAIGOMS,\nREIKALAVIMAI\n") + "I SKYRIUS\nBENDROSIOS NUOSTATOS\n1. Pirmas.\n2. Antras.\n3. Trečias.\n"
    assert [a.label for a in parse(text).main.articles] == ["1", "2", "3"]


def test_a_printed_table_of_contents_is_no_list_of_chapters():  # KKTT: 157 lines, 116 chapters without a point
    entries = "I SKYRIUS. NUOSTATOS\nI skirsnis. Bendrosios sąlygos\nII skirsnis. 1420 mm vamzdžiai\nXLI skirsnis. Namelių krovimas\nII SKYRIUS. MEDIENA\nLiteratūra\nPakeitimų lapas\n"
    body = "I SKYRIUS. NUOSTATOS\nI skirsnis. Bendrosios sąlygos\n1. Pirmas.\n2. Antras.\nII skirsnis. 1420 mm vamzdžiai\nRąstai\n3. Trečias.\n" \
           "XLI skirsnis. Namelių krovimas\n4. Ketvirtas.\nII SKYRIUS. MEDIENA\n5. Penktas.\n6. Šeštas.\n7. Septintas.\n8. Aštuntas.\n"
    _, heads, arts = rules("TURINYS\n" + entries + body)
    assert [h[:2] for h in heads] == [("skyrius", "I"), ("skirsnis", "I"), ("skirsnis", "II"), ("skirsnis", "XLI"), ("skyrius", "II")]
    assert arts["2"] == ["2. Antras."] and list(arts) == [str(n) for n in range(1, 9)]


def test_documents_of_one_order_whose_titles_begin_alike():  # 1-128 (three), 1B-877: the order's own points were read instead
    stamp = "PATVIRTINTA\nLietuvos Respublikos energetikos ministro\n2024 m. liepos 2 d. įsakymu Nr. 1-128\nENERGIJOS GEOGRAFINĖS INFORMACINĖS SISTEMOS\n"
    pts = "I SKYRIUS\nBENDROSIOS NUOSTATOS\n" + "".join(f"{n}. {{0}} {n}.\n" for n in range(1, 10))
    text = HEAD.split("PATVIRTINTA")[0] + stamp + "SAUGAUS TVARKYMO TAISYKLĖS\n" + pts.format("Saugus") + stamp + "VEIKLOS TĘSTINUMO PLANAS\n" + pts.format("Planas") + \
        stamp + "NAUDOTOJŲ ADMINISTRAVIMO TAISYKLĖS\n" + pts.format("Naudotojas")
    for name, word in (("saugaus tvarkymo taisyklės", "Saugus"), ("veiklos tęstinumo planas", "Planas"), ("naudotojų administravimo taisyklės", "Naudotojas")):
        main = parse(text, "energijos geografinės informacinės sistemos " + name).main
        assert len(main.articles) == 9 and main.articles[0].blocks[0].text == f"1. {word} 1."
