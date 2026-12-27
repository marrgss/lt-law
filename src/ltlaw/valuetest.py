"""The test of 2026-12-23 for /apie/bandymas/: do an assistant's answers get better with this site?

Source: docs/value_test_2026-12.json (tracked, public): the questions, the expected answers and every answer's verdict.
The page's figures are counted from it here, at build time, so the page can't say something the file doesn't.
"""
from __future__ import annotations

import collections
import json
import math
import pathlib

FILE = pathlib.Path(__file__).resolve().parents[2] / "docs" / "value_test_2026-12.json"
ARMS = ("memory", "web", "our_search", "our_page")
VERDICTS = ("right", "partly", "wrong", "dont_know")


def sign_test(a: int, b: int) -> float:
    """How often chance alone splits a + b questions this unevenly or more, if both ways are equally good (two-sided)."""
    n = a + b
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(a, b) + 1)) / 2 ** n) if n else 1.0


def lt(p: float) -> str:
    """0.125 -> "0,13", 0.0018 -> "0,002": half up, as a reader rounds."""
    d = 2 if p >= 0.01 else 3
    return f"{math.floor(p * 10 ** d + 0.5) / 10 ** d:.{d}f}".replace(".", ",")


def compare(qs: list[dict], given=lambda q: False) -> dict:
    """The web against our search over `qs`; `given` says which of the web's other answers are counted as right too."""
    web = {q["id"] for q in qs if q["verdicts"]["web"]["verdict"] == "right" or given(q)}
    ours = {q["id"] for q in qs if q["verdicts"]["our_search"]["verdict"] == "right"}
    p = sign_test(len(web - ours), len(ours - web))
    return {"n": len(qs), "web": len(web), "ours": len(ours), "only_web": len(web - ours), "only_ours": len(ours - web), "p": lt(p)}


def results(path: pathlib.Path = FILE) -> dict | None:
    """What the page shows, or None without the file (the page and the link to it are then left out)."""
    if not path.exists():
        return None
    d = json.loads(path.read_text())
    qs = d["questions"]
    doubt = lambda *kinds: lambda q: q.get("doubt_for_web") in kinds or q["verdicts"]["web"]["verdict"] == "partly"  # noqa: E731
    kinds = collections.Counter(q["doubt_for_web"] for q in qs if "doubt_for_web" in q)
    skipped = [round(100 * g["passed_over"] / g["looked_at"]) for g in d["groups"].values()]
    return {
        "date": d["date"], "model": d["model"], "n": len(qs), "groups": collections.Counter(q["group"] for q in qs),
        "arms": {a: {**collections.Counter({v: 0 for v in VERDICTS}), **collections.Counter(q["verdicts"][a]["verdict"] for q in qs),
                     "source": sum(q["verdicts"][a]["source"] == "right" for q in qs)} for a in ARMS},
        "answers": len(qs) * len(ARMS), "split": sum("judges" in v for q in qs for v in q["verdicts"].values()),
        "skipped": (min(skipped), max(skipped)), "kinds": kinds,
        "partly_left": sum(q["verdicts"]["web"]["verdict"] == "partly" and "doubt_for_web" not in q for q in qs),
        "plain": compare(qs), "known": compare([q for q in qs if q["group"] != "C"]),
        "lenient": compare(qs, doubt("page_not_opened", "key_debatable")),
        "most_lenient": compare(qs, doubt("page_not_opened", "key_debatable", "right_answer_wrong_reason")),
        "example": next(q for q in qs if q["id"] == "C08"),
    }
