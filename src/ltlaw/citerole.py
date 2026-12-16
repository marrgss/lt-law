"""What a citation is for (D-063, step 2): the role of each in-text link, read from the words around it.

A provision that cites another does so for a reason: the exception is there, the procedure is set there, the penalty, the
definition, the list of persons or cases, the requirements, the deadline, the legal basis. The pages' links (class
"xref", made by xref.Linker) carry no such type; an AI that follows `related` can't tell which links matter for its
question. This reads each link's clause (from the previous ";" or sentence end to the next) and assigns one role by
cue words, in priority order. It is a heuristic: every edge it makes is `proposed`, and the method names the cue.

Roles (from the citing provision's side: "P cites D for its …"):
  exception     P's rule does not apply in D's cases ("išskyrus … nurodytus atvejus", "netaikoma")
  definition    a word is used as D defines it ("sąvoka … apibrėžta")
  sanction      liability or a penalty for breaching P is in D, or P punishes breaching D ("atsako", "bauda")
  applies       D's rules apply here too ("taikomos … nuostatos", "mutatis mutandis")
  procedure     how to do it is set in D ("nustatyta tvarka", "tvarka ir sąlygomis", "nustatytais būdais")
  deadline      the time limit is in D ("terminas", "terminais")
  requirements  the requirements or conditions to meet are in D ("reikalavimus", "sąlygas", "kriterijus")
  cases         the cases or circumstances are listed in D ("numatytais atvejais")
  scope         the persons, things or documents meant are those named in D ("nurodytiems asmenims")
  basis         P acts on D as its basis ("vadovaujantis", "remiantis", "pagal")
  mention       none of the above
"""
import re
from html import unescape

ROLES = ["exception", "definition", "sanction", "applies", "procedure", "deadline", "requirements", "cases", "scope",
         "basis", "mention"]

# a part, an unnumbered paragraph, a point, a sub-point ("a) …", 5,241 EU and 342 LT pages; missed until 2026-12-11)
PART = re.compile(r'<p class="(?:part|para|point|sub)"[^>]*>(.*?)</p>', re.S)
LINK = re.compile(r'<a class="xref" href="([^"]+)">(.*?)</a>', re.S)
TAG = re.compile(r"<[^>]+>")
# a clause ends at ";" or ":" or at a sentence end (". " before a capital); "str." / "p." abbreviations and "1." numbers don't
END = re.compile(r";|:|(?<![0-9])(?<!\bstr)(?<!\bp)(?<!\bd)\.\s+(?=[A-ZĄČĘĖĮŠŲŪŽ])")
# the unlinked rest of a reference: "<a>šio straipsnio 2 dalies</a> 3, 4 ir 5 punktuose" (the reference ends after it)
TAIL = re.compile(r"(?:(?:\s*(?:\d+(?:\.\d+)*\d*[¹²³⁴⁵⁶⁷⁸⁹⁰]*|[a-zž](?:\)|–[a-zž])?|ir|ar|bei|arba|,|–|-|"
                  r"pirm\w*|antr\w*|treči\w*|ketvirt\w*|penkt\w*|šešt\w*)(?=[\s,–-]))*\s*"
                  r"(?:dal\w*|punkt\w*|papunkt\w*|straipsn\w*|pastraip\w*|pried\w*|skyri\w*|įtrauk\w*)\b)+", re.I)
JOIN = re.compile(r"^(?:\s*(?:,|ir|bei|arba|ar|–|-)\s*|\s+)$")  # between the links of one reference ("18 straipsnio 1, 2 ir 4")

W = r"[\wąčęėįšųūž]*"
CUES = [  # (role, window, pattern): window = ("before", n) / ("after", n): the n characters on that side of the reference
          # (in its clause); ("clause", None): anywhere in the clause; ("start", None): the whole text before it.
          # The cue nearest to the reference wins (a cue far away usually belongs to another reference); on a tie, the
          # earlier line here. Tuned on a hand-labelled sample (bin/onto_review.py, scope/ontology/reviews/roles.jsonl).
    ("exception", ("before", 90), re.compile(rf"išskyrus\b|išimt{W}|nepaisant\b|nukrypstant\s+nuo|nepažeidžiant|neatsižvelgiant\s+į|nedarant\s+poveikio", re.I)),
    ("exception", ("clause", None), re.compile(rf"\bnetaikom{W}|\bnetaiko\b|\bnetaikant\b", re.I)),
    ("definition", ("before", 60), re.compile(rf"apibrėžt{W}|sąvok{W}|suprantam{W}\s+taip|samprat{W}", re.I)),
    ("definition", ("after", 40), re.compile(rf"apibrėžt{W}|sąvok{W}|samprat{W}", re.I)),
    ("definition", ("start", None), re.compile(r"^\s*\d+(?:\.\d+)*[¹²³⁴⁵⁶⁷⁸⁹]*\.?\)?\s+[^–.;]{1,90}\s–\s*(?:kaip\s+apibrėžta\s*)?$")),
    ("sanction", ("before", 60), re.compile(rf"(?<!civilinės )(?<!civilinei )(?<!civilinę )(?<!civilinė )(?<!gamintojo )(?<!solidarią )(?<!solidarinę )(?<!solidarios )\batsakomyb{W}|\bbaud{W}|sankcij{W}|nuobaud{W}|baudžiam{W}|\batsako\b", re.I)),
    ("sanction", ("after", 50), re.compile(rf"(?<!civilinės )(?<!civilinei )(?<!civilinę )(?<!civilinė )(?<!gamintojo )(?<!solidarią )(?<!solidarinę )(?<!solidarios )\batsakomyb{W}|\bbaud{W}|sankcij{W}|nuobaud{W}|nusižengim{W}|pažeidim{W}", re.I)),
    ("applies", ("clause", None), re.compile(rf"mutatis\s+mutandis|atitinkamai\s+taikom{W}|taikom{W}\s+(?:\S+\s+){{0,14}}?nuostat{W}|nuostat{W}\s+(?:\S+\s+){{0,3}}?taikom{W}", re.I)),
    ("procedure", ("after", 90), re.compile(rf"\bnustatyt{W}\s+(?:\S+\s+){{0,2}}?(?:tvark(?!ym){W}|būd{W}|procedūr{W})|tvark{W}\s+ir\s+sąlyg{W}|\btvarka\b|procedūr{W}", re.I)),
    ("deadline", ("after", 50), re.compile(rf"\btermin{W}", re.I)),
    ("requirements", ("after", 60), re.compile(rf"reikalavim(?!u\b){W}|\bsąlyg{W}|kriterij{W}|pareig(?!ūn){W}", re.I)),
    ("requirements", ("before", 40), re.compile(rf"atitik{W}|laikantis|laikydam{W}", re.I)),
    ("cases", ("after", 60), re.compile(rf"\batvej{W}|aplinkyb{W}|pagrind(?!im){W}", re.I)),
    ("scope", ("after", 90), re.compile(rf"^\W{{0,3}}(?:\S+\s+){{0,3}}?(?:nurodyt|numatyt|minim|išvardyt|išvardint|apibūdint|nustatyt){W}", re.I)),
    ("scope", ("before", 25), re.compile(rf"(?:nurodyt|numatyt|išvardyt|nustatyt){W},?\s*(?:\S+\s*)?$|kaip\s+nurodyta\s*$", re.I)),
    ("basis", ("before", 35), re.compile(rf"vadovaujant{W}|vadovaudam{W}|vadovauja{W}|remiant{W}|remdam{W}|\bpagal\b|pagrindas\s+–", re.I)),
    ("basis", ("after", 30), re.compile(rf"^\W{{0,3}}(?:\S+\s+){{0,4}}?(?:tikslais|pagrindu)\b", re.I)),
    ("mention", ("before", 40), re.compile(rf"iš\s+dalies\s+pakeist{W}|pakeisti\b|perkeliam{W}", re.I)),
]

def text(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(TAG.sub("", html)))


def references(part_html: str):
    """The references in one part's HTML: (start, end, [urls]) in the part's plain text, consecutive links of one
    reference ("18 straipsnio 1, 2 ir 4 dalyse") grouped, and the plain text."""
    out, plain, pos = [], [], 0
    for m in LINK.finditer(part_html):
        between = text(part_html[pos:m.start()])
        plain.append(between)
        s = sum(map(len, plain))
        label = text(m.group(2))
        plain.append(label)
        e = s + len(label)
        if out and JOIN.match(between):
            out[-1] = (out[-1][0], e, out[-1][2] + [m.group(1)])
        else:
            out.append((s, e, [m.group(1)]))
        pos = m.end()
    plain.append(text(part_html[pos:]))
    return out, "".join(plain)


def role(plain: str, s: int, e: int) -> tuple[str, str]:
    """The role of the reference at plain[s:e] and the cue that decided it."""
    t = TAIL.match(plain, e)
    if t:
        e = t.end()
    starts = [m.end() for m in END.finditer(plain, 0, s)]
    c0 = starts[-1] if starts else 0
    m_end = END.search(plain, e)
    c1 = m_end.start() if m_end else len(plain)
    before, after = plain[c0:s], plain[e:c1]
    best = None
    for rank, (r, (where, n), rx) in enumerate(CUES):
        if where == "before":
            w = before[-n:]
            ms = list(rx.finditer(w))
            d = min((len(w) - m.end() for m in ms), default=None)
        elif where == "after":
            w = after[:n]
            ms = list(rx.finditer(w))
            d = min((m.start() for m in ms), default=None)
        elif where == "start":
            ms = list(rx.finditer(before))
            d = 0 if ms else None
        else:  # the whole clause: distance from the reference, on whichever side
            ms = list(rx.finditer(plain, c0, c1))
            d = min((s - m.end() if m.end() <= s else max(0, m.start() - e) for m in ms), default=None)
        if d is not None and where == "before" and r in ("basis", "requirements"):
            d += 30  # "vadovaujantis ⟦…⟧ nustatytais reikalavimais": the noun after says more than the verb before
        if d is not None and where == "before" and r == "sanction":
            d += 15  # "netraukiami atsakomybėn, kai yra ⟦…⟧ nustatytos sąlygos": the noun right after says what for
        if d is not None and r == "scope":
            d += 60  # "nurodytus/nustatytus" before a noun: the noun (reikalavimus, tvarka, atvejais …) says what for
        if d is not None and (best is None or (d, rank) < best[:2]):
            best = (d, rank, r, ms[0].group(0).lower())
    if best:
        return best[2], best[3]
    return "mention", ""


def scan_page(html: str, base: str = ""):
    """Each reference on an article/point page: (part id, [target urls], role, cue, snippet). Links within the page
    ("#d2") are made absolute with `base`, the page's own URL."""
    law = html.find('<div class="law">')
    if law < 0:
        return
    stop = min([i for i in (html.find('<div class="law ', law + 1), html.find("<details", law)) if i > 0] or [len(html)])
    last = ""  # a sub-point has no id of its own: it belongs to the part above it
    for pm in PART.finditer(html, law, stop):  # today's text only, not a future version or a diff below it
        m = re.search(r'id="([^"]+)"', html[pm.start():html.find(">", pm.start())])
        if m or not pm.group(0).startswith('<p class="sub"'):
            last = m.group(1) if m else ""
        pid = last
        refs, plain = references(pm.group(1))
        for s, e, urls in refs:
            r, cue = role(plain, s, e)
            urls = [base + u if u.startswith("#") else u for u in urls]
            t = TAIL.match(plain, e)
            e2 = t.end() if t else e
            yield pid, urls, r, cue, plain[max(0, s - 160): s] + "⟦" + plain[s:e2] + "⟧" + plain[e2: e2 + 160]
