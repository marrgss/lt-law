"""Numbers in references as the official text has them (D-104): "išskyrus 421 ir 42² punktuose" is "42¹ ir 42²".

The open data print most raised digits flat. A page shows the number raised when the text has exactly one reading: the act
(or the article) has no 421 and only one of 42¹, 4²¹ exists in it. The characters stay the same (D-002); where two readings
exist, or the words may name another document's point, the text stays as the data have it.

Raised so: articles, where a link resolves them (xref); parts and points of an article ("šio straipsnio 21 dalyje",
"šio kodekso 52 straipsnio 21 dalies 11 punkte"); points of rules ("Aprašo 291 punkte", "nurodyta 1861 punkte") and their
sub-points ("422.6 papunktyje" = 42².6), and a sub-point's own number ("291.1." under 29¹).
"""
from __future__ import annotations

import re

from .numbers import SUPERSCRIPT, candidates
from .xref import RE_ACT, resolve

_UP = str.maketrans("0123456789", SUPERSCRIPT)
_N = rf"[0-9]+[{SUPERSCRIPT}]*"
_ND = rf"{_N}(?:\.{_N})*"
_AND = r"(?:, | ir | ar | arba | bei | iki | ir \(ar\) | ir \(arba\) | ?[–-] ?)"
_L, _LD = rf"({_N}(?:{_AND}{_N})*)", rf"({_ND}(?:{_AND}{_ND})*)"
_PARTS = rf"(?:{_L} dal\w+(?: {_L} punkt\w*)?|{_L} punkt\w*)"
RE_OWN_PARTS = re.compile(rf"\b[šŠ]io straipsnio {_PARTS}")
RE_OWN_ITEMS = re.compile(rf"\b[šŠ]ios(?: straipsnio)? dalies {_L} punkt\w*")
RE_MORE = re.compile(rf"(?:, | ir | ar | arba | bei | ir \(ar\) ){_PARTS}")
RE_PARTS = re.compile(rf" {_PARTS}")
RE_POINTS = re.compile(rf"(?<![\w.,/–-]){_LD} ((?:punkt|papunk)\w*)")
RE_GENITIVE = re.compile(r"(?:o|ų|os|ės|ies|aus)$")
# the word right before a point's number when that point is another document's, or an annex's
_NOUN = r"(?:apraš|taisykl|reglament|nuostat|metodik|tvark|instrukcij|reikalavim|sąlyg|rekomendacij|program|norm|standart|gair|sutart|statut|konvencij)"
RE_OTHER = re.compile(r"(?i)(?:straipsn|dal(?:ies|yje|į|is)|pried|įstatym|kodeks|įsakym|nutarim|sprendim|direktyv|lentel|form)\w*$")
RE_DOC = re.compile(rf"(?i){_NOUN}\w*$")
RE_LAST_REF = re.compile(r"(\w+)[^\w]+" + _LD + r"[^;:]{0,3} ?(?:punkt|papunk|dal|straipsn)\w*[^;:.]*$")


def up(label: str) -> str:
    """"42-1" -> "42¹"."""
    return re.sub(r"-(\d+)", lambda m: m.group(1).translate(_UP), label)


def one_reading(token: str, have) -> str | None:
    """The raised form of a flat number when it is the only one that exists: no "21", and one of 2¹ … does. A number
    inside the run (16 of 1–20, no longer in the text) may be a removed one: not raised."""
    if len(token) < 2 or not re.fullmatch(r"[0-9]+", token) or token in have:
        return None
    if int(token) <= max((int(re.match(r"\d+", x)[0]) for x in have), default=0):
        return None
    hits = {c.label() for c in candidates(token) if c.label() in have}
    return up(hits.pop()) if len(hits) == 1 else None


def quoted(text: str, at: int) -> bool:
    """Inside „…“: another act's words, or the new wording of one."""
    return text.count("„", 0, at) > text.count("“", 0, at)


class Raiser:
    """For one act. `link`: its xref.Linker (with `anchors`); `heads`: the genitives by which rules name themselves
    ("aprašo"), `own`: their names before a number (pointed.own_names); `subs`: every sub-point's number, canonical."""

    def __init__(self, link, heads: tuple[str, ...] = (), own: re.Pattern | None = None, subs: set[str] = frozenset()):
        self.link, self.heads = link, heads
        self.own = own and re.compile(own.pattern[:own.pattern.index(r" (\d+")] + "$")
        self.flat: dict[str, set[str]] = {}  # "422.6" -> {"42-2.6"}
        self.plain = {s for s in subs if "-" not in s}
        for s in subs - self.plain:
            self.flat.setdefault(s.replace("-", ""), set()).add(s)
        self.top: dict[str, int] = {}  # "2." -> the highest n of 2.n, "" -> the highest point
        for s in [*subs, *link.anchors]:
            run = ""
            for x in s.split("."):
                self.top[run] = max(self.top.get(run, 0), int(x.partition("-")[0]))
                run += x + "."

    # -- laws ------------------------------------------------------------------------------------------------------
    def _parts(self, m: re.Match, anchors: set[str], out: list) -> None:
        """The numbers of one _PARTS match, by the anchors of the article they are in ("d2-1", "d2-1-p3", "p4-1")."""
        dal, items, bare = m.group(1), m.group(2), m.group(3)
        parts = {a[1:] for a in anchors if re.fullmatch(r"d\d+(?:-\d+)?", a)}
        if dal:
            self._list(m, 1, parts, out)
            if items:  # the last part named: "3 dalies 11 punkte"
                last = re.findall(_N, dal)[-1]
                part = resolve(last, parts)
                self._list(m, 2, {a.split("-p", 1)[1] for a in anchors if part and a.startswith(f"d{part}-p")}, out)
        elif bare and not parts:
            self._list(m, 3, {a[1:] for a in anchors if re.fullmatch(r"p\d+(?:-\d+)?", a)}, out)

    @staticmethod
    def _list(m: re.Match, g: int, have: set[str], out: list, shift: int = 0) -> None:
        for n in re.finditer(_N, m.group(g)):
            if r := one_reading(n.group(0), have):
                out.append((m.start(g) + n.start(), m.start(g) + n.end(), r))

    def _law(self, text: str, here: str, anchors: set[str], part: str | None, out: list) -> None:
        def chain(m: re.Match, a: set[str]) -> None:
            while m:
                self._parts(m, a, out)
                m = RE_MORE.match(text, m.end())
        for m in RE_OWN_PARTS.finditer(text):
            chain(m, anchors)
        if part:
            for m in RE_OWN_ITEMS.finditer(text):
                self._list(m, 1, {a.split("-p", 1)[1] for a in anchors if a.startswith(f"d{part}-p")}, out)
        for m in RE_ACT.finditer(text):
            if self.link.kind(m):
                continue  # "šio reglamento 5 straipsnio 21 dalyje" in a law: another act's parts
            lab = self.link.label(m.group(1), m.group(2), m.group(3))
            end = re.compile(r"straipsn\w+").search(text, m.end(1)).end()
            if lab and (p := RE_PARTS.match(text, end)):
                chain(p, anchors if lab == here else self.link.anchors.get(lab, set()))

    # -- rules made of points --------------------------------------------------------------------------------------
    def _mine(self, text: str, at: int) -> bool:
        """Whether a point named at `at` is this document's, by the words before it."""
        before = text[:at].rstrip(" (")
        if self.own and self.own.search(before) or re.fullmatch(rf"[\d.{SUPERSCRIPT}]*\)?", before):
            return True
        if re.search(r"[“”»\d)\]/],?$", before):  # after a document's quoted title or its number: maybe its point
            return False
        words = re.findall(r"[^\s(„“,;:]+", before[-120:])
        w, prev = words[-1], words[-2] if len(words) > 1 else ""
        if RE_OTHER.search(w):
            return False
        if RE_DOC.search(w):
            if w.lower() not in self.heads:
                return False
            if w[0].isupper():  # "Aprašo"; not "Konkursų aprašo", "Statybos Reglamento"
                return prev == "Tvarkos" or not prev[:1].isupper() or bool(re.search(rf"(?:^|[.“)¹²³⁴⁵⁶⁷⁸⁹⁰]\s*){re.escape(prev)}\s+{re.escape(w)}$", before))
            return prev == "Tvarkos" or not (prev[:1].isupper() or RE_GENITIVE.search(prev))  # "audito metodikos" may be another's
        # no name right before it: a list goes on ("Aprašo 11.1 papunktyje ir 111 punkte"), or its own
        m = RE_LAST_REF.search(re.split(r"[;:]\s|(?<=[^\d.]{3})\.\s", before)[-1])
        return not (m and (RE_OTHER.search(m.group(1)) or RE_DOC.search(m.group(1)) and m.group(1).lower() not in self.heads))

    def _sub(self, token: str) -> str | None:
        """The same for a sub-point's number: "422.6", "3.21"."""
        if token in self.plain or len(hit := self.flat.get(token, set())) != 1:
            return None
        lab, run = next(iter(hit)), ""
        for flat, x in zip(token.split("."), lab.split(".")):
            if flat != x and int(flat) <= self.top.get(run, 0):
                return None
            run += x + "."
        return up(lab)

    def _points(self, text: str, out: list) -> None:
        for m in RE_POINTS.finditer(text):
            if m.group(2) in ("punktų", "punktai", "punktus") and re.fullmatch(_ND, m.group(1)):
                continue  # "surinko 51 punktų": a score, not a point's number
            found = []
            for n in re.finditer(_ND, m.group(1)):
                t = n.group(0)
                r = one_reading(t, self.link.anchors) if "." not in t else self._sub(t)
                if r:
                    found.append((m.start(1) + n.start(), m.start(1) + n.end(), r))
            if found and self._mine(text, m.start(1)):
                out += found

    # -- both ------------------------------------------------------------------------------------------------------
    def text(self, text: str, here: str, anchors: set[str], anchor: str = "") -> str:
        """`text` of a block of article `here` (its version's `anchors`; the block's own `anchor`) with those numbers raised."""
        out: list[tuple[int, int, str]] = []
        for s, e, href in self.link.spans(text, here):
            if m := re.search(r"/(\d+(?:\.\d+)?)-(\d+)/(?:#|$)", href):
                a, b = m.groups()
                w = re.search(rf"(?<![\d.]){re.escape(a)}{b}(?=\s+straipsn|$)", text[s:e])
                if w:
                    out.append((s + w.start(), s + w.end(), a + b.translate(_UP)))
        if self.link.points:
            self._points(text, out)
        else:
            m = re.match(r"d(\d+(?:-\d+)?)(?:-|$)", anchor or "")
            self._law(text, here, anchors, m.group(1) if m else None, out)
        for s, e, r in sorted(set(out), reverse=True):
            if not quoted(text, s):
                text = text[:s] + r + text[e:]
        return text


def canonical(article: str, num: str) -> str:
    """A sub-point's number with its point's raised digit: "291.1" under 29-1 is "29-1.1"."""
    head, _, rest = num.partition(".")
    return f"{article}.{rest}" if "-" in article and head == article.replace("-", "") else num
