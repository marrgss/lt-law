"""A coming text is printed once (D-105): the real cases in small."""
import html
import re

from ltlaw.newwording import QUOTED, coming, place
from ltlaw.parse import Block
from ltlaw.render import env

LONG = " ".join(f"žodis{i}" for i in range(200))


def b(anchor, text, kind="part"):
    return Block(kind, None, text, anchor=anchor)


def run(today, future):
    return coming(today, future, lambda x: x.text)


def clean(h):
    """The coming words alone."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<del>.*?</del>", "", h))).split())


def test_only_what_changes_in_a_long_text():  # /ta/0981010ISTAVIII-971/str/33/
    today = [b("d1", "1. Direktorius:"), b("d1-p5", "5) atsižvelgdamas į ekstremaliosios situacijos sukeltą pavojų gyventojams, priima sprendimą;", "point"), b("d2", "2. " + LONG)]
    r = run(today, [today[0], b("d1-p5", "5) atsižvelgdamas į ekstremaliosios situacijos sukeltą ar keliamą pavojų gyventojams, priima sprendimą;", "point"), today[2]])
    assert not r["whole"] and r["n"] == 1 and not r["marks"]
    assert r["paras"] == [{"kind": "point", "what": "keičiasi", "anchor": "d1-p5", "place": "1 dalies 5 punktas",
                           "html": "5) atsižvelgdamas į ekstremaliosios situacijos sukeltą <ins>ar keliamą</ins> pavojų gyventojams, priima sprendimą;"}]


def test_a_short_text_whole_with_its_changes_marked():
    r = run([b("d1", "1. Terminas yra 5 darbo dienos nuo prašymo gavimo."), b("d2", "2. Kita.")],
            [b("d1", "1. Terminas yra 10 darbo dienų nuo prašymo gavimo."), b("d2", "2. Kita.")])
    assert r["whole"] and r["marks"] and [x["what"] for x in r["paras"]] == ["keičiasi", ""]
    # one kept word between two changed ones goes with them; the words that go say so without the tags too
    assert r["paras"][0]["html"] == "1. Terminas yra <del>[buvo: 5 darbo dienos]</del> <ins>10 darbo dienų</ins> nuo prašymo gavimo."


def test_new_removed_and_rewritten_paragraphs():
    old = [b("d1", "1. " + LONG), b("d2", "2. " + LONG.replace("žodis", "senas")), b("d3", "3. Tarnyba tvarko registrą."), b("d4", "4. Trumpa <b> dalis.")]
    r = run(old, [old[0], b("d2", "2. Neteko galios nuo 2029-07-01."), b("d3", "3. Tarnyba tvarko registrą."), b("d5", "5. Visai naujas sakinys apie kitką.")])
    assert [(x["what"], x["anchor"]) for x in r["paras"]] == [("keičiasi", "d2"), ("nebelieka", "d4"), ("naujas tekstas", "")]
    assert r["paras"][0]["html"] == "<ins>2. Neteko galios nuo 2029-07-01.</ins>"  # the old one stands above, linked
    assert r["paras"][1]["html"] == "<del>4. Trumpa &lt;b&gt; dalis.</del>"
    point = run([b("", "85. Mokymus organizuoja institucijos.")], [b("", "85. Prieš ženklinant dezinfekuoti.")])["paras"]  # a rule's point itself has no anchor
    assert [x["what"] for x in point] == ["keičiasi"]
    gone = run([old[0], old[1]], [old[0]])["paras"][0]
    assert gone["what"] == "nebelieka" and gone["html"].endswith(" […]</del>") and len(gone["html"]) < QUOTED + 20


def test_every_coming_paragraph_is_printed_or_stands_above():
    old = [b("d1", "1. " + LONG)] + [b(f"d1-p{i}", f"{i}) atvejis numeris {i} su paaiškinimu {i * 7};", "point") for i in range(1, 9)]
    new = [old[0], old[2], b("d1-p1-1", "1¹) įterptas atvejis;", "point"), old[1], *old[4:8], b("d1-p8", "8) atvejis numeris 8 su kitu paaiškinimu 56.", "point"), b("", "Pastraipa.", "para")]
    r = run(old, new)
    said = {clean(x["html"]) for x in r["paras"] if x["what"] != "nebelieka"} | {x.text for x in old}
    assert all(x.text in said for x in new)
    assert r["paras"][-1]["place"] == "1 dalies 8 punkte" or r["whole"]


def test_places():
    x = [b("d2-1", "2¹. A"), b("d2-1-p3", "3) b"), b("", "pastraipa"), b("d3", "3. C"), b("", "pastraipa"), b("p42.1", "42.1. d")]
    assert [place(x, i) for i in range(6)] == ["", "2¹ dalies 3 punktas", "2¹ dalies 3 punkte", "", "3 dalyje", ""]


def test_the_page_prints_it_once():
    src = env.loader.get_source(env, "article.html")[0]
    part = src[src.index('{% if future.text %}'):]
    part = part[:part.index("{% elif future.other_article %}")] + "{% endif %}"
    today = [b("d1", "1. " + LONG), b("d2", "2. Terminas yra 5 darbo dienos nuo dokumentų gavimo.")]
    text = run(today, [today[0], b("d2", "2. Terminas yra 9 darbo dienos nuo dokumentų gavimo.")])
    out = env.from_string(part).render(future={"text": text, "title_new": "Naujas", "title_was": "Senas"}, act={"u": {"gen": "straipsnio"}})
    seen = " ".join(re.sub(r"<[^>]+>", "", out).split())
    assert "Keičiasi tik šios vietos (1); visų kitų šio straipsnio vietų žodžiai lieka tokie patys kaip aukščiau" in seen
    assert "Keičiasi (dabar): 2. Terminas yra [buvo: 5] 9 darbo dienos nuo dokumentų gavimo." in seen and 'href="#d2"' in out
    assert "„Naujas“ (dabar – „Senas“)" in seen and "žodis5" not in seen
