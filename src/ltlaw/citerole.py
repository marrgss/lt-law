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
# a cue word within 4 words after the reference, with no comma between ("⟦…⟧ nustatyta tvarka", not "⟦…⟧ nurodytus
# dokumentus, kurių saugojimo terminas"): the word right after the reference says what it is for (hand check 2026-12-17,
# private/research/ROLE-CHECK.md); the distance is where the cue word (the pattern's group) starts
NEAR = r"^\W{0,3}(?:[^\s,;]+\s+){0,4}?"
# liability, not "responsibility" (atsakomybė also means a duty: "atsakomybė už disbalansą", "tenka atsakomybė už tai, kad")
NOTCIVIL = r"(?<!civilinės )(?<!civilinei )(?<!civilinę )(?<!civilinė )(?<!gamintojo )(?<!solidarią )(?<!solidarinę )(?<!solidarios )"
LIABLE = (rf"(?:administracin|baudžiam|drausmin|materialin|turtin){W}\s+atsakomyb{W}|{NOTCIVIL}atsakomyb{W}\s+(?:pagal\b|už\s+"
          rf"(?:\S+\s+){{0,3}}?(?:pažeidim|nusižengim|nusikal|veik))|atsakomybėn|atsakomybę\s+(?:lengvinanč|sunkinanč){W}|"
          rf"\batsako\s+(?:už\s+(?:\S+\s+){{0,2}}?(?:žal|pažeidim|nusižengim)|pagal\s+(?:\S+\s+){{0,2}}?(?:įstatym|kodeks|teisės\s+akt))")
OF = r"(?:\s+(?:šio|šių|to|tos|jo|jų)\s+\S+)?"  # "pagal šio įstatymo ⟦17 straipsnį⟧"
ACT = r"(?:tik|šio|šių|to|tos|jo|jų|atitinkamai|Lietuvos|Respublikos|[^\s,;]*(?:įstatymo|kodekso|reglamento|direktyvos|taisyklių|aprašo|Įstatymo|Kodekso))"
CUES = [  # (role, window, pattern). Windows:
          #   ("before", n): the n characters before the reference (in its clause), searched in the whole text so that a
          #     lookbehind sees the words before the window; ("after", n): the n characters after it;
          #   ("clause", None): anywhere in the clause; ("start", None): the whole text before it;
          #   ("span", None): a match that encloses the reference ("taikomos ⟦…⟧ nuostatos");
          #   ("around", None): the clause with the reference written "⟦R⟧" (80 characters before, 60 after).
          # The cue nearest to the reference wins (a cue far away usually belongs to another reference); on a tie, the
          # earlier line here. Tuned on hand-labelled samples (bin/onto_review.py, scope/ontology/reviews/roles.jsonl;
          # private/research/role-check-2026-12-17.jsonl).
    # "Nedarant poveikio ⟦…⟧", "Nepažeidžiant ⟦…⟧" (without prejudice to D): D prevails where they meet, so it is read
    # as an exception (the 12-17 checks judged these both ways: "applies" in the fresh one); "išimtas" = removed
    ("exception", ("before", 90), re.compile(rf"išskyrus\b|išimt(?:is|ies|į|imi|yje|ys|ims|imis|yse)\b|išimči{W}|nepaisant\b|nukrypstant\s+nuo|nepažeidžiant|neatsižvelgiant\s+į|nedarant\s+poveikio", re.I)),
    ("exception", ("clause", None), re.compile(rf"\bnetaikom{W}|\bnetaiko\b|\bnetaikant\b|\bnėra\s+taikom{W}", re.I)),
    ("definition", ("before", 60), re.compile(rf"(?<!gali )(?<!turi )(?<!išradimo )apibrėžt(?!{W}\s+vertim){W}(?:\s+[^\s,;]+){{0,4}}\s*$|kaip\s+(?:\S+\s+)?apibrėžt{W}|(?<![Šš]i )sąvok{W}|suprantam{W}\s+taip|samprat{W}", re.I)),
    ("definition", ("after", 40), re.compile(rf"(?<!išradimo )apibrėžt(?!{W}\s+vertim){W}|sąvok{W}|samprat{W}", re.I)),
    ("definition", ("start", None), re.compile(r"^\s*\d+(?:\.\d+)*[¹²³⁴⁵⁶⁷⁸⁹]*\.?\)?\s+[^–.;]{1,90}(?<!pagrindas)\s–\s*(?:kaip\s+apibrėžta\s*)?$")),
    ("sanction", ("before", 60), re.compile(rf"{LIABLE}|\bbaud{W}|sankcij{W}|nuobaud{W}|baudžiam{W}|\batsako\s+pagal{OF}\s*$", re.I)),
    # "⟦…⟧ numatyto baudos sumokėjimo termino": the fine's deadline is what D is cited for
    ("sanction", ("after", 50), re.compile(rf"{LIABLE}|\b(?:baud{W}|sankcij{W})\b(?!\s+(?:\S+\s+)?termin)|nuobaud{W}|nusižengim{W}|pažeidim{W}", re.I)),
    ("applies", ("span", None), re.compile(rf"(?:(?<!nėra )\btaikom{W}|\btaikant|\btaikytin{W}|mutatis\s+mutandis)\s+(?:\S+\s+){{0,14}}?nuostat{W}", re.I)),
    ("applies", ("around", None), re.compile(
        rf"mutatis\s+mutandis(?:\s+\S+){{0,8}}?\s+⟦R⟧|⟦R⟧(?:\s+[^\s,;]+){{0,4}}?\s+mutatis\s+mutandis|"
        rf"(?<!nėra )\b(?:taikom{W}|taikant|taikyti)(?:\s+{ACT})*\s+⟦R⟧\s*(?:nuostat|[,.;:]|$|ir\b|bei\b|arba\b)|"
        rf"⟦R⟧\W{{0,3}}(?:[^\s,;]+\s+){{0,3}}?nuostat{W}(?:\s+[^\s,;]+){{0,3}}?\s+(?:taip\s+pat\s+)?\btaikom", re.I)),
    ("procedure", ("after", 90), re.compile(rf"{NEAR}(tvark(?!y){W}|būd{W}|procedūr{W})|(tvark{W})\s+ir\s+sąlyg{W}", re.I)),
    ("procedure", ("before", 40), re.compile(rf"(?:procedūr{W}|tvark{W})\s+pagal{OF}\s*$|apskaičiuo{W}\s+pagal{OF}\s*$", re.I)),
    ("deadline", ("before", 50), re.compile(rf"termin{W},?\s+(?:nustatyt|numatyt|apskaičiuot){W}\s+pagal{OF}\s*$", re.I)),
    ("deadline", ("after", 50), re.compile(rf"{NEAR}(termin{W})\b(?!\s+[„\"])(?!\s+apibrėž)", re.I)),
    ("requirements", ("after", 60), re.compile(rf"{NEAR}(reikalavim(?!u\b){W}|sąlyg{W}|kriterij{W}|\S*pareig(?!ūn){W})", re.I)),
    ("requirements", ("before", 40), re.compile(rf"atitik{W}|laikantis|laikydam{W}|(?:būtin|reikalaujam){W}\s+pagal{OF}\s*$|tinkam{W}\s+finansuoti\s+pagal{OF}\s*$|laikym{W}\s+pagal{OF}\s*$", re.I)),
    ("cases", ("after", 60), re.compile(rf"{NEAR}(atvej{W}|aplinkyb{W}|pagrind(?:ą|o|ui|ai|ų|ams|ais|us|uose)\b)", re.I)),
    ("cases", ("before", 40), re.compile(rf"pagrind(?:as|ą|ai|us|ų)\s+pagal{OF}\s*$", re.I)),
    # "⟦…⟧ nustatytu pagrindu": a ground listed in D (not the legal basis of P)
    ("cases", ("after", 30), re.compile(rf"^\W{{0,3}}((?:nustatyt|nurodyt|numatyt){W})\s+pagrind(?:u|ais|ą|o|ai|ų|as|ui)\b", re.I)),
    ("definition", ("before", 40), re.compile(rf"laikom(?!asi){W}\s+\S+\s+pagal\s*$", re.I)),  # "laikomo pranešėju pagal ⟦…⟧"
    ("scope", ("after", 90), re.compile(rf"^\W{{0,3}}(?:\S+\s+){{0,3}}?(?:nurodyt|numatyt|minim|išvardyt|išvardint|apibūdint|nustatyt){W}", re.I)),
    ("scope", ("before", 25), re.compile(rf"(?:nurodyt|numatyt|išvardyt|nustatyt){W},?\s*(?:\S+\s*)?$|kaip\s+nurodyta\s*$", re.I)),
    ("basis", ("before", 35), re.compile(rf"vadovaujant{W}|vadovaudam{W}|vadovauja{W}|remiant{W}|remdam{W}|\bpagal\b|pagrindas\s+–", re.I)),
    ("basis", ("after", 30), re.compile(rf"^\W{{0,3}}(?:\S+\s+){{0,4}}?(pagrindu)\b", re.I)),  # not "tikslais" (a purpose, not a basis)
    ("mention", ("before", 40), re.compile(rf"iš\s+dalies\s+pakeist{W}|pakeisti\b|perkeliam{W}", re.I)),
]
PARTICIPLE = re.compile(r"^\W{0,3}(?:nurodyt|nustatyt|numatyt|išvardyt|išvardint)\w*\s", re.I)

def text(html: str) -> str:
    return re.sub(r"\s+", " ", unescape(TAG.sub("", html)))


# a sentence ends at ". " before a capital, but not after a number ("3. Su …") or an abbreviation or an initial
SENT = re.compile(r"(?<![0-9])(?<!\b\w)(?<!\bstr)(?<!\bNr)(?<!\bpvz)(?<!\bproc)\.\s+(?=[A-ZĄČĘĖĮŠŲŪŽ])")
LEAD = re.compile(r"^\s*\d+(?:\.\d+)*[¹²³⁴⁵⁶⁷⁸⁹⁰]*[.)]\s+")  # the part's or point's own number: the link says it
# words by which a sentence limits or forbids: such a sentence comes first in the list on the cited article's page
LIMITS = re.compile(r"\bišskyrus\b|\bišimt(?:is|ys|į|ies|imis)\b|\bnetaik|\bdraudžiam|\bnegali\b|\bnegalima\b|\bneleidžiam|\bneturi teisės\b", re.I)


def quote(plain: str, s: int, e: int, cap: int = 320) -> str:
    """The law's own sentence around the reference plain[s:e], word for word (D-093): why the link matters, without us
    saying it. A longer one is cut at words, the reference inside; "…" marks every cut."""
    starts = [m.end() for m in SENT.finditer(plain, 0, s)]
    a = starts[-1] if starts else 0
    if a == 0 and (m := LEAD.match(plain)) and m.end() <= s:
        a = m.end()
    m = SENT.search(plain, e)
    b = m.start() + 1 if m else len(plain)
    pre = post = ""
    if b - a > cap:
        a2 = max(a, s - max(0, cap - (e - s)) // 2)
        b2 = max(e, min(b, a2 + cap))
        a2 = max(a, min(a2, b2 - cap))
        if a2 > a and plain[a2 - 1] != " ":  # not in the middle of a word
            a2 = plain.find(" ", a2, s) + 1 or s
        if b2 < b and plain[b2] != " ":
            b2 = max(e, plain.rfind(" ", e, b2))
        pre, post, a, b = "… " if a2 > a else "", " …" if b2 < b else "", a2, b2
    return pre + re.sub(r"\s+", " ", plain[a:b]).strip() + post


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
    around = before[-80:] + "⟦R⟧" + after[:60]
    best = None
    for rank, (r, (where, n), rx) in enumerate(CUES):
        if where == "before":  # the whole text from the window's start: lookbehinds ("civilinės atsakomybės") see before it
            ms = list(rx.finditer(plain, max(c0, s - n), s))
            d = min((s - m.end() for m in ms), default=None)
        elif where == "after":  # where the cue word (the pattern's group, if any) starts
            ms = list(rx.finditer(after[:n]))
            d = min((min([m.start(g) for g in range(1, (m.lastindex or 0) + 1) if m.start(g) >= 0] or [m.start()])
                     for m in ms), default=None)
        elif where == "start":
            ms = list(rx.finditer(before))
            d = 0 if ms else None
        elif where == "span":
            ms = [m for m in rx.finditer(plain, c0, c1) if m.start() < s and m.end() > e]
            d = 0 if ms else None
        elif where == "around":
            ms = list(rx.finditer(around))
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
    if not best:
        return "mention", ""
    r, cue = best[2], best[3]
    if r == "basis" and cue == "pagal" and PARTICIPLE.match(after):
        return "scope", "pagal ⟦…⟧ nurodyt…"  # "pagal ⟦…⟧ nurodytus standartus": the noun after says what D is for
    if r == "exception" and re.search(r"išskyrus\b", before[-60:], re.I) and re.search(r"\bnetaikom", after, re.I):
        return "applies", "išskyrus … netaikomi"  # "reikalavimai, išskyrus ⟦…⟧, netaikomi": those do apply
    if cue.startswith("nepažeidžiant") and re.match(rf"\W{{0,3}}(?:\S+\s+){{0,8}}?(?:reikalavim|sąlyg)", after, re.I):
        return "requirements", "nepažeidžiant … reikalavimų"  # compliance with D, not "without prejudice to"
    if r in ("applies", "exception") and re.search(r"taik", cue) and not re.search(r"mutatis", before[-70:] + cue):
        # "subjektas, kuriam (ne)taikomas ⟦…⟧": D only says which ones are meant; "Jei/Kai (ne)taikomas ⟦…⟧", "Taikant
        # ⟦…⟧,": a condition, D isn't made to apply here (fresh check 12-17: 21 of 30 applies/exception errors)
        near = before[-70:]
        if re.search(rf"\bkuri{W}\s+(?:\S+\s+){{0,2}}?(?:(?:yra|nėra)\s+)?(?:ne)?taik{W}(?:\s+nuo)?\s*$", near, re.I) or \
           re.match(rf"\W{{0,3}}(?:ne)?taikom{W}\b", after, re.I) and re.search(rf"\bkuri{W}\s*(?:(?!pagal\b)\S+\s+){{0,2}}$", near, re.I):
            return "scope", "kuriam (ne)taikomas ⟦…⟧"
        if re.search(rf"(?:^|\b)(?:jei|jeigu|kai|kol|ketindam{W})\b[^,;]{{0,80}}?(?:ne)?taik{W}(?:\s+{ACT})*\s*$", near, re.I) or \
           re.match(rf"\W{{0,3}}(?:ne)?taikom{W}\b", after, re.I) and re.search(r"(?:^|\b)(?:jei|jeigu|kai)\s*$", near, re.I) or \
           re.fullmatch(r"\s*(?:\d+(?:\.\d+)*\.\s*)?taikant\s*", before, re.I):
            return "cases", "jei (ne)taikomas ⟦…⟧"
    return r, cue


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
