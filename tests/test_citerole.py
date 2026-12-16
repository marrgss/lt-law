from ltlaw.citerole import role


def r(text):
    s = text.index("⟦"); e = text.index("⟧") - 1
    return role(text.replace("⟦", "").replace("⟧", ""), s, e)[0]


def test_roles_from_cue_words():
    assert r("Šio įstatymo nuostatos netaikomos, išskyrus ⟦5 straipsnyje⟧ numatytus atvejus.") in ("exception", "cases")
    assert r("Leidimai išduodami ⟦šio įstatymo 7 straipsnyje⟧ nustatyta tvarka.") == "procedure"
    assert r("Taikomos ⟦šio kodekso 40 straipsnio⟧ nuostatos.") == "applies"
    assert r("Įmonė turi atitikti ⟦5 straipsnyje⟧ nustatytus reikalavimus.") == "requirements"


def test_sanction_only_for_liability_and_penalties():
    assert r("Už šio straipsnio pažeidimą skiriama bauda, nustatyta ⟦šio kodekso 12 straipsnyje⟧.") == "sanction"
    # liability words that are not about a penalty for this clause
    assert r("Pareigūnai netraukiami materialinėn atsakomybėn, kai yra ⟦šio įstatymo 66 straipsnio 14 dalyje⟧ nustatytos sąlygos.") == "requirements"
    assert r("Jei gamintojas pagal ⟦46 straipsnio 1 dalį⟧ yra pavedęs gamintojo atsakomybę perimančiai organizacijai") != "sanction"
    assert r("nedaro poveikio įmonės civilinei atsakomybei pagal ⟦29 straipsnį⟧.") == "basis"
