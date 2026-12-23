"""From when the act itself applies: "Įstatymas galioja nuo 2024-08-01" (D-099).

Every page gives the date of the consolidation it shows ("suvestinė redakcija nuo 2026-11-20"), which reads like the day
the act began. The register's row has the act's own first day (`isigalioja`) and its words on staged entry
(`isigal_sal_lt`). It is checked against the act's own entry clause wherever the text has one that can be read: on
2026-12-23 the row's day is the clause's day in 448 of 469 acts, in 10 the clause belongs to a later whole new wording, and
in 11 they differ (the day after publication typed where the text names another day). Said only when nothing speaks against it; otherwise None, and the page is silent:
- the act's clause names another day (unless it is the clause of a later whole new wording), or no day at all;
- a law approving a code: only the day the code itself applies from, if the register or the clause gives it (CK: the
  law's row says 2000-09-06, the code applies from 2001-07-01);
- rules approved by an order whose parts start on different days, or restated whole on a day we don't know;
- an entry day before the adoption day.
A later whole new wording is named too ("nauja redakcija nuo …"): the act is older than its present text."""
from __future__ import annotations

import re

from .currency import MONTHS

_DATE = r"(?:(\d{4}) ?m\. (" + "|".join(MONTHS) + r") (\d{1,2}) ?d(?:ien\w+|\b)|(\d{4})-(\d\d)-(\d\d))"
RE_DAY = re.compile(_DATE, re.I)
_WORD = r"(?:įstatym|kodeks|statut|nutarim|įsakym|sprendim)\w*"
# the clause about the whole act, at the start of its article or item: "1. Šis įstatymas, išskyrus …, įsigalioja …"
RE_WHOLE = re.compile(rf"^(?:\d+(?:\.\d+)*[.)]?\s*)?(?:N\s?u\s?s\s?t\s?a\s?t\s?(?:a\s?u|o\s?m\s?e|y\s?t\s?i),?\s*kad\s+)?šis {_WORD}"
                      rf"(?:,?\s*išskyrus.{{3,700}}?)?,?\s+(?:įsigalioja|įsigaliojo|įsigalios)\b(?:\s+nuo)?\s*(?P<rest>.*)", re.I | re.S)
RE_ENTERS = re.compile(r"įsigalioj|įsigalios", re.I)
RE_CODE = re.compile(rf"(?:kodeksas|statutas)\s+įsigalioj\w+\s+(?:nuo\s+)?{_DATE}", re.I)
APPROVES = re.compile(r"(?:kodekso|statuto)\b.*patvirtinimo", re.I)


def _iso(m: re.Match) -> str:
    g = m.groups()[-6:]
    return f"{g[0]}-{MONTHS[g[1].lower()]:02d}-{int(g[2]):02d}" if g[0] else "-".join(g[3:])


def _days(t: str) -> list[str]:
    return [_iso(m) for m in RE_DAY.finditer(t)]


def _clauses(act) -> tuple[list[str | None], set[str]]:
    """The act's own entry clauses: the day each clause about the whole act names (None: no day in it), and every day
    named by another clause of the approving act ("Nustatyti, kad 1 punktu patvirtinta tvarka įsigalioja 2023 m. …")."""
    segs = [s for s in act.segments if s.kind == "approval"]
    whole, other = [], set()
    for a in (a for s in segs or [act.main] for a in s.articles):
        for b in a.blocks:
            t = " ".join(b.text.split())
            if m := RE_WHOLE.match(t):
                d = RE_DAY.match(m["rest"])
                whole.append(_iso(d) if d else None)
            elif segs and RE_ENTERS.search(t):
                other |= set(_days(t))
    return whole, other


def _staged(note: str, first: str) -> bool:
    """The register names provisions that start later, or on a day it can't give ("tapus Europos Sąjungos nare"). Not the
    ones that start earlier: nearly every law's article on its implementing rules does, which says nothing about the law."""
    if not re.search(r"įsigalio(?:ja|s)\b", note, re.I):
        return False
    days = _days(note)
    return not days or any(d > first for d in days)


def of_act(act, row: dict, scope_act: dict, day: str) -> dict | None:
    """{"from", "word" ("Įstatymas"), "edition_from", "staged"} or None when it isn't sure."""
    first = (row.get("isigalioja") or "")[:10]
    adopted = (row.get("priimtas") or "")[:10]
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", first) or first < adopted or first > day:
        return None
    if row.get("priemusi_inst") == "Europos Sąjunga":
        return _eu(act, first, scope_act)
    note = str(row.get("isigal_sal_lt") or "")
    whole, other = _clauses(act)
    editions = sorted(d for d, _ in act.rewrites if first < d <= day)
    if None in whole or any(d != first and d not in editions for d in whole):
        return None
    if scope_act.get("adopted"):  # rules approved by an order or a resolution
        if set(act.restated) - {nr.rsplit("/", 1)[-1] for d, nr in act.rewrites if d <= day} or any(d != first for d in _days(note)) or any(d != first and d not in editions for d in other):
            return None
        word = "Tvirtinantis įsakymas" if scope_act.get("kind") == "Įsakymas" else "Tvirtinantis nutarimas"
        return {"from": first, "word": word, "edition_from": editions[-1] if editions else None, "staged": False}
    name = scope_act["name"].lower()
    word = next((w for w in ("Kodeksas", "Statutas", "Konstitucija") if name.endswith(w.lower())), "Įstatymas")
    if APPROVES.search(row.get("pavadinimas") or "") or word == "Kodeksas" and any(s.kind == "approval" for s in act.segments):
        if m := RE_CODE.search(note):
            first = _iso(m)
            if first > day:
                return None
        elif whole != [first]:
            return None
        note = note[m.end():] if m else note
    elif re.search(r"(?:keist|pakeist)\w*", note) and not whole:
        return None  # the entry day was moved, and the text has no clause to compare with
    return {"from": first, "word": word, "edition_from": editions[-1] if editions else None, "staged": not editions and _staged(note, first)}


def _eu(act, first: str, scope_act: dict) -> dict | None:
    """EUR-Lex's day of entry into force, with the day the act applies from when its final article gives one."""
    final = next((a for a in reversed(act.main.articles) if re.search(r"įsigaliojim|taikym", a.title or "", re.I)), None)
    text = " ".join(b.text for b in final.blocks) if final else ""
    if not re.search(r"\bši[s]? \w+ įsigalioja\b", text, re.I):
        return None
    general = rf"(?:\bJis|\bJi|reglamentas|direktyva|sprendimas) taikom\w+ nuo {_DATE}"
    days = {_iso(m) for m in re.finditer(general, text)}
    if len(days) > 1:
        return None
    apply = days.pop() if days else None
    rest = re.sub(rf"{general}|tiesiogiai taikom\w+", "", text)  # "… tiesiogiai taikomas visose valstybėse narėse"
    return {"from": first, "word": scope_act.get("kind") or "Reglamentas", "edition_from": None,
            "applies_from": apply if apply != first else None, "staged": bool(re.search(r"\btaikom\w+", rest))}


def words(s: dict | None, ended: bool = False) -> str:
    """The line on the pages: "Įstatymas galioja nuo 1997-01-01, nauja redakcija – nuo 2017-07-01"."""
    if not s:
        return ""
    if "applies_from" in s:
        fem = s["word"] == "Direktyva"
        out = f"{s['word']} įsigaliojo {s['from']}" + (f", taikom{'a' if fem else 'as'} nuo {s['applies_from']}" if s["applies_from"] else "")
    else:
        out = f"{s['word']} {'įsigaliojo' if ended else 'galioja nuo'} {s['from']}" + (f", nauja redakcija – nuo {s['edition_from']}" if s["edition_from"] else "")
    return out + (" (kai kurios nuostatos – nuo kitos dienos)" if s["staged"] else "")
