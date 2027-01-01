"""An act's title as we put it together: the capital of a proper name, and "patvirtintas" agreeing with the document (B127)."""
from ltlaw.render import approved_by, capitals_of, law_title


def test_the_register_says_whether_a_name_keeps_its_capital():
    assert law_title("Darbo kodeksas", "Lietuvos Respublikos darbo kodekso patvirtinimo, įsigaliojimo ir įgyvendinimo įstatymas") == "Lietuvos Respublikos darbo kodeksas"
    assert law_title("Lietuvos banko įstatymas", "Lietuvos Respublikos Lietuvos banko įstatymas") == "Lietuvos Respublikos Lietuvos banko įstatymas"
    assert law_title("Seimo statutas", "Lietuvos Respublikos\xa0Seimo statutas") == "Lietuvos Respublikos Seimo statutas"
    assert law_title("Civilinis kodeksas", "Lietuvos Respublikos civilinio kodekso patvirtinimo įstatymas") == "Lietuvos Respublikos civilinis kodeksas"
    assert law_title("Konstitucija", "") == "Lietuvos Respublikos Konstitucija"


def test_the_genitive_keeps_the_names_inner_capitals():
    assert capitals_of("lietuvos kariuomenės rūdninkų karinio poligono įstatymo", "Lietuvos kariuomenės Rūdninkų karinio poligono įstatymas") == \
        "Lietuvos kariuomenės Rūdninkų karinio poligono įstatymo"
    assert capitals_of("darbo kodekso", "Darbo kodeksas") == "Darbo kodekso"
    assert capitals_of("įstatymo „dėl užsieniečių teisinės padėties“", "Įstatymas „Dėl užsieniečių teisinės padėties“") == "Įstatymo „Dėl užsieniečių teisinės padėties“"


def test_approved_agrees_with_the_document():
    for name, form in (("Miško žemės pavertimo kitomis naudmenomis ir kompensavimo už pavertimą kitomis naudmenomis tvarkos aprašas", "patvirtintas"),
                       ("Specialieji kvalifikaciniai reikalavimai Lietuvos nacionalinės Martyno Mažvydo bibliotekos vadovams", "patvirtinti"),
                       ("Reikalavimai gamtinių dujų skirstymo sistemos balansavimo taisyklėms", "patvirtinti"),
                       ("Pagrindiniai organizaciniai reikalavimai, funkcijos ir pareigos, susijusios su duomenų mainais ir eksploatavimo saugumu", "patvirtinti"),
                       ("Kai kurių kategorijų darbuotojų, turinčių teisę į pailgintas atostogas, sąrašas ir šių atostogų trukmės aprašas", "patvirtinti"),
                       ("Kelių eismo taisyklės", "patvirtintos"), ("Investicijų grąžos normos nustatymo metodika", "patvirtinta"),
                       ("Naudojimosi vietine bendrojo naudojimo sistema taisyklės", "patvirtintos")):
        assert approved_by(name) == form, name
