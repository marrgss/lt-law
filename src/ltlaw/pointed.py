"""What the provisions an article points to say, when they decide its answer (D-099): "išskyrus Reglamento 39¹ punkte
nurodytus atvejus" is no answer without 39¹, and a reader or an assistant often opens this one page only.

Below the text the page quotes, word for word, the provisions OF THE SAME ACT that the text points to for
- an exception: "išskyrus … nurodytus atvejus", "išskyrus … straipsnį";
- the cases or the conditions of its own rule: "… nurodytais atvejais", "… nustatytas sąlygas".
Only a provision that is in force today and short enough to be quoted whole (MAX_ONE): a cut list of cases would look
complete. At most MAX_N on a page and MAX_ALL characters. Other references (procedure, requirements, documents) keep only
their link. Nothing is inferred: the choice is by the words around the reference.

Acts made of points name themselves by a short name ("Aprašo 24 punkte"): taken only when it is the act's own ("… tvarkos
aprašas (toliau – Aprašas)"), as the same word may name another document."""
from __future__ import annotations

import re

from .citerole import JOIN, LEAD, TAIL
from .numbers import SUPERSCRIPT, explicit
from .xref import resolve

MAX_ONE, MAX_ALL, MAX_N = 600, 1200, 3

RE_EXCEPT = re.compile(r"\b(?:išskyrus|išimt(?:is|ys|į|ies|imis|imi))\b[^;:]{0,60}$", re.I)
# no comma between: "nurodytą sprendimą, kitu atveju" is about another thing; "nurodytose pirkimo sąlygose" is a document
RE_CASES = re.compile(r"^\W{0,3}(?:[^\s,;.:]+\s+){0,2}?(?:nurodyt|nustatyt|numatyt|išvardy|išvardi)\w*\s+(?:[^\s,;.:]+\s+){0,2}?(?:atvej\w+|sąlyg(?!os[e])\w+)", re.I)
# a list goes on with numbers that are not links ("47 straipsnio 3 dalyje, 127 straipsnio 1, 2 dalyse, …"): the first
# exception of ten, quoted alone, would look like the only one
RE_GOES_ON = re.compile(r"^\s*(?:,|ir|ar|arba|bei)\s*(?:taip pat\s+)?(?:š\w+ \w+ )?\d")
RE_WENT_ON = re.compile(r"(?:straipsn|dal|punkt|papunk)\w*\s*(?:,|ir|ar|arba|bei)\s*(?:š\w+ \w+ )?$")
_UP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")

# the head word of a document's name -> its genitive, by which its own points name it
HEADS = {"aprašas": "aprašo", "taisyklės": "taisyklių", "reglamentas": "reglamento", "nuostatai": "nuostatų",
         "metodika": "metodikos", "tvarka": "tvarkos", "instrukcija": "instrukcijos", "reikalavimai": "reikalavimų",
         "sąlygos": "sąlygų", "rekomendacijos": "rekomendacijų", "programa": "programos", "norma": "normos"}
RE_ALIAS = re.compile(r"\(toliau\s*(?:vadinam\w*\s*)?[–-]\s*([^)–]{4,60})\)", re.I)


def genitives(name: str) -> tuple[str, ...]:
    """The words by which a document of this name calls itself before a point's number ("aprašo")."""
    heads = {**HEADS, "normos": "normų", "gairės": "gairių", "standartas": "standarto"}
    return tuple(g for h, g in heads.items() if re.search(rf"\b{h}\b", name.lower()))


def own_names(name: str, first_texts: list[str]) -> re.Pattern | None:
    """How this document's points name it, before a point's number: its alias ("Aprašo", "Tvarkos aprašo") given in its
    first points, and "šio aprašo"; for the head word its name has. No alias when those points give the word to two
    documents; one written in small letters only after "šio" (it could end another document's name)."""
    low, out = name.lower(), []
    for head, gen in HEADS.items():
        if not re.search(rf"\b{head}\b", low):
            continue
        out.append(rf"[Šš]i(?:o|ų|os) (?:\w+ ){{0,2}}(?i:{gen})")
        aliases = {a for t in first_texts for m in RE_ALIAS.finditer(t) if re.search(rf"\b{head}$", (a := m.group(1).strip(' „“"')).lower())}
        if len(aliases) == 1 and (a := aliases.pop())[0].isupper():
            at = len(a) - len(head)
            out.append(re.escape(a[:at] + (gen.capitalize() if a[at].isupper() else gen)))
    return re.compile(rf"(?<!\w)(?:{'|'.join(out)}) (\d+(?:-\d+|[{SUPERSCRIPT}]+)?(?:\.\d+(?:-\d+|[{SUPERSCRIPT}]+)?)*) "
                      r"(?:punkt|papunk)\w*") if out else None


class Quoter:
    """For one act. `shown`: label -> the blocks (parse.Block) of its article or point in force today, as its page shows
    them; `link`: the act's xref.Linker."""

    def __init__(self, link, shown: dict[str, list], own: re.Pattern | None = None, text=lambda b: b.text):
        self.link, self.shown, self.re_own, self.text, self.points = link, shown, own, text, link.points

    def _references(self, text: str, here: str) -> list[tuple[int, int, list[tuple[str, str]]]]:
        """(start, end, [(label, anchor)]): the references to other provisions of this act, a list as one."""
        found = []
        if self.points:
            for m in self.re_own.finditer(text) if self.re_own else ():
                tok = explicit(m.group(1))
                top = resolve(tok.split(".")[0], self.link.anchors)
                if top and top != here:
                    anchor = f"p{tok}" if "." in tok else ""
                    found.append((m.start(), m.end(), top, anchor))
        else:
            root = f"{self.link.base}{self.link.seg}/"
            for s, e, href in sorted(self.link.spans(text, here)):
                if href.startswith(root):
                    label, _, anchor = href[len(root):].partition("/#")
                    named = re.search(r"\bdal(?:is|ies|į|imi|yje)\b", text[s:e])
                    if label.rstrip("/") != here:  # a part the page doesn't have is not the whole article
                        found.append((s, e, label.rstrip("/"), anchor if anchor or not named else "?"))
        out: list = []
        for s, e, label, anchor in found:
            if out and s < out[-1][1]:
                continue
            if out and JOIN.match(text[out[-1][1]:s]):
                out[-1] = (out[-1][0], e, out[-1][2] + [(label, anchor)])
            else:
                out.append((s, e, [(label, anchor)]))
        return out

    def _whole(self, label: str, anchor: str) -> str | None:
        """The provision's words: the article, or the part or point at `anchor` with what stands under it, after the
        opening words of its list ("Šis įstatymas netaikomas: […] …"), without which a list's item says little."""
        blocks = self.shown.get(label) or []
        lead = ""
        if anchor:
            i = next((i for i, b in enumerate(blocks) if b.anchor == anchor), None)
            if i is None:
                return None
            j = i + 1
            while j < len(blocks) and (not blocks[j].anchor or blocks[j].anchor.startswith((anchor + "-p", anchor + "."))):
                j += 1
            above = re.sub(r"(?:-p|\.)\d+(?:-\d+)?$", "", anchor)
            k = next((k for k, b in enumerate(blocks[:i]) if above != anchor and (b.anchor == above or self.points and not k and "." not in above)), None)
            if k is not None and (x := LEAD.sub("", " ".join(self.text(blocks[k]).split()), count=1)).endswith(":"):
                lead = x + (" " if i == k + 1 else " […] ")
            blocks = blocks[i:j]
        t = " ".join(" ".join(self.text(b).split()) for b in blocks)
        if anchor or self.points:
            t = LEAD.sub("", t, count=1)  # its own number: the link says it
        t = t.strip()
        return (lead + t if len(lead) + len(t) <= MAX_ONE else t) if t else None

    def quotes(self, here: str, blocks: list) -> list[dict]:
        """[{"label", "anchor", "why": "exception" | "cases", "text"}] for the article `here`, in the text's order."""
        out, seen, size = [], set(), 0
        for b in blocks:
            t = b.text
            for s, e, targets in self._references(t, here):
                end = m.end() if (m := TAIL.match(t, e)) else e
                start = max((m.end() for m in re.finditer(r";|:|(?<=[^\d.]{3})\.\s+(?=[A-ZĄČĘĖĮŠŲŪŽ])", t[:s])), default=0)
                why = "exception" if RE_EXCEPT.search(t[start:s]) else "cases" if RE_CASES.match(t[end:end + 90]) else None
                if not why or RE_GOES_ON.match(t[end:]) or RE_GOES_ON.match(t[e:]) or RE_WENT_ON.search(t[:s]):
                    continue
                texts = [self._whole(*x) for x in targets]
                if any(x is None for x in texts) or sum(map(len, texts)) > MAX_ONE:
                    continue
                for (label, anchor), x in zip(targets, texts):
                    if (label, anchor) in seen or len(out) == MAX_N or size + len(x) > MAX_ALL:
                        continue
                    seen.add((label, anchor))
                    size += len(x)
                    out.append({"label": label, "anchor": anchor, "why": why, "text": x})
        return out


def _raised(n: str) -> str:
    return re.sub(r"-(\d+)", lambda m: m.group(1).translate(_UP), n)


def named(label: str, anchor: str, points: bool) -> str:
    """"39¹ punktas", "18.2 papunktis", "22 straipsnio 1 dalies 2 punktas"."""
    if points:
        return f"{_raised(label)}{anchor[anchor.index('.'):]} papunktis" if anchor else f"{_raised(label)} punktas"
    if m := re.fullmatch(r"p(\d+(?:-\d+)?)", anchor):
        return f"{_raised(label)} straipsnio {_raised(m[1])} punktas"
    m = re.fullmatch(r"d(\d+(?:-\d+)?)(?:-p(\d+(?:-\d+)?))?", anchor)
    if not m:
        return f"{_raised(label)} straipsnis"
    return f"{_raised(label)} straipsnio {_raised(m[1])} " + (f"dalies {_raised(m[2])} punktas" if m[2] else "dalis")
