"""What a short provision's page lacks because it stands right beside it (D-107): the neighbours' words, and what an
abbreviation given elsewhere in the act stands for. Exact words only; silent when more than one reading exists."""
from __future__ import annotations

import re

SHORT = 400  # a page's own text up to this many characters gets its neighbours whole, each up to the same length
REACH = 1  # neighbours each way: in all five pages of the study that lacked a neighbour's words, it stood right beside
SHOWN = 85  # a neighbour this short stands whole in the list of neighbours already
MOST = 6  # abbreviations on one page
KNOWN = {"ES", "PVM", "JAV", "LR", "EB"}  # everyone reads these

_SMALL = {"ir", "ar", "arba", "bei", "su", "prie", "dėl", "į", "iš", "už", "po", "nuo", "–", "-"}
_GIVEN = re.compile(r"\(toliau\s*(?:vadinama\s*)?[–-]\s*„?([^\s()„“;,]{2,12})“?\)")


def neighbours(own: str, around: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """(label, whole text) of the provisions beside a short one, those too long to stand in a list and short enough to print."""
    if not own or len(own) > SHORT:
        return []
    return [(k, t) for k, t in around if SHOWN < len(t) <= SHORT]


def _spelled(before: str, short: str) -> str | None:
    """The words right before "(toliau – SVSB)" whose first letters are the abbreviation; None if they aren't."""
    words = re.findall(r"[^\s,;:()„“]+", before)[-14:]
    tail = re.split(r"[,;:()„“]", before)[-1]  # an abbreviation's words stand together
    for n in range(2, len(words) + 1):
        w = words[-n:]
        if "".join(x[0] for x in w if x.lower() not in _SMALL).upper() == short.upper() and w[0].lower() not in _SMALL:
            s = " ".join(w)
            return s if s in tail else None
    return None


def abbreviations(texts: dict[str, str]) -> dict[str, tuple[str, str]]:
    """Abbreviation -> (the provision that gives it, its words), from each provision's text in force. One given twice
    with other words is left out."""
    out: dict[str, tuple[str, str]] = {}
    bad = set()
    for k, t in texts.items():
        for m in _GIVEN.finditer(t):
            x = m[1].strip(" .")
            if sum(c.isupper() for c in x) < 2 or x in KNOWN:
                continue
            s = _spelled(t[max(0, m.start() - 300):m.start()].strip(), x)
            if s is None or (x in out and out[x][1].lower()[:-3] != s.lower()[:-3]):
                bad.add(x)
            else:
                out.setdefault(x, (k, s))
    return {x: v for x, v in out.items() if x not in bad}


def used(own: str, label: str, given: dict[str, tuple[str, str]]) -> list[tuple[str, str, str]]:
    """(abbreviation, provision, words) for those this text uses without giving them itself."""
    hits = []
    for x, (k, s) in given.items():
        if k != label and s.lower() not in own.lower() and (m := re.search(rf"(?<!\w){re.escape(x)}(?!\w)", own)):
            hits.append((m.start(), x, k, s))
    return [h[1:] for h in sorted(hits)][:MOST]
