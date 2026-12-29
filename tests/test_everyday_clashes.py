"""A root shared by two words of different meaning must not bring the wrong law's words into a question (2026-12-29)."""
import pathlib
import re

import pytest

from ltlaw import questions as Q

E = Q.everyday(pathlib.Path(__file__).resolve().parents[1] / "scope" / "everyday.yaml")


def added(question: str) -> str:
    """The law's words a question gets: as questionWords in worker-mcp/index.js."""
    ws = re.findall(r"[a-z]+", question.lower().translate(Q.FOLD))
    have = {"=" + w for w in ws} | {Q.root(w) for w in ws if w not in Q.SKIP}
    return "; ".join(law for when, law in E["words"] if any(set(p) <= have for p in when))


@pytest.mark.parametrize("question, law", [
    ("Kam privalomas viešųjų pirkimų specialisto pažymėjimas?", "pirkėjas"),  # pirkti
    ("Ar darbo sutartis turi būti sudaryta raštu?", "radinys"),               # rastas
    ("Kiek žmonių gali gyventi viename kambaryje?", "sutuoktinis"),           # žmona
    ("Kokios yra atliekų rūšys?", "bendrojo naudojimo objektai"),             # rūsys
    ("Nesant testamento kas paveldi turtą?", "nėštumas"),                     # nėščia
    ("Kas gali kreiptis dėl pripažinimo neveiksniu?", "netinkamos kokybės"),  # neveikia
])
def test_another_words_twin_adds_nothing(question, law):
    assert law not in added(question)


@pytest.mark.parametrize("question, law", [
    ("Noriu pirkti butą", "pirkėjas"), ("Nusipirkau telefoną", "pirkėjas"), ("Rastas daiktas gatvėje", "radinys"), ("Ar žmona atsako už skolas?", "sutuoktinis"),
    ("Kam priklauso rūsys daugiabutyje?", "bendrojo naudojimo objektai"), ("Ar galima atleisti nėščią darbuotoją?", "nėštumas"), ("Neveikia nauja skalbimo mašina", "netinkamos kokybės"),
])
def test_the_word_itself_still_does(question, law):
    assert law in added(question)
