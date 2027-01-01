"""Is a newly added act read and labelled right? Checked against the register's own open data only (D-114).

Two halves, each a list of findings; a finding with `hold` keeps the act out until a person has looked:
  reading  a second, simpler reading of the source text, written apart from the parser (parse.py, points.py): every line of
           the document stands on a page, no heading, point or annex stands inside another provision, the numbers go on
           without a jump the text doesn't explain
  labels   what the register says about the act apart from the amending acts' texts: the adoption day of every act that
           amended it (`pakeista`), its list of consolidations, and the consolidation valid today set beside our labels
What neither can see: an error the source itself has, and an amendment the register does not have yet. A person's look at a
few acts of a batch covers that (`sample`). Nothing here asks any server for anything.
"""
from __future__ import annotations

import collections
import datetime as dt
import hashlib
import re
import unicodedata
from dataclasses import dataclass, field

_UP, _LO = "A-ZĄČĘĖĮŠŲŪŽ", "a-ząčęėįšųūž"
_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


@dataclass
class Finding:
    code: str                # lost-text | heading-inside | article-inside | point-inside | annex-inside | numbering | restart | annexes | …
    why: str                 # for a person: what was seen, with the place
    where: list[str] = field(default_factory=list)   # provision or annex numbers
    hold: bool = True


# --- the source text, read apart from the parser ------------------------------------------------

def raw_lines(text: str) -> list[str]:
    """The source's lines: one kind of space, no part markers, no empty lines."""
    t = re.sub(r"part_?[0-9a-f]{32}_?end", "", text or "")
    return [x for x in (re.sub(r"[\s\xa0\u2000-\u200b\u202f\ufeff]+", " ", l).strip() for l in t.split("\n")) if x]


def _key(s: str) -> str:
    """Letters and digits only, so "22¹.", "22-1." and "221." are one line."""
    return re.sub(r"[^0-9a-ząčęėįšųūž]+", "", unicodedata.normalize("NFC", s or "").translate(_SUP).lower())


def roman(s: str) -> int | None:
    n, v = 0, [_ROMAN.get(c) for c in s.upper()]
    if not v or None in v:
        return None
    for a, b in zip(v, v[1:] + [0]):
        n += -a if b > a else a
    return n


def _base(label: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"(\d+)(?:-(\d+))?", label)
    return (int(m[1]), int(m[2] or 0)) if m else None


# "VI SKYRIUS …", "iII. SKYRIUS …", "ketvirtasis SKIRSNIS …", "II skyrius. Nuorodos"; not "2 skyrius, 4 tomas" (a book), nor a
# sentence that begins with one ("III skyrius taikomas …"), nor a repealed one's stub, which e-tar prints in the same place
RE_HEADING = re.compile(rf"^(?:[IVXLCivxlc]{{1,9}}[\d-]*\.?|\d{{1,2}}(?:-\d+)?\.?|(?:[{_UP}{_LO}]+ )?[{_UP}{_LO}]+(?:asis|oji|ASIS|OJI)[\d()-]*\.?) "
                        rf"(SKYRIUS|SKIRSNIS|[Ss]kyrius|[Ss]kirsnis)(?=$|\.|\s+[{_UP}]|\s+[{_LO}]+\W+[{_UP}])")
RE_SECTION_LINE = re.compile(rf"^[{_UP}{_LO}]+(?:is|IS) SKIRSNIS\.?\s+(\S.+)$")
RE_APPROVED = re.compile(r"^PATVIRTINTA\b", re.I)
RE_GONE = re.compile(r"\bNete(?:ko|nka) galios\b", re.I)
RE_ANNEX_LINE = re.compile(r"^(?:(?:.{0,250}\s)?(\d+(?:-\d+)?)\s+|.{0,250}\s)?(?:priedas|PRIEDAS|Priedas)$")
RE_NUMBERED = re.compile(r"^(\d+)(?:([.-])(\d{1,2}))?(\.*)(\s*)(.*)$")
_NOTE_LINE = re.compile(r"^(?:Nr\.\s|TAR pastaba|[\w ]*pakeitimai:|\(?pak\.|[IVXL]+-\d+, \d{4}-|\d{4}-\d\d-\d\d, (?:Žin\.|paskelbta TAR ))|\(pak\. |^Papildyta |^Pakeistas? ", re.I)
_STAMP = re.compile(r"^(?:PATVIRTINT|Forma patvirtinta|Lietuvos Respublikos [\w ,]*(?:ministro|ministerijos|Vyriausybės|tarybos|direktoriaus|viršininko)?$)|"
                    r"(?:įsakym|nutarim|sprendim)\w+\s+Nr\.|redakcija\)?$|^\(.*\)$|^\d{4} m\. \w+ \d+ d\.", re.I)
RE_DATED = re.compile(r"^(?:Straipsni|Straipsnio dali|Dali|Punkt|Papunkči|Pastraip)\w*(?: \w+)? redakcija nuo (\d{4}-\d\d-\d\d)")
# the first lines of an annex header name whose annex it is: "… tvarkos aprašo" / "2 priedas"
RE_OWNER = re.compile(r"(?<!\w)(?:aprašo|taisyklių|nuostatų|metodikos|reikalavimų|programos|sąrašo|tvarkos|įsakymo|įstatymo|nutarimo)$")
RE_LATER = re.compile(r"redakcija nuo \d{4}\b.*:$")
_SEPARATOR = re.compile(r"^[\W_]+$")
RE_ROMAN_LINE = re.compile(r"^([IVXLCivxlc]{1,7})\s?\.\s*(.+)$")
RE_WRAPPED = re.compile(r"^(straipsnis|skyrius|skirsnis)\.\s*(.+)$", re.I)
RE_FILE = re.compile(r"\((?:pagal|pak\.?|nuo)? ?[\w./-]*\d[\w./-]*\)$|^[\w.-]+[-_]\w*\d+\w*[ _]\S*(?:apra[sš]|pried|pr\b|form)|\.(?:docx?|pdf|xlsx?)$|^\d+(?:-\d+)? pried", re.I)
RE_GROUP_NOTE = re.compile(r"^(?:Įstatymas|Kodeksas|Statutas|Nutarimas|Įsakymas|Priedas|Priedai|Skyrius|Skirsnis|Punktas) (?:papildyt|pakeist|netek)|^priedai$", re.I)


def _document(lines: list[str], act) -> tuple[int, int]:
    """The lines [begin, end) from our document's first provision to its end: the act-level amendment list, or the next
    approved document of the same order."""
    end = next((k for k in range(len(lines) - 1, -1, -1) if lines[k] == "Pakeitimai:"), len(lines))
    arts = act.main.articles
    first = next((_key(a.blocks[0].text) for a in arts if a.blocks), "")  # a repealed point 1 has no text
    points = getattr(act, "unit", None) == "punktas"
    if points:
        at = [k for k, l in enumerate(lines[:end]) if first and _key(l) == first]
        ours = next((k for k, l in enumerate(lines[:end]) if RE_APPROVED.match(l)), 0)
        begin = next((k for k in at if k > ours), at[0] if at else None)  # not the order's own words quoting point 1
    else:  # a code's approving law numbers its own articles first: ours is the one with our title
        at = [k for k, l in enumerate(lines[:end]) if re.match(rf"^„?{re.escape(arts[0].label.split('-')[0])}\S* straipsnis\b", l)]
        title = _key(arts[0].title)
        begin = next((k for k in at if title and title in _key(" ".join(lines[k:k + 3]))), at[0] if at else None)
    if begin is None:
        return 0, 0
    if points:
        end = next((k for k in range(begin + 1, end) if RE_APPROVED.match(lines[k])), end)
    return begin, end


def _own_lines(text: str, act) -> list[str]:
    """The lines of our document outside its annexes: a form's "9. Kontaktai" is no evidence of a point 9."""
    lines = raw_lines(text)
    begin, end = _document(lines, act)
    annexed = {_key(b.text) for x in act.main.annexes for b in x.blocks}
    return [l for l in lines[begin:end] if _key(l) not in annexed]


def lost_lines(text: str, act) -> tuple[list[str], list[str]]:
    """Lines of our document that no page shows, headers and notes apart: among the provisions, and after the last of them
    (annexes, forms). A line printed twice and shown once counts."""
    lines = raw_lines(text)
    begin, end = _document(lines, act)
    main, shown, joined = act.main, collections.Counter(), []
    for a in main.articles:
        for v in [a, *a.variants, *a.duplicates]:
            shown.update(_key(b.text) for b in v.blocks)
            joined.append(v.title)
    for h in main.headings:
        joined.append(h.title)
        shown.update(_key(r) for r in h.remarks)
    for x in main.annexes:
        shown.update(_key(b.text) for b in x.blocks)
        shown.update(_key(l) for l in x.history)
        joined += [x.title, x.header]
    shown.update(_key(l) for l in [*main.preamble, *main.signature])
    titles, big = "|".join(_key(j) for j in joined), "|" + "|".join(shown)
    last = [_key(b.text) for a in main.articles[-1:] for b in a.blocks if len(_key(b.text)) > 8]
    body = max((k for k in range(begin, end) if last and _key(lines[k]) in last), default=end)
    out = []
    for k in range(begin, end):
        l, key = lines[k], _key(lines[k])
        if not key or _SEPARATOR.match(l):
            continue
        if shown[key] > 0:
            shown[key] -= 1
            continue
        # a wrapped line is part of a longer one of ours; a numbered line has to begin one
        if len(key) >= 4 and (key in titles or ("|" + key if re.match(r"\d+(?:[.-]\d+)*[.)]", l) else key) in big) or RE_GONE.search(l) or _NOTE_LINE.search(l) or _STAMP.search(l):
            continue
        if RE_HEADING.match(l) or RE_ANNEX_LINE.match(l) or re.match(r"^„?\d+\S* straipsnis\b", l):
            continue  # shown in their own form; whether each was found: headings_inside, annexes, numbering
        if (m := RE_ROMAN_LINE.match(l) or RE_WRAPPED.match(l)) and _key(m[2]) in titles:
            continue  # "II. SĄVOKOS", "straipsnis. Atsakomybė" under its number: the title is shown, its figure apart
        if (m := RE_SECTION_LINE.match(l)) and any(_key(m[1]) == _key(h.title) for h in main.headings):
            continue  # "ketvirtasis SKIRSNIS aplinkybės, kurios …": a title in small letters (STR 2.05.21), shown as a heading
        if RE_FILE.search(l) or RE_GROUP_NOTE.match(l) or RE_LATER.search(l):
            continue  # the names of attached files under the text ("3 priedas (pagal V-1569)"), a note without its act
        if l.endswith(":") and k + 1 < len(lines) and _NOTE_LINE.search(lines[k + 1]):
            continue
        if len(l) < 160 and any(RE_ANNEX_LINE.match(x) for x in lines[k + 1:k + 7]):
            continue  # a line of an annex's header
        if k + 1 < len(lines) and RE_LATER.search(lines[k + 1]):
            continue  # the wording before a dated one that follows
        out.append((k, l))
    return [l for k, l in out if k <= body], [l for k, l in out if k > body]


def _before(text: str, act) -> list[str]:
    """Numbered provisions between the approval mark and our first one: a quoted "1 straipsnis" taken for the act's start."""
    lines = raw_lines(text)
    begin, _ = _document(lines, act)
    ours = next((k for k in range(begin - 1, -1, -1) if RE_APPROVED.match(lines[k])), None)
    shown = {_key(l) for l in act.main.preamble}  # an EU document's recitals are numbered too
    return [] if ours is None else [l for l in lines[ours:begin] if re.match(rf"^\d+\. [{_UP}]", l) and _key(l) not in shown and not RE_GONE.search(l)]


# --- the reading ----------------------------------------------------------------------------------

# "9(1) straipsnis. …", "393 straipsnis Motinystės …": an article's own line, however written (B110); not "12 straipsnis, …" in a
# sentence, a quoted „10 straipsnis. …“, or a note ("1254 straipsnis netenka galios …")
RE_ARTICLE_LINE = re.compile(r"^\d[\d.\-¹²³⁴⁵⁶⁷⁸⁹]{0,8}(?: ?\(?\d+\)?)? straipsnis\.? [A-ZĄČĘĖĮŠŲŪŽ]")


RE_NOTE_LINE = re.compile(r"^(?:Nr\. ?\S+, ?\d{2,4}[- .]\d\d[- .]\d\d\.?,|\d{4}[- .]\d\d[- .]\d\d\.?, ?Žin\.|Nr\. ?[^\s)]+,$|"
                          r"Lietuvos Respublikos Konstitucin\w+ Teism\w+, ?Nutarimas$|"
                          r"(?:Straipsnio|Dalies|Punkto|Papunkčio|Skyriaus|Skirsnio)(?: \w+){0,2} pakeitim(?:as|ai):?$)")


def _inside(act) -> list[Finding]:
    """A heading, a point or an annex header standing inside a provision: the parser took it for the text's own words."""
    main, points = act.main, getattr(act, "unit", None) == "punktas"
    heads, pts, stamps, dated, arts, notes = [], [], [], [], [], []
    labels = {a.label for a in main.articles}
    for a in main.articles:
        b0 = _base(a.label)
        for v in [a, *a.variants, *a.duplicates]:
            texts = [" ".join(b.text.split()) for b in v.blocks]
            for j, (b, t) in enumerate(zip(v.blocks, texts)):
                if b.kind == "editorial" or (points and j == 0):
                    continue
                if len(t) < 300 and (RE_HEADING.match(t) or
                                     (m := RE_ROMAN_LINE.match(t)) and roman(m[1]) and _capitals(m[2])):
                    heads.append((a.label, t))
                elif not points and RE_ARTICLE_LINE.match(t):
                    arts.append((a.label, t))
                elif (m := RE_DATED.match(t)) and m[1] <= (act.version_from or ""):  # a later one is shown with its date
                    dated.append((a.label, t))
                elif re.match(r"^PATVIRTINTA\b", t):
                    stamps.append((a.label, t))
                elif RE_NOTE_LINE.match(t):
                    notes.append((a.label, t))
                elif points and b.kind == "para" and b0 and (why := _swallowed(t, b0, labels, texts[j + 1:])):
                    pts.append((a.label, why))
    out = []
    if heads:
        out.append(Finding("heading-inside", f"{len(heads)} chapter or section heading(s) read as a provision's text: "
                           f"{heads[0][0]}: “{heads[0][1][:70]}”", [x[0] for x in heads]))
    if arts:
        out.append(Finding("article-inside", f"{len(arts)} article(s) read as the text of the article before, with no page of their own: in "
                           f"{arts[0][0]}: “{arts[0][1][:70]}”", [x[0] for x in arts]))
    if pts:
        out.append(Finding("point-inside", f"{len(pts)} point(s) read as the text of the point before: in {pts[0][0]}: “{pts[0][1][:70]}”",
                           [x[0] for x in pts]))
    if dated:
        out.append(Finding("wordings-mixed", f"a later wording read as a further part of the text: in {dated[0][0]}: “{dated[0][1][:70]}”", [x[0] for x in dated]))
    if notes:  # the law's words are whole, but an amendment listed there may be missing from the provision's history (B121)
        out.append(Finding("note-inside", f"{len(notes)} line(s) of a list of amendments shown as the text: in {notes[0][0]}: “{notes[0][1][:70]}”",
                           [x[0] for x in notes], hold=False))
    if stamps:
        out.append(Finding("document-inside", f"another approved document read as the text of {stamps[0][0]}", [x[0] for x in stamps]))
    return out


def _capitals(t: str) -> bool:
    """A title in capitals ("PAGRINDINĖS SĄVOKOS"), four letters of it at least."""
    letters = [c for c in t if c.isalpha()]
    return len(letters) >= 4 and sum(c.isupper() for c in letters) >= 0.8 * len(letters)


def _swallowed(t: str, b0: tuple[int, int], labels: set[str], rest: list[str]) -> str | None:
    """The line is a point of its own: the next number in turn, which the act otherwise lacks ("54. Kai …" in 53), or the
    next raised one ("412.Operatorius …" in 41¹). Not a list item in a point's table ("11. Projekto uždaviniai" in 1), nor a
    first sub-point typed without its full stop ("4.1 Regioniniai …", when 4.2. follows)."""
    if raised := re.match(r"^\d+[¹²³⁴⁵⁶⁷⁸⁹⁰]+\.", t):
        return t if _key(raised[0]) == f"{b0[0]}{b0[1] + 1}" and f"{b0[0]}-{b0[1] + 1}" not in labels else None
    m = RE_NUMBERED.match(t)
    if not m or not re.match(rf"[„“\"]?[{_UP}]", m[6]):
        return None
    base, sup = b0
    if not m[2] and int(m[1]) == base + 1 and m[4] and str(base + 1) not in labels:
        return t
    if f"{base}-{sup + 1}" in labels:
        return None
    if not m[2] and m[1] == f"{base}{sup + 1}" and m[4] and (sup or not m[5]):
        return t
    if m[2] and int(m[1]) == base and int(m[3]) == sup + 1 and not m[4] and sup:
        return t
    return None


def _numbering(text: str, act) -> list[Finding]:
    """The numbers in order. A number going back, or a raised one jumping, is a misread number; a number left out is one only
    if the text has a line that starts with it (repealed points are often just gone)."""
    main, out = act.main, []
    arts = [a for a in main.articles if _base(a.label)]
    if len(arts) < len(main.articles) * 0.9:
        return []  # "1.1 straipsnis" (the Civil Code): books number their articles anew
    points = getattr(act, "unit", None) == "punktas"
    starts = collections.defaultdict(list)
    for l in _own_lines(text, act):
        if (m := re.match(r"^„?(\d+)(?:-(\d+))?([⁰¹²³⁴⁵⁶⁷⁸⁹]*)\s?(?:\.|straipsnis\b)\s*(.*)$", l)) and (points or "straipsnis" in l[:16]):
            if not RE_GONE.search(l) and re.match(rf"[„“\"]?[{_UP}]", m[4]):
                starts[_key(m[1] + (m[2] or "") + m[3])].append(l)
    used = collections.Counter()
    for a in arts:
        used[_key(a.label)] += 1 + len(a.duplicates)
    back, jump, unread = [], [], []
    for p, q in zip(arts, arts[1:]):
        (pb, ps), (qb, qs) = _base(p.label), _base(q.label)
        if (qb, qs) <= (pb, ps):
            back.append(f"{q.label} after {p.label}")
        elif qb == pb and qs - ps > 5 or qb - pb > 1 and qb > 9 * max(pb, 1):
            jump.append(f"{q.label} after {p.label}")
        else:
            gone = [str(n) for n in range(pb + 1, qb)][:60] if qb > pb else [f"{pb}{n}" for n in range(ps + 1, qs)]
            unread += [f"{n}: “{starts[n][0][:50]}”" for n in gone if len(starts[n]) > used[n]]
    if back or jump:
        out.append(Finding("numbering", f"numbers out of turn, so misread: {', '.join((back + jump)[:4])}", [x.split()[0] for x in back + jump]))
    if unread:
        out.append(Finding("number-unread", f"{len(unread)} number(s) the text has and we do not: {'; '.join(unread[:3])}"))
    dup = [a.label for a in arts if a.duplicates]
    if len(dup) >= 3 or (dup and arts[0].label in dup):
        out.append(Finding("restart", f"numbers start again inside the text ({', '.join(dup[:6])}): a form, an annex or a second document "
                           "read as provisions", dup))
    elif dup:
        out.append(Finding("printed-twice", f"printed twice in the source, both texts shown and flagged: {', '.join(dup)}", dup, hold=False))
    return out


def _heading_numbers(act) -> list[Finding]:
    """Chapters in turn: a missing figure is a heading not read, unless the text says it was repealed."""
    out, last = [], {h.kind: 0 for h in act.main.headings[:1]}
    for h in act.main.headings:
        m = re.fullmatch(r"([IVXLCivxlc]+|\d+)(?:-?(\d+))?", h.num or "")
        n = None if not m else int(m[1]) if m[1].isdigit() else roman(m[1])
        if h.kind in ("knyga", "dalis"):
            last = {}
            continue
        if n is None:
            continue
        if h.kind == "skyrius":
            last.pop("skirsnis", None)
        prev = last.get(h.kind)
        if prev is not None and n > prev + 1:
            out.append((h.kind, prev, n))
        last[h.kind] = n
    return out


def _headings_missing(text: str, act) -> list[Finding]:
    lines, miss = _own_lines(text, act), []
    every = raw_lines(text)
    begin, _ = _document(every, act)
    ours = next((k for k in range(begin - 1, -1, -1) if RE_APPROVED.match(every[k])), max(begin - 30, 0))
    lines = every[ours:begin] + lines  # the first chapter's heading stands before the first provision
    for kind, a, b in _heading_numbers(act):
        for l in lines:
            if (m := RE_HEADING.match(l)) and m[1].lower() == kind and not RE_GONE.search(l):
                f = re.match(r"([IVXLCivxlc]+|\d+)\b", l)
                n = None if not f else int(f[1]) if f[1].isdigit() else roman(f[1])
                if n is not None and a < n < b and not any(_key(l) == _key(f"{h.num} {h.kind} {h.title}") for h in act.main.headings):
                    miss.append(l)
    return [Finding("heading-unread", f"{len(miss)} heading(s) the text has and the contents do not: “{miss[0][:70]}”")] if miss else []


def _annexes(text: str, act) -> list[Finding]:
    """Annex numbers in turn, and every annex header line of the text an annex of ours."""
    nums = [b for x in act.main.annexes if (b := _base(x.num or ""))]
    out = []
    back = [f"{q[0]} after {p[0]}" for p, q in zip(nums, nums[1:]) if q <= p]
    if back:
        out.append(Finding("annex-order", f"annex numbers out of turn: {', '.join(back[:4])}", [x.split()[0] for x in back], hold=False))
    prior = next((b for b in reversed(act.main.articles[-1].blocks) if b.kind != "editorial"), None)
    for x in act.main.annexes:
        foot, head = _key(prior.text) if prior else "", _key(x.header)
        if len(foot) >= 12 and foot in head or prior and re.match(r"^\d+\S* priedas\b", x.header) and RE_OWNER.search(prior.text):
            out.append(Finding("annex-cut", f"the header of annex {x.num or '(no number)'} begins in the text before it: “{prior.text[:70]}”", [x.num]))
        prior = x.blocks[-1] if x.blocks else None
    lines = raw_lines(text)
    begin, end = _document(lines, act)
    have, missing = {n for n, _ in nums}, []
    for k, l in enumerate(lines[begin:end], begin):
        m = RE_ANNEX_LINE.match(l)
        if not m or len(l) >= 200 or not (l[0].isupper() or l[0].isdigit() or len(l) < 60) or k and lines[k - 1].endswith((":", ",", ";", "„")):
            continue  # a sentence or a list naming an annex
        after = lines[k + 1] if k + 1 < end else ""
        if not after or RE_ANNEX_LINE.match(after) or _NOTE_LINE.search(after) or RE_FILE.search(after) or RE_GONE.search(after):
            continue  # the names of attached files: the text holds nothing of the annex itself
        if m[1] and m[1].isdigit() and int(m[1]) not in have and int(m[1]) <= max(have, default=0) + 1 or not m[1] and not act.main.annexes:
            missing.append(l)
    if missing:
        out.append(Finding("annexes", f"{len(missing)} annex header(s) not read as annexes: “{missing[0][-70:]}”"))
    return out


SHORT = 60  # a shorter line without a number is a form's label or a header's part


def _cut_short(lines: list[str], act) -> list[Finding]:
    """What stands after the line where our document ends because another one seems to begin there. If its first number is the
    one after our last, it is no other document but the rest of ours (LRKPKA: "patvirtinta Lietuvos Respublikos Seimo 1996 m. …",
    a line of a sentence, hid points 14 to 32; this reading believed the same stamp, B113). Otherwise another document of the
    same order, which the site has under its own name or not at all: named, not held."""
    begin, end = _document(lines, act)
    if not begin or end >= len(lines) or not RE_APPROVED.match(lines[end]):
        return []
    last = _base(act.main.articles[-1].label)
    first = next((int(m[1]) for l in lines[end:end + 400] if (m := re.match(rf"^(\d+)\s?\.\s*[{_UP}]", l))), None)
    if last and first == last[0] + 1:
        return [Finding("cut-short", f"the text goes on after “{lines[end][:50]}” with point {first}, and ours ends with {act.main.articles[-1].label}")]
    title = next((l for l in lines[end + 1:end + 12] if len(l) > 12 and _capitals(l)), lines[end])
    return [Finding("other-document", f"the order approves another document too: “{title[:90]}”", hold=False)]


def _stems(s: str) -> set[str]:
    return {w[:6] for w in re.findall(rf"[{_LO}]{{4,}}", s.lower())} - {"lietuv", "respub", "prieda"}


def _alike(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _titles(lines: list[str]) -> dict[int, set[str]]:
    """The stems of every approved document's title: the lines in capitals between its stamp and its first chapter or point."""
    out = {}
    for k in [k for k, l in enumerate(lines) if RE_APPROVED.match(l)]:
        stop = next((j for j in range(k + 1, min(k + 14, len(lines))) if RE_HEADING.match(lines[j]) or RE_ROMAN_LINE.match(lines[j])
                     or re.match(r"^1\.\s", lines[j])), k + 14)
        out[k] = _stems(" ".join(l for l in lines[k + 1:stop] if _capitals(l)))
    return out


def _foreign_annexes(text: str, act) -> list[Finding]:
    """Annexes whose header names another document of the same order ("Reikalavimų profesinio mokymo(si) vadovėliui 2 priedas",
    printed after the order's third document and read as that one's: ISAK-517, 2026-12-31)."""
    lines = raw_lines(text)
    marks = [k for k, l in enumerate(lines) if RE_APPROVED.match(l)]
    if len(marks) < 2 or not act.main.annexes:
        return []
    begin, _ = _document(lines, act)
    titles = _titles(lines)
    # ours by its title, and by its place (two stamps over one document: PDRNPPA)
    own = [_stems(act.main.title), titles[max((k for k in marks if k <= begin), default=marks[0])]]
    others = [s for s in titles.values() if s not in own]
    out = []
    for x in act.main.annexes:
        head = _stems(x.header)
        if len(head) < 2:  # the header's first lines may stand at the end of the text before it: "vadovėliui" / "2 priedas"
            at = next((k for k, l in enumerate(lines) if k > marks[0] and x.title and _key(l) == _key(x.header) and _key(x.title) in _key(" ".join(lines[k + 1:k + 4]))), None)
            head = _stems(" ".join(l for l in lines[max(0, at - 3):at] if len(l) < 60)) if at else head
        if len(head) >= 2 and any(_alike(head, s) > max(0.6, *(_alike(head, o) + 0.2 for o in own)) for s in others):
            out.append(x.num or "")
    return [Finding("annex-foreign", f"annex(es) {', '.join(out)} name another document of the same order in their header")] if out else []


def reading(text: str, act) -> list[Finding]:
    """Everything a second reading of the source finds wrong with the parse."""
    if not act.main.articles:
        return [Finding("nothing-read", "no provisions read")]
    out = _inside(act) + _numbering(text, act) + _headings_missing(text, act) + _annexes(text, act)
    if getattr(act, "unit", None) == "punktas":
        lines = raw_lines(text)
        begin, _ = _document(lines, act)
        marks = [k for k, l in enumerate(lines) if RE_APPROVED.match(l)]
        if marks and begin < marks[0]:
            out.append(Finding("order-read", "the order's own points are read, not the rules it approves"))
        out += _cut_short(lines, act) + _foreign_annexes(text, act)
        if (first := act.main.articles[0].label).split("-")[0] != "1":
            out.append(Finding("start", f"the first point read is {first}: what stands before it is on no page", [first]))
    among, after = lost_lines(text, act)
    among = _before(text, act) + among
    heavy = [l for l in among if len(l) >= SHORT or re.match(rf"^\d+(?:[.-]\d+)*\s?\.\s*[{_UP}]", l)]
    if heavy:
        out.append(Finding("lost-text", f"{len(heavy)} line(s) among the provisions on no page: “{heavy[0][:80]}”"))
    elif among:
        out.append(Finding("lost-lines", f"{len(among)} short line(s) among the provisions on no page: “{among[0][:60]}”", hold=False))
    if after:
        out.append(Finding("lost-annex-lines", f"{len(after)} line(s) after the last provision on no page: “{after[0][:60]}”", hold=False))
    return out


# --- the labels -------------------------------------------------------------------------------------

@dataclass
class Order:
    """An amending act the register has and the text does not hold yet, or holds only in part (its later stages)."""
    nr: str
    dates: list[str]         # every day it changes something from
    text: str | None         # None: not on this computer
    listed: bool = False     # the text's own list of amendments has it


_VERB = re.compile(r"(?:p\s?a\s?k\s?e\s?i\s?[čs]|p\s?a\s?p\s?i\s?l\s?d|p\s?r\s?i\s?p\s?a\s?ž|buvus|laik)", re.I)
_NUM = r"\d+(?:-\d+|[¹²³⁴⁵⁶⁷⁸⁹⁰]+)?(?:\.\d+)*\.?"
_NUMS = rf"({_NUM}(?:\s?(?:,|ir|bei|–|-)\s?{_NUM})*)"


def crude_targets(text: str, points: bool = True) -> tuple[list[str], list[str], list[int]]:
    """An amending act read a second time, by its command sentences alone: the numbers it changes, the ones it adds, and every
    number a line of its new wordings starts with. Written apart from currency.parse_amending*, and cruder."""
    changed, added, printed = [], [], []
    word = "punkt|papunkt" if points else "straipsn"
    for l in raw_lines(text):
        body = re.sub(r"^\d+(?:\.\d+)*\.?\s*", "", l)
        if _VERB.match(body) and len(l) < 1500:
            head = re.sub(r"„[^“]*“", " ", l.split("išdėst")[0])
            for m in re.finditer(rf"{_NUMS}\s+(?:{word})(\w*)", head, re.I):
                nums = []
                for part in re.split(r",|\bir\b|\bbei\b", m[1]):
                    ends = [x.rstrip(".") for x in re.findall(_NUM, part)]
                    if len(ends) == 2 and all(x.isdigit() for x in ends) and 0 < int(ends[1]) - int(ends[0]) < 200:
                        ends = [str(n) for n in range(int(ends[0]), int(ends[1]) + 1)]
                    nums += ends
                adds = re.match(r"(?:u|ais)\b", m[2]) and re.search(r"apild|laik", head, re.I)
                (added if adds else changed).extend(x.split(".")[0] for x in nums)
        elif m := re.match(rf"„?(\d+)\.\s?[{_UP}]", l):
            printed.append(int(m[1]))
    return changed, added, printed


def our_part(text: str, order: str, act) -> tuple[str, bool]:
    """Of an amending order's lines those that may be about our document, when its order approved several, and whether any command
    among them may be (an annex of ours replaced names no point, and still is one). Each command that
    fits another one's title better than ours takes its sub-items and new wordings with it. A point of the order itself
    ("2. Pakeisti 2 punktą" beside "3. Pakeisti nurodytu nutarimu patvirtintas … taisykles") goes too. In doubt a line stays.
    Written apart from currency.for_document, and cruder (B130)."""
    lines = raw_lines(text)
    stamps = _titles(lines)
    titles = [t for t in stamps.values() if t]
    if len(stamps) < 2 or not titles:
        return order, True
    head = _stems(act.main.title or "") if act.main else set()  # may be only its first line
    begin, _ = _document(lines, act)
    placed = [t for k, t in stamps.items() if t and k <= begin][-1:]
    ours = max(titles, key=lambda t: (len(head & t) / len(head) if head else 0, t in placed, -len(t)))
    if head and len(head & ours) < 0.8 * len(head):  # ours is not printed in capitals (VTPAVM): never take another's for it
        ours = head
    others = [t for t in titles if _alike(t, ours) < 0.95]
    own_points = {a.label for x in act.segments if x is not act.main for a in x.articles}
    fit = lambda t, said: len(t & said) / len(t) if t else 0.0
    rows, whose = [], {}
    for l in raw_lines(order):  # whose each command is: True another document's, False ours, None not said
        num, body = re.match(r"((?:\d+(?:\.\d+)*(?=\.?\s))?)\.?\s*(.*)", l).groups()
        if not _VERB.match(body) or len(l) >= 1500:
            rows.append((l, None, body))
            continue
        said = _stems(re.split(r",\s*patvirtint", re.sub(r"„[^“]*“", " ", body))[0])
        best = max(others, key=lambda t: (fit(t, said), len(t)), default=set())
        u, o = fit(ours, said), fit(best, said)
        now, up = None if max(u, o) < 0.6 else o == 1 > u or o == u == 1 and ours < best or o >= u + 0.2, num
        while now is None and up:  # what the item above it is about
            up = up.rpartition(".")[0]
            now = whose.get(up)
        whose[num] = now
        rows.append((l, num, body))
    some = any(x is not None for x in whose.values())
    out, touched, now = [], False, None
    for l, num, body in rows:
        if num is not None:
            now = whose[num]
            own = re.match(r"\S+(?: netekusi\w+ galios)? (\d+)(?:\.\d+)* (?:punkt|papunkt)", body)
            if now is None and some and own and own[1] in own_points:
                now = True
            opening = re.match(r"[^„:]*\b(?:nutarimą|įsakymą|sprendimą)\b[^„:]*(?:„[^“]*“[^„:]*)?:$", body)  # "Pakeičiu … įsakymą Nr. 5 „…“:"
            touched |= now is False or now is None and not opening
        if now is not True:
            out.append(l)
    return "\n".join(out), touched


# "… įstatymo Nr. I-1 nauja redakcija", "Pakeičiu … taisykles … ir jas išdėstau nauja redakcija": no provision is named, the whole act is
RE_ANEW = re.compile(r"\b(?:išdėst\w*|dėst\w*)[^„“]{0,40}nauja redakcija|\bnauj[aąo]s? redakcij[aąo]s?\s*$", re.I)


def sets_out_anew(text: str) -> bool:
    """Does an amending act replace a whole document? The sentence saying so names no provision of it."""
    for l in raw_lines(text)[:60]:
        l = re.sub(r"^\d+ straipsnis\. ", "", l)
        if len(l) < 1500 and RE_ANEW.search(l) and not re.search(r"\d\S*\s+(?:punkt|papunkt|straipsn|skyri|skirsn|pried|dal)\w*[^„“]{0,120}$", re.sub(r"„[^“]*“", " ", l), re.I):
            return True
    return False


def _same(a, b, day: str) -> bool:
    from .validate import law_text, norm
    return norm(law_text(a.variant_on(day))) == norm(law_text(b.variant_on(day)))


def _gone(a, day: str) -> bool:
    """No words left under the number, or "Neteko galios" (from a day that has come, or one we can't read) in their place."""
    from .parse import MONTHS
    v = a.variant_on(day)
    said = [x for x in [v.title, *(b.text for b in v.blocks if b.kind != "editorial")] if _key(x or "")]
    m = re.match(r"(?:\d\S*\s+)?Nete(?:ko|nka) galios(?: nuo (.{4,40}?))?\.?$", " ".join(said[0].split())) if said else None
    if not m or not (v.title or len(said) == 1):
        return not said
    since = m[1] or ""
    if w := re.match(r"(\d{4}) m\. (\w+) (\d{1,2}) d$", since):  # "2000 m. spalio 1 d."
        since = f"{w[1]}-{MONTHS[w[2]]:02}-{int(w[3]):02}" if w[2] in MONTHS else ""
    return not re.fullmatch(r"\d{4}-\d\d-\d\d", since) or since <= day


def _in_force(a, day: str) -> bool:
    from .currency import _article_repealed, article_expiry
    v = a.variant_on(day)
    return not _article_repealed(v)[0] and (article_expiry(v, a.label) or "9999") > day


def labels(text: str, act, st, row: dict, versions: list[dict], official, orders: list[Order], recovered: set[str],
           day: str, named: set[str] = frozenset()) -> list[Finding]:
    """Everything the register itself says against our labels for `day`. `versions`: its list of consolidations; `official`: the
    one valid on `day`, parsed, when it is another one than ours; `recovered`: provisions shown from elsewhere; `named`: the
    adoption days of the acts whose titles say they amend this one (what the labels look through)."""
    out, arts = [], act.main.articles
    current = {l for l, s in st.articles.items() if s.state == "current"}
    start = act.version_from or ""
    # the adoption day of every act that amended this one, as the register lists them, against the ones we know of
    held = {(x.get("adopted") or "")[:10] for x in act.amendments}
    held |= {d for l in raw_lines(text) if re.search(r"\bNr\. ", l) for d in re.findall(r"\d{4}-\d\d-\d\d", l)}
    known = held | set(named)
    last = max((x for x in held if x <= day), default="")
    unknown = sorted({d.strip()[:10] for d in (row.get("pakeista") or "").split(",") if d.strip()} - known)
    if unknown := [d for d in unknown if last < d <= day]:
        out.append(Finding("amender-unknown", f"the register says an act adopted on {', '.join(unknown[-3:])} amended this one; it is neither "
                           "in the text nor among the acts we know of", unknown))
    # a provision whose own text is gone, or says it is
    empty = [a.label for a in arts if a.label in current and _gone(a, day)]
    if empty:
        out.append(Finding("repealed-current", f"{len(empty)} provision(s) the text itself shows as repealed, and the label says they apply: "
                           f"{', '.join(empty[:6])}", empty))
    # the other way round: called repealed, while the text prints the number again with words of its own (ATĮ 34⁶, B108)
    twice = [a.label for a in arts if (s := st.articles.get(a.label)) and s.state == "repealed"
             and any(not _gone(d, day) for d in a.duplicates)]
    if twice:
        out.append(Finding("repealed-copy", f"{len(twice)} provision(s) labelled repealed are printed again with a text: "
                           f"{', '.join(twice[:6])}", twice))
    # a consolidation later than the text that applies already
    newer = sorted(v for r in versions if start < (v := (r.get("galioja_nuo") or "")[:10]) <= day)
    parts = {o.nr: our_part(text, o.text, act) for o in orders if o.text}
    if newer:  # a consolidation made for another document of the same order
        theirs = {d for o in orders if o.nr in parts and not parts[o.nr][1] for d in o.dates}
        newer = [v for v in newer if v not in theirs]
    if newer and len(current) == len(st.articles):
        out.append(Finding("later-version", f"the register has a consolidation from {newer[-1]}, our text is from {start or 'the adoption'} "
                           "and every label says it applies today", newer[-2:]))
    ended = [x for x in st.unexplained if x.startswith("next version")]
    if ended and current:
        out.append(Finding("change-unexplained", f"our text ended and no act we know of says why: {ended[0]}"))
    # the consolidation of the day, set beside each label; only when it runs up to our text's first day (else ours is the newer)
    compared = False
    if official is not None and official.main.articles and official.version_from != act.version_from:
        theirs, ours = {a.label: a for a in official.main.articles}, {a.label: a for a in arts}
        upto = official.version_to and (dt.date.fromisoformat(official.version_to) + dt.timedelta(days=1)).isoformat()
        if start < (official.version_from or "") or start > day and upto == start:
            compared = True
            wrong = [l for l, a in ours.items() if l in current and (l not in theirs or not _same(a, theirs[l], day))]
            wrong += [l for l, a in ours.items() if st.articles[l].state == "repealed" and not st.expires and l in theirs and _in_force(theirs[l], day)]
            wrong += [l for l, a in theirs.items() if l not in ours and l not in recovered and _in_force(a, day)]
            if wrong:
                out.append(Finding("official-differs", f"{len(wrong)} provision(s) differ from the register's consolidation of the day "
                                   f"({official.version_from}..{official.version_to or ''}) and no label says so: {', '.join(wrong[:6])}", wrong))
    if start > day and not compared and current and len(st.articles) - len(current) <= 1:
        out.append(Finding("future-text", f"our text applies only from {start}, {len(current)} of {len(st.articles)} labels say it applies "
                           "today, and there is no consolidation of the day to check them by"))
    # the acts the text does not hold yet, read a second time
    points = getattr(act, "unit", None) == "punktas"
    have = {_key(l): l for l in st.articles}
    shown = set(have) | {_key(l) for l in recovered} | {_key(x.get("label") or "") for x in st.coming}
    top = max((int(l) for l in st.articles if l.isdigit()), default=0)
    for o in orders:
        if not o.text or not any(d <= day for d in o.dates):
            continue
        part = parts[o.nr][0]
        changed, added, printed = crude_targets(part, points)
        if o.listed:
            stage = [d for d in o.dates if start < d <= day]
            ours = [x for x in dict.fromkeys(changed) if _key(x) in have]
            if stage and ours and all(have[_key(x)] in current for x in ours):
                out.append(Finding("stage-unread", f"No. {o.nr} takes effect in part on {stage[-1]}, after our text's first day, and no provision it "
                                   f"changes has a label saying so: {', '.join(ours[:6])}", ours))
            continue
        ours = [x for x in dict.fromkeys(changed) if _key(x) in have]
        still = [x for x in ours if have[_key(x)] in current]
        if (not points or len(set(o.dates)) > 1) and len(still) < len(ours):
            still = []  # in stages, or a law whose items name other laws' articles too: only when no label moved at all
        absent = [x for x in dict.fromkeys(added) if _key(x) not in shown]
        if points and top + 1 in printed and str(top + 1) not in shown and str(top + 1) not in absent:
            absent.append(str(top + 1))
        if len(current) > 0.9 * len(st.articles) and min(o.dates) <= day and sets_out_anew(part):
            out.append(Finding("order-anew", f"No. {o.nr} seems to set a whole document out anew from {min(o.dates)}, and the labels say the old text applies"))
        if still:
            out.append(Finding("order-unread", f"No. {o.nr} changes {', '.join(still[:6])}, and the label says the old text applies", still))
        if absent:
            out.append(Finding("added-missing", f"No. {o.nr} adds {', '.join(absent[:6])}, which no page of ours has", absent))
    return out


def ended(row: dict, day: str, soon: int = 14) -> list[Finding]:
    """The register's own last day of the act: gone already, or within days (the row's status may still say "galioja")."""
    end = (row.get("negalioja") or "")[:10]
    if end and end <= (dt.date.fromisoformat(day) + dt.timedelta(days=soon)).isoformat():
        return [Finding("ended", f"the register says the act {'ended' if end <= day else 'ends'} on {end}")]
    return []


def changed_since(rows: dict[str, dict], register) -> dict[str, list[Finding]]:
    """Amendments our stored texts can't know of: adopted since each was fetched. `rows`: document id -> its snapshot ({"fetched",
    "row"}); `register`: rows of the register's newest list of all acts. An amending act names the act it changes by day and
    number ("… 2016 m. gruodžio 12 d. įsakymo Nr. D1-880 … pakeitimo"): of 253 known amendments 248 are found so."""
    from .coming import MONTHS
    by, out = collections.defaultdict(list), collections.defaultdict(list)
    for doc, s in rows.items():
        d = dt.date.fromisoformat(s["row"]["priimtas"][:10])
        by[f"{d.year} m. {MONTHS[d.month - 1]} {d.day} d."].append(doc)
    if not by:
        return {}
    days = re.compile("|".join(map(re.escape, by)))
    for r in register:
        title = " ".join((r.get("pavadinimas") or "").split())
        for doc in {x for day in days.findall(title) for x in by[day]}:
            s = rows[doc]
            nr, listed = s["row"]["atv_dok_nr"].strip(), re.findall(r"\d{4}-\d\d-\d\d", s["row"].get("pakeista") or "")
            when = (r.get("priimtas") or "")[:10]
            # from a month before: the register lists some amendments weeks late, and one adopted then may be missing in the text
            if when not in listed and when >= (dt.date.fromisoformat(s["fetched"][:10]) - dt.timedelta(days=31)).isoformat() \
                    and re.search(rf"\bNr\. ?{re.escape(nr)}(?![\w/-])", title):
                out[doc].append(Finding("changed-since", f"No. {r.get('atv_dok_nr')} of {when} names this act, and our text was fetched on {s['fetched'][:10]}"))
    return dict(out)


# --- one act, one batch ------------------------------------------------------------------------------

@dataclass
class Report:
    abbr: str
    findings: list[Finding]
    weak: list[str] = field(default_factory=list)   # what the verdict could not lean on: these acts first in a person's sample

    @property
    def ok(self) -> bool:
        return not any(f.hold for f in self.findings)


def _official(doc: str, day: str, document) -> tuple[object | None, bool]:
    """(the register's consolidation valid on `day`, parsed; whether its text is on this computer)."""
    from . import source, today
    from .parse import parse
    rows = [r for r in source._suvestine_rows(doc) if (r.get("galioja_nuo") or "")[:10] <= day
            and (not r.get("galioja_iki") or day <= r["galioja_iki"][:10]) and today._faulty().get(r["suvestines_id"], ()) is not None]
    if not rows:
        return None, True
    r = max(source.dedupe_versions(rows, "latest"), key=lambda r: (r["galioja_nuo"], r.get("suv_duom_atnaujinimas") or ""))
    if not (source.DATA / "suvestine" / doc / f"{r['suvestines_id']}.json").exists():
        return None, False
    got = today._suvestine_text(doc, r)
    return (parse(today._with_header(got), document) if got else None), True


def check(scope_act: dict, laws, day: str) -> Report:
    """Read and label one act as the site would, and look for anything that speaks against it. `laws`: Laws(fetch=False)."""
    import json

    from . import currency, source, today
    from .parse import parse
    doc = scope_act["dokumento_id"]
    text, origin = source.act_text(doc)
    act = parse(text, scope_act.get("document"))
    found = reading(text, act)
    if not act.main.articles:
        return Report(scope_act["abbr"], found)
    act.prepared = origin.get("prepared")
    row, seen = source.latest_snapshot(doc)["row"], source.first_seen(doc, act.version_from)
    st = currency.assess(act, scope_act, laws, day, seen)
    currency.apply_register_state(st, row, day, scope_act)
    held = {(x.get("adopted") or "")[:10] for x in act.amendments}
    held |= {d for l in raw_lines(text) if re.search(r"\bNr\. ", l) for d in re.findall(r"\d{4}-\d\d-\d\d", l)}
    orders = []
    for law, d in currency._candidate_laws(act, scope_act, laws, day, seen):
        dates = sorted(law.all_dates) or [x for x in [d.get("isigalioja")] if x]
        listed = (d.get("priimtas") or "")[:10] in held
        if not listed or any((act.version_from or "") < x <= day for x in dates):
            path = source.DATA / "amending" / d["dokumento_id"] / "fixed.json"
            orders.append(Order(law.nr, dates, json.loads(path.read_text())["row"].get("tekstas_lt") if path.exists() else None, listed))
    official, at_hand = _official(doc, day, scope_act.get("document"))
    recovered = {x.article.label for x in today.find_today_only(act, doc, scope_act, laws, day)} | {n["label"] for n in st.added}
    named = {(d.get("priimtas") or "")[:10] for d in laws.meta.values() if not source.is_ruling(d) and currency._names_act(d, scope_act)}
    found += ended(row, day)
    found += labels(text, act, st, row, source._suvestine_rows(doc), official, orders, recovered, day, named)
    weak = []
    if orders:
        blind = sum(not o.text for o in orders)
        weak.append(f"labels rest on our reading of {len(orders)} act(s) the text does not hold yet" + (f", {blind} not on this computer" if blind else ""))
    if (act.version_from or "") > day:
        weak.append(f"the text applies only from {act.version_from}")
    if not at_hand:
        weak.append("the consolidation of the day is not on this computer")
    weak += [f"{f.code}: {f.why}" for f in found if not f.hold]
    return Report(scope_act["abbr"], found, weak)


def sample(reports: list[Report], size: int, weakest: int = 10) -> tuple[list[str], list[str]]:
    """The passed acts a person should open by hand: up to `weakest` with the least evidence, and `size` of the others drawn by a
    hash of the name, so nobody picks them. Only the drawn ones say anything about the rest of the batch: with none of them
    wrong, fewer than 3/size of it is (95 %)."""
    passed = [r for r in reports if r.ok]
    weak = sorted((r for r in passed if r.weak), key=lambda r: -len(r.weak))[:weakest]
    rest = sorted((r for r in passed if r not in weak), key=lambda r: hashlib.sha256(r.abbr.encode()).hexdigest())
    return [r.abbr for r in weak], [r.abbr for r in rest[:size]]
