"""api.write_refs: roles travel with references; rule-made observations (D-075)."""
import json

from ltlaw import api

B = "https://x"
ACTS = [{"alias": "/law/", "name": "Įstatymas", "cite": "Įstatymo", "url": f"{B}/ta/L/"},
        {"alias": "/rules/", "name": "Taisyklės", "cite": "Taisyklių", "url": f"{B}/ta/R/"}]
SEARCH_ACTS = [["L", "Įstatymas"], ["R", "Taisyklės"]]
ITEMS = [[0, "5", "Galiojantis", f"{B}/ta/L/str/5/", "5", "Galioja šiandien"],
         [0, "9", "Panaikintas", f"{B}/ta/L/str/9/", "9", "Neteko galios 2022-05-01"],
         [1, "1", "Pirmas", f"{B}/ta/R/p/1/", "1", "Galioja šiandien"]]


def build(refs):
    files = {}
    api.write_refs(lambda path, text: files.__setitem__(path, text), B, ACTS, ITEMS, SEARCH_ACTS, refs, {})
    return {k: json.loads(v) for k, v in files.items()}


def test_roles_travel_and_the_strongest_wins():
    f = build([(f"{B}/ta/R/p/1/", f"{B}/ta/L/str/5/", "procedure"), (f"{B}/ta/R/p/1/#d2", f"{B}/ta/L/str/5/", "exception")])
    assert f["/api/v1/refs/rules.json"]["1"]["cites"][0]["role"] == "exception"
    assert f["/api/v1/refs/law.json"]["5"]["cited_by"][0]["role"] == "exception"


def test_rules_based_on_a_repealed_article_get_an_observation():
    f = build([(f"{B}/ta/R/#pagrindas", f"{B}/ta/L/str/9/"), (f"{B}/ta/R/#pagrindas", f"{B}/ta/L/str/5/")])
    obs = f["/api/v1/observations.json"]
    assert list(obs) == ["rules"] and len(obs["rules"]) == 1
    assert obs["rules"][0]["rule"] == "R2" and "Neteko galios 2022-05-01" in obs["rules"][0]["text"]
