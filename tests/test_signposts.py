"""Signposts (signposts.py, D-102): shown only while both ends are the texts they were written from, and in force."""
import importlib.util
import json
import pathlib

import pytest

from ltlaw import signposts

PAGE = {"act": "dk", "label": "57", "fingerprint": "a", "arm": "shown", "batch": "b",
        "lines": [{"when": "Jei auginate <vaiką>", "act": "dk", "label": "61", "part": "d2", "fingerprint": "b"},
                  {"when": "Jei kitas aktas", "act": "ck", "label": "1.5", "part": "", "fingerprint": "c"}]}


def facts(**over):
    f = {("dk", "57"): ("a", "current"), ("dk", "61"): ("b", "current"), ("ck", "1.5"): ("c", "current")} | over.pop("x", {})
    return {k: {"url": f"https://x.lt/{k[0]}/{k[1]}/", "cite": f"{k[0].upper()} {k[1]} str.", "fingerprint": v[0], "state": v[1]} for k, v in f.items()}


def said(f):
    return [n["when"] for n in signposts.standing(PAGE, f)]


def test_both_ends_must_stand():
    assert len(said(facts())) == 2
    assert said(facts(x={("dk", "61"): ("changed", "current")})) == ["Jei kitas aktas"]  # the target was amended
    assert said(facts(x={("ck", "1.5"): ("c", "repealed")})) == ["Jei auginate <vaiką>"]
    assert said(facts(x={("dk", "57"): ("changed", "current")})) == []  # the page itself was amended: all of them rest
    assert said(facts(x={("dk", "57"): ("a", "pending")})) == []
    f = facts()
    del f["dk", "61"]  # its act was not built
    assert said(f) == ["Jei kitas aktas"]


def test_what_else_a_line_rests_on_must_stand():
    page = {**PAGE, "lines": [{**PAGE["lines"][0], "also": [{"act": "ck", "label": "1.5", "fingerprint": "c"}]}]}
    assert ("ck", "1.5") in signposts.wanted([page]) and len(signposts.standing(page, facts())) == 1
    assert signposts.standing(page, facts(x={("ck", "1.5"): ("changed", "current")})) == []


def test_the_line_is_labelled_escaped_and_leads_to_the_part():
    h = signposts.html(signposts.standing(PAGE, facts()))
    assert "DI / AI" in h and 'data-ai-generated="true"' in h and "&lt;vaiką&gt;" in h
    assert '<a href="https://x.lt/dk/61/#d2">DK 61 str.</a>' in h and 'href="https://x.lt/ck/1.5/"' in h


def test_a_page_named_twice_stops_the_build(tmp_path):
    for n in "ab":
        (tmp_path / f"{n}.json").write_text(json.dumps({"pages": [PAGE]}))
    with pytest.raises(SystemExit):
        signposts.load(tmp_path)


def test_the_checks_are_added_up_for_the_about_page(tmp_path):
    a = {"lines": 4, "claims": 10, "errors": 1, "wrong": 0, "first": {"lines": 5, "wrong": 1, "misleading": 2}}
    assert signposts.audit(tmp_path) is None
    for n in "ab":
        (tmp_path / f"{n}.json").write_text(json.dumps({"batches": {"x": {"audit": a}}, "pages": []}))
    assert signposts.audit(tmp_path) == {"lines": 8, "claims": 20, "errors": 2, "wrong": 0, "first": {"lines": 10, "wrong": 2, "misleading": 4}}


def test_the_lot_halves_each_pair_and_repeats():
    spec = importlib.util.spec_from_file_location("lot", pathlib.Path(__file__).resolve().parents[1] / "bin/signpost_lot.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    xs = [{"act": "a", "label": str(i), "kind": "point" if i % 3 else "article", "reads": 100 - i, "lines": [{"kind": "leads"}]} for i in range(41)]
    got = m.lot(xs, 7)
    assert got == m.lot(list(reversed(xs)), 7) and got != m.lot(xs, 8) and len(got) == 41
    pairs = {}
    for x in got:
        pairs.setdefault(x["pair"], []).append(x["arm"])
    assert all(sorted(v) == ["held", "shown"] for k, v in pairs.items() if k) and set(pairs.pop(None, ["shown"])) == {"shown"}
    whole = {"act": "b", "label": "1", "kind": "point", "reads": 500, "lines": [{"kind": "answer"}]}  # the line is the answer: shown, not drawn
    assert [(x["arm"], x["pair"]) for x in m.lot([whole, *xs], 7) if x["act"] == "b"] == [("shown", None)] and m.lot([whole, *xs], 7)[1:] == got
