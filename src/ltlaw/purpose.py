"""What an act is about, in its own words (D-106).

Most acts say it in their first provision: "Aprašas nustato …", "Šio įstatymo tikslas – …". The act's front page quotes
it, and search engines get it as the page's description instead of a sentence that is the same for every act. Nothing
is worded here: the quote is the law's text, cut only at a sentence's end or, when that is too far, at a word with "…".
"""
from __future__ import annotations

import re

LIMIT = 350  # characters of the quote on the page

# the verb that says what the act does; within the first provision's opening block
_DOES = re.compile(
    r"\b(nustato|nustatom[aio]s?|nustatyti|nustatytos|nustatyta|reglamentuoja|reglamentuojam[aio]s?|reguliuoja|reguliuojam[aio]s?|"
    r"apibrėžia|apibrėžiam[aio]s?|įgyvendina|įgyvendinam[aio]s?|įsteigiam[aio]s?|išdėstom[aio]s?|siekiama|taikom[aio]s?|skirt[aio]s?)\b")
_AIM = re.compile(r"\b(?:tiksl(?:as|ai)|paskirtis|uždavin(?:ys|iai))\b", re.I)
_TERM = re.compile(r"^[^.–]{3,80}\s–\s")  # "Paraiška – …": a definition, not the act's aim
_END = re.compile(r"(?<=[^\s.]{3}[.;])\s+(?=[A-ZĄČĘĖĮŠŲŪŽ(]|\d+\.\s)")  # a sentence's end; "2 d. " and "Nr. " are not one


def opening(texts: list[str]) -> str:
    """The first block; when it ends in a colon, its list too."""
    out = ""
    for t in texts:
        t = re.sub(r"\s+", " ", t or "").strip()
        if not t:
            continue
        out = f"{out} {t}".strip()
        if not out.endswith(":") and not (len(out) < LIMIT and out.count(":") and t[-1:] in ";,"):
            break
        if len(out) > LIMIT:
            break
    return out


def says(texts: list[str]) -> str | None:
    """The first provision's words on what the act does, or None when it doesn't say."""
    t = opening(texts)
    if len(t) < 40:
        return None
    does, aim = _DOES.search(t[:900]), _AIM.search(t[:300])
    if not does and not aim:
        return None
    if not aim and not re.match(r"Ši\w* ", t) and _TERM.match(re.sub(r"\([^()]*\)", "", t)):  # "(toliau – Aprašas)" is no definition
        return None
    out = ""
    for s in _END.split(t):
        if out and len(out) + 1 + len(s) > LIMIT:
            break
        out = f"{out} {s}".strip()
    m = does if does and not (aim and aim.start() < does.start()) else None
    if len(out) > LIMIT:
        if m and m.end() > LIMIT - 60:  # cut there, the quote would not say it
            return None
        out = out[:LIMIT].rsplit(" ", 1)[0].rstrip(" ,;–(") + "…"
    elif m and m.start() >= len(out):
        return None
    return out


def snippet(quote: str, room: int) -> str:
    """The same words for a search result: from the verb on when the subject is the act's own name ("… aprašas (toliau –
    Aprašas) nustato …"), at most `room` characters."""
    m = _DOES.search(quote)
    s = quote
    if m and m.group(1) in ("nustato", "reglamentuoja", "reguliuoja", "apibrėžia") and (m.start() > 30 or re.match(r"Š(?:is|io|ie|iuo)\b", quote)):
        s = quote[m.start():]
        s = s[:1].upper() + s[1:]
    return s if len(s) <= room else s[:room].rsplit(" ", 1)[0].rstrip(" ,;–(…") + "…"
