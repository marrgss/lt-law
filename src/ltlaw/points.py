"""Acts made of numbered points: Government resolutions approving rules (Kelių eismo taisyklės, KET).

Act
 └ Segment "approval"   the resolution itself ("1. Patvirtinti Kelių eismo taisykles (pridedama).")
 └ Segment "main"       the approved rules
    └ Heading*          SKYRIUS (and SKIRSNIS, if any)
       └ Article        a top-level point "52. …" (the unit, like an article of a law)
          └ Block       its text, sub-points "52.1. …", "77.1.2. …", paragraphs, each with notes
    └ Annex*            "Kelių eismo taisyklių 1 priedas"

The same data classes as laws (parse.py), so currency, rendering and validation work unchanged. Flattened
superscripts ("662" for 66², "3.21" for 3.2¹) are decoded by the same increasing-sequence rule.
Resolution numbers repeat every year, so references are keyed by number and adoption date ("875/2025-12-03").
"""
from __future__ import annotations

import collections
import itertools
import re

from .numbers import Num, Sequence, candidates, from_roman, to_roman

# flattened in the open data ("662."), explicit from e-tar HTML ("66-2."): both decode to 66²
RE_PT = re.compile(r"^(\d+(?:-\d+)?)\.\s+(.*)$")                          # "52. Text"
# a repealed chapter's stub, its points gone: "8 skyrius. Neteko galios nuo 2026-06-02" (ITIVKDĮN on e-tar, 2026-06-02):
# a heading, not the last point's words
RE_GONE_HEAD = re.compile(r"^(\d+|[IVXLC]+) (skyrius|skirsnis)\. (Neteko galios nuo \d{4}-\d\d-\d\d)$", re.I)
RE_SUBPT = re.compile(r"^(\d+(?:-\d+)?(?:\.\d+(?:-\d+)?)+)\.\s+(.*)$")  # "52.1. Text", "77.1.2. Text"
# "Kelių eismo taisyklių 1 priedas", a lone "priedas"; e-tar's "5<sup>1</sup> priedas" reads "5-1 priedas" (EĮAT)
_DOC_GEN = r"(?:aprašo|taisyklių|metodikos|nuostatų|reikalavimų|tvarkos|sąlygų|plano|programos)"
RE_PANNEX = re.compile(r"^(?P<pre>[A-ZĄČĘĖĮŠŲŪŽ][^\d]{0,80}? |(?:[A-ZĄČĘĖĮŠŲŪŽ]|(?P<cont>[a-ząčęėįšųūž]))(?:[^\d.;:]|[A-Z]{2}\d{4}[A-Z]?\b){0,300}?"
                       + _DOC_GEN + r" |(?P<nom>[a-ząčęėįšųūž][^\d.;:]{0,60} taisyklės )|(?P<std>(?:STR|HN) \d[\d.]*:\d{4} )|(?P<alone>(?:" + _DOC_GEN + r"|taisyklės) ))?(?:(?P<num>\d+(?:-\d+)?) )?priedas$")
# (`alone`: the header's last line when it is split just before the document's own word, "… tvarkos" / "aprašo 1 priedas":
# 26 rule sets' annexes had no page until 2026-12-30; "FR0471" in a form's name is no number of an annex)
# (`nom`: "Techninių tarnybų … jų veiklos / priežiūros taisyklės 1 priedas", TTSVPT; `std`: "STR 1.01.08:2002 2 priedas")
# (a long header on one line: "Atskirų … nustatymo bei taikymo metodikos 1 priedas", AEKRSNBM; its last line only, in
# lower case, when the header is split over several: "Energijos išteklių … / … / parengimo tvarkos aprašo 1 priedas", EIEEVSIA)
# an older rule set's chapter: "II. SĄVOKOS, SANTRUMPOS", "XI. SIURBLINIŲ REIKALAVIMAI" (DSPĮT, ŠTTŠPĮT, EETEKT: 197 rule
# sets); until 2026-11-11 read as the last line of the point before it, the act without chapters
RE_RHEAD = re.compile(r"^([IVXLC]+)\.\s+(\S.{1,320})$")  # (a long chapter title in capitals: AIPŽNGLT III, 200+ letters)


def _annex_cell(m: re.Match, annex: Annex | None, before: list[Annex], after_sep: bool, prev: str, nxt: str) -> bool:
    """"2 priedas" in a table of annex 7 (RVMA: which rule was broken): a cell that names an annex, no annex's header. It
    repeats the number of an earlier annex, with no document's name and no dividing line before it, and the next cell
    follows ("X", "13."), not a title: an annex's own annexes have one (VVSFOA: the contract of annex 4 has two). Also
    "Reglamento 8 priedas" beside each worked example of annex 8 itself (STR 2.05.08)."""
    if annex is not None and not after_sep and m.group("num") and annex.num == m.group("num") \
            and re.fullmatch(r"(?:Reglamento|Aprašo|Taisyklių|Nuostatų|Metodikos) ", m.group("pre") or ""):
        return True
    return bool(annex is not None and not after_sep and re.fullmatch(r"\S{1,3}|\d{1,3}\.", nxt) and m.group("num") and not m.group("pre") and not re.search(_DOC_GEN + r"$", prev)
                and annex.num != m.group("num") and any(x.num == m.group("num") for x in before))


def _annex_line(lines: list[str], i: int) -> re.Match | None:
    """The line that ends an annex's header; also "Priedas" alone, with a capital, under a header's line ("… licencijavimo
    taisyklių" / "Priedas", KTVLT). Alone after anything else it names an attached file or a field of a form."""
    if lines[i] == "Priedas" and i and re.search(_DOC_GEN + r"$", lines[i - 1]):
        return RE_PANNEX.match("priedas")
    if lines[i].startswith("TAR pastaba"):  # "TAR pastaba. priedas" among an annex's notes: the register's remark, no header
        return None
    return RE_PANNEX.match(lines[i])


def _upperish(t: str) -> bool:
    letters = [c for c in t if c.isalpha()]
    return len(letters) >= 3 and sum(c.isupper() for c in letters) / len(letters) >= 0.8


# the register's own note under a heading: whatever its form, the line above it is a chapter's (or a section's) title
RE_TITLE_NOTE = re.compile(r"^(?:Pakeistas (?:(skyriaus)|skirsnio) pavadinimas|(?:(Skyriaus)|Skirsnio) numeracijos pakeitimas):$")
# "II skyrius. Nuorodos" (the STR family), "II. skyrius VISUOMENĖS …", "Viii. BAIGIAMOSIOS NUOSTATOS", "I . BENDROSIOS …", "V1. …"
RE_ODD_HEAD = re.compile(r"^([IVXLC]+)(-?\d)?(\s?\.\s*|\s+)(?:(skyrius|skirsnis)(\.)?\s+)?(\S.{1,320})$", re.I)


def _caps(t: str) -> float:
    letters = [c for c in t if c.isalpha()]
    return sum(c.isupper() for c in letters) / len(letters) if len(letters) >= 3 else 0.0


def _after(lines: list[str], i: int) -> tuple[str, str | None]:
    """The line after line i and the register's notes on its title, and what those notes call it ("skyrius", "skirsnis")."""
    j, said = i + 1, None
    while j < len(lines) and (m := RE_TITLE_NOTE.match(lines[j])):
        said = "skyrius" if m.group(1) or m.group(2) else "skirsnis"
        j += 1
        while j < len(lines) and lines[j].startswith("Nr. "):
            j += 1
    return (lines[j] if j < len(lines) else ""), said


def _wrapped(lines: list[str], i: int) -> int:
    """How many lines below line i carry on its title in small letters before the next point ("II. Fitosanitarijos
    priemonės / bulvių gumbų verpstiškumo …", FPKBGVVT): 1 or 2, else 0."""
    for k in (1, 2, 3):
        x = lines[i + k] if i + k < len(lines) else ""
        if RE_PT.match(x):
            return k - 1
        if not x[:1].islower() or len(x) > 120 or x.endswith((".", ";", ",", ":")) or re.match(r"^\w+\)", x):
            return 0
    return 0


# "27.ŽŪA, nustačiusi …", "561 . Elektros …", "15..Jeigu …": a point whose number is written with a slip
RE_SLIPPED_PT = re.compile(r"^(\d+)(?:(?: \.\s*|\.\.\s*|\.|\.\*\s*)(?=[A-ZĄČĘĖĮŠŲŪŽ][^\s.])| \.\s+(?=\d+[A-Z] ))(.*)$")  # and "80 . 12A laukelis …", "14.* Namo …"

# "KETVIRTASIS SKIRSNIS. PROJEKTAVIMO METODAI …", "trečiasis SKIRSNIS PROJEKTINIAI …": a section among "TREČIASIS SKIRSNIS TITLE" (STR 2.05.21)
RE_ORDINAL_SECTION = re.compile(r"^([A-Za-zĄČĘĖĮŠŲŪŽąčęėįšųūž]+(?:is|IS)) SKIRSNIS\.?\s+(\S.{1,320})$")
RE_FIRST_PT = re.compile(r"^1[. ](?=[A-ZĄČĘĖĮŠŲŪŽ][a-ząčęėįšųūž])(.*)$")  # "1 Fiziniai asmenys …", "1.Pasėlių …": the document's first point


def _without_contents(lines: list[str]) -> list[str]:
    """The lines without a printed table of contents: "TURINYS" before the document's first point, up to where its first entry
    comes back as the first heading (KKTT: 157 lines, read as 116 more chapters without a point)."""
    k = next((i for i, l in enumerate(lines) if l == "TURINYS"), None)
    if k is None or k + 1 >= len(lines) or not any(RE_APPROVED_DOC.match(l) for l in lines[:k]) \
            or any(RE_PT.match(l) for l in lines[next(i for i, l in enumerate(lines) if RE_APPROVED_DOC.match(l)):k]):
        return lines
    back = next((j for j in range(k + 6, len(lines)) if lines[j] == lines[k + 1]), None)
    return lines if back is None or any(RE_PT.match(l) for l in lines[k:back]) else lines[:k] + lines[back:]


def _a_table_row(lines: list[str], i: int, n: int) -> bool:
    """Whether the number alone on line `i` is a table's: see _numbers_alone."""
    own = list(itertools.takewhile(lambda x: not re.match(r"\d{1,3}\.(?:\s|$)", x), lines[i + 1:]))
    after = re.match(r"\d+", lines[i + 1 + len(own)]) if i + 1 + len(own) < len(lines) else None
    sub = next((k for k, x in enumerate(own) if re.match(r"\d{1,3}\.\d{1,2}\.?(?:\s|$)", x)), 0)
    alone = any(re.match(r"\d{1,3}\.\d{1,2}\.?$", x) for x in own)
    return bool(alone and not own[max(sub - 1, 0)].rstrip().endswith(":") or after and 1 < int(after.group()) < n)


def _numbers_alone(lines: list[str]) -> list[str]:
    """A point's number alone on its line ("17." / "Fitosanitarijos punkto pareigūnas patikrina …") is put before its text, as
    the register prints every other point: until 2026-12-31 such a point was the last paragraphs of the one before it (B125:
    ĮLRVPJKT, VPDBBOŽT, PKVAGKPA …). Only the number that comes next, whose point stands nowhere else in the text, no row of a
    numbered table (STR 1.12.06, SPPTASCA: "7.1." alone under a line that doesn't end with a colon, or a lower number next)
    and nothing in a guide that counts anew under every heading (GAAPT). The entries of a list of amendments ("17." / "Lietuvos
    Respublikos aplinkos ministerija, Įsakymas" / "Nr. D1-734, …") are no points: joined to their number they were lost from the
    list, and the text looked as if it lacked them (55 acts; caught before the release)."""
    entry = {i for i, l in enumerate(lines) if re.match(r"\d{1,3}\.$", l) and any(x.startswith("Nr.") for x in lines[i + 2:i + 4])}
    points = [l for i, l in enumerate(lines) if i not in entry]
    alone = collections.Counter(l for l in points if re.match(r"\d{1,3}\.$", l))
    if not alone or max(alone.values()) > 5:
        return lines
    out: list[str] = []
    firsts = collections.Counter(int(m.group(1)) for l in points if (m := re.match(r"(\d{1,3})\.(?:\s|$)", l)))
    seen: set[int] = set()
    for i, l in enumerate(lines):
        if i not in entry and (m := re.match(r"(\d{1,3})\.$", l)) and firsts[n := int(m.group(1))] == 1 and n - 1 in seen and n + 1 not in seen \
                and i + 1 < len(lines) and re.match(r"[„A-ZĄČĘĖĮŠŲŪŽ]\w*[^\d.]{8}", lines[i + 1]) \
                and not _a_table_row(lines, i, n):
            out.append(l + " ")
            seen.add(n)
            continue
        if m := re.match(r"(\d{1,3})\.\s*\S", l):
            seen.add(int(m.group(1)))
        if out and out[-1].endswith(". ") and out[-1][:-2].isdigit():
            out[-1] += l
        else:
            out.append(l)
    return out


def _tidy_headings(lines: list[str]) -> tuple[list[str], dict[str, str]]:
    """Chapter and section lines written oddly, put into the forms read below: only the figure ("Viii." -> "VIII.") and the
    line's division ("II skyrius. Nuorodos" -> "II skyrius" / "Nuorodos") change, never a title's words. Until 2026-12-30
    such a line was the last line of the point before it, its points under the chapter before (B107: 60 rule sets).
    Only with evidence below it: the next point, another heading or the register's note on its title; only in the approved
    document itself, not in its annexes. Also returns the rewritten lines with what they were: one that turns out to be
    no heading is shown as printed (D-002)."""
    from .parse import _heading, ordinal_number
    lines = _without_contents(lines)
    out: list[str] = []
    was: dict[str, str] = {}
    skip = document = False
    section = 0  # the last "XX SKIRSNIS"
    last = base = ""  # the point before, as its number is printed; and without its raised figure ("322" is 32²: next 33)
    for i, l in enumerate(lines):
        if skip:
            skip = False
            continue
        document = bool(RE_APPROVED_DOC.match(l)) or document and not _annex_line(lines, i)
        if not document:
            out.append(l)
            continue
        if mp := RE_PT.match(l):
            last = mp.group(1).replace("-", "")
            base = base if base and len(last) > len(base) and last.startswith(base) else last
        elif last and (ms := RE_SLIPPED_PT.match(l)) and (int(ms.group(1)) in (int(last) + 1, int(base) + 1) or ms.group(1)[:-1] == last):
            last = ms.group(1)  # only the next number in turn, or the point's own with a raised figure (B110)
            base = last if int(last) == int(base) + 1 else base
            out.append(f"{last}. {ms.group(2)}")
            was[out[-1]] = l
            continue
        if not last and (mf := RE_FIRST_PT.match(l)) and next((m.group(1) for x in lines[i + 1:i + 200] if (m := RE_PT.match(x))), "") == "2":
            last = base = "1"  # only as the first number of the document, and point 2 is the next one (B116)
            out.append(f"1. {mf.group(1)}")
            was[out[-1]] = l
            continue
        two = lines[i + 1:i + 3]
        if re.fullmatch(r"[IVXLC]+\.", l) and len(two) == 2 and _upperish(two[0]) and not RE_PT.match(two[0]) and RE_PT.match(two[1]):
            out.append(f"{l} {two[0]}")  # "I." / "BENDROSIOS NUOSTATOS" (AKATAVSA)
            was[out[-1]] = f"{l}\n{two[0]}"
            skip = True
            continue
        if (mo := RE_ORDINAL_SECTION.match(l)) and not _heading(l) and ordinal_number(mo.group(1).upper()) \
                and not mo.group(2).endswith((".", ";", ",", ":")) \
                and i + 1 < len(lines) and RE_PT.match(lines[i + 1]):
            out += [f"{mo.group(1).upper()} SKIRSNIS", mo.group(2)]
            continue
        if ms := re.match(r"^([IVXLC]+) SKIRSNIS\b", l):
            section = from_roman(ms.group(1))
        elif (mr := RE_RHEAD.match(l)) and section and from_roman(mr.group(1)) == section + 1 and _upperish(mr.group(2)) \
                and any(re.match(rf"^{to_roman(section + 2)} SKIRSNIS\b", x) for x in lines[i + 1:i + 1500]):
            section += 1  # "XXI. JUNGTYS …" between "XX SKIRSNIS." and "XXII SKIRSNIS.": the word left out (STR 2.05.08)
            out += [f"{mr.group(1)} SKIRSNIS", mr.group(2)]
            continue
        m = RE_ODD_HEAD.match(l)
        if not m or _heading(l) or (out and out[-1].endswith(":")) or l.endswith((";", ":")):
            out.append(l)
            continue
        figure, sup, sep, word, stop, title = m.groups()
        n = from_roman(figure.upper())
        nxt, note = _after(lines, i)
        named = word and stop and figure.isupper()  # "XLII skirsnis. Kilnojamųjų …", "XXX skirsnis. 1420 mm skersmens …" (KKTT)
        if n > (199 if named else 40) or to_roman(n) != figure.upper() or re.match(r"E\.", title) or title[:1].isdigit() and not named \
                or not (word or "." in sep):
            out.append(l)
            continue
        point = (mp := RE_PT.match(nxt)) and (n == 1 or mp.group(1) != "1")  # not a list numbered from 1 under it
        if word:
            if "." in sep and figure.isupper() and word == "SKYRIUS" and not stop:
                out.append(l)  # "I. SKYRIUS TAIKYMO SRITIS" (HN 117): read below
                continue
            if (stop or _caps(title) >= 0.5) and (note or point or RE_ODD_HEAD.match(nxt) or _heading(nxt) or _wrapped(lines, i)
                                                  or (stop and len(title) < 200 and not title.endswith((".", ",")))):
                out += [f"{figure.upper()}{sup or ''} {word}", title]
                continue
        elif sup:
            if _caps(title) >= 0.8 and (note or point):  # "V1. PERSKOLINAMŲ PASKOLŲ …": chapter V¹ (VPPVGTST)
                out += [f"{figure.upper()}-{sup.lstrip('-')} skyrius", title]
                continue
        elif (not figure.isupper() or sep[0] != ".") and (note or point or RE_RHEAD.match(nxt) or _wrapped(lines, i)) \
                and (_caps(title) >= 0.5 or not figure.islower() or title[:1].isupper() and not title.endswith((".", ","))):
            out.append(f"{figure.upper()}. {title}")
            was[out[-1]] = l
            continue
        out.append(l)
    return out, was


def _as_printed(segments: list, was: dict[str, str]) -> None:
    """Puts back the tidied lines that no heading took."""
    for seg in segments:
        for a in seg.articles:
            for v in [a, *a.variants, *a.duplicates]:
                for k in range(len(v.blocks) - 1, -1, -1):
                    if (old := was.get(v.blocks[k].text)) is not None:
                        v.blocks[k].text, *more = old.split("\n")
                        v.blocks[k + 1:k + 1] = [type(v.blocks[k])("para", None, x) for x in more]
        seg.tail = [x for t in seg.tail for x in was.get(t, t).split("\n")]


RE_NEXT_PART = re.compile(r"^(?:[IVXLC]+ SKYRIUS|[A-ZĄČĘĖĮŠŲŪŽ]+ SKIRSNIS)\b")


def _added_block(lines: list[str], i: int) -> bool:
    """Whether the chapter or section around line i ends with the register's "Papildyta skyriumi/skirsniu" note: a part
    added by an amendment, whose points may repeat numbers already used (RŽNTKŽŠA III, D1-188)."""
    for x in lines[i + 1:i + 3000]:
        if x.startswith(("Papildyta skyriumi", "Papildyta skirsniu")):
            return True
        if RE_NEXT_PART.match(x):
            return False
    return False


def _roman_heading(lines: list[str], i: int) -> tuple[int, str, str] | None:
    """"II. SĄVOKOS": its number, figure and title, if the line can be an older rule set's chapter or section: in
    capitals, or a short line (no closing punctuation) a point follows ("I. bendrosios nuostatos", DSPĮT)."""
    m = RE_RHEAD.match(lines[i])
    if not m:
        return None
    try:
        n = from_roman(m.group(1))
    except KeyError:
        return None
    t = m.group(2).strip()
    if t[:1].isdigit() and not _upperish(t):  # "VI. 3–35 kV ĮTAMPOS …" (EĮRAAĮT), not "II. 1. …"
        return None
    if re.match(r"E\.\s", t):  # "L. E. SVEIKATOS APSAUGOS MINISTRO PAREIGAS …": the signer acting ("laikinai einantis"),
        return None            # not chapter L (11 rule sets lost their chapters to it until 2026-12-15)
    nxt = lines[i + 1] if i + 1 < len(lines) else ""
    # (in ordinary case: "V. Dujinių prietaisų įrengimas" / "I. BENDRIEJI NURODYMAI", DSPĮT)
    if _after(lines, i)[1] and not t.endswith((";", ":")):
        return n, m.group(1), t  # "IX. Nacionalinės miškų …" / "Pakeistas skyriaus pavadinimas:" (VMIAMN)
    if _upperish(t) and t.endswith(",") and _upperish(nxt) and not (RE_PT.match(nxt) or RE_RHEAD.match(nxt)):
        return n, m.group(1), t  # "II. PRIĖJIMO PRIE DOKUMENTŲ," / "KURIUOSE YRA …" (PNDFYDRT)
    if not t.endswith((".", ";", ",", ":")) and _wrapped(lines, i):
        return n, m.group(1), t
    if (_upperish(t) and not t.endswith((";", ",", ":"))) or (len(t) < 160 and not t.endswith((".", ";", ",", ":")) and (
            RE_PT.match(nxt) or ((mn := RE_RHEAD.match(nxt)) and (_upperish(mn.group(2)) or (  # "IV. PARDAVĖJO teisės ir
                mn.group(1) == "I" and i + 2 < len(lines) and RE_PT.match(lines[i + 2])))))):  # PAREIGOS" / "I. Bendrieji …" (PNPT)
        return n, m.group(1), t
    return None


def _next_chapter(lines: list[str], i: int, rh: tuple[int, str, str], top: int, art) -> bool:
    """A chapter right after a line that ends with a colon (the text before it lost its formula: ĮSEEBTDM IV and V, read as
    points 6 and 7 until 2026-12-31): in capitals, in turn (one may be repealed), and the next point in turn right under it."""
    mp = RE_PT.match(lines[i + 1]) if i + 1 < len(lines) else None
    return bool(mp and art is not None and top and rh[0] in (top + 1, top + 2) and _upperish(rh[2]) and str(art.label).isdigit()
                and mp.group(1) == str(int(art.label) + 1))


def _restarting(lines: list[str]) -> bool:
    """Points numbered from 1 again after a chapter line "II. KVIEČIAI" (GAAPT: a standard per chapter): such chapters
    can't be told apart by point numbers yet, so none of the act's "N. TITLE" lines is read as a chapter (as before
    2026-11-11), rather than some. Only up to the first annex: an annex's own chapters number their points from 1
    (TIPKLIPT 3 priedas "II. VANDUO", BNTLT, GGTGINA, NTRPVM: until 2026-12-15 their rules lost every chapter)."""
    last = 0
    for k, x in enumerate(lines):
        if last and RE_PANNEX.match(x):
            break
        if mp := RE_PT.match(x):
            last = int(mp.group(1)) if mp.group(1).isdigit() else last
        elif last and (h := _roman_heading(lines, k)) and h[0] >= 2:  # (after "I.": the rules after the order's points)
            nxt = next((m2.group(1) for y in lines[k + 1:k + 60] if (m2 := RE_PT.match(y))), None)
            if nxt is not None and nxt.isdigit() and int(nxt) < last and int(nxt) <= 2:
                return True
    return False


def _roman_level(lines: list[str], i: int, n: int, top: int, sub: int) -> str | None:
    """Which level "N. TITLE" is: "top" (the next chapter), "sub" (the next section of the current chapter, numbered
    from I in each: EETEKT, ELIĮT), or None (out of turn: a list item in a point). One number of either may be gone
    (repealed), more if in capitals. Both possible ("III." after chapter II's section II): a chapter if the next such
    heading is "I." (its sections begin), else a section."""
    caps = _upperish(RE_RHEAD.match(lines[i]).group(2))  # in capitals: chapters repealed in between (ŠTVT: IV, then IX)
    is_sub = top >= 1 and (n == sub + 1 or (sub >= 1 and (n == sub + 2 or (caps and n > sub)))
                           or (sub == 0 and caps and n == 2 and n <= top))  # (ŠTŠVĮPET IV: its sections from II)
    is_top = n == top + 1 or (top >= 1 and (n == top + 2 or (caps and n > top)))
    if is_sub and is_top and (n == top + 1) != (n == sub + 1):
        return "top" if n == top + 1 else "sub"  # one level in turn exactly, the other only past a gap
    if is_sub and is_top:
        nxt = next((h for k in range(i + 1, min(len(lines), i + 3000)) if (h := _roman_heading(lines, k))), None)
        return "top" if nxt is not None and nxt[0] == 1 else "sub"
    return "top" if is_top else "sub" if is_sub else None


def _lost_digit(lines: list[str], i: int, token: str, last: str) -> str | None:
    """"8. 1 % tikimybės …" as the first point of chapter VIII, between points 47 and 49 (STR 2.05.15): point 48, a digit lost
    in the source. Only when the next point is the one after it."""
    if not (last.isdigit() and token.isdigit()):
        return None
    whole = str(int(last) + 1)
    after = next((m.group(1) for x in lines[i + 1:i + 200] if (m := RE_PT.match(x))), "")
    return whole if len(token) < len(whole) and whole.endswith(token) and after == str(int(last) + 2) else None


def _figure(num: str) -> int:
    """A chapter's number as a figure: "IX", "9", "V-1" -> 9, 9, 5; 0 when it has none."""
    m = re.match(r"\d+|[IVXLC]+", num)
    return 0 if not m else int(m.group()) if m.group().isdigit() else from_roman(m.group())


def _late_chapter(lines: list[str], i: int, rh: tuple[int, str, str], top: int, chap: int, any_read: bool) -> str | None:
    """"XI. TITLE" out of turn for the "N." series, yet a chapter: "skyrius" when it goes on from "X SKYRIUS" (an amended
    chapter is written so whatever the act's own form) or the register's note calls it one; "top" when it belongs to the
    series though its number doesn't go up. Only with that note or the next point right below."""
    nxt, note = _after(lines, i)
    n, _, title = rh
    if not (note or ((m := RE_PT.match(nxt)) and m.group(1) != "1") or _wrapped(lines, i) or title.endswith(",")
            or ((h := RE_RHEAD.match(nxt)) and h.group(1) == "I")):
        return None
    # (one chapter may be repealed: "V. …" / "VII. SAUGOMŲ RŪŠIŲ …" in capitals after "I SKYRIUS", SRNA)
    if not top and chap and (n == chap + 1 or n == chap + 2 and _upperish(title)) or (note == "skyrius" and not top):
        return "skyrius"
    if note:
        return "top"
    if _upperish(title) and (n == top or title.startswith("BAIGIAMOSIOS NUOSTATOS")):  # a number printed twice, or wrong
        return "top" if top else "skyrius"
    return "top" if n == 2 and not any_read and _upperish(title) else None  # chapter I's line is a title or "1. …" (GSKNT)


RE_SIGNER = re.compile(r"^(Ministras Pirmininkas|Ministrė Pirmininkė|[A-ZĄČĘĖĮŠŲŪŽ][a-ząčęėįšųūž]+ (ministras|ministrė))\b")
RE_SEPARATOR = re.compile(r"^[–—_-]{5,}$")
# the approval stamp's own lines ("Lietuvos Respublikos aplinkos ministro", "2009 m. birželio 15 d. įsakymu Nr. D1-331",
# "(… redakcija)"): not a document's title
_STAMP_LINE = re.compile(r"(?:nutarimu|įsakymu|sprendimu|nutarimo|įsakymo|sprendimo)\s+Nr\.|redakcija\)?\s*$|^\(|^Lietuvos Respublikos [\w ]*(?:ministro|Vyriausybės|tarybos)$|\d{4}\s*m\.", re.I)
# the line before a document's first point: its title (ends with its type, any case) or a chapter line "I. Bendrosios nuostatos"
_DOC_START = re.compile(r"\b(?:aprašas|taisyklės|nuostatai|metodika|reglamentas|tvarka|sąlygos|reikalavimai|norma|planas|programa|"
                        r"sąrašas|statutas|instrukcija|kodeksas|aprašai|nuostatos)\W*$|^[IVXLC]+\.\s+\S", re.I)
RE_APPROVED_DOC = re.compile(r"^(?!patvirtinta )(?i:patvirtinta)\b")  # also "Patvirtinta" (No. 260/1999), not the verb "Patvirtinti"


def is_points(lines: list[str]) -> bool:
    """No "N straipsnis" anywhere, an approval line, and many numbered points: a points act. Short rules count too:
    3 points after the approval line (the order's own "1. Tvirtinu …" before it doesn't count): KPSPEAT has 6 points,
    MKPVKNSA 4, ITĮPTEBA 7 (2026-11-14), when point 1 follows the stamp within 10 lines (the stamp, the title, a
    chapter line): a document of paragraphs with a numbered list deep inside (PLNN2MLN, a TSO request) is not rules."""
    from .parse import RE_ART
    if any(RE_ART.match(l) for l in lines):
        return False
    first = next((i for i, l in enumerate(lines) if RE_APPROVED_DOC.match(l)), None)
    if first is None:
        return False
    if sum(1 for l in lines if RE_PT.match(l)) >= 8:  # VDAI's DPIA list has 10
        return True
    pts = [i for i, l in enumerate(lines[first:], first) if RE_PT.match(l)]
    # counted from the stamp's end: one that names the edition too ("(… 2016 m. spalio 11 d. įsakymo Nr. 1B-822 / redakcija)")
    # takes ten lines itself (EIDPPKET, KRSAŠPVA: read as no rules until 2026-12-31)
    end = next((i for i, l in enumerate(lines[first:first + 14], first) if re.search(r"redakcija\)$", l)), first)
    return len(pts) >= 3 and RE_PT.match(lines[pts[0]]).group(1) == "1" and pts[0] - end <= 10


def implied_stamp(lines: list[str]) -> list[str] | None:
    """An order approving rules made of points whose stamp lacks the word "PATVIRTINTA": "Lietuvos Respublikos
    energetikos ministro / 2011 m. vasario 25 d. įsakymu Nr. 1-52" (IAVPNPKA), or no stamp at all, the rules' title
    right after the minister's name (TAPĮKĮEA, 1-159). The lines with "PATVIRTINTA" put where the stamp starts; None
    where the order doesn't say it approves something attached ("Tvirtinu … (pridedama)") or no such place is found."""
    from .parse import _SIGNER, _STAMP_END, _titleish
    if any(RE_APPROVED_DOC.match(l) for l in lines):
        return None
    tv = next((i for i, l in enumerate(lines[:60]) if "pridedam" in l and
               re.match(r"^(?:\d+\.\s*)?(?:t ?v ?i ?r ?t ?i ?n ?u|patvirtinti)\b", l, re.I)), None)
    if tv is None:
        return None
    for j in range(tv + 1, min(tv + 25, len(lines) - 1)):
        if re.match(r"^\d{4} m\. ", lines[j]) and _STAMP_END.search(lines[j]):  # "2011 m. … įsakymu Nr. 1-52"
            k = j
            while k > tv + 1 and j - k < 3 and re.search(r"(ministro|ministerijos|komisijos|tarybos|direktoriaus)$", lines[k - 1], re.I):
                k -= 1
            return lines[:k] + ["PATVIRTINTA"] + lines[k:] if k < j else None
        if _SIGNER.match(lines[j]) and _titleish(lines[j + 1]):  # "Energetikos ministras Rokas Masiulis" / "TRETIESIEMS …"
            return lines[:j + 1] + ["PATVIRTINTA"] + lines[j + 1:]
    return None


# a Seimas number: "I-" (1990–1996), then the term's numeral from VIII on. The numerals between were never used, and
# "V-300" is a minister's order (health, education, defence: numbered anew every year)
RE_SEIMAS_NR = re.compile(r"(?:I|VIII|IX|X{1,3}(?:IX|IV|V?I{0,3}))-\d+")


def ref_key(nr: str, adopted: str) -> str:
    """Seimas numbers (XV-969) and Court rulings are unique; a resolution's or an order's number is not ("1950",
    "1-208", "V-300", VERT's "O3-1284" restart every year): those are keyed with their adoption date (B58, B88)."""
    if RE_SEIMAS_NR.fullmatch(nr) or re.fullmatch(r"KT[\w()-]+/\d{4}", nr) or not adopted:
        return nr
    return f"{nr}/{adopted}"


def _sub_label(token: str, seqs: dict) -> str:
    """'3.21' -> '3.2-1' when it follows 3.2 (the last component may be a flattened superscript)."""
    head, last = token.rsplit(".", 1)
    seq = seqs.setdefault(head, Sequence())
    return f"{head}.{seq.next(last).label()}"


def _full_title(lines: list[str], i: int) -> str:
    """The title that starts on line i, with the lines it goes on over: "ENERGIJOS GEOGRAFINĖS INFORMACINĖS SISTEMOS" /
    "NAUDOTOJŲ ADMINISTRAVIMO TAISYKLĖS" (three documents of one order begin alike, 1-128)."""
    from .parse import _heading, _titleish
    out = [lines[i]]
    for x in lines[i + 1:i + 5]:
        if not _titleish(x) or _heading(x) or RE_RHEAD.match(x) or RE_PT.match(x) or RE_APPROVED_DOC.match(x):
            break
        out.append(x)
    return " ".join(out)


def _document_titles(lines: list[str]) -> list[str]:
    """Every approved document's title (after each "PATVIRTINTA"), whole and in order. Until 2026-12-31 only its first line
    was kept, and a title cut before its 60th letter was not known for ours: amendments were taken for another document's (B130)."""
    from .parse import _heading, _titleish
    out, waiting, last = [], False, ""
    for i, l in enumerate(lines):
        if RE_APPROVED_DOC.match(l):
            waiting, last = True, ""
        elif waiting and _titleish(l) and not _heading(l):
            title = _full_title(lines, i)
            if re.search(r"^DĖL\b|\b(?:ĮSAKYMAS|NUTARIMAS|SPRENDIMAS) DĖL\b", title, re.I):
                continue  # the order's own title, under a stamp that is not its document's (SVVPFPP4T, NPNVVTA)
            out.append(title)
            waiting = False
        elif waiting and last and (_heading(l) or RE_PT.match(l) and _DOC_START.search(last)):
            if not _STAMP_LINE.search(last):  # a title not in capitals: the line before the first chapter or point (as in parse_points)
                out.append(last)
            waiting = False
        elif waiting:
            last = l
    return out


def doc_matches(title: str, selector: str) -> bool:
    """The approved document's title line starts with the scope's `document:` words (case and spacing ignored), as far
    as both go: two documents of one order may share their first 60 letters (PASPSPGA: "… konkrečių paslaugų sąrašas"
    and "… konkrečių paslaugų sąrašo sudarymo tvarkos aprašas"); a title cut at its first line still matches."""
    norm = lambda x: re.sub(r"[^a-z0-9ąčęėįšųūž]+", " ", (x or "").lower()).strip()  # digits too: "13-asis …" is not "8-asis …" (VAS, 2026-12-16)
    t, s = norm(title), norm(selector)
    n = min(len(t), len(s))
    return n >= min(60, len(s)) and t[:n] == s[:n]


# the number of a point whose closing dot is missing or odd: "162.1 Kai …" (162.¹), "522 Statytoju …" (52²), "32 Grūdų …";
# "22.1. Gėrimų …" (22.¹.) looks like a sub-point
RE_UNDOTTED = re.compile(r"^(\d+)(?:\.(\d{1,2})(\.)?|\s?\.\*?)?\s+([A-ZĄČĘĖĮŠŲŪŽ].*)$")


def _undotted_point(lines: list[str], i: int, prev, art) -> str | None:
    """The number ("162-1") of the point line i opens without the usual "N. ", else None (the line stays text of `art`).
    The open data lose raised digits, and some raised numbers have no dot after them or one before: "162.1 Kai 0,4–10 kV …"
    after 162.10 is point 162¹, not a second 162.1; until 2026-12-23 it was read as text of point 162 (28 points, D-103).
    Only what the text proves: the next number in turn, and either its own first sub-point follows ("291.1." under "29.1")
    or the first note after its text says a whole point was added there ("Papildyta punktu"). A sub-point typed without its
    dot ("4.16 Vidutinė …" after 4.15, "6.1 Biokuro …" after "6. …:") stays what it was."""
    from .parse import _heading
    m = RE_UNDOTTED.match(lines[i])
    if not m or prev is None or art is not prev or not prev.blocks:
        return None
    n, base = prev.num, m.group(1)
    if m.group(2) is None and base == str(n.base + 1):  # "12.* Bendruoju atveju …:" / "12.1. kambario;" (STR 2.02.09)
        return base if i + 1 < len(lines) and lines[i + 1].startswith(f"{base}.1. ") else None
    k = str(n.sup + 1)  # the next raised number: 52² after 52¹
    if (m.group(2) != k or base != str(n.base)) if m.group(2) else base != f"{n.base}{k}":
        return None
    if m.group(2):  # could be a sub-point: is it the next one, or does a list open right above it?
        subs = [b.num for b in prev.blocks if b.kind == "point"]
        before = next((b.text for b in reversed(prev.blocks) if b.kind != "editorial"), "").rstrip()
        if before.endswith((":", ";", ",")) or ((subs or m.group(3)) and f"{n.base}.{k}" not in subs):
            return None  # (with its dot, "22.1. Gėrimų …": only when 22 has its own 22.1 already)
    flat = f"{n.base}{k}"
    for l in lines[i + 1:i + 200]:
        if l.startswith((f"{flat}.1. ", f"{n.base}.{k}1. ")):
            return f"{n.base}-{k}"
        if l.lower().startswith("papildyta punktu"):
            return f"{n.base}-{k}"
        if RE_PT.match(l) or RE_SUBPT.match(l) or _heading(l) or RE_PANNEX.match(l) or l.startswith(("Papildyta", "Papunkč")):
            return None  # (its own "Punkto pakeitimai" may stand before its sub-points: 8¹ of order V-997)
    return None


def parse_points(text: str, document: str | None = None):
    from .parse import (MONTHS, REF, RE_HEAD, _asides, RE_VERSION, Act, Annex, Article, Block, Heading, Note, Ref, Segment, _heading, ref_day, stub_number,
                        _annex_num, _lines, _parse_amendment_list, _titleish, added_anew)
    # a point numbered with a real superscript ("22¹. Daugiabučio …", PŠKVSPA) reads as e-tar's "22-1." (B60)
    sup = "⁰¹²³⁴⁵⁶⁷⁸⁹"
    lines, was = _tidy_headings([re.sub(r"^(\d+(?:\.\d+)*)([⁰¹²³⁴⁵⁶⁷⁸⁹]+)\.", lambda m: f"{m.group(1)}-{''.join(str(sup.index(c)) for c in m.group(2))}.", l)
             for l in _numbers_alone(_lines(text))])
    vfrom = vto = published = None
    for l in lines[:12]:
        if m := RE_VERSION.match(l):
            vfrom, vto = m.groups()
            break
    for l in lines[:12]:
        if m := re.search(r"paskelbtas: TAR (\d{4}-\d{2}-\d{2})", l):
            published = m.group(1)
    # "Nutarimas netenka galios 2027-01-01:" + the act that ends it (TAARN, No. 901), above the consolidation's line: the whole
    # act's end, as for laws
    ending = next((k for k, l in enumerate(lines[:6]) if re.match(r"(?:Nutarimas|Įsakymas|Teisės aktas) netenka galios \d{4}-\d{2}-\d{2}:", l)), None)
    ended_by = [] if ending is None else list(itertools.takewhile(
        lambda l: not re.match(r"Suvestinė redakcija|(?:Nutarimas|Įsakymas|Teisės aktas) paskelbtas|Nauja .*redakcija nuo", l), lines[ending:ending + 8]))
    amend: list[dict] = []
    for i in range(len(lines) - 1, -1, -1):
        if lines[i] == "Pakeitimai:":
            amend = _parse_amendment_list(lines[i + 1:])
            lines = lines[:i]
            break
    rewrites = [(m.group(1), ref_key(m.group(2), m.group(3))) for m in re.finditer(
        r"Nauja (?:(?:nutarimo|įsakymo) )?redakcija nuo (\d{4}-\d{2}-\d{2}):\s*\nNr\.\s*([^,\s]+),\s*(\d{4}-\d{2}-\d{2})", "\n".join(lines[:30]))]
    # "(Lietuvos Respublikos sveikatos apsaugos ministro 2026 m. lapkričio 27 d. įsakymo Nr. V-1065 redakcija)" above the
    # document's title: restated whole by that order (HIN 27 -> 22 points, 2026-12-01, held by the nightly's guard)
    restated = [f"{m.group(1)}-{MONTHS[m.group(2)]:02d}-{int(m.group(3)):02d}" for m in re.finditer(
        r"(\d{4}) m\. (\w+) (\d{1,2}) d\.\s+(?:įsakymo|nutarimo)\s+Nr\.\s*\S+\s+redakcija\)", "\n".join(lines[:150]))
        if m.group(2) in MONTHS]

    title_lines: list[str] = []
    header_notes: list[str] = []
    approval = Segment("approval", "")
    main: Segment | None = None
    seg = None                          # the segment being filled
    art: Article | None = None
    stack: list[Heading] = []
    last_target = None
    annex: Annex | None = None
    annex_notes: list = []              # "Priedo pakeitimai" printed before the annex header
    seq = Sequence()
    subseqs: dict = {}
    stray: set[int] = set()             # points printed out of place (ids): the numbering goes on from before them
    copies: set[int] = set()            # points printed again further on (ids): a run of them may follow
    roman_top = roman_sub = 0           # older rule sets' chapters "II. SĄVOKOS" and their sections: the last numbers
    roman: set[int] = set()             # those headings (ids)
    full_title = ""                     # the document's title with all its lines, to tell the documents of one order apart
    chap = 0                            # the last chapter's number when no "N." series is open: the next may be "N+1. TITLE"
    restarting = _restarting(lines)
    approved_last = ""                  # the last line read after a "PATVIRTINTA" stamp (a title in lower case)
    mode = "head"                       # head | approval | signing | approved | main | annex
    after_sep = False                   # after a "––––" line, before the next annex header
    filed: Block | None = None          # the register's list of the annexes' files, at the end
    i = 0
    while i < len(lines):
        l = lines[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else ""

        # notes: a label line followed by "Nr." references
        noted = lambda k: _asides(lines, k) if k + 1 < len(lines) and (  # noqa: E731 — a register's note only between its list's lines
            not lines[k].startswith("TAR pastaba") or REF.match(lines[k + 1])) else 0
        aside = noted(i + 1)
        if l.endswith(":") and (REF.match(nxt) or aside) and not RE_PT.match(l) and not RE_SUBPT.match(l):
            note = Note(l.rstrip(": ").strip())
            i += 1
            while i < len(lines):
                if m := REF.match(lines[i]):
                    note.refs.append(Ref(ref_key(m.group(1), ref_day(m.group(2))), ref_day(m.group(2)), m.group(3), m.group(4)))
                    i += 1
                elif n := noted(i):  # a ruling or a register's note in the list (B121)
                    if art is not None and mode != "annex":
                        art.blocks.append(Block("editorial", None, " ".join(lines[i:i + n])))
                    i += n
                else:
                    break
            if not note.refs:
                continue
            low = note.label.lower()
            if "pried" in low and (after_sep or annex is None):
                annex_notes.append(note)  # after a separator line: the next annex's (KET 1 priedas)
                continue
            if mode == "annex" and annex is not None:
                annex.notes.append(note)
                continue
            if re.search(r"skyri|skirsn", low) and stack:
                stack[-1].notes.append(note)
            elif "papunk" in low and isinstance(last_target, Block) and last_target.kind == "point":
                last_target.notes.append(note)
            elif art is not None:
                art.notes.append(note)
            elif stack:
                stack[-1].notes.append(note)
            elif seg is not None:
                seg.warnings.append(f"note without a target: {note.label}")
            continue
        if mode in ("main", "annex") and (annex or art) is not None and re.fullmatch(r"Priedų pakeitimai:?", l):
            # the register's own list of the annexes' files, before the act's amendments: "1 priedas (nauja redakcija pagal V-1483)"
            # (63 rule sets had it as the last point's or annex's text)
            filed = Block("editorial", None, l)
            (annex or art).blocks.append(filed)
            i += 1
            continue
        if filed is not None:
            if RE_PANNEX.match(l) or RE_APPROVED_DOC.match(l):
                filed = None
            else:
                filed.text += " " + l
                i += 1
                continue
        if l.startswith("TAR pastaba") and art is not None:
            k = i + 1  # "TAR pastaba. Nauja redakcija" / "Nr. V-786, 2024-07-31, paskelbta TAR …": the act it names is the note's, not the point's text
            while k < len(lines) and REF.match(lines[k]):
                k += 1
            art.blocks.append(Block("editorial", None, " ".join(lines[i:k])))
            i = k
            continue

        if mode == "head_signing":
            if RE_APPROVED_DOC.match(l):
                mode = "head"  # re-read: the approved document starts
                continue
            approval.signature.append(l)
            i += 1
            continue
        if mode == "head":
            if l.startswith("TAR pastaba") and not any(t.isupper() for t in title_lines):
                # a note on the whole act before its title (ALKLT: "TAR pastaba. Dėl netikslaus … Nr. 530 … suvestinė
                # redakcija nerengiama." + the act it names): shown on the act page, as for laws
                grp = [l]
                # (it ends where the act's own header starts: an issuer line followed by "nutarimas"/"įsakymas", a "DĖL …"
                # title, or the stamp; a title in mixed case, "DĖL Asmens vardo …", isn't upper and was swallowed with the
                # whole resolution, so the rules' points were read as the resolution's: AVPRATPT, 2026-12-14)
                while i + 1 < len(lines) and not re.match(r"^(Nauja (?:(?:nutarimo|įsakymo) )?redakcija|(?:Nutarimas|Įsakymas) paskelbtas|TAR pastaba)", lines[i + 1]) \
                        and not lines[i + 1].isupper() and not lines[i + 1].startswith("DĖL ") and not RE_APPROVED_DOC.match(lines[i + 1]) \
                        and not (i + 2 < len(lines) and re.fullmatch(r"(?i)(nutarimas|įsakymas)", lines[i + 2])):
                    i += 1
                    grp.append(lines[i])
                header_notes.append(" ".join(grp))
                i += 1
                continue
            if RE_SIGNER.match(l) and title_lines:
                approval.signature.append(l)  # a resolution with no numbered items: its signatures (No. 86)
                mode = "head_signing"
                i += 1
                continue
            if RE_APPROVED_DOC.match(l) and title_lines:
                # a resolution with no numbered items ("Patvirtinti Ligos … nuostatus (pridedama).", No. 86): the
                # approved document starts here
                approval.title = " ".join(t for t in title_lines if _titleish(t) and not t.startswith("Nr."))
                mode, seg = "approved", approval
                i += 1
                continue
            if RE_PT.match(l):
                mode, seg = "approval", approval
                approval.title = " ".join(t for t in title_lines if _titleish(t) and not t.startswith("Nr."))
                continue  # re-read as a point
            if any(_titleish(t) for t in title_lines) and not _titleish(l) and (len(l) > 60 or l.endswith(":")
                                                                                or re.match(r"(Patvirtinti|Nustatyti|Pavesti|Pripažinti)\b", l)):
                approval.preamble.append(l)  # "Vadovaudamasi … Lietuvos Respublikos Vyriausybė nutaria:"
            else:
                title_lines.append(l)
            i += 1
            continue

        if RE_APPROVED_DOC.match(l):
            if main is not None and (document is None or doc_matches(main.title, document) or doc_matches(full_title, document)):
                if document is None:  # several documents, none chosen (scope `document:`): the first, and say so
                    main.warnings.append("more than one approved document; only the first is read")
                break  # the chosen document ends here
            # (the first document, or one we skip: it is replaced by the next)
            main, stack, annex, annex_notes = None, [], None, []
            mode, art, last_target, approved_last = "approved", None, None, ""
            i += 1
            continue
        if mode == "approved":
            if RE_RHEAD.match(l) and approved_last and not _STAMP_LINE.search(approved_last) and _roman_heading(lines, i):
                # "I. BendrOSIOS NUOSTATOS" is the first chapter, not the title: the line before is ("Suaugusiųjų ir
                # vaikų pneumonijos DIAGNOSTIKOS …", SVPŠRSDA1, whose document was dropped as not the one chosen)
                main = Segment("main", approved_last)
                mode, seg, seq, subseqs = "main", main, Sequence(), {}
                continue  # re-read as the first chapter
            if _titleish(l) and not _heading(l):
                main = Segment("main", l)
                full_title = _full_title(lines, i)
                mode, seg, seq, subseqs = "main", main, Sequence(), {}
            elif _heading(l) or (RE_PT.match(l) and _DOC_START.search(approved_last)):
                # (a point only after a title or a chapter line: SPĮDAAPT opens with a table whose rows are numbered
                # "1. Chirurginė pižama"; its points come after "I. BENDROSIOS NUOSTATOS")
                # the document starts with no title in capitals ("Mažmeninės prekybos taisyklės" / "I SKYRIUS", MPT;
                # "keleivių įvežamų … taisyklės" / "1. …", KĮPNIPVT): its title is the line before, the rest is read as
                # the document. Until 2026-11-09 every point before the first capitalised title was skipped (MPT 1-13).
                main = Segment("main", approved_last if approved_last and not _STAMP_LINE.search(approved_last) else "")
                mode, seg, seq, subseqs = "main", main, Sequence(), {}
                continue  # re-read as a heading or point
            else:
                approved_last = l
            i += 1  # the rest of the approval line ("Lietuvos Respublikos Vyriausybės … nutarimu Nr. 1950")
            continue
        if mode in ("approval", "signing") and RE_SIGNER.match(l):
            approval.signature.append(l)
            mode, art = "signing", None
            i += 1
            continue
        if mode == "signing":
            approval.signature.append(l)
            i += 1
            continue

        if RE_SEPARATOR.match(l):
            art, last_target, after_sep = None, None, True
            i += 1
            continue
        if seg is main and main is not None and (ma := _annex_line(lines, i)) \
                and not (not ma.group("pre") and i and re.search(r"\b(?:LST|EN|ISO|IEC)\b.*\s[A-Z]$", lines[i - 1])) \
                and not _annex_cell(ma, annex, main.annexes, after_sep, lines[i - 1] if i else "",
                                    lines[i + 1] if i + 1 < len(lines) else ""):
            # (not "LST EN 1775 C" / "1 priedas": a standard's annex C.1 in a table cell, e-tar's copy of DSPĮT)
            src = annex.blocks if annex is not None else art.blocks if art is not None else main.tail
            last = (src[-1] if isinstance(src[-1], str) else src[-1].text if src[-1].kind == "para" else "") if src else ""
            split = ma.group("cont") or ma.group("alone") or ma.group("nom")
            if split or (not ma.group("pre") and re.search(_DOC_GEN + r"$", last)) or (ma.group("std") and re.search(r"\breglamento$", last)):
                # the header's earlier lines were read as the last point's or annex's text or the tail: "Energijos
                # išteklių … / … / parengimo tvarkos aprašo 1 priedas" (EIEEVSIA); e-tar: "Kelių eismo taisyklių /
                # 3 priedas" (KET), "Atskirų … taikymo metodikos / 2 priedas" (AEKRSNBM)
                head = []
                while src and len(head) < 16:
                    t = src[-1] if isinstance(src[-1], str) else src[-1].text if src[-1].kind == "para" else ""
                    # header lines are short; only the one ending in "… taisyklių" may hold the whole header
                    if not t or len(t) > (300 if not head and not split else 150) \
                            or t.rstrip().endswith((".", ";", ":")) or RE_PT.match(t) or RE_SUBPT.match(t):
                        break
                    head.insert(0, src.pop() if isinstance(src[-1], str) else src.pop().text)
                    if not (t[:1].islower() or t[:1] in "(„"):  # its first line: "Kelių …", "2014–2020 metų …"
                        break
                l = " ".join(head + [l])
            elif annex is None and art is not None and l.lower() == "priedas":
                # "Kitos paskirties valstybinės žemės / sklypų pardavimo ir nuomos / taisyklių / priedas" (No. 260):
                # the header lines were read as the last point's text; take them back
                head = []
                while art.blocks and art.blocks[-1].kind == "para" and len(head) < 4 and len(art.blocks[-1].text) < 60 \
                        and not art.blocks[-1].text.rstrip().endswith((".", ";", ":")):
                    head.insert(0, art.blocks.pop().text)
                l = " ".join(head + [l])
            ttl = ""
            if nxt and not nxt.endswith(":") and not RE_PT.match(nxt):
                ttl, i = nxt, i + 1
            # a flattened superscript: "51 priedas" right after "5 priedas" is 5¹ (open data, EĮAT), as for laws
            annex = Annex(_annex_num(ma.group("num") or "", main.annexes), l, ttl, notes=annex_notes)
            annex_notes, after_sep = [], False
            main.annexes.append(annex)
            mode, art, last_target, stack = "annex", None, annex, []
            i += 1
            continue
        if mode == "annex" and annex is not None:
            b = Block("part" if RE_PT.match(l) else "para", None, l)
            annex.blocks.append(b)
            i += 1
            continue

        rh = _roman_heading(lines, i) if mode == "main" and not restarting and not _heading(l) else None
        said = level = late = None
        if rh:
            said = re.match(r"SKYRIUS(?:\s|$)", rh[2])
            level = "top" if said else _roman_level(lines, i, rh[0], roman_top, roman_sub)
            if not level and (late := _late_chapter(lines, i, rh, roman_top, chap, bool(main.headings))):
                level = "top"
        if rh and level and (roman_top or said or late or not main.articles or isinstance(last_target, Heading)) \
                and not (i and lines[i - 1].endswith(":") and not _next_chapter(lines, i, rh, roman_top, art)):
            # ("III. SKYRIUS SĄVOKOS …" says it is a chapter, in turn or not: HN 117 writes "II SKYRIUS / NUORODOS." between)
            # (chapter I comes before the first point or right after a part's heading, "ANTRA DALIS" (ŠTVT): else a
            # table's row, "I. GYVENAMOSIOS PASKIRTIES PASTATAI" in a point's table, STR 1.01.03; never right after
            # "…:", a list's item)
            if level == "top":
                roman_top, roman_sub = rh[0], 0
            else:
                roman_sub = rh[0]
            ttl = [re.sub(r"^SKYRIUS(?:\s+|$)", "", rh[2])]  # "I. SKYRIUS TAIKYMO SRITIS" (HN 117)
            while i + 1 < len(lines) and _upperish(lines[i + 1]) and not (RE_PT.match(lines[i + 1]) or _heading(lines[i + 1])
                                                                       or RE_RHEAD.match(lines[i + 1]) or RE_PANNEX.match(lines[i + 1])):
                i += 1
                ttl.append(lines[i])  # a title over two lines
            if said and not " ".join(ttl).strip() and i + 1 < len(lines) and len(lines[i + 1]) < 200 \
                    and not (RE_PT.match(lines[i + 1]) or _heading(lines[i + 1]) or RE_RHEAD.match(lines[i + 1])
                             or RE_PANNEX.match(lines[i + 1]) or lines[i + 1].endswith(":")):
                i += 1
                ttl.append(lines[i])  # "I. SKYRIUS" / "Bendrosios nuostatos" (VŽVVLIGA)
            # under the act's own chapters ("1 SKYRIUS" / "I. …"), sections and their parts; else chapters and sections
            own = any(h.kind == "skyrius" and id(h) not in roman for h in main.headings)
            kind = "skyrius" if said or late == "skyrius" else ("skirsnis" if level == "top" else "poskirsnis") if own \
                else ("skyrius" if level == "top" else "skirsnis")
            if late == "skyrius" and own:  # "X SKYRIUS" … "XI. TITLE" (PRTPASKA): one series, its sections from I again
                chap, roman_top = rh[0], 0
            wrapped = 0 if len(ttl) > 1 or _upperish(ttl[0]) else _wrapped(lines, i)
            ttl += lines[i + 1:i + 1 + wrapped]
            i += wrapped
            hd = Heading(kind, rh[1], " ".join(ttl).strip())  # ("III. SKYRIUS" / its title on the next line: EETNT)
            if not (late == "skyrius" and own):
                roman.add(id(hd))
            while stack and stack[-1].rank >= hd.rank:
                stack.pop()
            stack.append(hd)
            main.headings.append(hd)
            # (the lines up to the next point stay where they were read before 2026-11-11: an unnumbered subheading
            # "Bendrosios nuostatos", a chapter's opening sentence, with the point before; the act's tail is no place)
            last_target = hd
            i += 1
            continue
        gone = RE_GONE_HEAD.match(l) if mode == "main" else None
        if gone and "-" in (stub := stub_number(gone.group(1), gone.group(2), main.headings)):
            hd = Heading(gone.group(2).lower(), stub, gone.group(3))  # "41 skirsnis. Neteko galios …" after section 4: 4-1
            while stack and stack[-1].rank >= hd.rank:
                stack.pop()
            stack.append(hd)
            main.headings.append(hd)
            art, last_target = None, hd
            i += 1
            continue
        if mode == "main" and (h := _heading(l) or (gone and (gone.group(2).lower(), gone.group(1)))):
            kind, num = h
            ttl = [inline] if (inline := (RE_HEAD.match(l).group(5) if RE_HEAD.match(l) else None)) else []  # "I SKYRIUS BENDROSIOS NUOSTATOS"
            if gone:
                # e-tar writes the stub's number in figures ("6 skyrius. Neteko galios …") whatever the act's own: in an
                # act numbering its chapters "VI." or "VI SKYRIUS", the stub is chapter VI of that series (the chapters
                # after it stay chapters, TAR.40D64F4085CB), not a chapter of its own kind
                n = int(gone.group(1)) if gone.group(1).isdigit() else from_roman(gone.group(1).upper())
                series = bool(roman_top or roman_sub)  # the act's chapters are "VI." headings (D-053)
                if series or any(x.kind == kind and re.fullmatch(r"[IVXLC]+", x.num) for x in main.headings):
                    num = to_roman(n)
                if series:  # one series with the "VI." headings: their level, kind and counters
                    level = "top" if kind == "skyrius" else "sub"
                    own = any(x.kind == "skyrius" and id(x) not in roman for x in main.headings)
                    kind = "skyrius" if said else ("skirsnis" if level == "top" else "poskirsnis") if own \
                else ("skyrius" if level == "top" else "skirsnis")
                    if level == "top":
                        roman_top, roman_sub = n, 0
                    else:
                        roman_sub = n
                hd = Heading(kind, num, gone.group(3))
                if kind == "skyrius":
                    chap = n
                if series:
                    roman.add(id(hd))
                while stack and stack[-1].rank >= hd.rank:
                    stack.pop()
                stack.append(hd)
                main.headings.append(hd)
                art, last_target = None, hd
                i += 1
                continue
            if kind == "skyrius":
                chap = _figure(num)
            elif kind != "skirsnis":
                chap = 0
            elif roman_top and not any(h.kind == "skyrius" and id(h) not in roman for h in main.headings):
                chap = roman_top  # "III. …" / "PIRMASIS SKIRSNIS" … "ŠEŠTASIS SKIRSNIS" / "IV. …" (KBAT)
            roman_top = roman_sub = 0  # "PIRMA DALIS" / "I. ĮVADINĖS NUOSTATOS" (ŠTVT): each part's chapters from I
            while i + 1 < len(lines) and not (RE_PT.match(lines[i + 1]) or _heading(lines[i + 1]) or _roman_heading(lines, i + 1)
                                               or lines[i + 1].endswith(":") or RE_SEPARATOR.match(lines[i + 1])):
                i += 1
                ttl.append(lines[i])
            hd = Heading(kind, num, " ".join(ttl))
            while stack and stack[-1].rank >= hd.rank:
                stack.pop()
            stack.append(hd)
            main.headings.append(hd)
            art, last_target = None, hd
            i += 1
            continue

        # "102.. Text" right after point 101 (a typo, STR 2.02.12:2026): point 102; else text ("261.." stays in EEPPKRA 26,
        # as on e-tar)
        if (md := re.match(r"^(\d+)\.\.\s+(.*)$", l)) and seg is not None and seg.articles \
                and seg.articles[-1].label == str(int(md.group(1)) - 1):
            m = md
        elif (md := re.match(r"^(\d+)\.([A-ZĄČĘĖĮŠŲŪŽ].*)$", l)) and seg is not None and seg.articles \
                and seg.articles[-1].label == str(int(md.group(1)) - 1):
            m = md  # "52.Tarybos nutarimai …", no space, right after point 51 (SSTT): point 52
        else:
            m = RE_PT.match(l)
        undotted = None if m or seg is None or not seg.articles else _undotted_point(lines, i, seg.articles[-1], art)
        if m or undotted:
            token, rest = m.groups() if m else (undotted, RE_UNDOTTED.match(l).group(4))
            prev = next((x for x in reversed(seg.articles) if id(x) not in stray), None)
            if isinstance(last_target, Heading) and prev is not None and (whole := _lost_digit(lines, i, token, prev.label)):
                token = whole
            if prev is not None and art is not None and any(c == prev.num for c in candidates(token)) \
                    and re.match(rf"{re.escape(token)}\.\d+\.", rest):
                # the point's number again, then its own subpoints' numbers: a stray table cell ("10.  10.13.  10.14.1. 1
                # Vartotojas …" in the connection fee methodology's table, as on e-tar), the point's text, not a copy of it
                art.blocks.append(Block("para", None, l))
                last_target = art.blocks[-1]
                i += 1
                continue
            if prev is not None and any(c == prev.num for c in candidates(token)):
                # printed twice: "76. Neteko galios nuo 2020-01-01" left over, then the point added anew (KET 76)
                if not rest.startswith("Nete") and (old := added_anew(prev, vfrom or prev.title[-10:], "punktas")) is not None:
                    seg.articles[-1] = art = Article(prev.num, "", [Block("part", prev.label, l, anchor="")], old, list(stack))
                    seg.warnings.append(f"point {prev.label}: a repealed entry followed by the point added anew")
                else:
                    dup = Article(prev.num, "", [Block("part", prev.label, l)], path=list(stack))
                    prev.duplicates.append(dup)
                    seg.warnings.append(f"point {prev.label} printed twice without dates")
                    art = dup
                last_target = art
                i += 1
                continue
            if id(art) in copies and (nxt := min((x for x in seg.articles if x.num > art.num), key=lambda x: x.num,
                                                 default=None)) is not None and nxt.num in candidates(token):
                # the next point of a run printed again in a chapter the register marks as added (RŽNTKŽŠA: D1-188 added
                # chapter III numbering its points 20–32 anew, beside chapter II's 20–32): kept as that point's other
                # text, not as text of the one before it (a bibliography or a form numbered from 1 stays text)
                dup = Article(nxt.num, rest if rest.startswith("Neteko galios") else "", [] if rest.startswith("Neteko galios")
                              else [Block("part", nxt.label, l)], path=list(stack))
                nxt.duplicates.append(dup)
                copies.add(id(dup))
                seg.warnings.append(f"point {nxt.label} printed again further on")
                art = last_target = dup
                i += 1
                continue
            if id(art) in copies and not rest.startswith("Neteko galios") and (new_num := next((
                    c for c in candidates(token) if c > art.num
                    and (nxt is None or c < nxt.num) and not any(x.num == c for x in seg.articles)), None)) is not None:
                # a point new in that run, between two printed again (RŽNTKŽŠA III's 28¹–28⁵, "28-1." as e-tar writes
                # it): a point of its own, and the run goes on after it
                art = last_target = Article(new_num, "", [Block("part", new_num.label(), l)], path=list(stack))
                seg.articles.append(art)
                copies.add(id(art))
                subseqs = {}
                i += 1
                continue
            if prev is not None and not rest.startswith("Neteko galios") and \
                    all(c < prev.num for c in candidates(token)) and art is not None:
                # numbering going back inside a point: a table's notes ("1. Skaičiuojama …" under STR 2.02.12 54's
                # table), the point's own text; the sequence stays where it was, so "55." after them is 55, not 5⁵
                art.blocks.append(Block("para", None, l))
                last_target = art.blocks[-1]
                i += 1
                continue
            num = seq.next(token)
            if (same := next((x for x in seg.articles if x.num == num), None)) is not None:
                # the number again, further on (IVSMN: 42–44 in force in chapter VI, "42. Neteko galios nuo 2011-01-01"
                # left in chapter VII): the source prints it twice; kept as its other text, flagged (as for laws)
                dup = Article(num, rest if rest.startswith("Neteko galios") else "", [] if rest.startswith("Neteko galios")
                              else [Block("part", num.label(), l)], path=list(stack))
                same.duplicates.append(dup)
                if _added_block(lines, i):
                    copies.add(id(dup))  # its run goes on as copies too (see below)
                seg.warnings.append(f"point {num.label()} printed again further on")
                art = last_target = dup
                i += 1
                continue
            if rest.startswith("Neteko galios"):
                art = Article(num, rest, path=list(stack))
            else:
                art = Article(num, "", [Block("part", num.label(), l)], path=list(stack))
            if prev is not None and num.base > prev.num.base + 1:
                # a point printed out of place: the next point goes on from the one before it (ŠTTŠPĮT: 118, the new
                # wording of 191, then 120 … 190 and the old 191, in the open data and on e-tar alike). Kept where it is
                # printed, flagged; until 2026-11-11 points 120–190 were read as its text.
                ahead = next((mp.group(1) for x in lines[i + 1:i + 400] if (mp := RE_PT.match(x))), None)
                if ahead is not None and any(prev.num < c < num for c in candidates(ahead)):
                    stray.add(id(art))
                    seq.prev = prev.num
                    seg.warnings.append(f"point {num.label()} printed out of place, after point {prev.label}")
            subseqs = {}
            seg.articles.append(art)
            last_target = art
            i += 1
            continue
        if (m := RE_SUBPT.match(l)) and art is not None:
            label = _sub_label(m.group(1), subseqs)
            b = Block("point", label, l, anchor="p" + label)
            art.blocks.append(b)
            last_target = b
            i += 1
            continue
        if art is not None:
            b = Block("para", None, l)
            art.blocks.append(b)
            last_target = b
        elif seg is approval and not approval.articles:
            approval.preamble.append(l)
        elif seg is not None:
            seg.tail.append(l)
        i += 1

    if document is not None and main is not None and not (doc_matches(main.title, document) or doc_matches(full_title, document)):
        main = None  # the chosen document isn't in this text
    segments = [s for s in (approval, main) if s is not None]
    _as_printed(segments, was)
    title = approval.title or (main.title if main else "")
    act = Act(vfrom, vto, published, title, segments, amend)
    act.rewrites = rewrites
    act.restated = restated
    act.header_notes = ([" ".join(ended_by)] if ended_by else []) + header_notes
    act.expires = re.search(r"\d{4}-\d{2}-\d{2}", ended_by[0]).group(0) if ended_by else None
    act.documents = _document_titles(lines)
    act.unit = "punktas"  # (validate.dropped_lines, render)
    if main is None:
        approval.warnings.append("no approved rules found after PATVIRTINTA")
    return act
