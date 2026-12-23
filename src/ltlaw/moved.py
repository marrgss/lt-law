"""Where a provision goes in a coming whole new wording of its act (D-099): "gone from 2027-01-01 (repealed or renumbered)"
leaves the reader to compare two texts. The new wording is already here, so the words are compared:
- one provision of it, clearly nearer than any other, has mostly the same words: it is named ("nearly the same", or "the
  nearest"), whatever its number;
- none has even a small part of them, nor has any annex, and none has a title on the same subject (a rule rewritten in other
  words: LGĮ 11 "Diskriminaciniai skelbimai", new 12 "Draudimas diskriminuoti skelbimuose"): the page says that we found none;
- anything between: nothing is said.
On 2026-12-23, of 138 provisions of 20 acts, 23 got a name, 23 "none found" (these 46 all read) and 92 nothing. A fact about
words; whether the rule itself continues, the reader decides."""
from __future__ import annotations

import re
from collections import Counter
from difflib import SequenceMatcher

SAME, NEAR, LEAD = 0.9, 0.6, 0.2  # likeness of the word sequences; how much nearer than the second
NONE_LIKE, NONE_SHARE = 0.3, 0.45  # no provision: neither this like, nor holding this share of the words
TITLE = 0.4  # this share of the title's words in a new title: the same subject
SHORT = 8  # words: too few to say that there is none
_WORD = re.compile(r"[a-ząčęėįšųūž]+|\d+")
_LEAD = re.compile(r"^\s*\d+(?:[.-]\d+)*[¹²³⁴⁵⁶⁷⁸⁹⁰]*[.)]\s*")


def words(blocks: list[str]) -> list[str]:
    """A provision's words without its blocks' own numbers, which change with the renumbering."""
    return _WORD.findall(" ".join(_LEAD.sub("", b) for b in blocks).lower())


def _stems(title: str) -> set[str]:
    return {w[:6] for w in _WORD.findall(title.lower()) if len(w) > 3 and w[:6] not in ("įstaty", "nuosta")}


class NewWording:
    """`units`: label -> the texts of the blocks of each article or point of the new wording; `annexes`: annex blocks;
    `titles`: its articles' titles."""

    def __init__(self, units: dict[str, list[str]], annexes: list[str] = (), titles: list[str] = ()):
        self.titles = [_stems(t) for t in titles if t]
        self.units = {k: (w, Counter(w)) for k, v in units.items() if (w := words(v))}
        self.annexes = [Counter(words([t])) for t in annexes]

    def find(self, blocks: list[str], title: str = "") -> dict | None:
        """{"label", "same": nearly the same text} | {"label": None}: none found | None: can't say."""
        mine = words(blocks)
        if not mine or not self.units:
            return None
        bag = Counter(mine)
        common = {k: sum((bag & b).values()) for k, (_, b) in self.units.items()}
        near = sorted(self.units, key=lambda k: -common[k] / (len(mine) + len(self.units[k][0])))[:4]
        scored = sorted(((SequenceMatcher(None, mine, self.units[k][0], autojunk=False).ratio(), k) for k in near), reverse=True)
        best, label = scored[0]
        if best >= NEAR and (len(scored) == 1 or best - scored[1][0] >= LEAD):
            return {"label": label, "same": best >= SAME}
        share = max([*common.values(), *(sum((bag & b).values()) for b in self.annexes)]) / len(mine)
        subject = _stems(title or "")
        if any(len(subject & t) >= TITLE * len(subject) for t in self.titles if subject):
            return None
        if best < NONE_LIKE and share < NONE_SHARE and len(mine) >= SHORT:
            return {"label": None}
        return None
