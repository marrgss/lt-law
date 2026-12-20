import pytest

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


# Hand check 2026-12-17 (private/research/ROLE-CHECK.md): real clauses from the built site, each an error pattern the
# check found, or a right one the fixes must keep. "#n" is the line in private/research/role-check-2026-12-17.jsonl.


def test_applies_hand_check():
    assert r("aipsnio 6 dalyje nustatytą atvejį. Elektroninių pinigų įstaigai, kuriai išduota elektroninių pinigų įstaigos ribotos veiklos licencija, netaikomos šio įstatymo ⟦17, 22 ir 24 straipsnių⟧ nuostatos.") == 'exception'  # #71: 'netaikomos' is not 'taikomos'
    assert r("s atvejus, kai Tarnybos nustatyta tvarka ankstesnėms referencinio vaistinio preparato pakuotėms išpardavimo terminas netaikomas. Šis draudimas netaikomas pagal ⟦Farmacijos įstatymo 8 straipsnio 161 dalies⟧ nuostatas tiekiamiems lygiagrečiai importuojamiems vaistiniams preparatams.") == 'exception'  # #91: 'netaikomas pagal …'
    assert r("al riziką įvertintų pozicijų sumas, rizikos koeficientai taikomi visoms pozicijoms, jeigu tos pozicijos nėra atskaitomos iš nuosavų lėšų arba joms nėra taikoma ⟦72e straipsnio 5 dalies pirmoje pastraipoje⟧ nustatyta tvarka, laikantis šio reglamento 2 skirsnio nuostatų. Rizikos koeficientų taikymas grindžiamas priklauso nuo pozicijų klasės, kuriai pozicija yra pri") == 'exception'  # #68: 'nėra taikoma'
    assert r("2) ⟦Lietuvos Respublikos finansinio tvarumo įstatymo 1 straipsnio 2 dalyje⟧ nurodytas subjektas, kuriam taikomos Finansinio tvarumo įstatymo III skyriaus nuostatos;") != 'applies'  # #54: the 'taikomos … nuostatos' cue is about another provision
    assert r("Apskaičiuojant ⟦50a straipsnio 2 dalyje⟧ nurodytą KCCP, taikomos šios nuostatos:") != 'applies'  # #61: 'šios nuostatos' are the ones that follow
    assert r("tuose nurodytai suteikiančiajai institucijai, jeigu vienai iš veiklos rūšių, dėl kurios sudaroma sutartis, turėtų būti taikomos šio įstatymo nuostatos, skirtos ⟦šio įstatymo 15 straipsnio 1 dalies 1, 2 ir 3 punktuose⟧ nurodytai suteikiančiajai institucijai, o kitai – šio įstatymo nuostatos, skirtos šio įstatymo 15 straipsnio 1 dalies 4 ir 5 punktuose nurodytai suteikiančiaja") != 'applies'  # #81: D names the authority
    assert r("7. Turto vertinimo funkcijų perleidimui šio straipsnio 1 dalies 1 punkte nurodytam asmeniui mutatis mutandis taikomos ⟦šio įstatymo 14 straipsnio 1, 2, 3 ir 4 dalių⟧ nuostatos.") == 'applies'  # #52: mutatis mutandis taikomos ⟦…⟧ nuostatos
    assert r("3. Atliekant centrinės kredito unijos priežiūrą, taikomos ⟦Bankų įstatymo 64 straipsnio 5 dalies⟧ nuostatos.") == 'applies'  # #59: taikomos ⟦…⟧ nuostatos
    assert r("19. Nedarant poveikio šio straipsnio 22 daliai, europinei skaitmeninės tapatybės dėklei mutatis mutandis taikomas ⟦11 straipsnis⟧.") == 'applies'  # #77: mutatis mutandis taikomas ⟦…⟧
    assert r("1. ⟦Šio Įstatymo 26 straipsnio⟧ nuostatos taip pat taikomos:") == 'applies'  # #99: ⟦…⟧ nuostatos taip pat taikomos


def test_exception_hand_check():
    assert r("ė neviršija 30 000 Eur (trisdešimt tūkstančių eurų) (be pridėtinės vertės mokesčio), atliekant šiuos pirkimus, šio įstatymo reikalavimai, išskyrus šio įstatymo ⟦17 ir 96 straipsnius⟧, netaikomi.") == 'applies'  # #2: 'reikalavimai, išskyrus ⟦…⟧, netaikomi': those do apply
    assert r("1. Lietuvos Aukščiausiojo Teismo pirmininkas patikrina, ar prašymas dėl bylos atnaujinimo pateiktas nepažeidžiant ⟦šio Kodekso 457 straipsnio 1 ar 2 dalies ir 458 straipsnio⟧ reikalavimų, taip pat ar nėra atnaujintas bylos nagrinėjimas Europos žmogaus teisių teisme. Jeigu tokių pažeidimų yra arba bylos nagrinėjimas Europos žmogaus t") == 'requirements'  # #32: 'nepažeidžiant ⟦…⟧ reikalavimų': compliance
    assert r("2. Prokurorą atleisti iš tarnybos laikinojo nedarbingumo laikotarpiu ar atostogų metu, išskyrus ⟦šio Įstatymo 44 straipsnio 1 dalies⟧ 1–4, 11, 12 ir 14 punktuose nustatytus atvejus, draudžiama. Jeigu prokuroras atleidžiamas iš tarnybos pažeidžiant šią nuostatą, jo atleidimo diena laikoma kita") == 'exception'  # #4
    assert r("3. Nukrypstant nuo ⟦32 straipsnio 2 dalies, 30 straipsnio 5 dalyje⟧ nurodytais atvejais energinė vertė ir maistingųjų medžiagų kiekis ir (arba) XIII priedo B dalyje išvardytų referencinių suvartojamų kiekių procentinis dydis ga") == 'exception'  # #14: nukrypstant nuo
    assert r("ų sukakusiam vaikui. Vaikui, nesukakusiam 14 metų, vidutinės priežiūros priemonė gali būti skiriama išimtiniais atvejais, kai yra ⟦šio įstatymo 10 straipsnio 3 dalies 1 punkte⟧ nustatytas pagrindas.") != 'exception'  # spot check: 'išimtiniais' = exceptional


def test_procedure_hand_check():
    assert r("mą taip pat privaloma pateikti tais atvejais, kai bendra turima akcijų ir tiesiogiai ar netiesiogiai turimų finansinių priemonių suteikiamų balsų suma pasiekia ⟦šio įstatymo 15 straipsnio 1 dalyje⟧ nustatytas balsų ribas, jas peržengia didėjimo ar mažėjimo tvarka, atitinkamai įgijus ar perleidus akcijas ir (ar) tiesiogiai ar netiesiogiai turimas finansine") != 'procedure'  # #126: 'didėjimo ar mažėjimo tvarka' = in increasing order
    assert r("Jei leidimo verstis vaistų gamyba turėtojas prašo padaryti kurio nors detalaus aprašo pakeitimus, kaip nurodyta ⟦41 straipsnio 1 dalies a ir b punktuose⟧, laiko tarpas, reikalingas su šiuo prašymu susijusiai procedūrai, turi būti ne ilgesnis kaip 30 dienų. Išimtiniais atvejais šis terminas gali būti pratęstas ik") != 'procedure'  # #136: the procedure noun is far away
    assert r("1. Nutarimo administracinio nusižengimo byloje kopija (nuorašas) per tris darbo dienas nuo nutarimo priėmimo dienos išsiunčiama ⟦šio kodekso 573 straipsnio 1 dalyje⟧ nustatyta tvarka ar išduodama asmeniui, dėl kurio nutarimas priimtas, nukentėjusiajam, o šio kodekso 615 straipsnio 2 dalyje nurodytais atvejais – ir instituci") == 'procedure'  # #103
    assert r("b) įstaigos specialus anticiklinis rezervas sudaro ne daugiau kaip 1,25 % bendros pagal riziką įvertintų pozicijų sumos, apskaičiuotos pagal ⟦Reglamento (ES) Nr. 575/2013 92 straipsnio 3 dalį⟧.") == 'procedure'  # #386: 'apskaičiuotos pagal ⟦…⟧'
    assert r("11.13. laikytis ⟦Reglamento (ES) 2016/679 28 straipsnio 2 ir 4 dalyse⟧ nurodytų kito duomenų tvarkytojo pasitelkimo sąlygų pagal duomenų valdytojo sprendimą;") != 'procedure'  # spot check: 'tvarkytojo' = controller


def test_deadline_hand_check():
    assert r("c) terminų suderinimo ir ⟦3 straipsnyje⟧ pateiktų terminų apibrėžčių performulavimo atsižvelgiant į vėlesnius aktus dėl įstaigų ir susijusių klausimų;") != 'deadline'  # #153: 'terminų apibrėžčių' = terms (words)
    assert r("Nukrypstant nuo šios dalies pirmos pastraipos, kai šio straipsnio 1 ir 2 dalys taikomos Europos Centriniam Bankui, kaip nurodyta ⟦šio reglamento 4 straipsnio 2 punkto i papunktyje⟧, terminas „kitos institucijos“ reiškia bet kurią iš šios dalies pirmoje pastraipoje išvardytų institucijų, išskyrus nacionalines kompetentingas institucijas, k") != 'deadline'  # #170: 'terminas „…“' = a term (word)
    assert r("4. Kremavimo įmonė, kuri nutraukia kremavimo veiklą, ⟦šio įstatymo 14 straipsnio 2 dalyje⟧ nurodytus dokumentus, kurių saugojimo terminas nėra pasibaigęs, tolesniam saugojimui turi perduoti Lietuvos Respublikos dokumentų ir archyvų įstatymo nustatyta") != 'deadline'  # #198: the storage term is not in D
    assert r("2. ⟦5 straipsnio⟧ tikslais taikomos šios terminų apibrėžtys:") != 'deadline'  # spot check: 'terminų apibrėžtys'
    assert r("1. Jeigu pareiškėjas ar jo atstovas pateikia rašytinį prašymą ir sumoka už termino pratęsimą nustatytą mokestį, ⟦šio Įstatymo 18 straipsnio 4 dalyje, 19 straipsnio 3 dalyje, 20 straipsnio 1 dalyje, 22 straipsnio 1 dalyje, 31 straipsnio 1 dalyje, 334 straipsnio 1 ir 2 dalyse⟧ nustatyti terminai gali būti vieną kartą pratęsti, bet ne ilgiau kaip 2 mėnesiams nuo pirminio termino pabaigos dienos.") == 'deadline'  # #155
    assert r("raipsnio 1 dalies 1, 2 ar 3 punkte, arba sprendimą gautą turto tyrimo išvadą grąžinti papildyti turto tyrimą atlikusiai institucijai, jeigu dar nėra pasibaigęs ⟦šio įstatymo 5 straipsnio 5 dalyje⟧ nustatytas maksimalus turto tyrimo terminas.") == 'deadline'  # #199: 4 words between D and 'terminas'
    assert r("ministratorius centrinio mokesčių administratoriaus nustatyta tvarka baudų už administracinį nusižengimą sumokėjimą gali išdėstyti ne daugiau kaip 2 metams nuo ⟦Administracinių nusižengimų kodekso 675 straipsnio 2 dalyje⟧ numatyto baudos sumokėjimo termino dienos. Tokiu atveju jų mokėjimas išdėstomas mokesčių administratoriaus sprendimu, kuris priimamas laikantis Europos Sąjungo") == 'deadline'  # #434: '⟦…⟧ numatyto baudos sumokėjimo termino'


def test_requirements_hand_check():
    assert r("3. Valstybės narės užtikrina, kad kompetentingai reguliavimo institucijai būtų suteikti su ⟦4 straipsnio 1 dalyje⟧ apibūdinta nacionaline sistema susijusioms jos pareigoms vykdyti būtini teisiniai įgaliojimai. Tuo tikslu valstybės narės užtikrina, kad nacionalinėje sistemoj") != 'requirements'  # #249: D describes the system, the duties are P's
    assert r("eglamentuojama prieiga prie sistemos infrastruktūros ir nustatyti reikalavimai rinkos dalyviams, siekiantiems tapti sistemos nariais. Šis aprašas turi atitikti ⟦šio įstatymo 66 straipsnio 3 dalyje⟧ nustatytus reikalavimus.") == 'requirements'  # #213
    assert r("d) institucija, į kurią kreipiamasi, padarė išvadą, kad institucija pareiškėja nepateikė informacijos, kuri yra būtina pagal ⟦13 straipsnio 1 dalį⟧;") == 'requirements'  # #352: 'būtina pagal ⟦…⟧'


def test_definition_hand_check():
    assert r("20. Taryba gali apibrėžti bei tirti ir kitas rinkas ar ⟦Taisyklių 19 punkte⟧ nurodytų rinkų segmentus, atsižvelgiant į rinką sudarančius rinkos segmentus, teisės aktų pasikeitimus ar kitus objektyvius kriterijus, laikantis Taisyklėse nu") != 'definition'  # #264: the verb 'apibrėžti'
    assert r("2. Gamintojo apibrėžtas matavimo priemonės, naudojamos ⟦šio įstatymo 16 straipsnio 1 dalyje⟧ nurodytose teisinio metrologinio reglamentavimo srityse, normines veikimo sąlygas užtikrina energijos tiekimo įmonės arba fiziniai ir (arba) juridiniai asmenys") != 'definition'  # #272: 'Gamintojo apibrėžtas', across a comma
    assert r("3. ŪGRIS steigimo pagrindas – ⟦Lietuvos Respublikos veterinarijos įstatymo 16 straipsnis⟧.") == 'basis'  # #294: 'steigimo pagrindas – ⟦…⟧'
    assert r("edicininis tyrimas, išskyrus klinikinį vaistinių preparatų tyrimą, klinikinį tyrimą su medicinos priemone ir veiksmingumo tyrimą, su gyvais žmonėmis. Ši sąvoka ⟦šio įstatymo 1 straipsnio 2 dalyje⟧ nurodytuose šio įstatymo straipsniuose, jų dalyse ir punktuose vartojama šioje dalyje ir Reglamento (ES) 2017/745 2 straipsnio 45 punkte arba Reglamento (ES) 2") != 'definition'  # #299: 'Ši sąvoka': P's own term
    assert r("2. Europos patentas, kurio išradimo apibrėžties vertimas buvo paskelbtas pagal ⟦šio įstatymo 79 straipsnį⟧, laikomas ab initio negaliojančiu Lietuvos Respublikoje, jeigu šiam Europos patentui buvo įregistruotas bendras galiojimas pagal Reglamentą (ES) Nr. 1257/2012.") != 'definition'  # spot check: patent claims
    assert r("3) tarpuskaitos narys – tarpuskaitos narys, kaip apibrėžta ⟦Reglamento (ES) Nr. 648/2012 2 straipsnio 14 punkte⟧;") == 'definition'  # #252
    assert r("a) pranešėjo arba asmens, laikomo pranešėju pagal ⟦25 straipsnio 2 dalies b punktą, 25 straipsnio 6 dalį arba 25 straipsnio 7 dalį⟧, arba gavėjo, arba abiejų, priklausomai nuo atitinkamų kompetentingų institucijų sprendimo arba, jei tai neįvykdoma, pagal b punktą;") == 'definition'  # #374: 'laikomo pranešėju pagal ⟦…⟧'


def test_cases_hand_check():
    assert r(" kad Sąjungos registre prašomas ŽNLMKV skaičius, neviršijantis kitų valstybių narių nepanaudotos viso 2026–2030 m. laikotarpio kompensuojamojo kiekio, nurodyto ⟦šio reglamento 59aa straipsnio 1 dalyje⟧ ir esančio ES ŽNLMKV pagrindinėje sąskaitoje, dalies, būtų pervestas į valstybės narės LULUCF atitikties sąskaitą, jei prašančioji valstybė narė pagal Reglamen") != 'cases'  # #322: 'pagrindinėje' = main
    assert r("5. Kai apskaičiuodama pagal riziką įvertintų KIS pozicijų sumą (1 lygio KIS) įstaiga taiko ⟦132a straipsnyje⟧ nurodytus metodus ir kuri nors iš 1 lygio KIS pagrindinių pozicijų yra pozicija, kurią sudaro kito KIS investiciniai vienetai arba akcijos (2 lygio KIS), pagal") != 'cases'  # #329: 'pagrindinių' = underlying
    assert r("51) patronuojamoji įmonė – patronuojamoji įmonė, kaip apibrėžta Direktyvos 2013/34/ES 2 straipsnio 10 punkte ir ⟦22 straipsnyje⟧, įskaitant visas pagrindinės patronuojančiosios įmonės patronuojamosios įmonės patronuojamąsias įmones;") != 'cases'  # #345: 'pagrindinės' = ultimate
    assert r(" sumoms padengti (išskyrus atvejus, kai įskaitoma mokesčių mokėtojo prašymu), tačiau nėra kliūtis taikyti mokestinės prievolės užtikrinimo priemones, nurodytas ⟦šio Įstatymo 95 straipsnyje⟧, arba pagrindas jas naikinti.") != 'cases'  # #336: 'pagrindas' belongs to the next phrase
    assert r("amosi 59, 60 ir 61 straipsniais, gali patikrinti arba gali būti valstybių narių įpareigotos patikrinti, ar yra subrangovams taikytinų pašalinimo pagrindų pagal ⟦57 straipsnį⟧. Tokiais atvejais perkančioji organizacija reikalauja, kad ekonominės veiklos vykdytojas pakeistų subrangovą, kurio atžvilgiu atlikto patikrinimo rezultatai ro") == 'cases'  # #391: 'pašalinimo pagrindų pagal ⟦…⟧'
    assert r("Vertindami infrastruktūros spragas, ENTSO-E, ENTSO-G ir ENNOH savo analizę pagrindžia pagal ⟦12 straipsnį⟧ nustatytais scenarijais, laikosi principo „svarbiausia – energijos vartojimo efektyvumas“ ir pirmenybės tvarka apsvarsto visus atitinkamus alternatyvius sprend") != 'cases'  # spot check: 'pagrindžia' is a verb
    assert r("ėl vaisingumo išsaugojimo paslaugos teikimo. Informuoto paciento sutikime nurodytas sutikimas naudoti embrionus embriono donorystei arba nesutikimas tai daryti ⟦šio įstatymo 10 straipsnio 8 dalyje⟧ nurodytais atvejais sveikatos apsaugos ministro nustatyta tvarka gali būti atšauktas bet kuriuo metu iki šio įstatymo 10 straipsnio 8 arba 9 dalyje nurodytų ap") == 'cases'  # #302


def test_basis_hand_check():
    assert r("savininkė yra valstybė ar savivaldybė, regionų plėtros tarybas, Europos teritorinio bendradarbiavimo grupes ir viešuosius juridinius asmenis, veikiančius pagal ⟦Civilinio kodekso 2.46 straipsnio 3 dalyje⟧ nurodytą teisės aktą arba Lietuvos Respublikos Seimo priimtu teisės aktu patvirtintus įstatus, ar registruojant tęsiančių veiklą juridinių asmenų pakeistus ste") == 'scope'  # #392: 'pagal ⟦…⟧ nurodytą teisės aktą'
    assert r("2. 29 straipsnio ir, jei laikoma reikalinga, ⟦28 straipsnio⟧ tikslais ESMA palengvina ir koordinuoja kompetentingų institucijų ir trečiųjų valstybių atitinkamų priežiūros institucijų bendradarbiavimo susitarimų rengimą. ") != 'basis'  # #366: '⟦…⟧ tikslais' is a purpose
    assert r("ikį pagal 3 skyrių apskaičiuodama pagal riziką įvertintų pozicijų sumas 92 straipsnio 4 dalies a ir g punktų tikslais ir, kai aktualu, tikėtino nuostolio sumas ⟦36 straipsnio 1 dalies d punkte ir 62 straipsnio d punkte⟧ nurodyto skaičiavimo tikslais. Visais kitais atvejais, tais tikslais, įstaiga gali atsižvelgti į netiesioginio kredito užtikrinimo poveikį apskaičiuodama pagal") != 'basis'  # #389: 'skaičiavimo tikslais'
    assert r("2. Tarnybos darbuotojai, vadovaudamiesi ⟦Reglamento (ES) 2017/625 8 straipsnio 1 dalimi⟧, užtikrina iš fizinių ar juridinių asmenų gautos informacijos, sudarančios komercinę paslaptį, konfidencialumą.") == 'basis'  # #350
    assert r("io padidinimą pagal Reglamento (ES) 2018/842 6 straipsnio 3 dalies antrą pastraipą ir po to atitinkamai pakeitus skaičius, nurodytus sprendime, priimtame pagal ⟦Reglamento (ES) 2018/842 4 straipsnio 3 dalį⟧, vyriausiasis administratorius ES II priedo MITKV bendro kiekio sąskaitoje sukuria atitinkamą skaičių MITKV.") == 'basis'  # #356: 'sprendime, priimtame pagal ⟦…⟧'


def test_sanction_hand_check():
    assert r("4) profesinės civilinės atsakomybės draudimo liudijimą arba informaciją apie ⟦šio įstatymo 183 straipsnyje⟧ nurodytų išimčių taikymą.") != 'sanction'  # #402: 'civilinės atsakomybės' past the window's edge
    assert r("3. Valstybės narės gali, laikydamosi ⟦8 straipsnio⟧, nuspręsti, kad atsakomybę už atliekų tvarkymo, organizavimą turi iš dalies arba visiškai prisiimti produkto, iš kurio susidarė atliekos, gamintojai ir kad tok") != 'sanction'  # #420: producer responsibility
    assert r("nizacijoms, pagal šios dalies antrą pastraipą reikalaujančioms teikiant pasiūlymus naudoti kitas nei elektronines ryšio priemones, tenka atsakomybė už tai, kad ⟦84 straipsnyje⟧ nurodytoje atskiroje ataskaitoje būtų nurodytos šio reikalavimo priežastys. Prireikus perkančiosios organizacijos atskiroje ataskaitoje nurodo priežastis, kodė") != 'sanction'  # #436
    assert r("b) ar toks sustabdymas arba nutraukimas galėtų turėti reikšmingų neigiamų pasekmių valstybės narės, kuri pranešė apie savo pagrįstą nesutikimą pagal ⟦26 straipsnio 8 dalį⟧, fiskalinei atsakomybei;") != 'sanction'  # #440
    assert r("4. ⟦Reglamento (ES) 2019/943 5 straipsnio 1 dalyje⟧ nurodyta rinkos dalyvio atsakomybė už disbalansą gali būti netaikoma tik šiame įstatyme ir (ar) Atsinaujinančių išteklių energetikos įstatyme nustatytais atvej") != 'sanction'  # #442: balance responsibility
    assert r(", jeigu leidimas saugoti CO2 panaikinamas pagal šio įstatymo 8 straipsnio 5 dalį, iki bus išduotas naujas leidimas saugoti CO2, o jeigu saugykla uždaroma pagal ⟦šio įstatymo 12 straipsnio 1 dalies 3 punktą⟧, iki atsakomybė bus perduota pagal šio įstatymo 13 straipsnio 4 dalį, jeigu buvo įvykdyti šio įstatymo 15 straipsnyje nurodyti finansiniai įpareigojimai.") != 'sanction'  # #443
    assert r("5. Kai atsakomybė už ⟦4 straipsnio 1 ir 2 dalyse⟧ nurodytą slėginę įrangą ar agregatus tenka importuotojams, jie užtikrina, kad laikymo ir transportavimo sąlygos nepakenktų jų atitikčiai I priede nustatytiems ") != 'sanction'  # #444
    assert r("orderis neskiriamas, – apie priimtą sprendimą neskirti apsaugos nuo smurto orderio, sprendimo neskirti apsaugos nuo smurto orderio apskundimo tvarką, nustatytą ⟦šio įstatymo 9 straipsnio 1 dalyje⟧, taip pat apie atsakomybę už piktnaudžiavimą smurto artimoje aplinkoje pavojų patiriančių asmenų teisėmis;") != 'sanction'  # #437: 'atsakomybę' belongs to the next item
    assert r("2. Asmenys, privalantys teikti 6, 8 ir ⟦9 straipsnyje⟧ nurodytus duomenis, atsako už tai, kad agentūrai ir, jei reikalaujama, nacionalinėms reguliavimo institucijoms būtų laiku pateikti išsamūs ir tikslūs duom") != 'sanction'  # spot check: 'atsako už tai, kad' = is responsible
    assert r("9. Nuolatinės srovės linija prijungto elektros jėgainių parko modulio atsako RJND režimu bandymai atliekami pagal ⟦Reglamento (ES) 2016/631 48 straipsnio 3 dalį⟧.") != 'sanction'  # spot check: 'atsako' = response
    assert r("⟦Šio kodekso 6.302 straipsnyje⟧ nurodyti asmenys atsako už žalą, atsiradusią dėl klaidinančios reklamos, jeigu neįrodo, kad paskleista informacija atitinka tikrovę ir kad dėl informacijos tur") == 'sanction'  # spot check: liability for damage
    assert r("ksmus. Jeigu šių psichologų prašoma atlikti objektų tyrimą ir pateikti išvadą arba paaiškinimus jų kompetencijos klausimais, jie įspėjami dėl atsakomybės pagal ⟦Lietuvos Respublikos baudžiamojo kodekso 235 straipsnį⟧ už melagingos išvados ar paaiškinimo pateikimą.") == 'sanction'  # #404
    assert r("v) už ⟦20 straipsnio⟧ pažeidimus – 0,8 % jo bendros metinės apyvartos pagal paskutines turimas valdymo organo patvirtintas finansines ataskaitas arba 1 000 000 EUR, o tose valstybės") == 'sanction'  # #423
    assert r("1. Atsakomybė už ⟦šio įstatymo 24 straipsnyje⟧ nurodytus pažeidimus taikoma juridiniams asmenims, juridinių asmenų padaliniams, kitoms užsienio organizacijoms ir jų padaliniams; šie pažeidimai nagrinėjami, ") == 'sanction'  # #447


@pytest.mark.xfail(strict=True, reason="known misses left after the 2026-12-17 fixes")
@pytest.mark.parametrize("text, op, wrong", [
    ("lims, kurias eksploatuoja skirtingi ūkio subjektai (veiklos vykdytojai), leidime nurodoma konkreti kiekvieno ūkio subjekto (veiklos vykdytojo) atsakomybė pagal ⟦Taisyklių 14 punkte⟧ nurodytą deklaraciją.", '!=', 'sanction'),  # #422: 'atsakomybė pagal ⟦…⟧' here is a duty, not liability
    ("10. Visiems ⟦4 straipsnio 4 ir 5 dalyse⟧ nurodytiems atliekų vežimams taikomas reikalavimas sudaryti sutartį tarp vežimą organizuojančio asmens ir gavėjo dėl atliekų naudojimo. Jei gavėjas nėra įrengi", '!=', 'requirements'),  # #233: D names the shipments; the requirement is P's
    ("2) kai bepiločio orlaivio skrydis vykdomas nepaisant ⟦šio įstatymo 5 straipsnio 3 dalyje⟧ nustatyto draudimo;", '!=', 'exception'),  # #20: 'nepaisant ⟦…⟧ nustatyto draudimo' = in breach of D's ban
    ("b) jeigu ⟦1 straipsnio 2 dalyje⟧ nurodytuose teisėkūros procedūra priimamuose aktuose terminas, per kurį kompetentingos institucijos turi pasiekti susitarimą, nenustatytas, ir įvyksta viena iš", '!=', 'procedure'),  # #113: 'teisėkūros procedūra' is not D's procedure
    ("ėtojas šio straipsnio 29 dalyje, kai konkursas organizuotas vadovaujantis šiuo straipsniu, ar 221 straipsnio 9 dalyje, kai konkursas organizuotas vadovaujantis ⟦šio įstatymo 221 straipsniu⟧, nustatytais terminais negauna statybą leidžiančio dokumento ar leidimo gaminti elektros energiją. Laikotarpis pažeidimams pašalinti negali būti ilgesnis kaip ", '!=', 'deadline'),  # #178: the deadlines belong to the earlier reference
])
def test_known_misses(text, op, wrong):
    assert r(text) != wrong


# Fresh check 2026-12-17 (private/research/ROLE-CHECK-FRESH.md, role-check-fresh-2026-12-17.jsonl): round 2 fixes,
# 2026-12-20. Relative clauses and conditions are not "applies"/"exception"; explicit cues before "pagal".
def test_fresh_check_round2():
    assert r("c) kuriems taikomas ⟦35 straipsnis⟧;") == "scope"  # app18
    assert r("2. Įpareigotieji subjektai gali tvarkyti asmens duomenis, kuriems taikomas ⟦Reglamento (ES) 2016/679 9 straipsnis⟧, jeigu:") == "scope"  # app21
    assert r("3) visų profesijų, kurioms Lietuvos Respublikoje yra taikomas ⟦šio įstatymo 9 straipsnio 8 dalis⟧, sąrašas;") == "scope"  # app47
    assert r("Jei taikomas ⟦428e straipsnis⟧, įstaigos į šios dalies pirmos pastraipos g punkte nurodytas gautinas sumas") == "cases"  # app37
    assert r("3. Taikant ⟦19 straipsnį⟧, pirmininkas pasiūlo sprendimą sušaukti nepriklausomą komisiją") == "cases"  # app45
    assert r("1. Ketindama taikyti ⟦šio įstatymo 10 straipsnio⟧ nuostatas, kompetentinga institucija") == "cases"  # app17
    assert r("3. Kai ⟦116 straipsnis⟧ netaikomas, kompetentingos valdžios institucijos, prižiūrinčios įstaigą,") == "cases"  # exc09
    assert r("pertvarkytinam subjektui, kuriam nėra taikomas ⟦Reglamento (ES) Nr. 575/2013 92a straipsnis⟧ ir kuris priklauso grupei") == "scope"  # exc07
    assert r("iš transporto priemonių ir prietaisų išimtas baterijų atliekas pagal ⟦65 straipsnį⟧.") != "exception"  # exc11: removed
    assert r("vykdoma turint leidimą ir nepažeidžiant ⟦šio įstatymo 9 straipsnio 1 dalyje⟧ nurodytų veiklos, susijusios su nuodingosiomis medžiagomis, vykdymo sąlygų") == "requirements"  # exc44
    assert r("Nukentėjusysis atsako pagal ⟦šio kodekso 224 straipsnio 2 dalį⟧.") == "sanction"  # bas12
    assert r("2) vidutinės pajamos, nurodytos ir apskaičiuotos pagal šio įstatymo ⟦17 ir 18 straipsnius⟧, tenkančios vienam") == "procedure"  # bas17
    assert r("Jeigu pasibaigia ne ilgesnis kaip 10 metų terminas, nustatytas pagal ⟦Taisyklių 101 punktą⟧, o kitos") == "deadline"  # bas20
    assert r("kurioms netaikoma kontrolė įvežant į Sąjungą, kaip reikalaujama pagal ⟦47 straipsnio 1 dalį⟧, ir kurioms") == "requirements"  # bas19
    assert r("Motyvuotą pasiūlymą įvesti tiesioginį valdymą ⟦šio įstatymo 2 straipsnio 2 dalies 5 punkte⟧ nustatytu pagrindu, kai") == "cases"  # bas30
    # kept: an exemption D grants, a D that applies mutatis mutandis, "pagrindinės" is not a ground
    assert r("k) gyvūnų ir prekių, kuriems pagal ⟦48 straipsnį⟧ netaikomas 47 straipsnis.") == "exception"
    assert r("Jei valstybė narė taiko išimtį pagal ⟦32 straipsnį⟧, ji apie savo sprendimą praneša") == "exception"
    assert r("atostogos, kurioms mutatis mutandis taikomos ⟦šio kodekso 133 straipsnio 2 dalies⟧ nuostatos.") == "applies"  # #72
    assert r("4. Kiekvienas PSO bent kartą per metus atlieka ⟦42 straipsnio 4 dalyje⟧ nurodyto pagrindinės dispečerinės funkcijų") != "cases"
