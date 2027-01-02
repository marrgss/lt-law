"""Laws the Seimas has adopted that the register's open data do not hold yet (D-108).

The register's data can lag behind: on 2026-12-27 they ended with 12-17, while the Seimas had adopted 92 laws amending
acts of this site since. The Seimas's votes come from another dataset, and the title of a vote's item names the act and
usually its articles ("Darbo kodekso 185 straipsnio pakeitimo įstatymo projektas (Nr. XVP-1665(2))"). So a page can
say that its article is being changed before the law's text is here.

Measured 2026-12-27 on terms 9 and 10: 3,000 adoption votes on acts in scope; for 47 pairs of day and act (1.6%) a law never came
(mostly vetoes). 99% were published within 17 days of the vote, one in ten was in force within 7 days; of the laws
adopted on 10-31 December 59% were in force on 1 January.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import pathlib
import re

from . import currency, seimas

PUBLISHED_WITHIN = 20  # days from a vote after which a law still missing from data that reach that day isn't coming (a veto)
DOUBT_AFTER = 7        # days from a vote after which the law may be in force (one in ten is)
_RE_DATE_ONLY = re.compile(r"\bdatą\b")  # "pasiūlymui paskirti šio projekto priėmimo datą"
_RE_CHAPTER = re.compile(r"\b(?:skirsnio|skirsnių|skyriaus|skyrių)\b(?!\s+pavadinim)")


def _flat(title: str) -> str:
    """One title, however typed: "15(5)" and "15-5", hard and double spaces, without the draft's number and "projektas"."""
    t = seimas.RE_ITEM_DRAFT.sub("", " ".join(title.replace("\xa0", " ").split()).lower())
    return re.sub(r"\s*\bprojektas\b.*$", "", currency._sup_parens(t)).strip(' „“"')


def _key(title: str) -> str:
    """What tells two laws of one day on one act apart: the numbers and the few words left (the vote's title and the
    register's differ in "ir", "priedo", the act's number, "Lietuvos Respublikos")."""
    t = re.sub(r"^\W*lietuvos respublikos\s+", "", _flat(title))
    t = re.sub(r"\bn\s?r\.\s*[ivxl]+p?-\d+", "", t)
    return re.sub(r"\W+", "", re.sub(r"įstatym\w*|kodeks\w*|straipsn\w*|\bir\b|priedo?\b|nauja redakcija", "", t))


def targets(title: str) -> tuple[list[str], bool, str | None]:
    """(articles the title names, the whole act may change, the amending law it amends instead of the act itself)."""
    t = _flat(title)
    if m := re.search(currency.OF_LAW, t):  # "… įstatymo Nr. XV-1051 1 ir 2 straipsnių pakeitimo": that law's articles
        return [], False, m.group(1).upper()
    arts = [n for m in currency.RE_NUMLIST.finditer(t) for n in currency._range_nums(m.group(1))]
    whole = "nauja redakcija" in title.lower() or bool(_RE_CHAPTER.search(t)) or not arts and not re.search(r"\bpried|papildym", t)
    return list(dict.fromkeys(arts)), whole, None


def _alike(a: str, b: str) -> bool:
    """A law's title and a vote's that differ by editing only ("28 ir 47 straipsnių" became "2, 12, 24, 27, 28, 47, 53 straipsnių")."""
    x, y = set(targets(a)[0]), set(targets(b)[0])
    return not x or not y or 2 * len(x & y) >= min(len(x), len(y))


def _missing(voted: list[dict], held: list[str]) -> list[dict]:
    """The votes of one day on one act that no law in the data answers: first by the same title, then by a like one."""
    left, held = [], list(held)
    for v in voted:
        k = next((t for t in held if _key(t) == _key(v["darb_klausimas"])), None)
        held.remove(k) if k is not None else left.append(v)
    out = []
    for v in left:
        k = next((t for t in held if _alike(t, v["darb_klausimas"])), None)
        held.remove(k) if k is not None else out.append(v)
    return out


def _of_amender(nr: str, voted: str, meta: dict[str, dict], dates) -> tuple[list[str], bool]:
    """What an adopted law touches when it amends an amending law: the articles that law changes, if it is not wholly in the
    past (MedPĮ 3: XV-1051 from 2027-01-01, amended on 2026-12-22, its start date among the articles amended)."""
    since = (dt.date.fromisoformat(voted) - dt.timedelta(days=PUBLISHED_WITHIN)).isoformat()
    if nr not in meta or max([d for d in dates(nr) if d], default="9999") < since:
        return [], False
    arts, whole, _ = targets(meta[nr].get("pavadinimas") or "")
    return arts, whole


def find(votes: list[dict], meta: dict[str, dict], scope: list[dict], watermark: str | None, dates=lambda nr: ()) -> dict[str, list[dict]]:
    """Act (its abbreviation in the scope) -> the adopted laws missing from the register's data, newest first. `meta`: the
    register's laws by number; `dates`: the days a law's parts take effect."""
    if not watermark:
        return {}
    since = (dt.date.fromisoformat(watermark) - dt.timedelta(days=PUBLISHED_WITHIN)).isoformat()
    acts = [s for s in scope if not s["dokumento_id"].startswith("EU.") and not s.get("adopted")]
    voted: dict[tuple[str, str], dict[str, dict]] = collections.defaultdict(dict)
    for v in votes:
        day, item, q = (v.get("balsavimo_pradzia") or "")[:10], " ".join((v.get("darb_klausimas") or "").split()), v.get("balsavimo_klausimas") or ""
        if day < since or v.get("verdiktas") != "pritarta" or "priėmimo" not in q or _RE_DATE_ONLY.search(q) \
                or not re.search(r"""(?:įstatymo|kodekso|statuto|pakeitimo)["“”]? projektas""", item) or "nutarim" in item[:30].lower():
            continue
        t = re.sub(r"^\W*Lietuvos Respublikos\s+", "", item)
        named, m = {"pavadinimas": "Lietuvos Respublikos " + t[:1].lower() + t[1:]}, seimas.RE_DRAFT.search(item)
        for s in acts:
            if currency._names_act(named, s):
                voted[day, s["abbr"]][m.group(1) if m else item] = {**v, "darb_klausimas": item}  # one draft, one law
    if not voted:
        return {}
    by_abbr, days = {s["abbr"]: s for s in acts}, {d for d, _ in voted}
    held = collections.defaultdict(list)
    for d in meta.values():
        if d.get("rusis") in seimas.ADOPTED_KINDS and (d.get("priimtas") or "")[:10] in days:
            held[d["priimtas"][:10]].append(d)
    out: dict[str, list[dict]] = {}
    for (day, abbr), vs in sorted(voted.items(), key=lambda kv: kv[0], reverse=True):
        for v in _missing(list(vs.values()), [d["pavadinimas"] for d in held[day] if currency._names_act(d, by_abbr[abbr])]):
            item = v["darb_klausimas"]
            arts, whole, of_law = targets(item)
            if of_law:
                arts, whole = _of_amender(of_law, day, meta, dates)
            m, rec = seimas.RE_DRAFT.search(item), re.sub(r".*[?&]p_kl_stad_id=", "", v.get("suvestine") or "")
            title = re.sub(r"\s*projektas\s*(?:\(nauja redakcija\)\s*)?\(Nr\..*$", "", item).strip()
            out.setdefault(abbr, []).append({"adopted": day, "title": re.sub(r"įstatymo$", "įstatymas", title), "draft": m.group(1) if m else None,
                                             "vote": seimas.RECORD + rec if rec else None, "articles": arts, "whole_act": whole, "of_law": of_law})
    return out


def load(data: pathlib.Path, laws: "currency.Laws", scope: list[dict], watermark: str | None) -> dict[str, list[dict]]:
    """`find` on the newest term's votes; nothing without them."""
    files = sorted((p for p in data.glob("*/votes.json") if p.parent.name.isdigit()), key=lambda p: int(p.parent.name))
    if not files:
        return {}

    def dates(nr: str):
        law = laws.get(nr)
        return (law.all_dates if law else None) or {(laws.meta.get(nr) or {}).get("isigalioja")}
    return find(json.loads(files[-1].read_text()), laws.meta, scope, watermark, dates)


def touching(laws: list[dict], label: str) -> list[dict]:
    return [x for x in laws if x["whole_act"] or label in x["articles"]]


def doubtful(x: dict, day: str, lagging: bool) -> bool:
    """The law may be in force and nothing here can tell: the data lag and a week has passed since the vote. While the
    data keep up, a law that is not in them is not published, so it is not in force."""
    return lagging and day >= (dt.date.fromisoformat(x["adopted"]) + dt.timedelta(days=DOUBT_AFTER)).isoformat()


def _name(x: dict) -> str:
    return f"projektas Nr. {x['draft']}" if x["draft"] else f"„{x['title']}“"


def what(x: dict, accusative: str) -> str:
    """The adopted law, in the accusative: "Seimas … priėmė <what>"."""
    if x["of_law"]:
        return f"įstatymą, keičiantį ankstesnį šio {'akto' if x['whole_act'] else 'straipsnio'} pakeitimą (Nr. {x['of_law']})"
    return "šį aktą keičiantį įstatymą" if x["whole_act"] else f"šį {accusative} keičiantį įstatymą"


def reason(x: dict, accusative: str) -> str:
    """Why the label is "Neaišku, ar galioja" (after "Nepavyko patvirtinti, kad šis tekstas galioja šiandien")."""
    return (f"Seimas {x['adopted']} priėmė {what(x, accusative)} ({_name(x)}), o jo paskelbto teksto atviruose duomenyse dar nėra, "
            "todėl nežinia, ar pakeitimas jau įsigaliojo")


def notices(laws: list[dict]) -> list[str]:
    """The line on the act's front page: one, however many laws."""
    if not laws:
        return []
    def one(x: dict) -> str:
        t = x["title"] if len(x["title"]) <= 260 else x["title"][:260].rsplit(" ", 1)[0] + " …"
        return f"{x['adopted']} – {t}{' (projektas Nr. ' + x['draft'] + ')' if x['draft'] else ''}"
    what = "šį aktą keičiantį įstatymą, kurio" if len(laws) == 1 else "šį aktą keičiančius įstatymus, kurių"
    return [f"Seimas jau priėmė {what} paskelbto teksto atviruose duomenyse dar nėra, todėl čia nematyti, kas ir nuo kada keičiasi: "
            + "; ".join(map(one, laws))]
