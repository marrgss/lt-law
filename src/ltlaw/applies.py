"""How a change applies: the rules an amending law gives in its own last article ("Šio įstatymo 17 straipsnyje išdėstyto … 47
straipsnio … reikalavimas netaikomas iki 2026 m. spalio 31 d. …"). The Seimas Chancellery's consolidations leave them out, so an
article's text alone misleads about old contracts, pending cases and rights that begin later than the text (D-110).

Quoted word for word, on the articles they name: by the act's name and the article's number ("Darbo kodekso 59 straipsnio"), through
the amending law's own article ("šio įstatymo 17 straipsnis", whose heading names the article it changes), or, when the rule speaks of
the whole law, on every article the law changes. A rule we can't place is left out: missing is the state before this, a wrong place
would be new. Left out for the same reason: laws that amend another amending law, and a law amended since our copy of it was made."""
from __future__ import annotations

import datetime as dt
import json
import re

from . import currency, reuse, source

SINCE_YEARS = 3    # amendments adopted this long ago or later: older rules rarely decide a case today
RULES, LONGEST = 8, 1500  # paragraphs an article shows, characters of one (a longer one is left out, never cut)

SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
HEAD = re.compile(r"^[ \t]*(\d+)[ \t]+straipsnis\.?[ \t]*([^\n]*)$", re.M)
FINAL = re.compile(r"(šio )?((konstitucinio įstatymo|įstatymo|kodekso|statuto) )?(įsigalioj|baigiamosios|pereinamosios|įgyvendinim|taikym)", re.I)
END = re.compile(r"\n\s*(?:Skelbiu šį|Respublikos Prezident|Pakeitimai:|\*\*\*)")
NOTE = re.compile(r"^[^\n]{0,60}(?:pakeitimai|papildyta|pakeista)[^\n]{0,40}:\s*\n(?:\s*Nr\.[^\n]*\n?)+", re.I | re.M)

NUM, AND = r"\d+(?:-\d+)?", r"(?:, | ir | bei | ar | arba |, taip pat | ir \(ar\) )"
NUMS = rf"{NUM}(?:(?:{AND}|–){NUM})*"
PART = rf"{NUMS} (?:dal|punkt|papunk)\w+"
ITEM = rf"{NUMS} straipsn\w+(?: {PART}(?:(?:{AND}| ){PART})*)?"
LIST = rf"{ITEM}(?:{AND}{ITEM})*"
OWN = re.compile(rf"\b[Šš]io įstatymo ({LIST})")
SETS_OUT = re.compile(r"\s+(?:išdėst|pakeis|papildyt|pildom|nustat|nurod)\w+")
TITLE_OF_A_LAW = re.compile(r"[^.;„]{0,60}?\b(?:pakeitimo|papildymo|pripažinimo)\b")
S = r"(?:[^.;]|(?<=[ \d][md])\.)"  # inside one sentence: the dots of "2026 m. spalio 31 d." don't end it
PARTICIPLE = r"\w+(?:t[aioų]s|t[aų]|t[ai]e?ms|toms|tiems|tam|tai|tame|tuose|tose|toje|tais|tomis|tos|tų|tus|usi\w*|[iu]s(?:iems|ių))\b"
APPLIES = re.compile(rf"taikom|taikyt|taikant|pradeda|toliau galioja|lieka galioti|galioja iki|(?:iki|po) (?:šio įstatymo|\d{{4}} m\.){S}{{0,120}}?{PARTICIPLE}", re.I)
TASK = re.compile(rf"\b(?:priima|parengia|patvirtina|pakeičia|pateikia Lietuvos Respublikos Seimui|atlieka|paskelbia)\b{S}*(?:įgyvendinam|teisės akt|vertinim|projekt|interneto svetain)", re.I)
DEADLINE = re.compile(rf"\biki (\d{{4}} m\. \w+ \d{{1,2}}) d\.(?! {PARTICIPLE})")  # not "iki … d. paskirtos pensijos"
WHOLE = re.compile(rf"\b(?:šio įstatymo (?:nuostatos|reikalavimai)|šis įstatymas)\b{S}*?\b(?:ne)?taikom", re.I)
WHOLE_FIRST = re.compile(r"(?:Šio įstatymo (?:nuostatos|reikalavimai)|Šis įstatymas),? (?:ne)?taikom")
EXCEPT = re.compile(rf",? išskyrus {S}*?(?=, (?:ne)?taikom|, įsigalioja|[.;]|$)")
PLACE = re.compile(r"(?:yje|iuose|uose|ame|te|se)$")  # "…straipsnyje, … 1 dalyje": where the wording that follows is set out
BARE = re.compile(rf"(?:, | ir )({ITEM})(?![\w²³])")  # "…, 8 straipsnis, 12 straipsnio 1 dalis ir 24–31 straipsniai": the same act's, goes on without its name
HERE = re.compile(rf"\b[Šš]io straipsnio ({NUMS}) dal\w+")


def paragraphs(text: str) -> list[tuple[int, str, str]]:
    """(own article, paragraph's number or "", words) of the amending law's articles on entry into force and application."""
    text = currency._sup_parens(currency.spaces(text or ""))
    quoted = currency._quoted(text)
    heads = [h for h in HEAD.finditer(text) if not quoted(h.start())]
    out = []
    for i, h in enumerate(heads):
        if not FINAL.match(h[2].strip()):
            continue
        body = text[h.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
        body = NOTE.sub("\n", END.split(body)[0])
        for p in re.split(r"\n\s*(?=\d{1,2}(?:-\d+)?\.\s)", "\n" + body):
            p = " ".join(p.split())
            m = re.match(r"(\d{1,2}(?:-\d+)?)\. (.*)", p)
            if p:
                out.append((int(h[1]), m[1] if m else "", m[2] if m else p))
    return out


def act_name(title: str) -> str | None:
    """The amended act's name as a law's title gives it, for a pattern: "darbo kodekso", 'įstatymo „Dėl užsieniečių teisinės padėties“'."""
    t = re.sub(r"^\s*Lietuvos Respublikos\s+", "", " ".join(title.split()))
    m = re.match(r"(?:įstatymo „[^“]+“|[^„\d]*?\b(?:įstatymo|kodekso|statuto))(?= )", t)
    return m[0] if m else None


def named(p: str, name: str | None) -> list[re.Match]:
    """Where the paragraph names articles of the act itself, by its whole name: "Pareigūnų ir karių valstybinių pensijų įstatymo"
    is not "Valstybinių pensijų įstatymo", and another law's title with article numbers in it names nothing."""
    if not name:
        return []
    first = f"(?:(?<=Respublikos ){re.escape(name[0].lower())}|{re.escape(name[0].upper())})"
    rx = re.compile(rf"(?<!\w){first}{re.escape(name[1:])}(?: Nr\. [\w-]+)? ({LIST})")
    return [m for m in rx.finditer(p) if not TITLE_OF_A_LAW.match(p[m.end():])]


def articles(items: str) -> list[str]:
    """The article numbers in "3 straipsnio 1 dalis, 6 ir 7 straipsniai"."""
    return [n for m in re.finditer(rf"({NUMS}) straipsn", items) for n in currency._range_nums(re.sub(AND, ", ", m[1]))]


def rules(text: str, law: "currency.AmendingLaw", title: str = "", day: str = "0000") -> list[dict]:
    """[{"own", "par", "text", "direct": the act's articles it names, "through": the law's own articles, "whole"}], in the law's order."""
    out, every = [], paragraphs(text)
    name = act_name(title)
    for own_art, par, p in every:
        if not 40 <= len(p) <= LONGEST or not APPLIES.search(p) or TASK.search(p) and "taikom" not in p:
            continue
        if re.search(r"įsigalioja (?:tok|ši)\w*|redakcija:", p):
            continue  # a staged wording: the site shows it as the article's coming text
        if not re.search(r"taikom|galioj|pradeda|įsigalioj", p) and (ds := DEADLINE.findall(p)) and re.search(r"\b(?:privalo|turi|perskaičiuoja|išmoka|pateikia|perduoda|suderina)\b", p) \
                and max(_iso(d) for d in ds) < day:
            continue  # a task whose last day has passed
        bare = re.sub(r"„[^“”]*[“”]", lambda m: m[0] if name and m[0] in name else "„“", p)  # a quoted wording's "šio įstatymo" is the act's
        said = EXCEPT.sub("", bare)
        direct = [m for m in named(said, name) if not (law.rewrite_own is not None and re.search(r"galioj\w+ [^,;]{0,60}$", said[:m.start()]))]
        nums = [n for m in direct for n in articles(m[1])]
        if direct and law.rewrite_own is not None:
            nums += [n for m in BARE.finditer(said, direct[0].end()) if re.search(r"(?:is|ys|iai|as|ai)$", m[1]) for n in articles(m[1])]
        # "šio įstatymo 20 straipsnio 3 dalyje" of a law that speaks of the act by the same words: the act's article, already named
        through = {int(n) for m in OWN.finditer(said) for n in articles(_alone(m[1]) if direct and SETS_OUT.match(said[m.end():]) else m[1])
                   if n.isdigit()} - law.entry_articles
        if law.rewrite_own is None and through & {int(n) for n in nums if n.isdigit()}:
            through = set()
        whole = bool(WHOLE_FIRST.match(said)) and not (direct and OWN.search(said)) or not direct and not through and bool(WHOLE.search(said))
        if direct or any(law.targets.get(o) for o in through) or whole:
            out.append({"own": own_art, "par": par, "text": p, "direct": nums, "through": sorted(through), "whole": whole})
    return out


def _alone(items: str) -> str:
    """"6 straipsnio, 12 straipsnyje" before "išdėstyto … 48² straipsnio": 48² is what the 12th sets out, the 6th stands alone."""
    parts = re.findall(ITEM, items)
    while parts and PLACE.search(parts[-1]):
        parts.pop()
    return ", ".join(parts)


def _iso(d: str) -> str:
    m = re.match(r"(\d{4}) m\. (\w+) (\d+)", d)
    return f"{m[1]}-{currency.MONTHS.get(m[2].lower(), 12):02d}-{int(m[3]):02d}"


def resolve(token: str, law: "currency.AmendingLaw", labels: set[str]) -> str | None:
    """The act's article an amending law's number means: "191" is 19¹ when the law's title says "19-1" and not "191"; else article 191
    if the act has one; else the one raised reading the act has."""
    if token in labels and ("-" in token or token in law.title_targets):
        return token
    said = {t for t in law.title_targets if "-" in t and t.replace("-", "") == token}
    if len(said) == 1 and token not in law.title_targets:
        return next(iter(said & labels), None)
    if token in labels:
        return token
    hits = {x for x in labels if "-" in x and x.replace("-", "") == token}
    return hits.pop() if len(hits) == 1 else None


def places(rule: dict, law: "currency.AmendingLaw", labels: set[str]) -> set[str]:
    """The act's articles the rule stands on."""
    changed = {o: {x for t in ts if (x := resolve(t, law, labels))} for o, ts in law.targets.items()}
    every = set().union(*changed.values()) if changed else set()
    if rule["whole"]:
        return every
    direct = {x for t in rule["direct"] if (x := resolve(t, law, labels))}
    if law.rewrite_own is None:
        direct &= every  # an article the law doesn't change is named for another reason
    return direct | {x for o in rule["through"] for x in changed.get(o, ())}


def begins(rule: dict, law: "currency.AmendingLaw", label: str, labels: set[str]) -> str | None:
    """The day the change the rule speaks of took or takes effect: of the amending law's own articles that change this article (XV-969
    changes DK 23 twice, from 2026-06-07 and from 2027-01-01: those the rule names), else of the whole new wording. None when its parts
    start on different days: the rule doesn't say which part, and a wrong day is worse than none."""
    own = [o for o, ts in law.targets.items() if any(resolve(t, law, labels) == label for t in ts)]
    said = {int(n) for m in OWN.finditer(rule["text"]) for n in articles(m[1]) if n.isdigit()}
    if law.rewrite_own is not None and (law.rewrite_own in said or not own):
        own = [law.rewrite_own]
    own = [o for o in own if o in said] or own
    days = {x for o in own for x in law.own_dates.get(o, set()) | ({law.default} if o not in law.exceptions and o not in law.whole else set())}
    return days.pop() if len(days) == 1 and not law.unresolved else None


def with_referred(rs: list[dict], text: str) -> list[dict]:
    """The rules with the paragraphs they lean on ("Šio straipsnio 4 ir 9 dalyse nurodyti …"), in the law's order."""
    every = {(o, par): p for o, par, p in paragraphs(text) if par}
    have = {(r["own"], r["par"]) for r in rs}
    for r in list(rs):
        for n in (n for m in HERE.finditer(r["text"]) for n in currency._range_nums(re.sub(AND, ", ", m[1]))):
            k = (r["own"], n)
            if k in every and k not in have and len(every[k]) <= LONGEST and not TASK.search(every[k]):
                have.add(k)
                rs.append({"own": r["own"], "par": n, "text": every[k], "direct": [], "through": [], "whole": False})
    return sorted(rs, key=lambda r: (r["own"], [int(x) for x in re.findall(r"\d+", r["par"])]))


def raised(text: str, law: "currency.AmendingLaw", title: str, labels: set[str], anchors: dict[str, set[str]]) -> str:
    """The law's words with the raised digits the open data lose, where the paragraph names this act: "Mokslo ir studijų įstatymo 762
    straipsnio" is 76² when the act has it; the same for a part or a point ("171 dalies") the article has. Whatever isn't
    certain stays as it is, and so do other acts' numbers and the amending law's own."""
    up = lambda label: label.split("-")[0] + label.split("-")[1].translate(SUP) if "-" in label else label  # noqa: E731

    def item(m: re.Match) -> str:
        nums = [resolve(n, law, labels) or n for n in re.findall(NUM, m[1])]
        have = anchors.get(nums[0], set()) if len(nums) == 1 else set()

        def part(x: re.Match) -> str:
            kind = "d" if x[2].startswith("dal") else "p"
            known = {a for y in have for a in re.findall(rf"(?:^|-){kind}(\d+(?:-\d+)?)(?=-[dp]|$)", y)}

            def one(n: re.Match) -> str:
                hits = [a for a in known if "-" in a and a.replace("-", "") == n[0]]
                return up(hits[0]) if n[0] not in known and len(hits) == 1 else n[0]
            return re.sub(NUM, one, x[1]) + " " + x[2]
        it = iter(nums)
        return re.sub(NUM, lambda _: up(next(it)), m[1]) + m[2] + re.sub(rf"({NUMS}) ((?:dal|punkt|papunk)\w+)", part, m[3])

    for m in reversed(named(text, act_name(title))):
        text = text[:m.start(1)] + re.sub(rf"({NUMS})( straipsn\w+)((?: {PART}(?:(?:{AND}| ){PART})*)?)", item, m[1]) + text[m.end(1):]
    return text


def _amends(d: dict, meta: dict[str, dict]) -> str | None:
    """The amending law this law amends ("… papildymo 17-1, 48-1 … straipsniais įstatymo Nr. XV-330 51 straipsnio pakeitimo įstatymas"): by the
    register's title of the law whose number it cites, whatever stands between (currency.OF_LAW knows fewer forms)."""
    for nr in re.findall(r"įstatymo nr\. ([ivxl]+-\d+)", re.sub(r"„[^“”]*[“”]", "", (d.get("pavadinimas") or "").lower())):
        if re.search(r"(?:pakeitimo|papildymo|pripažinimo)\b.*įstatymas\W*$", (meta.get(nr.upper()) or {}).get("pavadinimas") or "", re.I | re.S):
            return nr.upper()
    return None


def recent(laws: "currency.Laws", day: str) -> dict[str, tuple[dict, "currency.AmendingLaw", list[dict]]]:
    """Amending laws of the last SINCE_YEARS whose text we hold and that have such rules: read once a run."""
    if getattr(laws, "_applies", None) is None:
        with reuse.unseen():
            laws._applies = _recent(laws, day)
    return laws._applies


def naming(laws: "currency.Laws", scope_act: dict, day: str) -> dict[str, tuple[dict, "currency.AmendingLaw", list[dict]]]:
    """Those of them whose title names this act."""
    reuse.saw("act:applies")
    with reuse.unseen():
        return {nr: x for nr, x in recent(laws, reuse.real(day)).items() if currency._names_act(x[0], scope_act)}


reuse.READ["act:applies"] = lambda site, act: {nr: [d, rs, text] for nr, (d, _, rs, text) in naming(site.laws, act, site.day).items()}


def _recent(laws: "currency.Laws", day: str) -> dict:
    since = (dt.date.fromisoformat(day) - dt.timedelta(days=round(365.25 * SINCE_YEARS))).isoformat()
    ours = {nr: d for nr, d in laws.meta.items() if (d.get("priimtas") or "") >= since and d.get("rusis") in source.LAW_TYPES
            and re.search(r"pakeitimo|papildymo|pripažinimo", d.get("pavadinimas") or "")}
    amended: dict[str, set[str]] = {}
    for nr, d in ours.items():
        if x := _amends(d, laws.meta):
            amended.setdefault(x, set()).add(nr)
    of_laws = set().union(*amended.values()) if amended else set()
    out = {}
    for nr, d in ours.items():
        p = source.DATA / "amending" / d["dokumento_id"] / "fixed.json"
        if nr in of_laws or not p.exists():
            continue  # a law amending another amending law: its article numbers are that law's
        text = json.loads(p.read_text())["row"].get("tekstas_lt") or ""
        if any(x not in text for x in amended.get(nr, ())) or not (law := laws.get(nr)):
            continue  # changed since our copy: its rules may be others now
        if r := rules(text, law, d["pavadinimas"], day):
            out[nr] = (d, law, r, text)
    return out


def for_act(laws: "currency.Laws", scope_act: dict, day: str, labels: set[str], anchors: dict[str, set[str]]) -> dict[str, list[dict]]:
    """label -> [{"law", "adopted", "where", "applies_from", "text"}] for the articles of one act, the newest law first.
    `applies_from`: the first day of the change the rule speaks of."""
    out: dict[str, list[dict]] = {}
    born = str(scope_act.get("adopted") or (laws.meta.get(scope_act.get("number") or "") or {}).get("priimtas") or "")
    for nr, (d, _, rs, text) in sorted(naming(laws, scope_act, day).items(), key=lambda x: (x[1][0].get("priimtas") or "", x[0]), reverse=True):
        if born > (d.get("priimtas") or ""):
            continue
        law = laws.get(nr)  # the same one, with what it was read from
        on: dict[str, list[dict]] = {}
        for r in rs:
            for label in places(r, law, labels):
                on.setdefault(label, []).append(r)
        for label, mine in on.items():
            starts = [begins(r, law, label, labels) for r in mine]
            first = starts[0] if len(set(starts)) == 1 else None
            for r in with_referred(list(mine), text):
                out.setdefault(label, []).append({
                    "law": nr, "adopted": d["priimtas"], "where": f"{r['own']} str." + (f" {r['par']} d." if r["par"] else ""),
                    "applies_from": starts[mine.index(r)] if r in mine else first,
                    "text": raised(r["text"], law, d["pavadinimas"], labels, anchors)})
    return {k: v[:RULES] for k, v in out.items()}
