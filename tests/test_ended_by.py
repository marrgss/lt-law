"""An ended act's pages link to the act that ends it, or that the same order approves, when this site has it."""
from ltlaw.render import ended_by, env

NOTE = ("Įsakymas netenka galios 2027-01-01: Lietuvos Respublikos aplinkos ministerija, Įsakymas Nr. D1-129, 2026-07-08, "
        "paskelbta TAR 2026-07-08, i. k. 2026-11645 Dėl statybos techninio reglamento STR 2.02.12:2026 „Pastatai“ patvirtinimo")
LAW = ("Įstatymas netenka galios 2027-01-01: Lietuvos Respublikos Seimas, Įstatymas Nr. XV-1072, 2026-06-25, paskelbta TAR "
       "2026-07-03, i. k. 2026-11525 Lietuvos Respublikos nekilnojamojo turto registravimo įstatymas")
STR = {"name": "STR 2.02.12:2026 „Pastatai“", "url": "https://x.lt/ta/2026-11645/", "number": "D1-129", "word": "įsakymas"}
NTR = {"name": "Nekilnojamojo turto registravimo įstatymas", "url": "https://x.lt/ta/2026-11525/", "number": "XV-1072", "word": None}
HERE = {"2026-11645": [STR], "2026-11525": [NTR]}


def line(e, past=False):
    return str(env.get_template("_ended.html").module.ending_act(e, past)).strip()


def test_the_order_that_ends_an_act_is_followed_to_what_it_approves():
    e = ended_by([NOTE], "104301MISAK000D1-91", HERE)
    assert e["acts"] == [STR]
    assert line(e) == ('Jį panaikina įsakymas Nr. D1-129; tuo pačiu įsakymu patvirtinta: '
                       '<a href="https://x.lt/ta/2026-11645/">STR 2.02.12:2026 „Pastatai“</a>.')


def test_a_law_that_ends_a_law_is_linked_itself():
    assert line(ended_by([LAW], "0961010ISTA00I-1539", HERE), past=True) == \
        'Jį panaikino <a href="https://x.lt/ta/2026-11525/">Nekilnojamojo turto registravimo įstatymas</a>.'


def test_nothing_is_said_without_the_register_code_of_an_act_here():
    assert ended_by([NOTE], "x", {}) is None and ended_by([], "x", HERE) is None and line(None) == ""
    assert ended_by([NOTE], "2026-11645", HERE) is None  # never to itself
    # another note about the act, with the code of an amending order: not an ending
    assert ended_by(["TAR pastaba. Įsakymas įsigalioja 2027-01-01, i. k. 2026-11645"], "x", HERE) is None
