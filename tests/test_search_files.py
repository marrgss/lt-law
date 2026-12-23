"""The files the Worker's search reads in place (2026-12-23: searches ran over its CPU limit): acts.txt, the small definition
files, the number of an act's text files. bin/check_mcp.mjs checks the Worker's side of them against a built site."""
import json

from ltlaw import api, definitions


def row(key, name, url="https://x.lt/ta/2016-23709/", **more):
    return {"key": key, "abbr": key.upper(), "abbreviation": None, "cite": key.upper(), "name": name, "url": url, "n": 1, **more}


ROWS = [row("dk", "Darbo kodeksas", genitive="Lietuvos Respublikos darbo kodekso"),
        row("pvmi", "Pridėtinės vertės mokesčio įstatymas", "https://x.lt/ta/1020010ISTA00IX-751/", abbreviation="PVMĮ"),
        row("bdar", "Reglamentas „BDAR“ – 100 %", "https://x.lt/es/32016R0679/", names=["GDPR"]),
        row("dir", "Direktyva dėl darbo laiko", "https://x.lt/es/31993L0104/"),
        row("dk-2", "Darbo kodeksas")]


def parts():
    t = api.acts_table(ROWS)
    assert t.isascii()
    head, names, words, starts, rows = t.split("\n\n")
    assert names.split("\n") == sorted(names.split("\n")) and words.split("\n") == sorted(words.split("\n"))
    return head, {x: int(i) for x, i in (line.split("\t") for line in names.split("\n"))}, dict(line.split("\t") for line in words.split("\n")), starts, rows


def test_acts_table_rows_are_those_of_acts_json():
    _, _, _, starts, rows = parts()
    for i, a in enumerate(ROWS):
        at = int(starts[8 * i:8 * i + 8])
        assert json.loads(rows[at:].split("\n", 1)[0]) == a


def test_acts_table_names():
    head, names, words, _, _ = parts()
    assert names["dk"] == names["!dk"] == names["@dk"] == names["=darbo kodeksas"] == 0  # the first act of two with one name
    assert names["@dk-2"] == 4
    assert names["=lietuvos respublikos darbo kodekso"] == names["=darbo kodekso"] == 0
    assert names["~pvm"] == names["!pvmi"] == 1 and "~d" not in names
    assert names["/2016-23709"] == 0 and names["/1020010ista00ix-751"] == 1
    assert names["gdpr"] == names["#2016/679"] == names["#679/2016"] == 2 and "!gdpr" not in names
    assert names["#1993/104"] == names["#93/104"] == names["#104/93"] == 3
    assert names["=reglamentas %201e%bdar%201c% %2013% 100 %0025%"] == 2  # as `ascii` in the Worker
    assert words["darbo"] == "0,3,4" and "del" not in words
    assert head.split() == ["darb", "kodeks"]  # in over a quarter of the names


def test_definition_files_by_the_last_word():
    keys = definitions.tail_keys
    assert keys({"term": "Elektros energijos vartotojas", "alias": None}) == {"vart"}
    assert keys({"term": "Asmens duomenys", "alias": "duomenys apie asmenį"}) == {"duom", definitions._seq("asmenį")[0][:4]}
    assert keys({"term": "ES", "alias": None}) == set()


def test_big_articles_of_an_act_get_files_of_their_own():
    small = {str(i): 2_000 for i in range(90)}
    assert api.chunks_for(small) == 3 and api.chunks_for({}) == 1
    big = small | {"priedas-1": 1_500_000, "priedas-6": 1_200_000}
    n = api.chunks_for(big)
    assert 3 <= n <= 24 and api.fnv1a("priedas-1") % n != api.fnv1a("priedas-6") % n
    assert api.chunks_for({"priedas-1": 5_000_000}) == 1  # one article: more files would not help


def test_write_act_puts_each_article_where_the_worker_looks():
    out = {}
    arts = [{"label": x, "pretty": x, "title": None, "url": "u", "status": {"state": "current"}, "blocks": [{"text": "a" * size}]}
            for x, size in (("1", 10), ("2", 500_000), ("priedas-1", 700_000))]
    n = api.write_act(lambda p, t: out.update({p: json.loads(t)}), "x", arts)
    assert n == len(out) > 1
    for a in arts:
        assert out[f"/api/v1/text/x/{api.fnv1a(a['label']) % n}.json"][a["label"]]["text"][0]["text"] == a["blocks"][0]["text"]
