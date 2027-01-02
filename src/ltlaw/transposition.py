"""EU directives: by when they had to be transposed, and which Lithuanian acts Lithuania reported to the Commission.

Source: the EU Publications Office's open SPARQL endpoint (CELLAR; no key). Two queries per batch of directives:
  - the deadlines: `directive_date_transposition`, often several for one directive (the day to adopt and the day to apply,
    or parts with days of their own), so all are kept and shown;
  - the national measures (NIM) Lithuania reported. A measure is joined to our acts by an exact key: its
    `number_official_journal`, when it is the register's code (tar_kodas, "2024-13535"), or the document id in its e-tar
    link; else a law by its own Seimas number. The digits in the CELEX number ("72022L2555LTU_202404392") are NOT the register's code.

The answers are kept in data/state/eu_transposition.json, each directive with the day it was read: re-read weekly, a few
queries a night, within a time budget. A failed query leaves the stored answer with its day; nothing here stops a build.

What the pages say is what the source holds, never a judgement: a passed deadline or an empty list doesn't mean that
Lithuania has not transposed a directive (2024/2831: nothing reported on 2026-12-22, three laws adopted on 12-01).
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import pathlib
import re
import time
import urllib.parse
import urllib.request

from . import currency, eu, reuse, source

FILE = "eu_transposition.json"  # in data/state
SPARQL = "https://publications.europa.eu/webapi/rdf/sparql"
REFRESH_DAYS = 7
BATCH = 20       # directives a query
BUDGET_S = 120   # a night's time for all of it
TRIES_DOWN = 2   # queries failing in a row: the source is down, the rest waits for the next night
HOLD_DAYS = 21   # an answer that lost more than half is not believed until the stored one is this old
MEMBER_SINCE = "2004-05-01"  # an older deadline was not one for Lithuania
NIM_URL = "https://eur-lex.europa.eu/legal-content/LT/NIM/?uri=CELEX:{}"
NOTHING = "Komisijai praneštų Lietuvos teisės aktų šiame šaltinyje nėra"
PREFIX = ("PREFIX cdm: <http://publications.europa.eu/ontology/cdm#>\nPREFIX xsd: <http://www.w3.org/2001/XMLSchema#>\n")
# a law approving a code has a date of its own, not the code's (the Civil Code: approved by a law in force since
# 2000-09-06, applied from 2001-07-01): no date is given for one
APPROVES = re.compile(r"patvirtinimo,? (?:ir )?(?:įsigaliojimo|įgyvendinimo)", re.I)
SHOWN = 8        # reported acts on a directive's page; all are in its data.json
ANNEXED = 3      # directives named in an article's line; the rest are counted

# a reported law's own Seimas number ("Radiacinės saugos įstatymas Nr. VIII-1019"): titles of laws only, and never the
# title of a law that changes another one, whose first number is that other law's
LAW_NO = re.compile(r"\bnr\.?\s*([ivxlc]+\s?[-–]\s?\d+)", re.I)
CHANGES = re.compile(r"pakeit|keitim|papildym|pripažin|netek|nutarim|įsakym|(?:įstatymo|kodekso)\W*nr\b", re.I)

# an amending law's instruction to add an entry to the annex, and what it adds ("Papildyti Kodekso priedą 20 punktu:
# „20. … direktyva (ES) 2024/2831 …“"). A restated annex ("ir jį išdėstyti taip") doesn't say which entries are new
ADDS = re.compile(r"^\W*(?:\d+\W+)?Papildyti\b(?![^\n„]*išdėstyti)[^\n„]*(?:\bpried(?:ą|ėlį)\b[^\n„]*\bpunkt(?:u|ais)\b|\bpried(?:u|ėliu)\b)[^\n„]*\s*„(.*?)“\W*(?:\n|$)", re.S | re.M | re.I)


def own_number(title: str | None) -> str | None:
    """The Seimas number of the law a reported title names, when the title is that law's own."""
    t = re.sub(r"\([^)]*\)", " ", title or "")
    found = {re.sub(r"\s", "", n).replace("–", "-").upper() for n in LAW_NO.findall(t)}
    return found.pop() if len(found) == 1 and not CHANGES.search(t) and re.search(r"\b(?:įstatymas|kodeksas)\b", t, re.I) else None


def annex_entries(text: str) -> list[str]:
    """The directives (CELEX) an amending law's text adds to an annex: each entry's own act, not the ones it mentions."""
    out = []
    for m in ADDS.finditer(text.replace("\xa0", " ")):
        for line in m.group(1).splitlines():
            entry = re.sub(r"^\W*\d+\W*?\.\s*", "", line.strip())
            if eu.looks_like_instrument(entry) and (refs := eu.find(entry)):
                out.append(refs[0].celex)
    return [c for c in dict.fromkeys(out) if is_directive(c)]


def is_directive(celex: str | None) -> bool:
    return bool(re.fullmatch(r"3\d{4}L\d{4}", celex or ""))


# --- reading the source ------------------------------------------------------------------------------------
def _sparql(query: str, timeout: int = 40) -> list[dict]:
    body = urllib.parse.urlencode({"query": query, "format": "application/sparql-results+json"}).encode()
    req = urllib.request.Request(SPARQL, data=body, headers={"Accept": "application/sparql-results+json", "User-Agent": "open-data-client"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read())  # over its limit the service answers something other than JSON: an error, as a timeout
    return [{k: v["value"] for k, v in b.items()} for b in out["results"]["bindings"]]


def _queries(batch: list[str]) -> tuple[str, str]:
    values = " ".join(f'"{c}"^^xsd:string' for c in batch)
    head = f"VALUES ?c {{ {values} }} ?w cdm:resource_legal_id_celex ?c . "
    return (PREFIX + f"SELECT DISTINCT ?c ?d WHERE {{ {head}OPTIONAL {{ ?w cdm:directive_date_transposition ?d }} }}",
            PREFIX + f"SELECT DISTINCT ?c ?m ?n ?l ?t ?nd WHERE {{ {head}"
            "?x cdm:measure_national_implementing_implements_resource_legal ?w ; cdm:resource_legal_id_celex ?m . "
            'FILTER(CONTAINS(STR(?m), "LTU")) '
            "OPTIONAL { ?x cdm:measure_national_implementing_number_official_journal ?n } "
            "OPTIONAL { ?x cdm:measure_national_implementing_national_website_link ?l } "
            "OPTIONAL { ?x cdm:work_title ?t } "
            "OPTIONAL { ?x cdm:measure_national_implementing_date_notification ?nd } }")


def _measure(r: dict) -> dict:
    """One reported act: the register's code, the register's document id, the title, the day it was reported."""
    n, link = (r.get("n") or "").strip(), r.get("l") or ""
    doc = re.search(r"e-tar\.lt/.*?legalAct(?:Editions)?/(?:lt/TAD/)?(TAR\.[0-9A-F]+|[0-9a-f]{32})", link)
    return {k: v for k, v in {"tar": n if re.fullmatch(r"\d{4}-\d{5}", n) else None, "doc": doc.group(1) if doc else None,
                              "title": " ".join((r.get("t") or "").split()) or None, "notified": (r.get("nd") or "")[:10] or None}.items() if v}


def _merged(rows: list[dict]) -> list[dict]:
    """A directive's measures, an act reported twice once (its first report), the latest reported first."""
    out: dict[str, dict] = {}
    for m in sorted((_measure(r) for r in rows), key=lambda m: (m.get("notified") or "9999", m.get("title") or "")):
        out.setdefault(m.get("tar") or m.get("doc") or (m.get("title") or "").lower(), m)
    return sorted((m for k, m in out.items() if k), key=lambda m: m.get("notified") or "", reverse=True)


def read(batch: list[str], ask=None) -> dict[str, dict]:
    """The source's answer for these directives. One it doesn't know is not in it."""
    ask = ask or _sparql
    q_dates, q_measures = _queries(batch)
    dates, measures = ask(q_dates), ask(q_measures)
    known = {r["c"] for r in dates}
    out = {}
    for c in batch:
        if c in known:
            days = {r["d"][:10] for r in dates if r["c"] == c and r.get("d")}
            real = sorted(d for d in days if "1950" <= d[:4] < "2100")
            out[c] = {"deadlines": real, "measures": _merged([r for r in measures if r["c"] == c]),
                      # "1001-01-01": a deadline that depends on an event (2017/1572: six months after a notice), not a date
                      **({"undated_deadline": True} if len(real) < len(days) else {})}
    return out


# --- the stored copy ---------------------------------------------------------------------------------------
def load(path: pathlib.Path | None = None) -> dict[str, dict]:
    """celex -> {checked, deadlines, measures}; {} when never read or unreadable (the pages then say nothing)."""
    path = path or source.STATE / FILE
    try:
        rows = json.loads(path.read_text())["directives"].items()
        return {c: r for c, r in rows if dt.date.fromisoformat(r["checked"]) and isinstance(r["deadlines"], list) and isinstance(r["measures"], list)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def _age(row: dict | None, day: str) -> int:
    return (dt.date.fromisoformat(day) - dt.date.fromisoformat(row["checked"])).days if row else 9999


def refresh(wanted: list[str], day: str, path: pathlib.Path | None = None, budget_s: float = BUDGET_S, ask=None, pause: float = 0.5) -> dict:
    """Read the directives of `wanted` not read for a week (the unread and the oldest first) and store them. Never
    raises: what could not be read keeps its last answer and its day. Returns counts for the build's log."""
    path = path or source.STATE / FILE
    have, t0, failures = load(path), time.time(), 0
    order = {c: i for i, c in reversed(list(enumerate(wanted)))}
    due = sorted((c for c in order if is_directive(c) and _age(have.get(c), day) >= REFRESH_DAYS),
                 key=lambda c: (have[c]["checked"] if c in have else "", order[c]))
    log = {"wanted": len(order), "due": len(due), "read": 0, "held": [], "error": None}
    for k in range(0, len(due), BATCH):
        if time.time() - t0 > budget_s or failures >= TRIES_DOWN:
            break
        try:
            got = read(due[k:k + BATCH], ask)
        except Exception as e:  # noqa: BLE001  the stored answers stay
            failures += 1
            log["error"] = f"{type(e).__name__}: {e}"[:160]
            continue
        failures = 0
        for c, row in got.items():
            old = have.get(c)
            if old and _age(old, day) < HOLD_DAYS and (len(row["deadlines"]) < len(old["deadlines"]) / 2 or
                                                       len(row["measures"]) < len(old["measures"]) / 2):
                log["held"].append(c)  # a cut answer looks like this; asked again next night
                continue
            have[c] = {"checked": day, **row}
            log["read"] += 1
        time.sleep(pause)
    if log["read"]:
        path.parent.mkdir(parents=True, exist_ok=True)
        source.write_atomic(path, json.dumps({"source": SPARQL, "directives": have}, ensure_ascii=False, separators=(",", ":")))
    log["left"] = sum(_age(have.get(c), day) >= REFRESH_DAYS for c in due)
    log["oldest"] = min((have[c]["checked"] for c in order if c in have), default=None)
    return log


# --- what the pages say ------------------------------------------------------------------------------------
def _undated(row: dict) -> dict:
    return {"undated_deadline": True} if row.get("undated_deadline") else {}


def _nothing(row: dict) -> dict:
    """The one sentence for "nothing reported", only where Lithuania had a deadline: without it the list means nothing."""
    return {"note": NOTHING} if deadlines_for_lt(row) and not row["measures"] else {}


def deadlines_for_lt(row: dict | None) -> list[str]:
    """The deadlines since Lithuania's accession: the only ones it had to meet."""
    return [d for d in (row or {}).get("deadlines") or [] if d >= MEMBER_SINCE]


class Transposition:
    """The stored answers joined to our acts. Built once, before the acts are (render.Site.prepare)."""

    def __init__(self, rows: dict[str, dict], scope: list[dict], pages: dict[str, dict], laws, day: str):
        """`pages`: an act's abbreviation -> {tar, doc, title, name, number, url, adopted, since, until}."""
        self.rows, self.day, self.pages = reuse.Watched("directive", rows), day, pages
        self.laws = copy.copy(laws) if laws is not None else None  # a reader of cached texts: it never fetches, and
        if self.laws is not None:                                 # leaves the build's own cache alone
            self.laws.fetch, self.laws._cache, self.laws._read = False, {}, {}
        self.own: dict[str, str] = {}  # the register's code or document id -> the act's abbreviation, if it has a page
        for abbr, p in pages.items():
            for k in (p["tar"], p["doc"]):
                self.own.setdefault(k, abbr)
        meta = laws.meta if laws is not None else {}
        self.law: dict[str, str] = reuse.Watched("law_key")  # the same keys -> the key in the amending acts' metadata
        for nr, d in meta.items():
            for k in (d.get("tar_kodas"), d.get("dokumento_id")):
                if k:
                    self.law.setdefault(k, nr)
        # our laws by their own number, for reported titles without a code; resolutions' and orders' numbers repeat
        self.by_number = {p["number"].upper(): sa["abbr"] for sa in scope if not sa.get("adopted") and (p := pages.get(sa["abbr"])) and p["number"]}
        self._texts: dict[str, str] = {}
        self.annexing = {nr: c for nr, d in meta.items() if "pried" in (d.get("pavadinimas") or "").lower() and (c := annex_entries(self._text(nr)))}
        self.amends: dict[str, list[str]] = reuse.Watched("amends", self._amended(scope, meta))

    def _amended(self, scope: list[dict], meta: dict) -> dict[str, list[str]]:
        """Reported amending act -> our acts it names in its title. By number first, so a law isn't tried on every act."""
        reported = {self.law[k] for r in self.rows.values() for m in r["measures"] for k in (m.get("tar"), m.get("doc")) if k in self.law} | set(self.annexing)
        by_number: dict[str, list[dict]] = {}
        by_name = []
        for sa in scope:
            if sa["dokumento_id"].startswith("EU.") or sa["abbr"] not in self.pages:
                continue
            for n in source.number_forms(sa.get("number") or ""):
                by_number.setdefault(n.lower(), []).append(sa)
            if not sa.get("adopted"):
                by_name.append(sa)
        out = {}
        for nr in reported:
            named = [sa for n in re.findall(r"nr\.\s*([^\s„“”,;]+)", (meta[nr].get("pavadinimas") or "").lower()) for sa in by_number.get(n, [])]
            when_ = meta[nr].get("priimtas") or "9999"  # adopted before our act: it changed an earlier act of that name
            #   (XII-1616 of 2015, the Labour Code of 2002)
            out[nr] = list(dict.fromkeys(sa["abbr"] for sa in named + by_name if currency._names_act(meta[nr], sa)
                                         and when_ >= (self.pages[sa["abbr"]]["adopted"] or "0000")))
        return out

    def dates(self, nr: str) -> tuple[str | None, list[str]]:
        """An amending act's entry into force and the other days its articles have of their own (from its text when we
        hold it: XV-1294 from 2027-01-01, art. 5 from 01-02, art. 4 from 09-01; else the register's one day)."""
        d = self.laws.meta.get(nr) or {}
        if APPROVES.search(d.get("pavadinimas") or ""):
            return None, []
        try:
            law = self.laws.get(nr)
        except Exception:  # noqa: BLE001  a text we can't read: the register's day
            law = None
        first = (law.default if law else None) or d.get("isigalioja")
        own = {x for ds in law.own_dates.values() for x in ds} if law else set()
        return first, sorted(own - {first}) if first else []

    def _own(self, m: dict) -> str | None:
        """Our act that a reported act is: by the register's code or id, else (no such key known here) by a law's own
        number. "I-…" numbers were given out twice (the Supreme Council, then the Seimas): there the name must match too."""
        keys = [m[k] for k in ("tar", "doc") if m.get(k)]
        if own := next((self.own[k] for k in keys if k in self.own), None):
            return own
        nr = own_number(m.get("title")) if not any(k in self.law for k in keys) else None
        abbr = self.by_number.get(nr or "")
        if abbr and nr.startswith("I-") and self.pages[abbr]["name"].lower() not in " ".join(m["title"].lower().split()):
            return None
        return abbr

    def measure(self, m: dict) -> dict:
        """A reported act with what we know of it."""
        keys = [m[k] for k in ("tar", "doc") if m.get(k)]
        out = {"title": m.get("title"), "tar_kodas": m.get("tar"), "reported": m.get("notified"),
               "official_url": f"https://www.e-tar.lt/portal/lt/legalAct/{m['doc']}" if m.get("doc") else None}
        if own := self._own(m):
            p = self.pages[own]
            edition = re.search(r"redakcija nuo (\d{4}-\d\d-\d\d)", m.get("title") or "")
            out.update(act=own, name=p["name"], number=p["number"], url=p["url"], repealed_from=p["until"],
                       in_force_from=None if APPROVES.search(p["title"]) else p["since"],
                       edition_from=edition.group(1) if edition else None)
        elif nr := next((self.law[k] for k in keys if k in self.law), None):
            d = self.laws.meta[nr]
            first, later = self.dates(nr)
            out.update(number=d["atv_dok_nr"], kind=(d.get("rusis") or "").lower() or None, in_force_from=first, other_dates=later,
                       repealed_from=d.get("negalioja"), title=" ".join((d.get("pavadinimas") or m.get("title") or "").split()),
                       amends=[{"act": a, "name": self.pages[a]["name"], "url": self.pages[a]["url"]} for a in self.amends.get(nr, [])],
                       official_url=out["official_url"] or f"https://www.e-tar.lt/portal/lt/legalAct/{d['dokumento_id']}")
        return {k: v for k, v in out.items() if v}

    def directive(self, celex: str) -> dict | None:
        """For a directive's own page; None when the source has not been read for it."""
        row = self.rows.get(celex)
        if not row or not (row["deadlines"] or row["measures"]):
            return None
        acts = [self.measure(m) for m in row["measures"]]
        # those with a page here (the act, or the one it changes) first, the newest first in each group; a page already
        # in the list (another edition of the act, another change of it) comes last, so the few lines shown are different acts
        acts.sort(key=lambda x: (bool(x.get("url") or x.get("amends")), x.get("edition_from") or x.get("in_force_from") or x.get("reported") or "", x.get("number") or ""), reverse=True)
        seen: set[str] = set()
        target = lambda x: x.get("act") or (x["amends"][0]["act"] if x.get("amends") else None)  # noqa: E731
        again = [x for x in acts if (abbr := target(x)) and (abbr in seen or seen.add(abbr))]
        acts = [x for x in acts if not any(x is y for y in again)] + again
        return {"deadlines": row["deadlines"], **_undated(row), "reported_by_lithuania": acts, "reported_total": len(acts),
                "checked": row["checked"], "source": NIM_URL.format(celex), **_nothing(row)}

    def in_act(self, celex: str | None, abbr: str, added_by: list[str] = ()) -> dict | None:
        """For one directive in a Lithuanian act's list: the deadlines, and of the reported acts this act itself and the
        ones that changed it. `added_by`: the acts the text's own note names as having added the entry."""
        row = self.rows.get(celex or "")
        if not row or not (row["deadlines"] or row["measures"]):
            return None
        mine = []
        for m in row["measures"]:
            keys = [m[k] for k in ("tar", "doc") if m.get(k)]
            if self._own(m) == abbr or any(abbr in self.amends.get(self.law.get(k), ()) for k in keys):
                mine.append(self.measure(m))
        mine.sort(key=lambda x: x.get("in_force_from") or "", reverse=True)
        # the act itself, reported in several editions: said once, by the newest
        this = sorted((x for x in mine if x.get("act")), key=lambda x: x.get("edition_from") or "", reverse=True)
        mine = [x for x in mine if not x.get("act")] + this[:1]
        reported = {x.get("number") for x in mine}
        added = [self._added(nr) for nr in self.adders(celex, abbr, added_by) if self.laws.meta[nr]["atv_dok_nr"] not in reported]
        return {"deadlines": row["deadlines"], **_undated(row), "reported_here": mine, "added_by": added, "reported_total": len(row["measures"]),
                "checked": row["checked"], "source": NIM_URL.format(celex), **_nothing(row)}

    def _added(self, nr: str) -> dict:
        first, later = self.dates(nr)
        d = self.laws.meta[nr]
        return {k: v for k, v in {"number": d["atv_dok_nr"], "kind": (d.get("rusis") or "").lower(), "in_force_from": first, "other_dates": later}.items() if v}

    def _text(self, nr: str) -> str:
        """An amending act's text, when we hold it."""
        reuse.saw("text", nr)
        if nr not in self._texts:
            d = self.laws.meta.get(nr) if self.laws is not None else None
            path = source.DATA / "amending" / ((d or {}).get("dokumento_id") or "?") / "fixed.json"
            try:
                self._texts[nr] = json.loads(path.read_text())["row"].get("tekstas_lt") or ""
            except (OSError, ValueError, KeyError):
                self._texts[nr] = ""
        return self._texts[nr]

    def _names(self, nr: str, celex: str) -> bool:
        """Whether the text of `nr` names the directive. A note stays with a list's number when the entry under it is
        replaced (EEĮ's annex, item 19: a 2023 regulation under a note of a 2021 law), so the note alone proves nothing."""
        return any(r.celex == celex for r in eu.find(self._text(nr)))

    def adders(self, celex: str, abbr: str, noted: list[str] = ()) -> list[str]:
        """The acts that put a directive's entry into this act's annex: the ones the note under the entry names, if their
        text names the directive; and the ones whose own text adds the entry (a new version often has no notes yet)."""
        return [nr for nr in dict.fromkeys([*(n for n in noted if self._names(n, celex)), *self._annexing(celex, abbr)])]

    def _annexing(self, celex: str, abbr: str) -> list[str]:
        reuse.saw("annexing", celex, abbr)
        with reuse.unseen():
            return [n for n, cs in self.annexing.items() if celex in cs and abbr in self.amends.get(n, ())]

    def annexed(self, abbr: str, entries: list[tuple[str, list[str]]]) -> dict[str, list[str]]:
        """Amending act -> the directives it put into this act's annex. `entries`: (CELEX, the acts its note names)."""
        out: dict[str, list[str]] = {}
        for celex, noted in entries:
            for nr in self.adders(celex, abbr, noted) if is_directive(celex) else ():
                out.setdefault(nr, []).append(celex)
        return out

    def by_article(self, annexed: dict[str, list[str]], articles: list) -> dict[str, tuple[str, str]]:
        """Article label -> (amending act, "added" or "amended"), for the acts of `annexed`: the one that made the newest
        change its notes name, else the one that added it, by its note or by the act's own text. The act's text must
        have the article's number: a note the register put under the wrong article proves nothing."""
        out: dict[str, tuple[str, str]] = {}
        if not annexed:
            return out
        key = lambda r: r.nr if r.nr in self.laws.meta else f"{r.nr}/{r.adopted}"  # noqa: E731
        labels = [a.label for a in articles]
        in_text = self._added_articles(annexed, labels)
        for a in articles:
            own = [(n.label.lower(), r) for n in a.notes for r in n.refs]
            refs = [r for _, r in own] + [r for b in a.blocks for n in b.notes or [] for r in n.refs]
            last = max((r.adopted or "" for r in refs), default="")
            added = [key(r) for label, r in own if ADDED.match(label)]
            added, newest = ([nr for nr in xs if nr in annexed and self._numbers(nr, a.label)]
                             for xs in (added, [key(r) for r in refs if r.adopted == last]))
            if hit := next((nr for nr in newest if nr not in added), None):
                out[a.label] = (hit, "amended")
            elif added:
                out[a.label] = (added[0], "added")
            elif (nr := in_text.get(a.label)) and not any(ADDED.match(label) for label, _ in own) and min((r.adopted or "" for r in refs), default="9999") >= self.laws.meta[nr]["priimtas"]:
                title = _bare(a.title)
                if title and title in _bare(self._text(nr)):
                    out[a.label] = (nr, "added")
        return out

    def _numbers(self, nr: str, label: str) -> bool:
        n, _, k = label.partition("-")  # 110-1 is also written 1101, 110(1), 110¹
        forms = [label, n + k, f"{n}({k})", n + k.translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹"))] if k else [n]
        number = re.compile(rf"(?<![\d.])(?:{'|'.join(map(re.escape, forms))})(?!\d)")
        return any((m := number.search(line)) and (not line[:m.start()].strip(" „") or re.search(r"straipsn|punkt", line, re.I))
                   for line in self._text(nr).splitlines())

    def article_fact(self, hit: tuple[str, str], annexed: dict[str, list[str]], names: dict[str, dict]) -> dict:
        """What an article says of the act that added or last changed it: which directives that act put into the annex,
        with their deadlines. Not that the article transposes them. `names`: CELEX -> {short, url} of the annex's list."""
        nr, how = hit
        d = self.laws.meta[nr]
        return {"law": d["atv_dok_nr"], "kind": (d.get("rusis") or "").lower(), "adopted": d.get("priimtas"), "relation": how,
                "directives": [{"celex": c, "short": names[c]["short"], "url": names[c]["url"], **deadline_fields(self.rows.get(c))} for c in annexed[nr]]}

    def _added_articles(self, annexed: dict, labels: list[str]) -> dict[str, str]:
        """Article label -> the act whose own text adds it ("Papildyti Kodeksą 110¹ straipsniu"); not when its number,
        written without the index ("1101"), could be two of our articles."""
        out = {}
        for nr in annexed:
            try:
                law = self.laws.get(nr)
            except Exception:  # noqa: BLE001  a text we can't read says nothing
                law = None
            for token in [t for o in getattr(law, "additions", ()) for t in law.targets.get(o, [])]:
                fits = [x for x in labels if currency._matches(token, x)]
                if len(fits) == 1:
                    out[fits[0]] = nr
        return out


reuse.READ["text"] = lambda site, act, nr: site.transposition._text(nr)
reuse.READ["annexing"] = lambda site, act, celex, abbr: site.transposition._annexing(celex, abbr)
ADDED = re.compile(r"papildyta (?:nauju )?(?:straipsniu|punktu)|(?:įstatymas|kodeksas) papildyta?s? (?:nauju )?straipsniu", re.I)


def _bare(s: str) -> str:
    return re.sub(r"\W+", "", s or "").lower()


def deadline_fields(row: dict | None) -> dict:
    """An article's facts on a directive's deadlines; {} when there is none Lithuania had."""
    d = deadlines_for_lt(row)
    return {"transposition_deadlines": d, **_undated(row)} if d else {}


def when(x: dict, day: str) -> str:
    """"įsigaliojo 2022-08-01"; "įsigalios 2027-01-01, kai kurios nuostatos – 2027-01-02, 2027-09-01"; "" if not known."""
    first = x.get("in_force_from")
    if not first:
        return ""
    out = f"{'įsigalios' if first > day else 'įsigaliojo'} {first}"
    if x.get("other_dates"):
        out += f", kai kurios nuostatos – {', '.join(x['other_dates'])}"
    if (x.get("repealed_from") or "9999") <= day:
        out += f", neteko galios {x['repealed_from']}"
    return out


UNDATED = " ir dar vienas, kurio datos šaltinis nenurodo"


def deadline_words(deadlines: list[str]) -> str:
    """Every deadline, in words for a directive's page; one from before the accession says so."""
    return ", ".join(deadlines) + (f" (Lietuva ES narė nuo {MEMBER_SINCE})" if deadlines and deadlines[0] < MEMBER_SINCE else "")


INDEXED = 40  # reported acts of one directive in articles.json; data.json has all


def _brief(x: dict) -> dict:
    keep = ("name", "number", "url", "edition_from", "in_force_from", "other_dates", "repealed_from")
    out = {k: x[k] for k in keep if x.get(k)}
    if not x.get("act"):  # not an act with a page: its title, and the acts it changes that have one
        out.update({k: x[k] for k in ("title", "official_url") if x.get(k)}, **({"amends": [a["url"] for a in x["amends"]]} if x.get("amends") else {}))
    return out


def for_index(eu_list: list[dict], transposed: dict | None) -> dict:
    """The same facts, shorter, for articles.json, which the agents' API reads (get_act_contents, related): a directive's
    `transposition`; a Lithuanian act's `eu_directives` (the directives of its annex the source knows)."""
    out = {}
    if transposed:
        out["transposition"] = {**transposed, "reported_by_lithuania": [_brief(x) for x in transposed["reported_by_lithuania"][:INDEXED]]}
    rows = [x for x in eu_list if x.get("transposition")]
    if rows:
        dates = ("number", "in_force_from", "other_dates", "repealed_from")
        short = lambda xs: [{"this_act": True} if x.get("act") else {k: x[k] for k in dates if x.get(k)} for x in xs]  # noqa: E731
        out["eu_directives"] = {
            "source": "EUR-Lex (CELLAR)", "checked": min(x["transposition"]["checked"] for x in rows),
            "list": [{k: v for k, v in {"celex": x["celex"], "name": x["short"], "deadlines": x["transposition"]["deadlines"],
                                        "undated_deadline": x["transposition"].get("undated_deadline"),
                                        "reported_here": short(x["transposition"]["reported_here"]), "added_by": short(x["transposition"]["added_by"]),
                                        "reported_total": x["transposition"]["reported_total"], "note": x["transposition"].get("note")}.items()
                      if v or k == "reported_total"} for x in rows]}
    return out
