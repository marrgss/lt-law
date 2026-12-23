"""The coming text of an article or a point, printed once below today's (D-105).

Whole when it is short (WHOLE_CHARS) or most of it changes (WHOLE_SHARE); otherwise only the paragraphs that change, as
the others say the same words as today's text above, and the page says so. Either way a changed paragraph is the new
one, its new words marked and those that go in their place: "per <del>[buvo: 5]</del> <ins>10</ins> darbo dienų", readable
without the tags too. A paragraph written anew is printed plain (the old one stands above). One that goes is named,
and quoted (its start, when it is long)."""
from __future__ import annotations

import difflib
import html
import re
from collections import Counter

from .numbers import SUPERSCRIPT

WHOLE_CHARS, WHOLE_SHARE = 1000, 2 / 3
ANEW = 0.5  # fewer words kept than this: the paragraph is new, not changed
QUOTED = 300  # a paragraph that goes: quoted whole up to here
_UP = str.maketrans("0123456789", SUPERSCRIPT)


def words_changed(old: str, new: str) -> str | None:
    """HTML of `new` with its changes marked; None when too little of `old` is left for that to be readable."""
    a, b = old.split(), new.split()
    ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    if 2 * sum(i2 - i1 for op, i1, i2, *_ in ops if op == "equal") < ANEW * (len(a) + len(b)):
        return None
    runs: list[list[int]] = []  # changed runs; one or two words kept between two of them go with them
    for op, i1, i2, j1, j2 in ops:
        if op != "equal":
            if runs and i1 - runs[-1][1] <= 2:
                runs[-1][1], runs[-1][3] = i2, j2
            else:
                runs.append([i1, i2, j1, j2])
    out, at = [], 0
    for i1, i2, j1, j2 in runs:
        out.append(html.escape(" ".join(b[at:j1])))
        if i2 > i1:
            out.append(f"<del>[buvo: {html.escape(' '.join(a[i1:i2]))}]</del>")
        if j2 > j1:
            out.append(f"<ins>{html.escape(' '.join(b[j1:j2]))}</ins>")
        at = j2
    return " ".join(x for x in [*out, html.escape(" ".join(b[at:]))] if x)


def _pairs(old: list[str], new: list[str]) -> list[tuple[int | None, int | None]]:
    """The paragraphs of a changed run beside each other, in order: those that share most words, half at least."""
    A, B = [Counter(x.split()) for x in old], [Counter(x.split()) for x in new]
    like = lambda i, j: 2 * sum((A[i] & B[j]).values()) / max(1, sum(A[i].values()) + sum(B[j].values()))  # noqa: E731
    n, m = len(old), len(new)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    score = [[s if (s := like(i, j)) >= ANEW else 0.0 for j in range(m)] for i in range(n)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            best[i][j] = max(best[i + 1][j], best[i][j + 1], best[i + 1][j + 1] + score[i][j] if score[i][j] else 0.0)
    out, i, j = [], 0, 0
    while i < n or j < m:
        if i < n and j < m and score[i][j] and best[i][j] == best[i + 1][j + 1] + score[i][j]:
            out.append((i, j)); i += 1; j += 1  # noqa: E702
        elif i < n and (j == m or best[i][j] == best[i + 1][j]):
            out.append((i, None)); i += 1  # noqa: E702
        else:
            out.append((None, j)); j += 1  # noqa: E702
    return out


def _own(b) -> str:
    """What makes two paragraphs the same place: the anchor; a rule's point itself has none."""
    return b.anchor or ("own" if b.kind == "part" else "")


def place(blocks: list, i: int) -> str:
    """Where a paragraph of a law's article stands: "1 dalies 3 punktas", "2 dalyje" (a paragraph within it); "" when its
    own number says it (a part, a rule's sub-point)."""
    up = lambda x: re.sub(r"-(\d+)", lambda m: m[1].translate(_UP), x)  # noqa: E731
    k = next((k for k in range(i, -1, -1) if blocks[k].anchor), None)
    m = k is not None and re.fullmatch(r"d(\d+(?:-\d+)?)(?:-p(\d+(?:-\d+)?))?(?:-r\d+)?", blocks[k].anchor)
    if not m or k == i and not m[2]:
        return ""
    return (f"{up(m[1])} dalies {up(m[2])} " + ("punktas" if k == i else "punkte")) if m[2] else f"{up(m[1])} dalyje"


def coming(today: list, future: list, text) -> dict:
    """{"whole": bool, "marks": words shown that go, "n": changed places, "paras": [{"kind", "place", "what", "anchor", "html"}]}; `what`: "" (the same),
    "keičiasi", "naujas tekstas", "nebelieka"; `anchor`: its place in today's text. `text`: a block as the site prints it."""
    old, new = [text(b) for b in today], [text(b) for b in future]
    rows = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == "equal":
            rows += [("", None, j) for j in range(j1, j2)]
            continue
        run = _pairs(old[i1:i2], new[j1:j2])
        for k, (i, j) in enumerate(run):  # "6. Neteko galios" in the place of a part 6: the part changes
            if j is None and (own := _own(today[i1 + i])):
                m = next((m for m, (x, y) in enumerate(run) if x is None and y is not None and _own(future[j1 + y]) == own), None)
                if m is not None:
                    run[k], run[m] = (None, None), (i, run[m][1])
        for i, j in run:
            if i is None and j is None:
                continue
            rows.append(("nebelieka" if j is None else "naujas tekstas" if i is None else "keičiasi",
                         None if i is None else i1 + i, None if j is None else j1 + j))
    size = sum(map(len, new))
    changed = sum(len(new[j]) for what, _, j in rows if what and j is not None)
    whole = size <= WHOLE_CHARS or changed >= WHOLE_SHARE * size
    paras = []
    for what, i, j in rows:
        if not what and not whole:
            continue
        b = today[i] if j is None else future[j]
        if j is None:
            t = old[i] if len(old[i]) <= QUOTED else " ".join(old[i][:QUOTED].split()[:-1]) + " […]"
            shown = f"<del>{html.escape(t)}</del>"
        else:
            marked = words_changed(old[i], new[j]) if i is not None else None
            shown = marked or (f"<ins>{html.escape(new[j])}</ins>" if what else html.escape(new[j]))
        paras.append({"kind": b.kind, "what": what, "html": shown, "anchor": today[i].anchor if i is not None else "",
                      "place": "" if not what or whole and j is not None else place(today, i) if j is None else place(future, j)})
    return {"whole": whole, "marks": any("[buvo: " in x["html"] for x in paras), "n": sum(1 for x in rows if x[0]), "paras": paras}
