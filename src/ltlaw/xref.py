"""Cross-reference links inside one act: "šio kodekso 52 straipsnio 2 dalyje" → /…/str/52/#d2.

Only links whose target exists: the article (or point) is in the act, the part anchor is on its page. A flattened
superscript in the text ("211 straipsnio": 21¹ or 211?) is linked only when exactly one reading is an article of
the act. The words are never changed, only wrapped in a link (D-002); everything else is escaped.
Other acts in scope: "Lietuvos Respublikos darbo kodekso 52 straipsnio" → that act's article (class Others).
A superscript the text itself shows ("šio Įstatymo 45¹ straipsnio", older texts' "5(1) straipsnio") names exactly that
article (numbers.explicit); the open data shows few: it prints most as flattened digits ("42" for 4²).
Lists and ranges of articles ("šio kodekso 52 ir 53 straipsniuose", "5–7 straipsnių") and of parts ("šio straipsnio
1 ir 2 dalyse", "šio kodekso 52 straipsnio 2–4 dalyse"): each number is linked (a range by its two ends).
"""
from __future__ import annotations

import re

from markupsafe import Markup, escape

from . import citerole, eu as eu_refs, reuse
from .numbers import SUPERSCRIPT, candidates, explicit, split_roman

_SUP = rf"(?:-\d+|[{SUPERSCRIPT}]+)"  # "21-1" (amending acts' titles), "21¹" (as the source prints it, rarely)
_SUPX = rf"(?:-\d+|[{SUPERSCRIPT}]+|\(\d{{1,2}}\))"  # articles also "21(1)" (older texts)
PART = rf"(\d+{_SUP}?) dal(?:is|ies|į|imi|yje)\b"
POINT = rf"(\d+{_SUP}?) punkt(?:as|o|ą|u|e)\b"
# "šio straipsnio 2 dalyje", "šio straipsnio 3 dalies 1 punkte"
RE_HERE = re.compile(rf"\bšio straipsnio {PART}(?: {POINT})?", re.I)
# "šio kodekso 52 straipsnio 2 dalyje", "šio Įstatymo 21-1 straipsnyje" (a flattened "211" is resolved below)
_THIS = r"\b(?:šio (?:kodekso|įstatymo|statuto|reglamento|sprendimo)|šios direktyvos) "
RE_ACT = re.compile(rf"{_THIS}(\d+(?:\.\d+)?{_SUPX}?[a-z]{{0,2}}) straipsn(?:is|io|į|iu|yje)\b(?: {PART})?(?: {POINT})?", re.I)
# lists and ranges: "šio kodekso 52 ir 53 straipsniuose", "šio įstatymo 5–7, 9 straipsnių" (each number is linked)
_NUM = rf"\d+(?:\.\d+)?{_SUPX}?"
RE_ACT_LIST = re.compile(rf"{_THIS}({_NUM}(?:(?:, | ir | bei |\s?–\s?){_NUM})+) "
                         r"straipsn(?:iai|ių|iams|ius|iais|iuose)\b", re.I)
# lists of parts: "šio straipsnio 1 ir 2 dalyse", "… 52 straipsnio 2–4 dalių" (plural forms only)
_PN = rf"\d+{_SUP}?"
_PLIST = rf"({_PN}(?:(?:, | ir | bei |\s?–\s?){_PN})+) dal(?:ys|ių|ims|is|imis|yse)\b"
RE_HERE_LIST = re.compile(rf"\bšio straipsnio {_PLIST}", re.I)
RE_PARTS_AFTER = re.compile(rf" {_PLIST}")
# an EU act's own articles, named bare ("kaip nurodyta 6 straipsnio 1 dalyje", D-037): another act's article always has
# that act's name right before the number ("Reglamento (ES) 2019/1020 2 straipsnio", "SESV 290 straipsnį"), so a bare
# number is the act's own unless the word before it names a document, ends a citation (")", "2019/1020") or is a number
RE_EU_SELF = re.compile(rf"(?:(?<=\s)|^)(\d+[a-z]{{0,2}}) straipsn(?:is|io|į|iu|yje)\b(?: {PART})?")
OTHER_DOC = re.compile(r"(?i:reglament|direktyv|sprendim|sutart|veikim|konvencij|chartij|protokol|susitarim|kodeks|įstatym|"
                       r"nutarim|akt)\w*$|[)\d/]|^[A-ZĄČĘĖĮŠŲŪŽ]{2,}$")  # the last: an abbreviation ("SESV")
# what kind of act "šio …" names; in a law "šio reglamento 9 straipsnio" is the EU regulation just named, not the law (B115)
RE_KIND = re.compile(r"šios?\s+(kodeks|įstatym|statut|reglament|direktyv|sprendim)", re.I)
# "… mokesčio įstatymo 13 straipsnio papildymo įstatymas (Žin., 2001, Nr. 43-1491)": the name of an old amending law, often
# to an earlier law of the same name, not a reference to today's article 13 (B115)
RE_OLD_LAW = re.compile(r" (?:pakeitimo|papildymo|pripažinimo netekusi\w+ galios)\b[^;„“]{0,200}?\bįstatym\w+ \(Žin\.")
# rules approved by a resolution (KET): "Taisyklių 66 punkte", "šių Taisyklių 3.21 papunktyje"
RE_RULES = re.compile(rf"\b(?:šių )?Taisyklių (\d+{_SUP}?(?:\.\d+{_SUP}?)*) (?:punkt|papunkt)\w*")


def resolve(token: str, labels) -> str | None:
    """'52' -> '52'; a flattened '211' -> '21-1' only if exactly one reading is an article of the act; a superscript
    the text shows ('21-1', '21¹', '21(1)') -> exactly that article, if the act has it. A dotted number is read like
    any other: CK's '2.101' is 2.101 or 2.10¹ (the CK approval law cites 2.10¹ so, e-tar 2026-12-17)."""
    token = explicit(token)
    if "-" in token:
        return token if token in labels else None
    hits = {c.label() for c in candidates(split_roman(token)) if c.label() in labels}
    return hits.pop() if len(hits) == 1 else None



def sup(words: str, href: str) -> str:
    """The link's words escaped; a superscript the open data printed flat ("5651 straipsnio" for 565¹) shown raised,
    when the link resolved it ("…/565-1/"): the same characters, the official text's form (D-002 unchanged)."""
    m = re.search(r"/(\d+)-(\d+)/(?:#|$)", href)
    w = str(escape(words))
    if not m:
        return w
    a, b = m.groups()
    return re.sub(rf"(?<![\d.]){a}{b}(?=\s+straipsn)", f"{a}<sup>{b}</sup>", w, count=1)

_UP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def raised(words: str, hrefs: list[str]) -> str:
    """The same for plain text (a quoted sentence, D-093): "42 straipsnio" is "4² straipsnio" when its link says 4-2."""
    for h in hrefs:
        if m := re.search(r"/(\d+)-(\d+)/(?:#|$)", h):
            a, b = m.groups()
            words = re.sub(rf"(?<![\d.]){a}{b}(?=\s+straipsn)", a + b.translate(_UP), words)
    return words


class Others:
    """References to other acts in scope: "Lietuvos Respublikos darbo kodekso 52 straipsnio" → DK 52, and without
    "Lietuvos Respublikos" when the name starts with a capital ("Energetikos įstatymo 23 straipsnio", the usual form in
    rules after the first mention; D-036): a capital never starts a name inside another ("atominės energetikos
    įstatymo" is not EĮ). Longest names first; article pages only (their part anchors depend on that act's build)."""

    def __init__(self, acts: list[dict]):
        # acts: {"genitive", "url" (the act's base URL), "seg", "labels"[, "eu_names"]}
        self.labels = {a["url"]: a["labels"] for a in acts}
        # EU acts (D-037) by their numbered names in any case ("Reglamento (ES) 2016/679", "… Tarybos reglamento (ES)
        # 2016/679"): a number names one act, so no other act's name can hide inside it
        self.by_eu = {n.lower(): a for a in acts for n in a.get("eu_names") or []}
        eu = sorted(self.by_eu, key=len, reverse=True)
        self.re_eu = re.compile(r"\b(?i:(" + "|".join(re.escape(n) for n in eu) + r"))(?: \([^()]{2,80}\))?"
                                r" (\d+[a-z]{0,2}) straipsn(?:is|io|į|iu|yje)\b") if eu else None
        acts = [a for a in acts if not a.get("eu_names")]
        self.by_gen = {a["genitive"].lower(): a for a in acts if a.get("genitive") and a.get("seg") == "str"}
        names = sorted(self.by_gen, key=len, reverse=True)
        full = "|".join(re.escape(n) for n in names)
        bare = "|".join(re.escape(n[:1].upper() + n[1:]) for n in names)
        self.re = re.compile(r"(?:\b(?i:Lietuvos Respublikos) (?i:(" + full + r"))|(?<![Rr]espublikos )\b(" + bare + r"))"
                             rf"(?: \(?Nr\. [^\s)]+\)?)? (\d+(?:\.\d+)?{_SUPX}?) straipsn(?:is|io|į|iu|yje)\b") if names else None

    def meant(self, head: str, kind: str) -> dict | None:
        """The act "šio reglamento" ("šio kodekso") means in an act of another kind: the one of that kind the sentence
        named last, by its number (a code by its full name). None when it isn't here, or another one of the kind stands
        in between without a number ("Audito reglamentas"): then no link, never a guess."""
        if kind == "kodeks":
            m = list(re.finditer(r"(?<!šio )\b(?i:kodeks)\w*", head))
            low = head[:m[-1].end()].lower() if m else ""
            hits = [g for g in self.by_gen if g.endswith("kodekso") and re.search(rf"(?:^|[\s(„]){re.escape(g)}$", low)]
            return self.by_gen[max(hits, key=len)] if hits else None
        if kind not in ("reglament", "direktyv", "sprendim"):
            return None
        named = [m for m in eu_refs.RE_EU.finditer(head) if m.group("type").lower().startswith(kind)]
        if not named or re.search(rf"(?<!šio )(?<!šiame )\b{kind}", head[named[-1].end():], re.I):
            return None
        word = {"reglament": "reglamento", "direktyv": "direktyvos", "sprendim": "sprendimo"}[kind]
        ident = " ".join(named[-1].group(0)[len(named[-1].group("type")):].split()).lower()
        return self.by_eu.get(f"{word} {ident}") or self.by_eu.get(f"{word} {ident.replace('nr. ', '')}")

    def find(self, text: str):
        if self.re_eu is not None:
            for m in self.re_eu.finditer(text):
                act = self.by_eu[m.group(1).lower()]
                reuse.saw("labels", act["url"])
                lab = resolve(m.group(2), act["labels"])
                if lab:
                    yield m.start(), m.end(), f"{act['url']}str/{lab}/"
        if self.re is None:
            return
        for m in self.re.finditer(text):
            act = self.by_gen.get((m.group(1) or m.group(2)).lower())
            if act:
                reuse.saw("labels", act["url"])
            lab = resolve(m.group(3), act["labels"]) if act else None
            if lab and not RE_OLD_LAW.match(text, m.end()):
                yield m.start(), m.end(), f"{act['url']}str/{lab}/"


reuse.READ["labels"] = lambda site, act, url: site.others.labels.get(url)


def _open(text: str) -> int:
    return text.count("„") - text.count("“") - text.count("”")


RE_REWRITES = re.compile(r"pakeičiam|keičiam|papildom|įterpiam|įrašom|pridedam|išdėstom", re.I)


def quoted_blocks(texts: list[str]) -> dict[str, int]:
    """The paragraphs of one article that hold wording an EU act gives another act, and how many quotations are open
    where each begins: such wording runs over many paragraphs, and "šio reglamento 4 straipsnio" there is that act's
    article. Only a quotation opened after words of amendment counts: the source has stray marks that never close."""
    out, depth, before = {}, 0, ""
    for t in texts:
        if depth > 0 or "„" in t and RE_REWRITES.search(before + " " + t):
            out[t] = depth
            depth = max(0, depth + _open(t))
        before = t
    return out


class Linker:
    """Links for one act. `anchors`: article label -> the anchors on its page ("d2", "d3-p1", "p3.2")."""

    def __init__(self, base: str, seg: str, anchors: dict[str, set[str]], points: bool = False, others: Others | None = None,
                 sink: list | None = None, eu: bool = False, name: str | None = None, quoted: dict[str, int] | None = None):
        self.base, self.seg, self.anchors, self.points, self.others = base, seg, anchors, points, others
        self.eu = eu  # an EU act: its own articles are named bare (RE_EU_SELF)
        self.name = name and name.lower()  # the act's own name, by which "šio reglamento" is told from "šio įstatymo"
        self.quoted = quoted or {}  # an EU act's paragraphs with wording it gives another act (quoted_blocks)
        self.made = 0
        self.sink = sink  # (from URL, to URL) of every link to another article, for the agents' `related` (D-036)

    def kind(self, m: re.Match) -> str | None:
        """The kind of act "šio …" names when this act is not of that kind (then it means another act), else None."""
        k = (r := RE_KIND.match(m.group(0))) and r.group(1).lower()
        return k if k and self.name and k not in self.name else None

    def _quoted(self, text: str, m: re.Match) -> bool:
        """Inside the wording an EU act gives another act: "šio reglamento 4 straipsnio" is that act's article."""
        head = text[:m.start()]
        return self.eu and text in self.quoted and self.quoted[text] + _open(head) > 0

    def _elsewhere(self, text: str, m: re.Match, kind: str, numbers: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
        act = self.others.meant(text[:m.start()], kind) if self.others is not None else None
        return [(s, e, f"{act['url']}{act['seg']}/{lab}/") for s, e, n in numbers if (lab := resolve(n, act["labels"]))] if act else []

    def label(self, token: str, part: str | None = None, point: str | None = None) -> str | None:
        """The article `token` names; a flattened superscript ("42": 42 or 4²) both of whose readings are articles is
        settled by the part and point it names, when exactly one reading has that point (PVMĮ: 43 references to
        "42 straipsnio 1 dalies 5 punkte" were left unlinked, 2026-12-16)."""
        lab = resolve(token, self.anchors)
        token = explicit(token)
        if lab or not (part and point) or "-" in token:
            return lab
        part, point = explicit(part), explicit(point)
        hits = {c.label() for c in candidates(split_roman(token))
                if f"d{part}-p{point}" in self.anchors.get(c.label(), set())}
        return hits.pop() if len(hits) == 1 else None

    def _part(self, label: str, part: str | None, point: str | None) -> str:
        if not part:
            return ""
        part, point = explicit(part), point and explicit(point)
        have = self.anchors.get(label, set())
        for a in ([f"d{part}-p{point}"] if point else []) + [f"d{part}"]:
            if a in have:
                return "#" + a
        return ""

    def _part_list(self, label: str, m: re.Match, url: str) -> list[tuple[int, int, str]]:
        """Each part number of a list that has an anchor on `label`'s page (m.group(1) is the list)."""
        have = self.anchors.get(label, set())
        return [(m.start(1) + n.start(), m.start(1) + n.end(), f"{url}#d{explicit(n.group(0))}")
                for n in re.finditer(_PN, m.group(1)) if f"d{explicit(n.group(0))}" in have]

    def spans(self, text: str, here: str) -> list[tuple[int, int, str]]:
        """Every reference of `text` with a target: (start, end, address); they may overlap (html: the first wins)."""
        spans: list[tuple[int, int, str]] = []
        for m in RE_HERE.finditer(text):
            frag = self._part(here, m.group(1), m.group(2))
            if frag:
                spans.append((m.start(), m.end(), frag))
        for m in RE_HERE_LIST.finditer(text):
            spans += self._part_list(here, m, "")
        if not self.points:
            for m in RE_ACT_LIST.finditer(text):
                if self._quoted(text, m):
                    continue
                if k := self.kind(m):
                    spans += self._elsewhere(text, m, k, [(m.start(1) + n.start(), m.start(1) + n.end(), n.group(0)) for n in re.finditer(_NUM, m.group(1))])
                    continue
                for n in re.finditer(_NUM, m.group(1)):
                    lab = self.label(n.group(0))
                    if lab:
                        spans.append((m.start(1) + n.start(), m.start(1) + n.end(), f"{self.base}{self.seg}/{lab}/"))
            for m in RE_ACT.finditer(text):
                if self._quoted(text, m):
                    continue
                if k := self.kind(m):
                    spans += self._elsewhere(text, m, k, [(m.start(), m.end(), m.group(1))])
                    continue
                lab = self.label(m.group(1), m.group(2), m.group(3))
                if lab:
                    url = f"{self.base}{self.seg}/{lab}/"
                    spans.append((m.start(), m.end(), url + self._part(lab, m.group(2), m.group(3))))
                    if not m.group(2) and (pl := RE_PARTS_AFTER.match(text, m.end())):
                        spans += self._part_list(lab, pl, url)
        else:
            for m in RE_RULES.finditer(text):
                tok = explicit(m.group(1))
                top = self.label(tok.split(".")[0])
                if top:
                    # the anchor of a sub-point has the data's form: "42².6" is #p422.6
                    sub = next(("#" + x for x in ("p" + tok, "p" + tok.replace("-", "")) if x in self.anchors.get(top, set())), "") if "." in tok else ""
                    spans.append((m.start(), m.end(), f"{self.base}{self.seg}/{top}/{sub}"))
        if self.eu:
            for m in RE_EU_SELF.finditer(text):
                head = text[:m.start()]
                if head.count("„") > head.count("“"):
                    continue  # inside a quoted wording of another act it amends: that act's article
                before = [w for w in head.split() if not re.fullmatch(r"\d+\.|[a-z]{1,3}\)|\(\w{1,4}\)", w)][-1:] \
                    if not re.fullmatch(r"\s*(?:\d+\.|[a-z]{1,3}\)|\(\w{1,4}\))\s*", head) else []  # "4. 2 straipsnio": the part's number
                lab = m.group(1) if m.group(1) in self.anchors else None
                if lab and lab != here and not (before and OTHER_DOC.search(before[-1].rstrip(",;:"))):
                    spans.append((m.start(), m.end(), f"{self.base}{self.seg}/{lab}/" + self._part(lab, m.group(2), None)))
        if self.others is not None:
            spans += list(self.others.find(text))
        return spans

    def html(self, text: str, here: str, anchor: str | None = None, record: bool = False) -> Markup:
        """`record`: the page's own text (not an older wording shown below it): its links go to `sink`."""
        spans = self.spans(text, here)
        if not spans:
            return Markup(escape(text))
        out, pos = [], 0
        for s, e, href in sorted(spans):
            if s < pos:
                continue  # overlapping matches: the first wins
            out += [str(escape(text[pos:s])), f'<a class="xref" href="{escape(href)}">{sup(text[s:e], href)}</a>']
            pos = e
            self.made += 1
            if record and self.sink is not None and not href.startswith("#"):  # a part of the same article: not a reference
                # what the reference is for (exception, procedure, deadline …), from the words of its clause (citerole)
                self.sink.append((f"{self.base}{self.seg}/{here}/" + (f"#{anchor}" if anchor else ""), href,
                                  citerole.role(text, s, e)[0], raised(citerole.quote(text, s, e), [h for *_, h in spans])))
        out.append(str(escape(text[pos:])))
        return Markup("".join(out))
