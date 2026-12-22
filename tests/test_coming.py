"""What changes on the coming dates (coming.py): the kind of each change, and how the page groups them."""
from ltlaw.coming import WORDS, by_day, kind, lt_date, main_date


def test_kind():
    on = "2027-01-01"
    fut = {"applies_from": on, "changes_on": on, "repealed": False}
    assert kind(on, "current", expires=on, future=fut) == "act_ends"
    assert kind(on, "pending") == "takes_effect" and kind(on, "pending", repeal_on=on) == "repealed"
    assert kind(on, "current", future=fut) == "new_text" and kind(on, "current", future={**fut, "repealed": True}) == "repealed"
    assert kind(on, "current", future={**fut, "same_text": True}) == "same_text"
    # changed first, repealed later: the first date isn't the repeal
    assert kind(on, "current", future={"applies_from": "2027-07-01", "changes_on": on, "repealed": True}) == "new_text"
    assert kind(on, "current", future_change=(on, "XV-1", True)) == "amended"
    assert kind(on, "current", future_change=(on, "XV-1", False)) == "may_change"
    assert kind(on, "current") == "part_takes_effect"


def row(act, n, change, on="2027-01-01", state="current"):
    return {"act": act, "article": str(n), "on": on, "state_now": state, "change": change, "url": f"u/{act}/{n}/", "title": None}


def test_page_groups():
    act = lambda abbr, n, rep=0: {"abbr": abbr, "tag": abbr, "name": "x", "url": "u", "unit": "punktas", "n": n, "counts": {"repealed": rep}}
    acts = [act("NEW", 3, 1), act("OLD", 2), act("LAW", 9), act("PART", 9)]
    areas = [{"name": "Statyba", "acts": [{"abbr": "LAW"}]}, {"name": "Sveikata", "acts": [{"abbr": "LAW"}, {"abbr": "PART"}]}]
    rows = [row("NEW", 1, "takes_effect", state="pending"), row("NEW", 2, "takes_effect", state="pending"),
            row("OLD", 1, "act_ends"), row("OLD", 2, "act_ends", state="repealed"), row("LAW", 5, "new_text"), row("PART", 1, "takes_effect", state="pending"),
            row("LAW", 6, "repealed", on="2027-01-08"), row("LAW", 7, "new_text", on="2027-09-01"), row("GONE", 1, "new_text"),
            row("PART", 4, "same_text")]
    d, later = by_day(rows, acts, areas, "2026-12-22")
    assert [a["name"] for a in d["begins"]] == ["NEW – x"] and [a["n"] for a in d["ends"]] == [1]
    assert [(g["name"], len(g["acts"])) for g in d["groups"]] == [("Statyba", 1), ("Sveikata", 1)]  # LAW once
    assert (d["n"], d["same"], d["n_acts"], later["on"]) == (2, 1, 2, "2027-01-08") and main_date([d, later]) is d and main_date([]) is None
    assert {r["change"] for r in rows} <= set(WORDS) and lt_date("2027-01-01") == "2027 m. sausio 1 d."
