"""Court practice (VISION §4): which articles of the acts on this site a Supreme Court (LAT) or Supreme Administrative
Court (LVAT) ruling cites, as derived facts only: the ruling's id, court, kind, date and case number, and the cited act,
article, part and point. Ruling texts and the names in them are never stored or shown (they are anonymised by the
courts, and corrections follow within days: re-derive from the source).

A citation is found by
  - the act's name in the genitive ("Lietuvos Respublikos darbo kodekso 57 straipsnio 1 dalies"), which may define an
    alias ("… kodekso (toliau – DK) 57 straipsnio") used later in the ruling;
  - the act's abbreviation on this site ("CPK 346 straipsnio 2 dalyje"), when the abbreviation is unique among the acts
    and either common in court practice (COMMON) or the act is also named in the ruling (an uncommon one may mean
    something else there).
An abbreviation names an older act before the date its present act replaced it (OLD_BEFORE: the Labour Code of 2002
until 2017-06-30; the administrative procedure law, renumbered in its new wording of 2016-07-01): such citations are
dropped, not linked to today's article. The same for every act that got a whole new wording: its numbers mean today's
provisions only from that day (`numbers_from`; 5.4% of 500,056 citations, 2026-12-23: a 2016 ruling on VTĮ 15 is about
another article 15). A case begun before that day may still cite the old numbers after it: not told apart. Spike 2026-12-20 (200 rulings): precision 60/60, 96% resolved.
"""
from __future__ import annotations

import re

COMMON = {"CK", "CPK", "BK", "BPK", "ABTĮ", "ANK", "DK", "VAĮ", "MAĮ", "PVMĮ", "GPMĮ", "VPĮ", "ŽĮ", "KĮ", "SDPĮ"}
OLD_BEFORE = {"DK": "2017-07-01", "ABTĮ": "2016-07-01"}
SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹"
NUM = rf"(\d+(?:\.\d+)?(?:[{SUP}]+|\(\d{{1,2}}\))?)"
TAIL = rf" {NUM} straipsn\w*(?: {NUM} dal\w*)?(?: {NUM} punkt\w*)?"
MARKER = re.compile(r"redakcij", re.I)
NEW_WORDING = re.compile(r"nauja redakcija – nuo (\d{4}-\d\d-\d\d)")
LETTER = "A-Za-zĄČĘĖĮŠŲŪŽąčęėįšųūž"


def numbers_from(since: dict | None) -> str | None:
    """The day from which an act's numbers mean today's provisions: its last whole new wording, else its start (the
    site's `act.in_force_since`, D-099: {"from", "text"}). None: not known."""
    if not since:
        return None
    m = NEW_WORDING.search(since.get("text") or "")
    return m.group(1) if m else since.get("from")


def trie_pattern(words: list[str]) -> str:
    """One regex alternative for many words, shaped as a trie (shared prefixes once): ~3,000 act names in the genitive
    as a flat alternation took minutes for 13,000 rulings."""
    trie: dict = {}
    for w in words:
        node = trie
        for ch in w:
            node = node.setdefault(ch, {})
        node[""] = {}

    def walk(node: dict) -> str:
        end = "" in node
        alts = [re.escape(ch) + walk(sub) for ch, sub in sorted(node.items()) if ch != ""]
        if not alts:
            return ""
        body = alts[0] if len(alts) == 1 else "(?:" + "|".join(alts) + ")"
        return f"(?:{body})?" if end else body
    return walk(trie)


def label(num: str) -> str:
    """"45¹" / "45(1)" -> "45-1" (the site's article labels)."""
    num = re.sub(r"\((\d{1,2})\)", r"-\1", num)
    return re.sub(f"[{SUP}]+", lambda m: "-" + "".join(str(SUP.index(c)) for c in m.group(0)), num)


class Extractor:
    """`acts`: the site's acts ({"key", "abbr", "genitive", "numbers_from", …}); EU acts are left out by the caller."""

    def __init__(self, acts: list[dict]):
        self.by_gen = {}
        for a in acts:
            g = (a.get("genitive") or "").lower().strip()
            if len(g) > 8:
                self.by_gen.setdefault(g, a)
        seen: dict[str, int] = {}
        for a in acts:
            if a.get("abbr"):
                seen[a["abbr"]] = seen.get(a["abbr"], 0) + 1
        self.by_abbr = {a["abbr"]: a for a in acts if a.get("abbr") and seen[a["abbr"]] == 1}
        gens = list(self.by_gen)
        self.re_gen = re.compile(rf"(?<![{LETTER}])(" + trie_pattern(gens) + r")(?: \((?:toliau|toliau vadinama)\s*[–-]\s*"
                                 r"(?:ir )?([^)]{1,40})\))?(?:" + TAIL + ")?", re.I) if gens else None

    def cites(self, text: str, date: str) -> list[dict]:
        """The citations of one ruling adopted on `date`, in text order; one per (act, article, part, point)."""
        text = text or ""
        found, named, aliases = [], set(), {}
        for m in self.re_gen.finditer(text) if self.re_gen else []:
            a = self.by_gen[m.group(1).lower()]
            named.add(a["key"])
            if m.group(2):
                for al in re.split(r",\s*", m.group(2)):
                    al = al.strip().strip("„“\"")
                    if 1 < len(al) <= 15:
                        aliases[al] = a
            if m.group(3):
                found.append((m.start(), a, m.group(3), m.group(4), m.group(5), "name"))
        names = dict(aliases)
        for ab, a in self.by_abbr.items():
            if ab not in names and (ab in COMMON or a["key"] in named):
                names[ab] = a
        if names:
            keys = sorted(names, key=len, reverse=True)
            rx = re.compile(rf"(?<![{LETTER}])(" + "|".join(re.escape(k) for k in keys) + r")" + TAIL)
            for m in rx.finditer(text):
                found.append((m.start(), names[m.group(1)], m.group(2), m.group(3), m.group(4),
                              "alias" if m.group(1) in aliases else "abbr"))
        out, seen = [], set()
        for pos, a, art, part, point, how in sorted(found, key=lambda x: x[0]):
            if date < max(a.get("numbers_from") or "", OLD_BEFORE.get(a.get("abbr"), "")):
                continue
            k = (a["key"], label(art), part, point)
            if k in seen:
                continue
            seen.add(k)
            out.append({"act": a["key"], "article": label(art), "part": part, "point": point, "how": how,
                        "marker": bool(MARKER.search(text[pos:pos + 220]))})
        return out


# --- the build: per article, the rulings that cite it (derived facts in data/state/caselaw.jsonl, bin/caselaw.py) ---
SHOWN = 5  # rulings listed on an article page (newest merits rulings); the rest are counted


def load(path) -> dict[str, dict[str, list[dict]]]:
    """act key -> cited label (as the ruling writes it) -> rulings ({id, court, kind, date, case}); {} without the file."""
    import json
    import pathlib
    p = pathlib.Path(path)
    if not p.exists():
        return {}
    out: dict[str, dict[str, list[dict]]] = {}
    with p.open() as f:
        for line in f:
            r = json.loads(line)
            ruling = {k: r[k] for k in ("id", "court", "kind", "date", "case")}
            for act, label in {(c[0], c[1]) for c in r["cites"]}:
                out.setdefault(act, {}).setdefault(label, []).append(ruling)
    return out


def by_label(cited: dict[str, list[dict]], labels: set[str]) -> dict[str, list[dict]]:
    """The act's cited labels resolved to its articles (a flattened "1471" is 147¹ only when that is the one reading the
    act has, xref.resolve); rulings newest first, each once."""
    from .xref import resolve
    out: dict[str, dict[str, dict]] = {}
    for token, rulings in cited.items():
        try:
            lab = resolve(token, labels)
        except ValueError:
            lab = None
        if lab:
            for r in rulings:
                out.setdefault(lab, {})[r["id"]] = r
    return {k: sorted(v.values(), key=lambda r: (r["date"], r["id"]), reverse=True) for k, v in out.items()}


def block(rulings: list[dict], amended: list[str]) -> dict | None:
    """The article page's facts: counts, how many came before the last amendment (dates only, never a judgement),
    the newest merits rulings, each flagged when an amendment of the article was adopted after it."""
    if not rulings:
        return None
    merits = [r for r in rulings if r["kind"] != "atranka"]
    last = max(amended) if amended else None
    shown = [{**r, "before_change": bool(last and r["date"] < last)} for r in merits[:SHOWN]]
    return {"n": len(rulings), "lat": sum(r["court"] == "LAT" for r in rulings), "lvat": sum(r["court"] == "LVAT" for r in rulings),
            "first_year": min(r["date"] for r in rulings)[:4], "last_year": max(r["date"] for r in rulings)[:4],
            "before_last_change": sum(1 for r in rulings if last and r["date"] < last), "last_change": last, "shown": shown}
