"""Render parsed acts to static HTML + JSON (no JavaScript).

Layout (all directory indexes, so URLs have no .html):
  /                              list of acts
  /ta/<tar_kodas>/               act: table of contents (or list of books for CK)
  /ta/<tar_kodas>/knyga/<n>/[dalis/<n>/]  contents split by book/part when an act is long
  /ta/<tar_kodas>/str/<label>/   one article: 52, 21-1, 6.228-1
  /ta/<tar_kodas>/priedas/<n>/   one annex
  /ta/<tar_kodas>/data.json      the whole act with statuses and provenance
  /_redirects                    aliases /dk/52 -> canonical (Cloudflare Pages format)
  /sitemap.xml, /robots.txt
Pages carry <meta name="robots" content="noindex"> unless indexable=True (P3 launch switch).
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import pathlib
import re
from dataclasses import dataclass, replace as with_changes
from types import SimpleNamespace
from urllib.parse import quote

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import escape

import difflib
import html as htmlmod

from . import coming, eu
from .currency import ActStatus, Laws, _article_repealed, _pretty, apply_register_state, assess
from .today import _suvestine_valid_on, _with_header, find_today, find_today_only, mark_new
from .validate import dropped_lines
from .xref import Linker, Others, quoted_blocks, raised
from . import eurlex, moved, nearby, newwording, pointed, purpose, starts, transposition
from . import api, applies, caselaw, definitions, explain, feeds, fulltext, questions, seimas, signposts, thirdparty, unpublished, valuetest
from .parse import Act, Article, Block, Note, parse
from .points import RE_UNDOTTED
from . import picked
from .raising import Raiser, canonical, up
from . import currency, reuse, source

ETAR_ACT = "https://www.e-tar.lt/portal/lt/legalAct/{}/asr"
ETAR_DOC = "https://www.e-tar.lt/portal/lt/legalAct/{}"
STATE_LABEL = {"current": "Galioja šiandien", "pending": "Įsigalios {}", "outdated": "Gali būti pasenęs", "unknown": "Neaišku, ar galioja",
               "repealed": "Neteko galios {}"}
STATES = ("current", "pending", "outdated", "unknown", "repealed")
ANNEX_LABEL = "Priedas: ar galioja šiandien, netikrinama"
ANNEX_NOTE = ("an annex of the consolidation in `text` (the stored one, or the one valid today when the stored one is past or "
              "future, source Suvestine): whether it is in force today and has today's wording is not checked; check "
              "e-tar.lt / EUR-Lex")
# a formula is an image on e-tar and absent from the open data: all that is left of it is its number alone on a line
# ("(6.6a)"; 2026-11-04: 496 such lines in 30 acts, VERT's price methodology among them, B73)
EQUATION_ONLY = re.compile(r"\(\s*\d+(?:\.\d+)*[a-z]?\s*\)")
FORMULA_MARK = "[formulė šaltinio tekste pateikta paveikslėliu – žr. e-tar.lt]"
FORMULAS_NOTICE = ("Šio teisės akto formulės oficialiame tekste pateiktos paveikslėliais, o atviruose duomenyse jų nėra: "
                   "čia matyti tik jų numeriai. Skaičiavimams naudokite tekstą e-tar.lt.")
FLATTENED_NOTE = "A table in the official text, given one cell per line in the open data: check the figures there."
STALE_DAYS = 2   # pages say so when the data were last checked longer ago than this
REGISTER_LAG_DAYS = 2  # article pages warn when more working days than this have no publication in the open data yet
# (TAR publishes on working days; the open data takes 1 day (60%) or 2 (30%), A19. 2026-10-31: the newest was 10-26,
# 4 working days missing, 5 calendar days: the old calendar threshold of 5 said nothing, and SŽNSĮ XV-1230 was among them)
HOLIDAYS = {"01-01", "02-16", "03-11", "05-01", "06-24", "07-06", "08-15", "11-01", "11-02", "12-24", "12-25", "12-26"}


def annex_keys(nums: list[str]) -> list[str]:
    """The annexes' addresses ("priedas/<key>/", "priedas-<key>"): each number's first annex has its own number; then the ones
    without a number (CPK has two) and a number's repeats (the annexes of a form that is annex 3 itself, EPLSAFPT) get their
    place in the list, or the next number no annex has. (Until 2027-01-01 a repeat could take the number of a later annex: 80
    annexes of 13 acts stood under another's number, RPKPĮ's annex 4 at priedas/5/.)"""
    keys, used = [""] * len(nums), set()
    for i, n in enumerate(nums):
        if n and n not in used:
            keys[i] = n
            used.add(n)
    for i, n in enumerate(nums):
        if not keys[i]:
            k = i + 1 if n or "1" in used else 1
            while str(k) in used:
                k += 1
            keys[i] = str(k)
            used.add(str(k))
    return keys


def annex_label(x) -> str:
    """How an annex is named in lists, the API and the MCP answers: "6¹ priedas", "V priedas"; an appendix "1 priedėlis"
    (REACH XVII), or with its annex where the letters repeat (_appendix_nums: "I-A" -> "I priedo A priedėlis",
    2021/2139); the MCP server reads all of these back (worker-mcp articleLabel)."""
    num = re.sub(r"-(\d+)", lambda m: m.group(1).translate(SUP), x.num or "")
    if "priedėlis" in (x.header or "").lower():
        m = re.fullmatch(r"([IVXLC]+|\d+)-([A-Z])", x.num or "")
        return f"{m[1]} priedo {m[2]} priedėlis" if m else f"{num + ' ' if num else ''}priedėlis"
    return f"{num + ' ' if num else ''}priedas"


def annex_heading(x) -> str:
    """The page's heading: the header as printed ("I PRIEDAS", "1 priedėlis"); an appendix whose letter repeats in
    another annex says whose it is ("I priedo A priedėlis"), so its page title is not the same as II's."""
    if "priedėlis" in (x.header or "").lower() and re.fullmatch(r"([IVXLC]+|\d+)-([A-Z])", x.num or ""):
        return annex_label(x)
    return x.header or annex_label(x)


ANNEX_SPLIT_CHARS = 40_000  # an annex longer than this, with chapters, gets a page per chapter too (2026-12-15)
_ACH_ALONE = re.compile(r"^([IVXLC]+|\d+)\.?\s+(?:skyrius|SKYRIUS)\.?$")  # "XV skyrius" (its title on the next line)
_ACH_INLINE = re.compile(r"^([IVXLC]+|\d+)\.?\s+(?:skyrius|SKYRIUS)\.?\s+(\S.{1,250})$")  # "XX SKYRIUS NEATSINAUJINANČIOS …"
_ACH_ROMAN = re.compile(r"^([IVXLC]+)\.\s+(\S.{2,250})$")  # "II. VANDUO", in capitals


def annex_chapters(blocks: list[Block]) -> list[tuple[int, str, str]]:
    """A long annex's chapters: (index of the chapter's first block, its number, its title). The STR 2.01.02 energy
    method (annex 2, 300k characters, a page read often) has 30: a reader that
    keeps a page's start saw chapters I–III only. Chapters must come in turn from I (or 1), one may be missing
    (repealed), else a table's "II. …" row would start one; fewer than three: none."""
    from .numbers import from_roman
    out, want = [], 1
    for i, b in enumerate(blocks):
        t = b.text.strip()
        if m := _ACH_INLINE.match(t):
            num, title = m.group(1), m.group(2)
        elif m := _ACH_ALONE.match(t):
            nxt = blocks[i + 1].text.strip() if i + 1 < len(blocks) else ""
            num, title = m.group(1), (nxt if len(nxt) <= 250 and not re.match(r"^\d+(\.\d+)*\.\s", nxt) else "")
        elif (m := _ACH_ROMAN.match(t)) and _upperish(m.group(2)):
            num, title = m.group(1), m.group(2)
        else:
            continue
        try:
            n = int(num) if num.isdigit() else from_roman(num)
        except (KeyError, ValueError):
            continue
        if n in (want, want + 1):
            out.append((i, num, title))
            want = n + 1
    return out if len(out) >= 3 else []


def _upperish(t: str) -> bool:
    letters = [c for c in t if c.isalpha()]
    return len(letters) >= 3 and sum(c.isupper() for c in letters) / len(letters) >= 0.8


def _easter(y: int) -> dt.date:
    a, b, c = y % 19, y // 100, y % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l_) // 433
    month, day = divmod(h + l_ - 7 * m + 90, 25)
    return dt.date(y, month, (h + l_ - 7 * m + 33 * month + 19) % 32)


def working_days_between(after: str, before: str) -> int:
    """Lithuanian working days strictly between two ISO days (Labour Code art. 123 holidays, Easter Monday)."""
    d, end, n = dt.date.fromisoformat(after) + dt.timedelta(days=1), dt.date.fromisoformat(before), 0
    while d < end:
        n += d.weekday() < 5 and d.strftime("%m-%d") not in HOLIDAYS and d != _easter(d.year) + dt.timedelta(days=1)
        d += dt.timedelta(days=1)
    return n
DATA_LICENSE = "https://creativecommons.org/licenses/by/4.0/deed.lt"
# IndexNow (bin/indexnow.py): public by design, served as /<key>.txt for the search engines to check
SKILL_PATH = "/skills/lithuanian-law-research/SKILL.md"
INDEXNOW_KEY = "f180eb8eacb25a690b2eef66a5f653fe"
# The official MCP registry checks this public key to accept "lt.atviri-teises-aktai/*" entries from us (bin/mcp_registry.py;
# the private key stays on the maintainer's PC, ~/.config/lt-law/mcp-registry-ed25519.pem)
MCP_REGISTRY_PUBKEY = "ahGaP+7P6sD21TpRevLjXEgnqgTdyUG9uAY3ZBgM8+o="
CONTACT = "kontaktai@atviri-teises-aktai.lt"  # Cloudflare Email Routing → the maintainer


def ld_json(obj: dict) -> str:
    """JSON for a <script> element: '<' escaped so text can never close the element."""
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")


def _day_before(d: str) -> str:
    return (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat()

env = Environment(loader=FileSystemLoader(pathlib.Path(__file__).parent / "templates"),
                  autoescape=select_autoescape(["html"]), trim_blocks=True, lstrip_blocks=True)


SAID = "2:"  # a hash made by said_hash
RE_MAIN = re.compile(r"<main\b.*?</main>", re.S)
# the two notices that the register's data are late: they come and go on every page (until 2026-12-30 the second made every act's
# contents page "changed" on the day it appeared)
RE_LAG_BOX = re.compile(r'<div class="box box-unknown"><strong>Atviruose duomenyse naujausi.*?</div>|<div class="box box-stale".*?</div>', re.S)


def said_hash(tpl: str, html: str, ctx: dict, moving: list[str]) -> str:
    """What a page says, as a hash: its day in the sitemap, and what IndexNow announces, change only with it. Until
    2026-12-23 it was the whole HTML, so each release that touched the design told search engines that all 164,000 pages
    had changed."""
    return hashed(article_said(ctx) if tpl == "article.html" else page_said(html, moving))


def hashed(said: str) -> str:
    return SAID + hashlib.sha1(said.encode()).hexdigest()[:16]


def article_said(ctx: dict) -> str:
    """What a provision's page says: the law's words, its status and what is coming; not the lines around them."""
    def words(blocks) -> list:
        return [[b["text"], b.get("cells")] if isinstance(b, dict) else [b.text, b.cells or None] for b in blocks or []]
    st, f, fc, x = ctx.get("status"), ctx.get("future"), ctx.get("future_change"), ctx.get("explanation")
    return json.dumps([ctx["art"]["title"], words(ctx.get("blocks")), ctx.get("shown_state"), st and [st.state, st.applies_from, st.part_pending, st.note],
                       f and [f.get("applies_from"), bool(f.get("repealed")), bool(f.get("other_article")), f.get("title"), words(f.get("blocks")),
                              [str(c["html"]) for c in f.get("changes") or []]],
                       fc and list(fc[:2]), ctx.get("expires"), ctx.get("gone_from"), ctx.get("repeal_on"), x and x["sentences"]]
                      + ([[[n["adopted"], n["title"]] for n in ctx["adopted_news"]]] if ctx.get("adopted_news") else []),
                      ensure_ascii=False, default=str)


def page_said(html: str, moving: list[str]) -> str:
    """What any other page says: the words of its main part, without the tags and the days that move every night."""
    m = RE_MAIN.search(html)
    said = re.sub(r"<[^>]+>", " ", RE_LAG_BOX.sub("", m[0] if m else html))
    for x in moving:
        said = said.replace(x, "")
    return " ".join(said.split())


def act_key_of(sa: dict) -> str:
    """An act's key in the API (`act` in definitions, search results): its slug, or its abbreviation; the same string as
    its alias (acts.json `key`, the URL, api/v1/refs/<key>.json), long names cut the same way (2026-12-10: 27 acts with
    names over 220 bytes had their whole name here and the cut one in acts.json, so 155 definitions joined no act)."""
    return api_key(fit_alias(sa.get("slug") or (slug("-".join(sa["name"].split())) if sa.get("no_abbr") else slug(sa["abbr"]))))


def api_key(alias: str) -> str:
    """acts.json `key` (api.py): the alias's last segment; an EU number in a name ("… (ES) 2021/887 …") puts a slash in it"""
    return alias.rstrip("/").rsplit("/", 1)[-1]


def slug(s: str) -> str:
    return s.lower().translate(str.maketrans("ąčęėįšųūž", "aceeisuuz"))


# the unit of an act: an article of a law, a point of rules approved by a Government resolution (KET). Both
# nouns are masculine, so "šis …", "šio …", "šiame …" agree either way
UNITS = {"straipsnis": {"seg": "str", "nom": "straipsnis", "gen": "straipsnio", "acc": "straipsnį", "loc": "straipsnyje",
                        "short": "str.", "plural": "straipsniai", "ins_pl": "straipsniais", "gen_pl": "straipsnių",
                        "amender": "įstatymas", "part": "dalis"},
         "punktas": {"seg": "p", "nom": "punktas", "gen": "punkto", "acc": "punktą", "loc": "punkte",
                     "short": "p.", "plural": "punktai", "ins_pl": "punktais", "gen_pl": "punktų",
                     "amender": "nutarimas", "part": "papunktis"}}


def page_title_for(info, scope_act: dict, u: dict, pretty: str, a: "Article") -> str:
    """An article's or point's <title>. A point has no heading: its first words say what it is about, where the title
    used to repeat the rule set's long name ("…aprašo 10 punktas | …aprašas"; most pages assistants read are such points,
    found through Bing, 2026-12-16). The act's name follows only when the cite is an abbreviation ("KET 134 punktas")."""
    if a.title:
        return f"{info.cite} {unit_name(u, pretty, a.title)} | {info.name}"
    first = list_title(a)
    first = first if len(first) <= 90 else first[:88].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    head = f"{info.cite} {pretty} {u['nom']}" + (f": {first}" if first else "")
    return head if scope_act.get("no_abbr") else f"{head} | {info.name}"


def unit_name(u: dict, pretty: str, title: str) -> str:
    """'52 straipsnis. Nuotolinis darbas'; a point has no title: '52 punktas'."""
    return f"{pretty} {u['nom']}" + (f". {title}" if title else "")


NEIGHBOURS = 2  # articles listed beside an article, each way
MAX_TOC = 300


def contents_pages(articles: list, depth: int = 0) -> list[tuple[list, list]]:
    """An act's contents pages, (headings, articles): one for small acts; otherwise split by book, then by part, so
    that no contents page lists more than MAX_TOC articles (page size < 100 KB)."""
    if len(articles) <= MAX_TOC:
        return [([], articles)]
    keys: list = []
    for a in articles:
        h = a.path[depth] if len(a.path) > depth and a.path[depth].kind in ("knyga", "dalis", "antraštinė dalis", "skyrius") else None
        if not keys or keys[-1][0] is not h:
            keys.append((h, []))
        keys[-1][1].append(a)
    if len(keys) == 1 or any(h is None for h, _ in keys):
        return [([], articles)]  # no usable split level
    return [([h, *sub_path], sub) for h, arts_h in keys for sub_path, sub in contents_pages(arts_h, depth + 1)]


def toc_path(base_path: str, headings: list) -> str:
    return base_path + "".join(f"{slug(h.kind).replace(' ', '-')}/{h.num}/" for h in headings)


def contents_order(articles: list):
    """Each article with the headings that begin just before it on its contents page: (article, [(depth, heading, id)])."""
    n, prev = 0, []
    for a in articles:
        new = []
        for depth, h in enumerate(a.path):
            if depth >= len(prev) or prev[depth] is not h:
                n += 1
                new.append((depth, h, f"h{n}"))
        prev = a.path
        n += 1
        yield a, new


def heading_ids(articles: list):
    """(article, the id its lowest heading has on its contents page, None without a heading)."""
    hid = None
    for a, new in contents_order(articles):
        hid = new[-1][2] if new else hid
        yield a, hid if a.path else None


# a resolution's or order's key: '875/2025-12-03', 'D1-188/2026-10-19', '1-348/D1-1014/3-742/2024-11-29' (a joint
# order); the whole number before the date ("D1-Nr. 188" was shown for D1-188 until 2026-11-24)
RE_KEY = re.compile(r"(?<![\w/-])(?!\d{4}-\d{2}-\d{2}/)((?:[A-ZĄČĘĖĮŠŲŪŽ0-9]+-)*\d+(?:/(?:[A-ZĄČĘĖĮŠŲŪŽ0-9]+-)*\d+)*)"
                    r"/(\d{4}-\d{2}-\d{2})\b")


def nr_text(s: str) -> str:
    """Resolution and order keys in text for people: '875/2025-12-03' -> 'Nr. 875 (2025-12-03)', 'D1-188/2026-10-19'
    -> 'Nr. D1-188 (2026-10-19)'."""
    return RE_KEY.sub(r"Nr. \1 (\2)", s or "")


env.filters["nrs"] = nr_text
LAW_DOCS: dict[str, str] = reuse.Watched("law_doc")  # amending act number or key -> dokumento_id (filled by Site), for links on pages
ADOPTED: dict[str, dict] = reuse.Watched("vote")  # law number -> the Seimas vote that adopted it (seimas.adopted_votes, filled by Site)


def law_links(text: str):
    """A reason for readers with each amending act linked to e-tar: 'XV-659' and '875/2025-12-03' (shown as
    'Nr. 875 (2025-12-03)'). Escaped first; only our own links are added."""
    from markupsafe import Markup, escape
    def link(nr: str, shown: str) -> str:
        doc = LAW_DOCS.get(nr)
        return f'<a href="{escape(ETAR_DOC.format(doc))}">{shown}</a>' if doc else shown
    t = str(escape(text or ""))
    t = RE_KEY.sub(lambda m: link(m.group(0), f"Nr. {m.group(1)} ({m.group(2)})"), t)
    t = re.sub(r"(?<![\w-])([IVXL]+-\d+)\b", lambda m: link(m.group(1), m.group(1)), t)
    return Markup(t)


env.filters["lawlinks"] = law_links


def vote_text(v: dict | None):
    """'; Seime už 90, prieš 0, susilaikė 1' after an amending law's date in the notes, linked to the lrs.lt record."""
    from markupsafe import Markup, escape
    if not v:
        return ""
    t = f"už {v['for']}, prieš {v['against']}, susilaikė {v['abstain']}"
    if v.get("record"):
        t = f'<a href="{escape(v["record"])}" title="Seimo balsavimas dėl įstatymo priėmimo {escape(v["at"])}">{t}</a>'
    return Markup(f"; Seime {t}")


env.filters["vote"] = vote_text
env.filters["ucfirst"] = lambda t: (t[:1].upper() + t[1:]) if t else t  # keeps "XV-659" (capitalize would not)


env.filters["when"] = transposition.when
env.globals["box"] = {"stale": "", "lag": "", "end": ""}  # what stands around a warning that comes and goes with the night (ltlaw.reuse.BOX)
env.filters["deadline_words"] = transposition.deadline_words
env.filters["for_lt"] = lambda deadlines: transposition.deadlines_for_lt({"deadlines": deadlines})
env.filters["short_title"] = lambda t: _short_title(t)
env.globals["eu_shown"] = transposition.SHOWN
env.globals["eu_undated"] = transposition.UNDATED
env.globals["eu_annexed"] = transposition.ANNEXED


def _short_title(title: str) -> str:
    """A reported act's title as a list item: without "Lietuvos Respublikos", at most about 110 characters."""
    t = re.sub(r"\bLietuvos Respublikos (?=\w)", "", title or "", flags=re.I)
    return _clip(t[:1].upper() + t[1:], 110)


def law_key(ref, meta: dict) -> str:
    """A note's amending act as the metadata is keyed: a law by its number, a resolution or an order with its date."""
    return ref.nr if ref.nr in meta else f"{ref.nr}/{ref.adopted}"


def acts_count(n: int, prefix: str = "") -> str:
    """Lithuanian agreement after a number: 1 ES teisės aktą, 2 ES teisės aktus, 11 ES teisės aktų."""
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {prefix}teisės aktą"
    if 2 <= n % 10 <= 9 and not 12 <= n % 100 <= 19:
        return f"{n} {prefix}teisės aktus"
    return f"{n} {prefix}teisės aktų"


env.filters["acts_count"] = acts_count


def law_title(name: str, register_title: str) -> str:
    """"Lietuvos Respublikos darbo kodeksas", but "Lietuvos Respublikos Lietuvos banko įstatymas", "… Seimo statutas":
    the register's own title says whether the name begins with a capital there (49 laws, B127)."""
    m = re.search(r"Lietuvos Respublikos (\w+)", " ".join((register_title or "").split()))
    proper = name == "Konstitucija" or bool(m) and m.group(1) == name.split()[0]
    return "Lietuvos Respublikos " + (name if proper else name[:1].lower() + name[1:])


def capitals_of(genitive: str, name: str) -> str:
    """The genitive (kept in small letters, it is matched in titles) with its first letter and the name's inner capitals:
    "Lietuvos kariuomenės Rūdninkų karinio poligono įstatymo" (B127). The words before the head noun are the same in both."""
    own, out = name.split(), genitive.split()
    out = [o if o.lower() == g.lower() and i else g for i, (g, o) in enumerate(zip(out, own))] + out[len(own):]
    g = " ".join(out)
    return g[:1].upper() + g[1:]


# a document's own word in the nominative; "taisyklės", "sąlygos", "formos" are not here: they are genitives too
DOC_NOUN = {"patvirtintas": "aprašas sąrašas planas reglamentas statutas standartas klasifikatorius rinkinys modelis",
            "patvirtinti": "reikalavimai nuostatai kriterijai įkainiai dydžiai normatyvai aprašai sąrašai rodikliai principai",
            "patvirtinta": "metodika tvarka programa instrukcija koncepcija strategija"}
DOC_NOUN = {w: form for form, ws in DOC_NOUN.items() for w in ws.split()}


def approved_by(name: str) -> str:
    """"patvirtintas / patvirtinta / patvirtinti / patvirtintos", agreeing with the document's head noun: "aprašas,
    patvirtintas …", "metodika, patvirtinta …", "reikalavimai, patvirtinti …", "taisyklės, patvirtintos …"."""
    # the head noun: the last word in the nominative, quoted titles and designations aside ("Statybos techninis
    # reglamentas STR 1.07.03:2017 „…“" -> "reglamentas"; "Duomenų tvarkymo operacijų, kurioms …, sąrašas" -> "sąrašas";
    # "… asmens duomenų tvarkymo sutartyse" -> "sąlygos" before it)
    words = [x.lower() for x in re.sub(r"„[^“]*“?", " ", name).replace(",", " ").split() if re.fullmatch(r"[^\W\d]+", x) and not x.isupper()]
    w = next((x for x in reversed(words) if x.endswith(("as", "is", "us", "ai", "a", "ė", "os", "ės"))), "")
    nouns = [x for x in words if x in DOC_NOUN]
    if len(nouns) > 1 and re.search(rf"\b{nouns[-2]}\b.* ir ", name, re.I):
        return "patvirtinti"  # two documents: "… sąrašas ir … aprašas" (PAILGA)
    if nouns and w not in DOC_NOUN and words.index(nouns[-1]) < 6 and not re.search(r"(?:taisyklės|sąlygos|rekomendacijos|gairės)$", name):
        return DOC_NOUN[nouns[-1]]  # "Kvalifikaciniai reikalavimai … bibliotekos … vadovams" (B127)
    if w.endswith(("as", "is", "us")):
        return "patvirtintas"
    if w.endswith("ai"):
        return "patvirtinti"
    if w.endswith(("a", "ė")):
        return "patvirtinta"
    return "patvirtintos"  # "taisyklės", "sąlygos", "nuostatos"


def lt_count(n: int, one: str, few: str, many: str) -> str:
    """A number with its noun in the nominative: 1 teisės aktas, 7 teisės aktai, 11 (or 20) teisės aktų."""
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {one}"
    return f"{n} {few}" if 2 <= n % 10 <= 9 and not 12 <= n % 100 <= 19 else f"{n} {many}"


env.filters["lt_count"] = lt_count
SCOPE_DIR = pathlib.Path(__file__).resolve().parents[2] / "scope"
env.globals["contact"] = CONTACT
# where people can support the site, if they want to (D-086): empty = nothing about it is shown anywhere
SUPPORT_URL = (yaml.safe_load((SCOPE_DIR / "support.yaml").read_text()) or {}).get("url") or ""
if SUPPORT_URL and not SUPPORT_URL.startswith("https://"):
    raise ValueError("scope/support.yaml: url must start with https://")
env.globals["support_url"] = SUPPORT_URL
# the stylesheet: one file for every page, its name carries a hash of its content so it can be cached "immutable"
SITE_CSS = (pathlib.Path(__file__).parent / "templates" / "site.css").read_text()
# one stable file, its version in the query: a page cached from before a deploy still finds a stylesheet (a hashed
# file name would be gone after the deploy and leave such a page unstyled); the browser caches each version's URL
CSS_VERSION = hashlib.sha1(SITE_CSS.encode()).hexdigest()[:10]
env.globals["css_file"] = f"site.css?v={CSS_VERSION}"
CODE_URL = "https://github.com/marrgss/lt-law"  # the public code repository (D-055)
env.globals["code_url"] = CODE_URL


AREAS = pathlib.Path(__file__).resolve().parents[2] / "scope" / "areas.yaml"
STATIC_REDIRECTS = 2000  # the host's limit on a `_redirects` file's static rules
BARE_ALIASES = 1890  # lines for "/dk": with ACT_RULES under the count from which the nightly warns (split_site.REDIRECT_LIMIT - 100)


def _area_groups(acts: list[dict]) -> list[dict]:
    """The home page list by area (scope/areas.yaml), each in the file's order; acts not listed go under "Kiti"."""
    import yaml
    areas = yaml.safe_load(AREAS.read_text())["areas"] if AREAS.exists() else []
    by = {a["abbr"]: a for a in acts}
    out, used = [], set()
    for g in areas:
        mine = [by[x] for x in g["acts"] if x in by]
        used |= {a["abbr"] for a in mine}
        if mine:
            out.append({"name": g["name"], "slug": g.get("slug"), "acts": mine})
    rest = [a for a in acts if a["abbr"] not in used]
    if rest:
        out.append({"name": "Kiti" if out else "Teisės aktai", "acts": rest})
    return out


def _plain(a) -> str:
    """An article's title and text, one string (for finding defined terms)."""
    return " ".join([a.title or ""] + [b.text for b in a.blocks])


def act_alias(seed_slug: str | None, name: str, abbr: str, tag: str | None) -> str:
    """The act's short URL (/dk/, /viesuju-istaigu-istatymas/): the seed's slug, the abbreviation in use, or the name.
    A file name is at most 255 bytes (api/v1/refs/<alias>.json): a name longer than 220 (the longest kept whole) gives its
    first words and a hash of the whole (2026-11-03: rules with 250–500-byte names). Characters a file name can't hold
    on every system (GitHub's artifacts refuse them: "M 1:5 000", 2026-11-26) become a hyphen."""
    return fit_alias(seed_slug or (slug("-".join(name.split())) if not tag else slug(abbr)))


def fit_alias(alias: str) -> str:
    """An alias that fits a file name on every system (act_alias): no ["<>|*?:\\], at most 220 bytes."""
    alias = re.sub(r'-*["<>|*?:\\]+-*', "-", alias)
    if len(alias.encode()) > 220:
        cut = alias.encode()[:150].decode("utf-8", "ignore").rsplit("-", 1)[0].rstrip(",-")
        alias = f"{cut}-{hashlib.sha1(alias.encode()).hexdigest()[:6]}"
    return alias

URL_SAFE = ":/?#[]@!$&'()*+,;=%~"  # urllib.parse.quote keeps these: only non-ASCII and spaces get escaped
SITEMAP_URLS = 45000  # the protocol's limit is 50,000 a file (64,799 in one until 2026-11-04)


def _clip(text: str, n: int) -> str:
    """At most about n characters, cut at a word, "…" when cut (a quote's start: the link leads to the whole)."""
    text = (text or "").strip()
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(",;:–- ") + " …"


def sitemap_files(urls: list[tuple[str, str]], base: str, day: str, limit: int = SITEMAP_URLS) -> list[tuple[str, str]]:
    """(file name, content): one sitemap.xml, or above the limit parts sitemap-1.xml … and sitemap.xml as their index
    (robots.txt names sitemap.xml either way)."""
    head = '<?xml version="1.0" encoding="UTF-8"?>\n<%s xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    def urlset(part):
        # the protocol wants URLs escaped (RFC 3986): 30 orders' codes hold "Į", and some crawlers cut a raw one off
        return head % "urlset" + "".join(f"<url><loc>{quote(u, safe=URL_SAFE)}</loc><lastmod>{d}</lastmod></url>\n"
                                         for u, d in part) + "</urlset>\n"
    if len(urls) <= limit:
        return [("sitemap.xml", urlset(urls))]
    parts = [urls[i:i + limit] for i in range(0, len(urls), limit)]
    index = head % "sitemapindex" + "".join(f"<sitemap><loc>{base}/sitemap-{n}.xml</loc><lastmod>{day}</lastmod></sitemap>\n"
                                            for n in range(1, len(parts) + 1)) + "</sitemapindex>\n"
    return [("sitemap.xml", index)] + [(f"sitemap-{n}.xml", urlset(part)) for n, part in enumerate(parts, 1)]


def redirect_lines(rules: list[str], most_bare: int = BARE_ALIASES) -> list[str]:
    """The `_redirects` file within the host's limits: 100 dynamic rules ("/dk/:n"; beyond them the aliases are served
    only by the account's Bulk Redirects, bin/cf_redirects.py) and 2,000 static ones (2026-11-04: 2,022 at 1,011 acts,
    the deploy refused). Bulk Redirects match "/dk/" and its subpaths, not "/dk": the bare aliases, shortest first
    ("/dk" is typed, a 150-letter name isn't). They land on an act's list of provisions, which has no page of its own:
    ACT_RULES, the same few for all acts (a line for each was a limit on the acts: D-116). Static rules come first."""
    dynamic = [r for r in rules if ":n" in r]
    bare = sorted((r for r in rules if ":n" not in r), key=len)[:most_bare]
    return bare + (dynamic if len(dynamic) + len(ACT_RULES) <= 100 else []) + ACT_RULES


# "/ta/<act>/str/" -> the act's page; an act's own page is at most two names deep (source.act_path)
ACT_RULES = [f"/{top}/{act}/{seg}/ /{top}/{act}/ 301" for top, act in (("ta", ":act"), ("ta", ":act/:doc"), ("es", ":act")) for seg in ("str", "p")]
RE_ACT_RULE = re.compile(r"^/(?:ta/[^/]+(?:/[^/]+)?|es/[^/]+)/(?:str|p)/$")  # the addresses they take


RE_ENDED_BY = re.compile(r"^\w+ (?:netenka|neteko) galios \d{4}-\d{2}-\d{2}:.*?\bi\. k\. ([\w-]+)", re.S)


def ended_by(header_notes: list[str], tar: str, by_tar: dict[str, list[dict]]) -> dict | None:
    """The acts of this site that the act ending this one is or approves. Exact: the text's own note gives that act's
    register code ("Įsakymas netenka galios 2027-01-01: … Įsakymas Nr. D1-129 …, i. k. 2026-11645 …"), which is their
    pages' address. Seven acts on 2026-12-23 (five STRs → STR 2.02.12:2026; NTRĮ → its successor); a reader of an ended
    act was sent to e-tar.lt though the act that took its place was here."""
    code = next((m[1] for n in header_notes if (m := RE_ENDED_BY.search(n))), None)
    found = by_tar.get(code or "") if code != tar else None
    return {"word": found[0]["word"], "number": found[0]["number"], "acts": found} if found else None


def cite_of(scope_act: dict) -> str:
    """What precedes an article number: the established abbreviation ("DK 52 str."), or for an act with none in use
    the genitive of its name ("Vyriausybės įstatymo 5 str."): abbreviations are never coined (D-026)."""
    if not scope_act.get("no_abbr"):
        return scope_act["abbr"]
    g = scope_act["genitive"]
    return re.sub(r"„(\w)", lambda m: "„" + m.group(1).upper(), g[:1].upper() + g[1:])


@dataclass
class ActInfo:
    abbr: str     # the key (URLs, data); shown only when it is an established abbreviation (`tag`)
    name: str
    genitive_cap: str
    number: str
    tar: str
    doc: str
    etar_url: str
    full_title: str
    u: dict = None  # unit words (UNITS)
    paren: str = ""  # " (DK)" after the name, or ""
    tag: str = ""   # the abbreviation shown ("DK"), or "" for an act with none in use (seed `no_abbr`): cited by name
    approved_as: tuple[str, str] | None = None  # rules: ("Įsakymas", "Lietuvos Respublikos energetikos ministro 2010 m. … įsakymas Nr. 1-38")
    cite: str = ""  # what precedes an article number: "DK" or "Vyriausybės įstatymo" ("… 5 str.")
    # where the official text is and whose consolidation this is (D-037: EU acts from EUR-Lex)
    official_site: str = "e-tar.lt"
    consolidation: str = "Seimo kanceliarijos suvestinė redakcija"
    eu: bool = False


def _facts(art: Article, meta: dict) -> dict | None:
    """The article's amendment facts from its notes (the article's and its parts'): the amending acts, distinct, with
    the last one; for the one-line summary under the status strip (L1: computed, no generated prose, D-080)."""
    seen: dict[str, dict] = {}
    for n in list(art.notes) + [n for b in art.blocks for n in (b.notes or [])]:
        for r in _refs([n], meta)[0]["refs"]:
            if r["adopted"]:
                seen.setdefault(r["nr"], r)
    if not seen:
        return None
    last = max(seen.values(), key=lambda r: r["adopted"])
    return {"amended": len(seen), "last": last, "first_year": min(r["adopted"] for r in seen.values())[:4]}


def _refs(notes: list[Note], meta: dict) -> list[dict]:
    out = []
    for n in notes:
        refs = []
        for r in n.refs:
            d = meta.get(r.nr)
            url = ETAR_DOC.format(d["dokumento_id"]) if d else "https://www.e-tar.lt"
            refs.append({"nr": r.nr.split("/")[0], "adopted": r.adopted, "url": url,  # '875/2025-12-03' shown as 875
                         **({"vote": ADOPTED[r.nr]} if r.nr in ADOPTED else {})})
        out.append({"label": n.label, "refs": refs})
    return out


SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def display_text(b: Block) -> str:
    """The text with its own flattened superscript number shown as such: '161. …' → '16¹. …' when the
    anchor says the part is 16¹ (the anchor is decoded by the parser; the text keeps the source form). The numbers in its
    references too, once raise_texts has read the act."""
    if b.shown:
        return b.shown
    t = b.text
    if b.anchor and (m := __import__("re").search(r"(\d+)-(\d+)$", b.anchor)):
        n, k = m.groups()
        for flat in (n + k, f"{n}-{k}"):  # "161." or, after points.parse_points (B60), "22-1."
            if t.startswith(flat) and t[len(flat):len(flat) + 1] in (".", ")"):
                t = n + k.translate(SUP) + t[len(flat):]
                break
    if t == b.text and b.num and "-" in b.num and b.kind in ("part", "point"):  # points: "662." → "66².", "3.21." → "3.2¹."
        flat = b.num.replace("-", "")
        if t.startswith(flat) and t[len(flat):len(flat) + 1] in (".", ")"):
            t = re.sub(r"-(\d+)", lambda m: m.group(1).translate(SUP), b.num) + t[len(flat):]
        elif b.kind == "part":  # a point without its closing dot (points.RE_UNDOTTED): "162.1 Kai" → "162.¹ Kai", "522 Statytoju" → "52² Statytoju"
            n, _, k = b.num.partition("-")
            if m := re.match(rf"{n}\.?{k}(?=\.? )", t):
                t = m[0][:-len(k)] + k.translate(SUP) + t[m.end():]
    if not EU_ACT and (t.rstrip().endswith(("pagal šią formulę:", "pagal formulę:", "apskaičiuojamas taip:")) or EQUATION_ONLY.fullmatch(t.strip())):
        t += " " + FORMULA_MARK
    return t


def raise_texts(raiser: Raiser, now: list[Article], stored: list[Article]) -> None:
    """`shown` of every block: the raised digits of its references (raising.py, D-104), once for the page, the JSON, the
    list of changes and the fingerprint. `now`: today's articles; `stored`: the other wordings, whose paragraphs equal to
    today's are printed as today's (a part added only later may allow only one of the two readings)."""
    same: dict[tuple[str, str], str] = {}
    for first, group in ((True, now), (False, stored)):
        for a in group:
            anchors = {b.anchor for b in a.blocks if b.anchor}
            for b in a.blocks:
                if not first and (t := same.get((a.label, b.text))):
                    b.shown = t
                    continue
                b.shown = ""
                t = display_text(b)
                if b.num and (n := canonical(a.label, b.num)) != b.num and t.startswith(b.num):  # "421.1." under 42¹
                    t = up(n) + t[len(b.num):]
                b.shown = raiser.text(t, a.label, anchors, b.anchor)
                if first:
                    same.setdefault((a.label, b.text), b.shown)


def _unique_anchors(blocks: list[dict]) -> list[dict]:
    """Two wordings of one part printed side by side (TAR pastaba "… redakcija nuo D") share an anchor."""
    seen: dict[str, int] = {}
    for b in blocks:
        a = b.get("anchor")
        if a:
            seen[a] = seen.get(a, 0) + 1
            if seen[a] > 1:
                b["anchor"] = f"{a}-r{seen[a]}"
    return blocks


# what the version fields of data.json mean (feedback P7, S7): which level to trust for "does this apply today"
DATA_EXPLAIN = {
    "applies_today": "Use each article's `status` and `blocks`: that is today's text and its label, recomputed every night. "
                     "`text.source` says which official consolidation the text comes from.",
    "act.consolidation_valid_from": "The newest consolidation the open data holds for the act (one per act). It can be a "
                                    "future or a past version: it is the source we read, not a statement about today. "
                                    "`version_state_today` says which (current, future, past).",
    "laws_in_force_not_in_text": "Amending acts already in force that this consolidation doesn't include yet. The articles they "
                                 "change are labelled 'Gali būti pasenęs', unless today's text was found in another official "
                                 "consolidation (then the article shows that text, labelled current).",
    "future": "An adopted later wording of an article, from `applies_from`; `changed_parts` lists the parts whose wording "
              "changes (anchors); `same_text`: a new consolidation whose words for this article are the same as today's. Empty future with a `future_change` in the status: the change is known from the amending "
              "act, its consolidated text not yet.",
    "annexes": "Shown as published, without a status label.",
}


def _changed_parts(today: list[Block], future: list[Block]) -> list[str]:
    """The parts whose wording differs between today's text and the future one, by anchor ("d102"; added or removed
    ones too): a 100-part definitions article changes in one or two parts, not as a whole (feedback P9)."""
    norm = lambda b: " ".join(display_text(b).split())  # noqa: E731
    a = {b.anchor: norm(b) for b in today if b.anchor}
    f = {b.anchor: norm(b) for b in future if b.anchor}
    order = [b.anchor for b in future if b.anchor] + [b.anchor for b in today if b.anchor and b.anchor not in f]
    return [k for k in dict.fromkeys(order) if a.get(k) != f.get(k)]


# the act being rendered: "[paveikslas N]" in an EU act's text -> its image's path on the site (Renderer.act)
IMAGES: dict[str, str] = {}
EU_ACT = False  # an EU act's formulas are its images, shown (not "see e-tar")


def _blocks(blocks: list[Block], meta: dict, link=None, here: str | None = None, record: bool = False) -> list[dict]:
    """Blocks for a page; with a Linker, also "html": the same text with cross-reference links (pages only).
    `record`: the page's own text, whose references the agents' `related` lists (D-036)."""
    from markupsafe import Markup
    out = [{"kind": b.kind, "text": display_text(b), "anchor": b.anchor, "notes": _refs(b.notes, meta)} for b in blocks]
    if link is not None:
        for x in out:
            x["html"] = link.html(x["text"], here, x["anchor"], record)
    for x in out:  # an EU act's formula or figure where the text has it
        if IMAGES and "[paveikslas " in x["text"]:
            h = str(x.get("html") or htmlmod.escape(x["text"], quote=False))
            x["html"] = Markup(eurlex.IMAGE.sub(lambda m: f'<img src="{IMAGES[m.group(1)]}" alt="Paveikslas {m.group(1)} '
                                                          f'(formulė ar schema)" loading="lazy">' if m.group(1) in IMAGES
                                                else m.group(0), h))
    _table_rows(out)
    return _unique_anchors(out)


def _table_rows(out: list[dict]) -> None:
    """An EU act's table comes as one line a row, its cells joined by " | " (eurlex, converter 4): such lines get
    "cells" (and "cells_html"), and a run of rows with as many cells opens and closes one table. Lithuanian texts
    have no "|"."""
    from markupsafe import Markup
    for x in out:
        if "|" in x["text"]:
            x["cells"] = [c.strip() for c in x["text"].split("|")]
            if x.get("html"):
                x["cells_html"] = [Markup(c.strip()) for c in str(x["html"]).split("|")]
    for i, x in enumerate(out):
        if x.get("cells"):
            same = lambda y: bool(y and y.get("cells") and len(y["cells"]) == len(x["cells"]))
            x["tbl_open"] = not same(out[i - 1] if i else None)
            x["tbl_close"] = not same(out[i + 1] if i + 1 < len(out) else None)


def _title_case(upper: str) -> str:
    """'LIETUVOS RESPUBLIKOS DARBO KODEKSAS' -> 'Lietuvos Respublikos darbo kodeksas'."""
    s = upper.lower().capitalize()
    return s.replace("lietuvos respublikos", "Lietuvos Respublikos").replace("Lietuvos respublikos", "Lietuvos Respublikos")


SHORT_WORDS = {"IR", "IŠ", "SU", "Į", "AR", "NUO", "DĖL", "PO", "BE", "PER", "KAI", "KUR", "TAI", "JŲ", "JO", "JOS",
               "ARBA", "BEI", "AT", "IKI", "TIK", "NE", "KAIP", "UŽ", "PRIE", "TARP", "APIE", "ANT", "PAS", "VIS"}


PROPER = [("lietuvos respublikos", "Lietuvos Respublikos"), ("lietuvos respublika", "Lietuvos Respublika"),
          ("europos sąjung", "Europos Sąjung"), ("europos bendrij", "Europos Bendrij"), ("lietuvos", "Lietuvos"),
          ("europos", "Europos"), ("konstitucij", "Konstitucij"), ("seimo", "Seimo"), ("vyriausybės", "Vyriausybės"),
          ("vyriausybė", "Vyriausybė"), ("respublikos prezident", "Respublikos Prezident"),
          ("konstitucinis teismas", "Konstitucinis Teismas"), ("konstitucinio teismo", "Konstitucinio Teismo"),
          ("europos komisij", "Europos Komisij"), ("seimas", "Seimas")]


def long_acronyms(texts) -> set[str]:
    """Words of 5-8 capitals an act writes inside its ordinary sentences (ENISA, ENTSO, SCADA, LITGRID): kept in capitals
    in its all-caps headings. Not from text mostly in capitals (a quoted heading), nor within „…“ (a sign's words,
    "„PAVOJUS“"), nor Roman numerals."""
    out = set()
    for t in texts:
        t = re.sub(r"„[^“]*“", " ", t)
        letters = [c for c in t if c.isalpha()]
        if letters and sum(c.isupper() for c in letters) / len(letters) <= 0.3:
            out |= {w for w in re.findall(r"\b[A-ZĄČĘĖĮŠŲŪŽ]{5,8}\b", t) if not re.fullmatch(r"[IVXLCDM]+", w)}
    return out


def sentence_case(t: str, acronyms: set[str] | None = None) -> str:
    """'III SKYRIUS PVM TARIFAI'-style titles -> 'PVM tarifai'; mixed-case titles are kept.

    All-caps words of 2-4 letters that aren't common short words are taken as acronyms
    (PVM, ES, EB, VMI) and kept upper-case.
    """
    if not t:
        return t
    def odd(w: str) -> bool:  # small-caps residue ("teritoriJOS") or a long all-caps word
        core = "".join(c for c in w if c.isalpha())
        return (any(c.isupper() for c in core[1:]) and not core.isupper()) or (len(core) >= 5 and core.isupper())
    # small-caps residue the source left as a lowercase start ("viešosios informacijos … Reikalavimai", VIĮ)
    lower_start = t[0].islower() and any(w[:1].isupper() for w in t.split(" ")[1:])
    if not lower_start and not any(odd(w) for w in t.split(" ")):
        return t  # a normal title: keep it exactly
    t = t.upper()
    words = t.split(" ")
    out = []
    for i, w in enumerate(words):
        core = w.strip(",.;:()–-")
        if core.isalpha() and ((2 <= len(core) <= 4 and core not in SHORT_WORDS and (acronyms is None or core in acronyms))
                               or (acronyms is not None and len(core) > 4 and core in acronyms)):  # ENISA, ENTSO
            out.append(w)
        else:
            out.append(w.lower())
    s = " ".join(out)
    for low, proper in sorted(PROPER, key=lambda x: -len(x[0])):
        s = s.replace(low, proper)
    # a capital after a full stop, but not after abbreviations ("2020 m. sausio 1 d. nuostatos")
    s = re.sub(r"(?<!\bm)(?<!\bd)(?<!\bnr)(?<!\bstr)(?<!\bp)([.!?] )([a-ząčęėįšųūž])",
               lambda m: m.group(1) + m.group(2).upper(), s)
    return s[:1].upper() + s[1:]


def _word_diff(a: str, b: str) -> str:
    """HTML of b relative to a: removed words in <del>, added in <ins> (escaped)."""
    wa, wb = a.split(), b.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, wa, wb, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(htmlmod.escape(" ".join(wa[i1:i2])))
        else:
            if i2 > i1:
                out.append("<del>" + htmlmod.escape(" ".join(wa[i1:i2])) + "</del>")
            if j2 > j1:
                out.append("<ins>" + htmlmod.escape(" ".join(wb[j1:j2])) + "</ins>")
    return " ".join(out)


def printed_fingerprint(a: Article) -> str:
    """The fingerprint an explanation carries: of the article's text as the site prints it, since its writer gets the text
    from the published JSON (bin/explain_queue.py)."""
    return explain.text_fingerprint(a.title, [(b.kind, display_text(b)) for b in a.blocks])


def _changes(today: list[Block], future: list[Block]) -> list[dict]:
    """Changed paragraphs between two versions of one article (aligned by paragraph text)."""
    return text_changes([display_text(b) for b in today], [display_text(b) for b in future])  # "641." = "64¹." (P8)


def text_changes(ta: list[str], fb: list[str]) -> list[dict]:
    """The same for paragraphs as plain strings (the dated pages' "Kas pakeista", bin/export_history.py)."""
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ta, fb, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        old_t, new_t = " ".join(ta[i1:i2]), " ".join(fb[j1:j2])
        out.append({"html": _word_diff(old_t, new_t), "kind": "pakeista" if old_t and new_t else ("išbraukta" if old_t else "nauja")})
    return out


CHANGES_DAYS = 14  # how far back the pages of what changed go; the Atom feeds keep more
# names people use for an act besides its abbreviation (GDPR for BDAR): search, the API and MCP find it by them
ACT_NAMES: dict[str, list[str]] = yaml.safe_load((SCOPE_DIR / "names.yaml").read_text())["names"]
KEY_ACTS = ["Konstitucija", "DK", "CK", "BK", "ANK", "CPK", "BPK", "ABTĮ", "PVMĮ", "GPMĮ", "VPĮ", "VAĮ"]  # home page quick links
DEFS_PER_FILE = 25_000  # /api/v1/definitions.json: ~680 bytes each, 17 MB
RESERVED_PATHS = {"api", "ta", "es", "mcp", "apie", "paieska", "sritis", "vert", "skills", "kaip-buvo", "visi", "pakeitimai"}


def short_names(a: dict, acts: list[dict]) -> dict:
    """{"short": ["gdpr"]}: the names that can be an address too, for the act's index row (bin/cf_redirects.py)."""
    names = {slug(n) for n in a.get("names") or [] if " " not in n and n.isascii()}
    taken = {x["alias"].rstrip("/").rsplit("/", 1)[-1] for x in acts} | RESERVED_PATHS
    return {"short": sorted(names - taken)} if names - taken else {}


# a text in force today read from a consolidation that has ended: without this, "nuo 2027-01-01 iki 2027-01-01" beside "Galioja šiandien" reads as a contradiction
NO_NEWER = "naujesnės redakcijos čia dar nėra; "


def version_words(start: str | None, end: str | None = None) -> str:
    """"nuo 2024-01-01 iki 2025-01-01"; nothing for an act with no consolidation date ("nuo None" on 8,000 pages until 2026-11-05)."""
    return f"nuo {start}" + (f" iki {end}" if end else "") if start else ""


def _today_source(tt) -> str:
    """Where today's text comes from, for the source line (today.TodayText)."""
    if tt.origin == "new wording":  # B47: the amending act's own text; no consolidation of it yet
        nr = tt.ref.rsplit("/", 1)  # a joint order's number has slashes too: "1-348/D1-1014/3-742/2010-12-22"
        return (f"{tt.issuer or 'Vyriausybės'} {source.lt_date(nr[1])} {tt.kind_gen or 'nutarimo'} Nr. {nr[0]} nauja redakcija, taikoma nuo {tt.version_from}"
                " (oficialus tekstas; suvestinė redakcija atviruose duomenyse dar neparengta)") if len(nr) == 2 else \
               f"{tt.ref} nauja redakcija, taikoma nuo {tt.version_from}"
    return (f"Seimo kanceliarijos suvestinė redakcija nuo {tt.version_from}" + (f" iki {tt.version_to}" if tt.version_to else "")
            + (" (atvirų duomenų suvestinių archyvas)" if tt.origin == "Suvestine" else " (mūsų archyvas)"))


def _after_number(b: Block) -> str:
    """The text without its own number: "52. Text", also a point's odd ones ("162.1 Kai …", "12.* Bendruoju …")."""
    if b.num and (m := RE_UNDOTTED.match(b.text)):
        return m.group(4)
    return re.sub(r"^\d+(?:-\d+|[⁰¹²³⁴-⁹]+)?\.\s*", "", display_text(b))  # as the page prints it (D-104): "669.1." is 66⁹.1


LINE, LINE_LONG, LIST_MOST = 88, 140, 30_000


def front_line(arts: list[Article]) -> int:
    """How long the opening words of a rule's points may be on its front page (D-106): a model choosing from the list
    which point to open named the right one first in 44 of 60 questions at 140 characters (and at 200), in 31 at 88
    (2026-12-24). A list that would grow over LIST_MOST characters keeps the short lines."""
    return LINE_LONG if sum(len(list_title(a, LINE_LONG)) for a in arts) <= LIST_MOST else LINE


def list_title(a: Article, room: int = LINE) -> str:
    """The title in lists (contents, navigation, search): a point has none, so its first words."""
    if a.title:
        return a.title
    # the opening text, and when it ends in a colon its list too ("… pripažįstama: 1) …; 2) …"): a snippet that stops
    # at "pripažįstama:" says nothing (CK 3.88 in Google, 2026-10-28)
    first = ""
    for b in a.blocks:
        if b.kind not in ("part", "para", "point", "sub") or not b.text:
            continue
        t = _after_number(b) if not first else display_text(b)
        first = f"{first} {t}".strip()
        if not first.endswith(":") or len(first) > max(160, room):
            break
    return first if len(first) <= room + 2 else first[:room].rsplit(" ", 1)[0].rstrip(" ,;–(") + "…"


def act_description(info, u: dict, says: str | None = None) -> str:
    """An act's contents page in search results: what the act regulates, in its own words (D-106). Without such words:
    that this is today's text; the title says "aktuali redakcija", what people search for (Search Console, 2026-10-28)."""
    if says:
        return purpose.snippet(says, 155)
    s = (f"{info.name}{info.paren}: aktuali, šiandien galiojanti redakcija {u['ins_pl']}. Prie kiekvieno – ar galioja "
         f"šiandien, būsimi pakeitimai ir nuoroda į e-tar.lt.")
    return s if len(s) <= 160 else _clip(f"{info.name}{info.paren}: aktuali redakcija {u['ins_pl']}, su galiojimo žymomis ir nuoroda į e-tar.lt.", 200)


def _description(a: Article, lead: str = "") -> str:
    """The search snippet. With `lead` ("DK 52 str. · Galioja šiandien") the status comes first and the title (already
    the page's <title>) is left out: a reader sees in the results whether the text applies."""
    # the opening text, and when it ends in a colon its list too ("… pripažįstama: 1) …; 2) …"): a snippet that stops
    # at "pripažįstama:" says nothing (CK 3.88 in Google, 2026-10-28)
    first = ""
    for b in a.blocks:
        if b.kind not in ("part", "para", "point", "sub") or not b.text:
            continue
        t = _after_number(b) if not first else display_text(b)
        first = f"{first} {t}".strip()
        if not first.endswith(":") or len(first) > 160:
            break
    if lead:
        s = f"{lead} · {first or a.title or ''}".rstrip(" ·")
    else:
        s = f"{a.title}. {first}" if first and a.title else first or a.title  # a point has no title
    return s if len(s) <= 155 else s[:152].rsplit(" ", 1)[0] + "…"


def _annex_description(heading: str, x: Article) -> str:
    """An annex's search snippet: which act's annex, its name, and the opening of its text. The name alone was often a
    heading in capitals ("ĮGYVENDINAMI EUROPOS SĄJUNGOS TEISĖS AKTAI"), the snippet Bing called too short (2026-11-21)."""
    title = (x.title or "").strip()
    if title.isupper():  # a heading in capitals says the same as the text below it: the text it is
        title = ""
    text = ""
    for b in x.blocks:
        t = re.sub(r"[□☐■]\s*(?:\[\s*\])?\s*", "", b.text or "").strip()  # form tick boxes ("□[] Pirminė paraiška")
        if not t or t.isupper() or t == title:
            continue
        text = f"{text} {t}".strip()
        if len(text) > 160:
            break
    s = " · ".join(p for p in (heading, title.rstrip("."), text) if p)
    return s if len(s) <= 155 else s[:152].rsplit(" ", 1)[0] + "…"


FAVICON_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="#1f5fa8"/>'
               '<path d="M16 18h32M16 29h32M16 40h22M16 51h14" stroke="#fff" stroke-width="6" stroke-linecap="round"/></svg>')


def _favicon_ico() -> bytes:
    """The same mark as a 32×32 ICO (a PNG inside), for browsers and crawlers that ask for /favicon.ico."""
    import struct
    import zlib
    n, blue, white = 32, (31, 95, 168, 255), (255, 255, 255, 255)
    lines = [(8, 9, 24), (8, 14, 24), (8, 19, 19), (8, 24, 15)]  # (x0, y, x1) at 32 px: the SVG's lines halved
    px = []
    for y in range(n):
        row = []
        for x in range(n):
            corner = min(x, n - 1 - x) < 6 and min(y, n - 1 - y) < 6 and \
                (min(x, n - 1 - x) - 6) ** 2 + (min(y, n - 1 - y) - 6) ** 2 > 36
            on = any(x0 <= x <= x1 and abs(y - ly) <= 1 for x0, ly, x1 in lines)
            row.append((0, 0, 0, 0) if corner else white if on else blue)
        px.append(row)
    raw = b"".join(b"\x00" + bytes(c for p in row for c in p) for row in px)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)  # noqa: E731
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    return struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", n, n, 0, 0, 1, 32, len(png), 22) + png


def _icon_png(n: int = 512) -> bytes:
    """FAVICON_SVG's mark as an n×n PNG (for the MCP registry's icon and apps that want a bitmap; 2026-11-09): the
    SVG's geometry on a 64-unit grid, 4×4 samples a pixel, standard library only."""
    import struct
    import zlib
    segs = [(16, 18, 48), (16, 29, 48), (16, 40, 38), (16, 51, 30)]  # (x0, y, x1); stroke 6, round caps

    def inside_rect(x: float, y: float) -> bool:  # 64×64, corner radius 12
        cx, cy = min(max(x, 12), 52), min(max(y, 12), 52)
        return (x - cx) ** 2 + (y - cy) ** 2 <= 144 and 0 <= x <= 64 and 0 <= y <= 64

    def on_line(x: float, y: float) -> bool:
        return any((x - min(max(x, x0), x1)) ** 2 + (y - ly) ** 2 <= 9 for x0, ly, x1 in segs)
    s, raw = 4, bytearray()
    for py in range(n):
        raw.append(0)
        for px in range(n):
            cover = white = 0
            for i in range(s):
                for j in range(s):
                    x, y = (px + (i + 0.5) / s) * 64 / n, (py + (j + 0.5) / s) * 64 / n
                    if inside_rect(x, y):
                        cover += 1
                        white += on_line(x, y)
            k = s * s
            if not cover:
                raw += b"\x00\x00\x00\x00"
                continue
            w = white / cover  # share of white within the shape; alpha from the rounded corners
            raw += bytes([round(31 + (255 - 31) * w), round(95 + (255 - 95) * w), round(168 + (255 - 168) * w), round(255 * cover / k)])
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)  # noqa: E731
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")


def stale_for(day: str, fetched: str) -> bool:
    """Whether a page has to say that its data were last checked days ago."""
    return (dt.date.fromisoformat(day) - dt.date.fromisoformat(fetched)).days > STALE_DAYS


def fetched_of(doc: str, snap: dict | None = None) -> str:
    """The day an act's text was last checked, not the day it last changed; a fallback's (PINNED), the day of its copy."""
    snap = snap or source.latest_snapshot(doc)
    return ((doc not in source.PINNED and source.last_checked(doc)) or snap["fetched"])[:10]


reuse.READ["act:text"] = lambda site, act: source.act_text(act["dokumento_id"])
reuse.READ["lagging"] = lambda site, act: site.lagging


class UndoDict(dict):
    """A dict that remembers the values it overwrote since track(), so undo() can put them back: Site.checkpoint() for
    lastmod (~150,000 pages) without copying it for every act (that copy was ~8 minutes of a nightly, 2026-12-11)."""
    _log: dict | None = None
    _GONE = object()
    journal: dict | None = None  # every key written while set, with the value before (ltlaw.pool: what one act changed, rollbacks included)

    def __setitem__(self, k, v):
        if self._log is not None and k not in self._log:
            self._log[k] = self.get(k, self._GONE)
        if self.journal is not None:
            self.journal.setdefault(k, self.get(k, self._GONE))
        super().__setitem__(k, v)

    def track(self) -> dict:
        self._log = {}
        return self._log

    def undo(self, log: dict) -> None:
        self._log = None
        if self.journal is not None:
            for k, v in log.items():
                self.journal.setdefault(k, v)
        for k, v in log.items():
            if v is self._GONE:
                self.pop(k, None)
            else:
                super().__setitem__(k, v)


class Site:
    def __init__(self, out: pathlib.Path, base_url: str, day: str, indexable: bool, laws: Laws):
        self.out, self.base, self.day, self.indexable, self.laws = out, base_url.rstrip("/"), day, indexable, laws
        self.watermark = source.register_watermark()  # the open data's newest TAR publication (A19)
        self.third_source, third = thirdparty.load()  # others' open findings (D-081)
        self.third = reuse.Watched("third", third)
        self.caselaw = reuse.Watched("caselaw", caselaw.load(source.STATE / "caselaw.jsonl"))  # rulings citing the articles (derived facts, VISION §4)
        if laws is not None:
            LAW_DOCS.update({k: v["dokumento_id"] for k, v in laws.meta.items() if v.get("dokumento_id")})
            if (source.DATA / "seimas").exists():  # the adoption vote next to an amending law in the notes (D-054 step 2)
                ADOPTED.update(seimas.adopted_votes(source.DATA / "seimas", laws.meta))
        self.unpublished: dict[str, list[dict]] = reuse.Watched("adopted_news")  # act -> laws the Seimas adopted that the open data lack (D-108; prepare)
        lag = working_days_between(self.watermark, day) if self.watermark else 0
        self.lagging = lag > REGISTER_LAG_DAYS
        self.built = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
        self.sitemap: list[str] = []
        self.refs: list[tuple[str, str]] = []  # (from URL, to URL): links between articles and from decisions (D-036)
        self.decision_info: dict[str, dict] = {}
        self.eu_on_site: dict[str, str] = {}  # CELEX -> this site's page of an EU act in the scope: links go there, not EUR-Lex
        self.eu_implemented_by: dict[str, list[dict]] = reuse.Watched("eu_by")  # CELEX -> the Lithuanian acts whose annex lists it (D-037)  # a regulator decision's page URL -> its number, date, title, label
        self.soft_warnings: list[str] = []  # problems the nightly reports without failing (decision pages, D-034)
        self.def_rows: list[dict] = []  # every definition made by an article shown today (definitions.definitions_in)
        self.def_refs: list[dict] = []
        self.concepts: list[dict] = []  # defined terms, what they narrow, where they are used (definitions.concepts)  # sentences that say where an act's terms are defined (definitions.References)
        self.acts_meta: list[dict] = []  # number, adoption date, issuer, URL of every act in scope (links from decisions)
        self.by_tar: dict[str, list[dict]] = {}  # register code -> the acts in scope with it (ended_by)
        self.redirects: list[str] = []
        self.acts_index: list[dict] = []
        self.order_docs: dict[str, list[dict]] = {}  # "ta/<TAR>/" -> the documents of that order in scope (D-027)
        self.nav_acts: dict[str, dict] = {}  # abbr -> the act's sidebar entry (see prepare())
        # the sidebar lists the areas, not every act: 897 acts on each page were 90 % of its bytes (2026-11-03), and
        # one added act changed every page of the site
        self.nav_areas: list[dict] = []
        self.search_items: list[list] = []  # [act index, label, title, url, pretty, label] (/api/v1/items/)
        self.search_stems: list[set] = []   # the words of each item's page, for full-text search (fulltext.py)
        self.signs = signposts.load()  # who should read on, and why (signposts.py)
        self.sign_ends = signposts.wanted(self.signs)
        self.sign_test = {(x["act"], x["label"]) for x in self.signs if x.get("pair") is not None}
        self.sign_facts: list[tuple] = []  # ((act, label), the text and state today) of both ends of every signpost
        self.search_roots: list[str] = []   # how often each item says each word, for questions (questions.py)
        self.search_acts: list[list] = []   # [abbr, name]
        self.act_index = -1
        self.aliases: dict[str, str] = {}
        self.alias_of: dict[str, str] = {}   # abbr -> short alias, for index.json / llms.txt
        self.upcoming: list[dict] = []       # articles whose label changes on a coming date
        self.ledger_today: dict = {}         # abbr -> label -> (state shown, text fingerprint) (ledger.py)
        self.sources_today: dict = {}        # abbr -> where the shown texts came from, for the feeds' wording (feeds.py)
        self.ledger_totals: dict | None = None
        lm = source.STATE / "lastmod.json"   # url -> [content hash, date it last changed]
        self.lastmod: dict[str, list[str]] = UndoDict(json.loads(lm.read_text()) if lm.exists() else {})

    def prepare(self, scope_acts: list[dict], refresh=None) -> None:
        """Read each act's TAR code first: links between acts, and the sidebar's entry for each. `refresh` is called with
        the directives these acts are, implement or mention, before what is stored about them is read (transposition)."""
        import yaml
        if self.laws is not None and (source.DATA / "seimas").exists():
            self.unpublished = reuse.Watched("adopted_news", unpublished.load(source.DATA / "seimas", self.laws, scope_acts, self.watermark))
        targets = []
        pages, listed, mentioned = {}, [], []
        abbrs = {sa["abbr"] for sa in scope_acts}
        self.nav_areas = [{"name": g["name"], "url": f"{self.base}/sritis/{g['slug']}/", "slug": g["slug"]}
                          for g in (yaml.safe_load(AREAS.read_text())["areas"] if AREAS.exists() else [])
                          if g.get("slug") and abbrs & set(g["acts"])]
        for sa in scope_acts:
            row = source.latest_snapshot(sa["dokumento_id"])["row"]
            path = source.act_path(sa, row["tar_kodas"])
            self.order_docs.setdefault("/".join(path.split("/")[:2]) + "/", []).append({"path": path, "name": sa["name"], "url": f"{self.base}/{path}"})
            if eurlex.is_eu(sa["dokumento_id"]):
                self.eu_on_site[eurlex.celex_of(sa["dokumento_id"])] = f"{self.base}/{source.act_path(sa, row['tar_kodas'])}"
            self.nav_acts[sa["abbr"]] = {"abbr": sa["abbr"], "tag": "" if sa.get("no_abbr") else sa["abbr"], "name": sa["name"],
                                         "url": f"{self.base}/{source.act_path(sa, row['tar_kodas'])}"}
            self.acts_meta.append({"number": sa.get("number"), "adopted": sa.get("adopted"), "issuer": sa.get("issuer"),
                                   "url": f"{self.base}/{source.act_path(sa, row['tar_kodas'])}"})
            if not eurlex.is_eu(sa["dokumento_id"]):
                self.by_tar.setdefault(row["tar_kodas"], []).append(  # `word`: the order that approves it; None: a law itself
                    {"name": sa["name"], "url": f"{self.base}/{source.act_path(sa, row['tar_kodas'])}", "number": sa.get("number"),
                     "word": ("įsakymas" if sa.get("kind") == "Įsakymas" else "nutarimas") if sa.get("adopted") else None})
                pages[sa["abbr"]] = {"tar": row["tar_kodas"], "doc": sa["dokumento_id"], "title": row.get("pavadinimas") or "", "name": sa["name"], "number": sa.get("number"),
                                     "url": f"{self.base}/{source.act_path(sa, row['tar_kodas'])}",
                                     "adopted": (row.get("priimtas") or "")[:10] or None, "since": (row.get("isigalioja") or "")[:10] or None, "until": (row.get("negalioja") or "")[:10] or None}
            try:  # article numbers of every act, for links from other acts (xref.Others)
                act = parse(source.act_text(sa["dokumento_id"])[0], sa.get("document"))
            except Exception:  # noqa: BLE001  the act's own build reports problems
                continue
            labels = {x.label for x in act.main.articles}
            if sa["abbr"] in pages:
                listed += [x.ref.celex for x in eu.implemented(act) if x.ref]
                mentioned += [r.celex for x in act.main.articles for r in eu.mentioned(x)]
            targets.append({"genitive": sa.get("genitive"), "url": f"{self.base}/{source.act_path(sa, row['tar_kodas'])}",
                            "seg": "p" if sa.get("unit") == "punktas" else "str", "labels": labels,
                            **({"eu_names": eurlex.cited_names(sa)} if eurlex.is_eu(sa["dokumento_id"]) else {})})
        self.others = Others(targets)
        directives = [c for c in dict.fromkeys([*self.eu_on_site, *listed, *mentioned]) if transposition.is_directive(c)]
        if refresh:
            refresh(directives)
        self.transposition = transposition.Transposition(transposition.load(), scope_acts, pages, self.laws, self.day)
        if self.laws is not None:  # read once here, not once in every build worker (they fork after this)
            currency._titles(self.laws.meta)
            applies.recent(self.laws, self.day)
        # every act by its name, for "sąvokos suprantamos taip, kaip jos apibrėžtos … įstatyme" (feedback P10)
        self.references = definitions.References([
            {"genitive": sa.get("genitive"), "act": act_key_of(sa), "name": sa["name"],
             "url": f"{self.base}/{source.act_path(sa, source.latest_snapshot(sa['dokumento_id'])['row']['tar_kodas'])}"}
            for sa in scope_acts if sa.get("genitive")])

    def nav(self, here: str, abbr: str | None = None, **extra) -> dict:
        me = self.nav_acts.get(abbr) if abbr else None
        tag = me["tag"] if me else abbr
        return {"here": here, "act": me, "areas": self.nav_areas, "act_abbr": abbr, "act_tag": tag, "arts": None, "contents": None, **extra}

    def write(self, path: str, html: str) -> None:
        self.put(path.strip("/") if path.endswith((".json", ".xml", ".txt", ".js", ".css", ".html", ".ico", ".svg", ".png", ".md", "_redirects", "_headers"))
                 else f"{path.strip('/')}/index.html".lstrip("/"), html)

    def put(self, name: str, content: str | bytes) -> None:
        """One file of the site; while an act is recorded, kept as well (ltlaw.reuse)."""
        data = content if isinstance(content, bytes) else content.encode()
        if reuse.Recording.now:
            reuse.Recording.now.files.append((name, data))
            data = reuse.as_printed(data)
        if reuse.MARK in data:
            raise RuntimeError(f"{name}: a day that moves every night was not printed (ltlaw.reuse)")
        p = self.out / name
        with reuse.unseen():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)

    def page(self, tpl: str, path: str, **ctx) -> None:
        ctx.setdefault("nav", self.nav("other"))
        canonical = self.base + path
        fetched = ctx.get("fetched")
        wm, rec = self.watermark, reuse.Recording.now
        always = rec and rec.moving  # both warnings in the kept page, each between its marks
        stale = fetched if fetched and (always or stale_for(self.day, fetched)) else None
        html = env.get_template(tpl).render(root=self.base, canonical=canonical, indexable=self.indexable,
                                            day=self.day, stale=stale, watermark=wm,
                                            register_lag=wm if wm and not ctx.get("eu") and (always or self.lagging) else None,
                                            **({"box": reuse.BOX} if always else {}), **ctx)
        self.write(path, html)
        # sitemap lastmod = the day what the page says last changed (D-100), ignoring dates that move every day
        eu_read = ctx.get("eu_checked") or (ctx.get("transposed") or {}).get("checked")  # re-read weekly (transposition)
        said = article_said(ctx) if tpl == "article.html" else None
        if rec:
            rec.pages.append((path, said and (said if any(m in said for m in reuse.MARKS.values()) else hashed(said)), eu_read))
        self.dated(path, hashed(reuse.as_printed(said)) if said else
                   said_hash(tpl, reuse.as_printed(html.encode()).decode(), ctx, [reuse.real(x) for x in (self.day, fetched, wm, eu_read) if x]))
        self.sitemap.append(canonical)  # always produced; robots.txt + noindex decide indexing

    def dated(self, path: str, h: str) -> None:
        """The page's day in the sitemap: today's when it says something else than the last time."""
        old = self.lastmod.get(path)
        if old and not old[0].startswith(SAID):  # a hash of the whole HTML (until 2026-12-23): its day stays
            self.lastmod[path] = [h, old[1]]
        elif not old or old[0] != h:
            self.lastmod[path] = [h, reuse.real(self.day)]

    def _lags(self) -> bool:
        reuse.saw("lagging")
        return self.lagging

    def _adopted_list(self, acts: list[dict]) -> list[dict]:
        """/pakeitimai/numatomi/: the adopted laws the open data lack (D-108), newest day first, by act, with the
        articles their titles name that have a page here."""
        days: dict[str, list[dict]] = {}
        for a in acts:
            for x in self.unpublished.get(a["abbr"], []):
                seg = a.get("seg", "str")
                arts = [{"n": n, "url": f"{a['url']}{seg}/{n}/"} for n in x["articles"] if (self.out / a["path"] / seg / n / "index.html").exists()]
                days.setdefault(x["adopted"], []).append({**x, "name": f"{a['tag']} – {a['name']}" if a.get("tag") else a["name"], "url": a["url"], "arts": arts})
        return [{"day": d, "laws": sorted(days[d], key=lambda r: (r["name"], r["draft"] or ""))} for d in sorted(days, reverse=True)]

    def changes_pages(self, events: list[dict], built: list[dict], areas: list[dict]) -> None:
        """/pakeitimai/ and each area's: what changed, for people (the Atom feeds hold the same for readers). After the
        night's events are known, so bin/nightly.py calls it after finish(); finish() has put the addresses in the sitemap."""
        acts = {b["abbr"]: {"name": f"{b['tag']} – {b['name']}" if b.get("tag") else b["name"], "url": b["url"]} for b in built}
        groups = [g for g in areas if g.get("slug")]

        def why(abbr: str, label: str | None, day: str) -> str | None:
            """A label uncertain because the Seimas passed a law whose text the open data lack: that vote's day."""
            days = sorted({x["adopted"] for x in unpublished.touching(self.unpublished.get(abbr, []), label or "") if x["adopted"] <= day})
            return f"Seimas {', '.join(days)} priėmė pakeitimą, kurio teksto atviruose duomenyse dar nėra" if days else None
        self.page("changes.html", "/pakeitimai/", page_title="Kas pasikeitė Lietuvos teisės aktuose – Atviri teisės aktai", jsonld=None, nav=self.nav("changes"),
                  description="Naujausi Lietuvos ir ES teisės aktų pakeitimai šioje svetainėje: nauji tekstai ir pasikeitusios žymos, pagal dienas ir sritis.",
                  group=None, days=CHANGES_DAYS, areas=groups, atom=f"{self.base}/atom.xml", n_adopted=sum(map(len, self.unpublished.values())),
                  digest=feeds.digest(events, self.base, self.day, acts, CHANGES_DAYS, areas=groups, why=why))
        for g in groups:
            self.page("changes.html", f"/sritis/{g['slug']}/pakeitimai/", page_title=f"{g['name']}: kas pasikeitė – Atviri teisės aktai", jsonld=None, nav=self.nav("changes"),
                      description=f"{g['name']}: naujausi teisės aktų pakeitimai, nauji tekstai ir pasikeitusios žymos, pagal dienas.",
                      group=g, days=CHANGES_DAYS, areas=groups, atom=f"{self.base}/sritis/{g['slug']}/atom.xml", picked=self.picked_of(g["slug"]),
                      digest=feeds.digest(events, self.base, self.day, acts, CHANGES_DAYS, set(g["acts"]), why=why))

    def picked_of(self, area: str) -> list[dict]:
        """The provisions an area's pages name (picked.py), of those built tonight and in force."""
        return picked.standing(picked.load().get(area, []), self.search_items, self.search_acts, self.base, STATE_LABEL["current"])

    def checkpoint(self) -> dict:
        """State before building one act, so a rejected build can be undone (bin/nightly.py)."""
        return {"sitemap": len(self.sitemap), "redirects": len(self.redirects), "items": len(self.search_items),
                "acts": len(self.search_acts), "aliases": dict(self.aliases), "alias_of": dict(self.alias_of),
                "upcoming": len(self.upcoming), "refs": len(self.refs), "signs": len(self.sign_facts), "lastmod": self.lastmod.track()}

    def rollback(self, cp: dict, act_dir: pathlib.Path | None) -> None:
        del self.sitemap[cp["sitemap"]:], self.redirects[cp["redirects"]:]
        del self.search_items[cp["items"]:], self.search_acts[cp["acts"]:], self.upcoming[cp["upcoming"]:]
        del self.search_stems[cp["items"]:], self.search_roots[cp["items"]:], self.refs[cp["refs"]:], self.sign_facts[cp["signs"]:]
        self.aliases, self.alias_of = cp["aliases"], cp["alias_of"]
        self.lastmod.undo(cp["lastmod"])
        if act_dir and act_dir.exists():
            import shutil
            inner = {pathlib.Path(self.out / d["path"]) for d in self.order_docs.get(act_dir.relative_to(self.out).as_posix() + "/", [])} - {act_dir}
            for p in list(act_dir.iterdir()) if inner else ():  # the order's other documents have their folders in here
                if p not in inner:
                    shutil.rmtree(p) if p.is_dir() else p.unlink()
            if not inner:
                shutil.rmtree(act_dir)

    def label(self, state: str, applies_from: str | None) -> str:
        if state == "pending" and getattr(self, "eu_act", False):  # an EU act in force, this article applies later (D-037)
            return f"Taikomas nuo {applies_from}"
        return STATE_LABEL[state].format(applies_from or "").strip()

    # -------------------------------------------------------------------------------------
    def act(self, scope_act: dict) -> dict:
        snap = source.latest_snapshot(scope_act["dokumento_id"])
        row = snap["row"]
        with reuse.unseen():
            fetched = reuse.moving("fetched", fetched_of(scope_act["dokumento_id"], snap))
        # [abbreviation typed to narrow ("" if none in use: a coined one could be an ordinary word), name, unit, cited as]
        self.search_acts.append(["" if scope_act.get("no_abbr") else scope_act["abbr"], scope_act["name"],
                                 UNITS[scope_act.get("unit", "straipsnis")]["short"], cite_of(scope_act)])
        self.act_index = len(self.search_acts) - 1
        reuse.saw("act:text")
        with reuse.unseen():
            text, origin = source.act_text(scope_act["dokumento_id"])
        srcs = self.sources_today[scope_act["abbr"]] = {
            "text": hashlib.sha1(text.encode()).hexdigest()[:12], "today": {},
            "eu_version": (row.get("eu_version") or row.get("tar_kodas")) if eurlex.is_eu(scope_act["dokumento_id"]) else None}
        act = parse(text, scope_act.get("document"))
        srcs["from"] = act.version_from
        act.prepared = origin.get("prepared")
        st = assess(act, scope_act, self.laws, self.day, source.first_seen(scope_act["dokumento_id"], act.version_from))
        self.eu_act = eurlex.is_eu(scope_act["dokumento_id"])
        if self.eu_act:  # from when each article applies: the act's final article (D-037)
            stages, notices = eurlex.application(act, self.day)
            for lab, (kind, when, note) in stages.items():
                s = st.articles.get(lab)
                if s is None or s.state == "repealed":
                    continue
                if kind == "pending":
                    s.state, s.applies_from, s.changes_on, s.reasons = "pending", when, when, [note]
                else:
                    s.part_pending, s.note = when, note
            st.notices += notices
            if scope_act.get("kind") == "Direktyva":
                st.notices.append("Tai direktyva: ji įpareigoja valstybes nares, o asmenims taikomi ją į nacionalinę teisę "
                                  "perkeliantys teisės aktai (Lietuvoje – žr. aktus, kurie ją įgyvendina).")
        if not eurlex.is_eu(scope_act["dokumento_id"]) and sum(EQUATION_ONLY.fullmatch(b.text.strip()) is not None
                                                               for x in act.main.articles for b in x.blocks) >= 3:
            st.notices.append(FORMULAS_NOTICE)
        not_yet, register_bad = apply_register_state(st, row, self.day, scope_act)
        meta = self.laws.meta
        # "Įstatymo „Dėl užsieniečių teisinės padėties“": the genitive is lower case (it is matched in titles)
        gen_cap = re.sub(r"„(\w)", lambda m: "„" + m.group(1).upper(), capitals_of(scope_act["genitive"], scope_act["name"]))
        is_eu = eurlex.is_eu(scope_act["dokumento_id"])
        info = ActInfo(scope_act["abbr"], scope_act["name"], gen_cap,
                       scope_act["number"], row["tar_kodas"], row["dokumento_id"],
                       eurlex.eurlex_url(row.get("eu_version") or row["tar_kodas"]) if is_eu else ETAR_ACT.format(row["dokumento_id"]),
                       re.sub(r"\s*\(?Tekstas svarbus EEE\.?\s*\)?\s*$", "", " ".join(row["pavadinimas"].split())) if is_eu else
                       law_title(scope_act["name"], row["pavadinimas"]),
                       dict(UNITS[scope_act.get("unit", "straipsnis")],
                            **({"amender": "įsakymas"} if scope_act.get("kind") == "Įsakymas" else {})))
        info.tag, info.cite = ("" if scope_act.get("no_abbr") else info.abbr), cite_of(scope_act)
        info.paren = f" ({info.tag})" if info.tag else ""
        if is_eu:  # D-037
            info.official_site, info.eu = "EUR-Lex", True
            info.number = f"{scope_act.get('kind') or 'Reglamentas'} {scope_act['number']}"  # "Reglamentas (ES) 2016/679"
            info.consolidation = "ES Leidinių biuro konsoliduota redakcija" if row.get("eu_version") else "Oficialiajame leidinyje paskelbtas tekstas"
        elif not act.version_from:  # never consolidated: the open data hold the act as adopted
            info.consolidation = "Priimtas teisės akto tekstas (suvestinės redakcijos atviruose duomenyse nėra)"
        # the Constitution was adopted by referendum (1992): no single body to name
        passed_by = None if info.abbr == "Konstitucija" else \
            (scope_act.get("issuer_nom") or "Lietuvos Respublikos Vyriausybė") if scope_act.get("adopted") else "Lietuvos Respublikos Seimas"
        if is_eu:
            passed_by = eurlex.adopted_by(row["pavadinimas"])
        elif scope_act.get("adopted"):  # rules approved by a Government resolution or a minister's order (D-033)
            ins = "įsakymu" if scope_act.get("kind") == "Įsakymas" else "nutarimu"
            info.full_title = (f"{scope_act['name']}, {approved_by(scope_act['name'])} {scope_act.get('issuer') or 'Lietuvos Respublikos Vyriausybės'} "
                               f"{source.lt_date(scope_act['adopted'])} {ins} Nr. {scope_act['number']}")
            word = "įsakymas" if ins == "įsakymu" else "nutarimas"
            who = scope_act.get("issuer") or "Lietuvos Respublikos Vyriausybės"
            info.approved_as = (word.capitalize(), f"{who[:1].upper()}{who[1:]} {source.lt_date(scope_act['adopted'])} {word} Nr. {scope_act['number']}")
        u = info.u
        base_path = "/" + source.act_path(scope_act, info.tar)
        global EU_ACT
        EU_ACT = is_eu
        IMAGES.clear()  # an EU act's images (formulas, figures: "[paveikslas N]" in its text) as files beside its pages
        for n, uri in (row.get("eu_images") or {}).items():
            if m := re.match(r"data:image/(\w+);base64,(.*)", uri, re.S):
                ext = {"jpeg": "jpg"}.get(m.group(1), m.group(1))
                self.put(f"{base_path.strip('/')}/img/{n}.{ext}", base64.b64decode(m.group(2)))
                IMAGES[n] = f"{base_path.rstrip('/')}/img/{n}.{ext}"
        version = version_words(act.version_from, act.version_to)
        common = dict(act=info, act_url=self.base + base_path, version=version, version_from=act.version_from or "", fetched=fetched, eu=is_eu,
                      started=st.started, ended_by=ended_by(act.header_notes, info.tar, self.by_tar) if st.expires else None)
        # an act that took effect by its own date, which the register's open data have not reached: the same fact for programs (additive)
        by_date = {"in_force_by_date": st.started} if st.started else {}
        # from when the act itself applies, not only its consolidation (D-099); None when the register's day isn't sure
        since = None if not_yet else starts.of_act(act, row, scope_act, self.day)
        common["since"] = starts.words(since, bool(st.expires and st.expires <= self.day))
        arts = act.main.articles
        # acronyms are the words this act itself writes in capitals in its text (PVM, ES, VMI)
        acr = {w for x in arts for b in x.blocks for w in re.findall(r"\b[A-ZĄČĘĖĮŠŲŪŽ]{2,4}\b", b.text)}
        acr |= long_acronyms(b.text for x in arts for b in x.blocks)
        sc = lambda t: sentence_case(t, acr)  # noqa: E731
        url = {a.label: f"{base_path}{u['seg']}/{a.label}/" for a in arts}
        # cross-reference links within this act: every article (point) and the anchors its page can carry
        link = Linker(self.base + base_path, u["seg"], {}, points=u["seg"] == "p",  # anchors: after today_map below
                      others=getattr(self, "others", None), sink=self.refs, eu=eurlex.is_eu(scope_act["dokumento_id"]),
                      name=" ".join([str(scope_act.get(k) or "") for k in ("name", "genitive", "kind")] + (eurlex.cited_names(scope_act) if is_eu else [])),
                      quoted={t: n for a in arts for t, n in quoted_blocks([b.text for b in a.blocks]).items()} if is_eu else None)

        # today's text from older consolidations (Suvestine): the register's only (D-037)
        today_map = {} if is_eu else find_today(act, st, scope_act["dokumento_id"], scope_act, self.laws, self.day)
        # the anchors each page will carry: today's recovered text where there is one, else the stored text
        link.anchors.update({a.label: {b.anchor for b in (today_map[a.label].article if a.label in today_map
                                                           else a.variant_on(self.day)).blocks if b.anchor} for a in arts})
        today_only = [] if is_eu else find_today_only(act, scope_act["dokumento_id"], scope_act, self.laws, self.day)
        if not is_eu:  # the raised digits of references, before anything is printed or compared
            stored = [v for a in arts for v in (a, *a.variants, *a.duplicates)]
            now_texts = [today_map[a.label].article if a.label in today_map else a.variant_on(self.day) for a in arts] + [x.article for x in today_only]
            own = pointed.own_names(scope_act["name"], [b.text for a in arts[:3] for b in a.blocks]) if link.points else None
            raise_texts(Raiser(link, pointed.genitives(scope_act["name"]), own,
                               {canonical(x.label, b.num) for x in [*stored, *now_texts] for b in x.blocks if b.num and "." in b.num}
                               if link.points else set()),
                        now_texts, [v for v in stored if not any(v is x for x in now_texts)])
        if register_bad or not_yet:
            today_map, today_only = {}, []
        elif not is_eu:
            mark_new(act, st, today_map, scope_act["dokumento_id"], scope_act, self.laws, self.day)
        # laws adopted by the Seimas that the open data do not hold yet (D-108): said on the articles they name; the label
        # stops saying "Galioja šiandien" once such a law may be in force and nothing here can tell
        adopted_news = [] if not_yet or st.expires and st.expires <= self.day else self.unpublished.get(scope_act["abbr"], [])
        adopted_news = [{**x, "what": unpublished.what(x, u["acc"])} for x in adopted_news]
        news_of = {k: hit for k in [*st.articles, *(x.article.label for x in today_only)] if (hit := unpublished.touching(adopted_news, k))}
        doubt = {k: why for k, hit in news_of.items()
                 if (why := [unpublished.reason(x, u["acc"]) for x in hit if unpublished.doubtful(x, self.day, self._lags())])}
        st.notices += unpublished.notices(adopted_news)
        # how recent changes apply (old contracts, pending cases, rights that begin later): the amending laws' own rules (D-110)
        apply_rules = {} if is_eu or u["seg"] != "str" or not_yet else applies.for_act(
            self.laws, scope_act, self.day, {a.label for a in arts}, {k: set(v) for k, v in link.anchors.items()})

        def seen_state(label: str) -> str:
            """The state an article's label shows: by the dates we hold, "unknown" when `doubt` has it."""
            state = st.articles[label].state
            state = "current" if label in today_map and state != "repealed" else state
            return "unknown" if state == "current" and label in doubt else state
        title_now = {k: list_title(v.article) for k, v in today_map.items() if st.articles[k].state != "repealed"}
        eu_impl = eu.implemented(act)
        eu_list = [{"celex": x.ref.celex if x.ref else None, "short": x.ref.short if x.ref else None,
                    "url": self.eu_on_site.get(x.ref.celex, x.ref.url) if x.ref else None, "kind": x.ref.kind if x.ref else None,
                    "entry": x.entry}
                   for x in eu_impl]
        for x, item in zip(eu_impl, eu_list):  # by when a directive had to be transposed, and what was reported (additive)
            if x.ref and (t := self.transposition.in_act(x.ref.celex, info.abbr, [law_key(r, meta) for r in x.added_by])):
                item["transposition"] = t
        # the act that added or last changed an article, when it also put a directive into the annex (D-096)
        annexed = {} if is_eu else self.transposition.annexed(info.abbr, [(x.ref.celex, [law_key(r, meta) for r in x.added_by]) for x in eu_impl if x.ref])
        annexing = self.transposition.by_article(annexed, [today_map[a.label].article if a.label in today_map else a.variant_on(self.day) for a in arts])
        eu_names = {x["celex"]: x for x in eu_list}
        eu_link = self.base + base_path + "#es"
        for x in eu_list:  # which Lithuanian acts transpose an EU act: shown on that act's page (D-037)
            if x["celex"]:
                mine = self.eu_implemented_by.setdefault(x["celex"], [])
                if not any(y["url"] == self.base + base_path for y in mine):
                    mine.append({"cite": info.cite, "name": info.name, "url": self.base + base_path})

        # beside the text: the nearest articles of the same lowest heading (chapter/section), two each way, and the link
        # to that heading in the act's contents; the whole list there, not on every page (pages are read whole, and paid for)
        page_list = contents_pages(arts)
        contents_at = {a.label: self.base + toc_path(base_path, hp) + (f"#{hid}" if hid else "")
                       for hp, sub in page_list for a, hid in heading_ids(sub)}

        def side_nav(i: int) -> dict:
            last = lambda a: a.path[-1] if a.path else None  # noqa: E731
            items = []
            for k in range(max(0, i - NEIGHBOURS), min(len(arts), i + NEIGHBOURS + 1)):
                x = arts[k]
                if last(x) is not last(arts[i]):
                    continue
                sx = st.articles[x.label]
                items.append({"pretty": x.num.pretty(), "title": title_now.get(x.label, list_title(x)), "url": self.base + url[x.label],
                              "current": k == i,
                              "state": seen_state(x.label), "state_label": self.label("unknown" if seen_state(x.label) == "unknown" else sx.state, sx.applies_from)})
            return self.nav("article", info.abbr, arts=items if len(items) > 1 else None, contents=contents_at[arts[i].label])

        # each provision's text in force today: what the others point to is quoted from it (pointed.py)
        now = {}
        for a in arts:
            if a.label not in doubt and st.articles[a.label].state != "repealed" and (a.label in today_map or st.articles[a.label].state == "current"):
                now[a.label] = today_map[a.label].article if a.label in today_map else a.variant_on(self.day)
        firsts = [b.text for a in arts[:3] for b in a.blocks]
        quoter = pointed.Quoter(link, {k: x.blocks for k, x in now.items()},
                                pointed.own_names(scope_act["name"], firsts) if link.points else None, display_text)

        def quoted(label: str, blocks: list[Block]) -> list[dict]:
            return [{**q, "name": pointed.named(q["label"], q["anchor"], link.points),
                     "url": self.base + url[q["label"]] + (f"#{q['anchor']}" if q["anchor"] else ""),
                     "text": raised(q["text"], [h for *_, h in link.spans(q["text"], q["label"])])}
                    for q in quoter.quotes(label, blocks)]

        # a short provision's page: its neighbours' words and the abbreviations given elsewhere (nearby.py). The pages of
        # the signposts' test stay as they were until it ends (D-102): a neighbour is often what a line points to
        now_text = {k: " ".join(display_text(b) for b in x.blocks if b.text and b.kind != "editorial") for k, x in now.items()}
        given = nearby.abbreviations(now_text)

        def beside(i: int, quotes: list[dict]) -> tuple[list[dict], list[dict]]:
            a = arts[i]
            if a.label not in now or (act_key, a.label) in self.sign_test:
                return [], []
            path = lambda x: x.path[-1] if x.path else None  # noqa: E731
            near = [x for x in arts[max(0, i - nearby.REACH):i + nearby.REACH + 1]
                    if x is not a and path(x) is path(a) and x.label in now and not any(q["label"] == x.label for q in quotes)]
            by = {x.label: x for x in near}
            # a point's own number stands beside its text already
            bare = lambda k, t: re.sub(r"^\d+[⁰¹²³⁴-⁹]*\.\s+", "", t) if u["nom"] == "punktas" else t  # noqa: E731
            return ([{"url": self.base + url[k], "pretty": by[k].num.pretty(), "title": now[k].title, "text": bare(k, t)}
                     for k, t in nearby.neighbours(now_text[a.label], [(x.label, now_text[x.label]) for x in near])],
                    [{"short": x, "url": self.base + url[k], "pretty": _pretty(k), "words": w} for x, k, w in nearby.used(now_text[a.label], a.label, given)])

        # where a provision that the coming whole new wording lacks went (moved.py)
        coming_text = None
        if act.version_from and act.version_from > self.day:
            new = {a.label: x for a in arts if not _article_repealed(x := a.variant_on(self.day))[0]}
            coming_text = moved.NewWording({k: [display_text(b) for b in x.blocks] for k, x in new.items()},
                                           [b.text for x in act.main.annexes for b in x.blocks], [x.title for x in new.values()])

        def moved_to(x: Article) -> dict | None:
            hit = coming_text and coming_text.find([display_text(b) for b in x.blocks], x.title)
            return hit and {**hit, "pretty": hit["label"] and _pretty(hit["label"]),
                            "url": hit["label"] and self.base + url[hit["label"]] + ("#nuo" if hit["label"] in today_map else "")}

        art_json: list[dict] = []
        from .ledger import fingerprint
        led = self.ledger_today[info.abbr] = {}
        # defined terms (a law's "Pagrindinės … sąvokos", a rule's definitions point): with their definition below each article that uses them (definitions.py)
        finder = definitions.Finder(definitions.terms_of(arts), {a.label: _plain(a) for a in arts}, definitions.terms_opened(now.values()))
        act_key = act_key_of(scope_act)  # = alias below
        assert act_key == api_key(act_alias(scope_act.get("slug"), info.name, info.abbr, info.tag))
        own_url = self.base + base_path
        ref_aliases = self.references.aliases(b.text for a in arts for b in a.blocks[:3])
        self.terms_total = getattr(self, "terms_total", 0) + len(finder.terms)
        used: dict[str, list[str]] = {}  # a defined term's URL -> the articles that use it (the concept graph, S11)
        explained = explain.load(act_key)
        ex_records = explain.published_records() if explained else {}  # plain-language explanations, labelled and audited (D-080)
        third = self.third.get(scope_act["dokumento_id"], [])  # others' findings about this act (D-081)
        third_labels = {x.label for x in arts}
        third_gone = {x.label for x in arts if _article_repealed(x)[0]} if third else set()
        cited = caselaw.by_label(self.caselaw.get(act_key, {}), third_labels)
        for i, a in enumerate(arts):
            s = st.articles[a.label]
            tt = today_map.get(a.label) if s.state != "repealed" else None
            stored_shown = a.variant_on(self.day)
            shown = tt.article if tt else stored_shown
            dated = "current" if tt else s.state  # by the dates we hold
            shown_state = seen_state(a.label)     # the label: "unknown" when an adopted law we cannot read may be in force
            future = None
            if tt and s.state == "pending":
                ch = _changes(tt.article.blocks, stored_shown.blocks)
                size = sum(len(b.text) for b in tt.article.blocks + stored_shown.blocks)
                future_repeal = _article_repealed(stored_shown)[0]
                sm = difflib.SequenceMatcher(None, " ".join(display_text(b) for b in tt.article.blocks).split(),
                                             " ".join(display_text(b) for b in stored_shown.blocks).split(), autojunk=False)
                other_article = (not future_repeal and sm.real_quick_ratio() < 0.3 or not future_repeal and sm.ratio() < 0.3) \
                    and (tt.article.title or "").lower() != (stored_shown.title or "").lower()
                future = {"applies_from": s.applies_from, "changes_on": s.changes_on, "changes": [] if other_article else ch,
                          "blocks": _blocks(stored_shown.blocks, meta) if size < 25000 or other_article else None,
                          "title": stored_shown.title, "other_article": other_article, "repealed": future_repeal,
                          # the coming consolidation has the same words (131 of 947 on 2026-12-22): not announced as a change
                          "same_text": not (ch or other_article or future_repeal),
                          "moved": moved_to(tt.article) if other_article else None}
                if ch and not (other_article or future_repeal):  # printed once: whole, or what changes (D-105)
                    future["text"] = newwording.coming(tt.article.blocks, stored_shown.blocks, display_text)
                    old_t, new_t = (sc(x.title or "").strip() for x in (tt.article, stored_shown))
                    if new_t and " ".join(old_t.split()).lower() != " ".join(new_t.split()).lower():
                        future["title_new"], future["title_was"] = new_t, old_t
            if tt:
                today_src = _today_source(tt)
            # the stored text's other wordings; not when today's text is a new wording (B47): the stored one is then
            # simply the old text, not a wording "in this text" (its history is on the dated pages)
            others = [] if tt and tt.origin == "new wording" else [v for v in [a, *a.variants] if v is not shown]
            label = self.label(shown_state, s.applies_from)
            gone, gone_on = _article_repealed(shown)
            repeal_on = gone_on if gone and gone_on and gone_on > self.day and dated == "pending" else None
            if repeal_on:
                label = f"Netenka galios {repeal_on}"
            text_from, text_to = (tt.version_from, tt.version_to) if tt else (act.version_from, act.version_to)
            path_titles = [f"{h.num if h.kind != 'dalis' or h.num[:1].isupper() else h.num.capitalize()} "
                           f"{h.kind}{(' ' + sc(h.title)) if h.title else ''}" for h in a.path]
            title = page_title_for(info, scope_act, u, a.num.pretty(), shown)
            # JSON-LD describes the text shown on the page: its consolidation date and legal force today
            ld = {"@context": "https://schema.org", "@type": "Legislation",
                  "name": f"{info.cite} {unit_name(u, a.num.pretty(), shown.title)}",
                  "legislationIdentifier": f"{info.number} {a.label} {u['short']}", "inLanguage": "lt",
                  "legislationJurisdiction": "EU" if is_eu else "LT", "url": self.base + url[a.label], "isBasedOn": info.etar_url,
                  "license": DATA_LICENSE, "legislationDateVersion": text_from,
                  "isPartOf": {"@type": "Legislation", "name": info.name, "legislationIdentifier": info.number,
                               "sameAs": info.etar_url}}
            if passed_by:  # who adopted the act (not who publishes this page: that is us, unofficially)
                ld["legislationPassedBy"] = {"@type": "GovernmentOrganization", "name": passed_by}
            force = {"current": "InForce", "pending": "NotInForce", "repealed": "NotInForce"}.get(shown_state)
            if force:
                ld["legislationLegalForce"] = f"https://schema.org/{force}"
            if repeal_on:
                ld.pop("legislationLegalForce", None)  # in force until repeal_on, but its text isn't shown here
            elif shown_state == "pending":
                ld["temporalCoverage"] = f"{s.applies_from}/.."
            note = ("" if tt or shown_state != dated or st.version_state == "current" or s.state != "current" else
                    f"vėlesnių šio {u['gen']} pakeitimų ši redakcija neapima" if st.version_state == "future"
                    else (NO_NEWER if act.version_to and act.version_to < self.day else "") + f"vėlesnių šio {u['gen']} pakeitimų neaptikta")
            ver = f"redakcija, galiojanti {self.day}" if shown_state == "current" else \
                f"redakcija nuo {text_from}" if tt and text_from else \
                f"redakcija nuo {act.version_from}" if act.version_from else "priimtas tekstas"
            # the next date on which this page's label stops being true (E1: app.js flips it on the day)
            # the first day this page's label stops being true: the first staged change, not the last
            changes_on = ((future["changes_on"] or future["applies_from"]) if dated == "current" and future else
                          repeal_on or (s.applies_from if shown_state == "pending" else None))
            if dated == "current" and not tt and s.changes_on:  # part dates, expiry, adopted later laws
                changes_on = min(x for x in (changes_on, s.changes_on) if x)
            fchange = (tt.status.future_change if tt and tt.status else None) if tt else s.future_change
            if dated == "current" and fchange:
                changes_on = min(x for x in (changes_on, fchange[0]) if x)
            if not changes_on and st.expires and st.expires > self.day:
                changes_on = st.expires
            if changes_on and shown_state == "current":
                ld["temporalCoverage"] = f"../{_day_before(changes_on)}"
            if changes_on:
                self.upcoming.append({"url": self.base + url[a.label], "act": info.abbr, "article": a.num.pretty(),
                                      "title": list_title(shown), "on": changes_on, "state_now": dated,
                                      "change": coming.kind(changes_on, dated, expires=st.expires, repeal_on=repeal_on,
                                                            future=future, future_change=fchange)})
            eu_here = [{"short": r.short, "url": self.eu_on_site.get(r.celex, r.url), "celex": r.celex,
                        **({} if is_eu else transposition.deadline_fields(self.transposition.rows.get(r.celex)))}
                       for r in eu.mentioned(shown)]
            annex_fact = self.transposition.article_fact(annexing[a.label], annexed, eu_names) if a.label in annexing and shown_state != "repealed" else None
            found_here = thirdparty.for_article(third, a.label, third_labels, third_gone, self.third_source) if third else []
            terms_here = [{"term": t.term, "url": self.base + url[t.label] + "#" + t.anchor, "definition": t.definition,
                           "short": _clip(t.definition, 280)}
                          for t in finder.found(a.label, _plain(shown)) if t.label in url]
            # sentences that say where this act's terms are defined (feedback P10): on the block, in the index, on the page
            by_ref = {}
            if shown_state != "repealed":
                for b in shown.blocks:
                    for r in self.references.find(b.text, ref_aliases):
                        r["acts"] = [x for x in r["acts"] if x["url"] != own_url]
                        if r["acts"] or r["not_on_site"] or r["also_other_acts"]:
                            by_ref.setdefault(b.anchor, []).append(r)
                            self.def_refs.append({"act": act_key, "cite": info.cite, "act_name": info.name, "label": a.label,
                                                  "number": a.num.pretty(), "anchor": b.anchor,
                                                  "url": self.base + url[a.label] + (f"#{b.anchor}" if b.anchor else ""), **r})
            refs_here = list({x["url"]: x for v in by_ref.values() for r in v for x in r["acts"]}.values())
            for t in terms_here:
                used.setdefault(t["url"], []).append(a.label)
            led[a.label] = (shown_state, fingerprint(shown))
            if tt:  # shown from another version than the stored text: which one (a new one taking over is no correction)
                srcs["today"][a.label] = tt.version_from
            art_json.append({
                "label": a.label, "pretty": a.num.pretty(), "title": shown.title, "url": self.base + url[a.label],
                "path": [{"kind": h.kind, "num": h.num, "title": h.title} for h in a.path],
                "status": {"state": shown_state, "label": label, "day": self.day, "repealed_from": repeal_on,
                           "future_change": {"from": fchange[0], "law": fchange[1], "certain": fchange[2]} if fchange else None,
                           "part_pending_from": None if tt else s.part_pending, "note": None if tt else s.note,
                           "label_valid_until": _day_before(changes_on) if changes_on else None,
                           "reasons": doubt.get(a.label, []) if dated == "current" else s.reasons,
                           **({"adopted_not_in_data": [{k: x[k] for k in ("adopted", "draft", "title", "vote")} for x in news_of[a.label]]} if a.label in news_of else {}),
                           "applies_from": s.applies_from if shown_state in ("pending", "repealed") else None, **by_date},
                "text": {"consolidation_valid_from": text_from, "consolidation_valid_to": text_to,
                         "source": tt.origin if tt else "Dokumentas"},
                "blocks": [{"kind": x["kind"], "anchor": x["anchor"], "text": x["text"], "notes": x["notes"],
                            **({"defined_by_reference": by_ref[x["anchor"]]} if x["anchor"] in by_ref else {}),
                            **({"images": {n: self.base + IMAGES[n] for n in eurlex.IMAGE.findall(x["text"]) if n in IMAGES}}
                               if "[paveikslas " in x["text"] else {})}
                           for x in _blocks(shown.blocks, meta)],
                "notes": [{"label": n.label, "refs": [{**r.__dict__, **({"vote": ADOPTED[r.nr]} if r.nr in ADOPTED else {})}
                                                       for r in n.refs]} for n in shown.notes],
                "future": {"applies_from": future["applies_from"], "changes_on": future["changes_on"],
                           "different_article": future["other_article"], "repealed": future["repealed"],
                           "title": future["title"], "blocks": [{"kind": b.kind, "anchor": b.anchor, "text": display_text(b)}
                                                                for b in stored_shown.blocks],  # 64¹, as today's (P8)
                           "changed_parts": _changed_parts(shown.blocks, stored_shown.blocks),
                           "same_text": future["same_text"]} if future else None,
                "other_versions": [{"valid_from": v.valid_from, "valid_to": v.valid_to, "blocks": [b.text for b in v.blocks]}
                                   for v in others],
                "eu_mentioned": eu_here, **({"eu_added_to_annex": annex_fact} if annex_fact else {}),
                **({"application_rules": apply_rules[a.label]} if a.label in apply_rules and shown_state != "repealed" else {}),
                "defined_terms": [{k: v for k, v in t.items() if k != "short"} for t in terms_here],
                "third_party_findings": found_here,
                "explanation": ({"ai_generated": True, "summary": ex["summary"], "written_on": ex["written_on"],
                                 "audited": ex["audited"], "audit": ex["audit"]} if (ex := explain.for_article(
                                     explained, a.label, printed_fingerprint(shown), shown_state, ex_records, self.day)) else None)})
            cite = f"{info.cite} {unit_name(u, a.num.pretty(), shown.title)} ({info.full_title}, {ver})."
            art_json[-1]["cite"] = cite
            self.search_items.append([self.act_index, a.label, list_title(shown), self.base + url[a.label], a.num.pretty(), label])
            if label != "Neteko galios" and not label.startswith("Neteko galios"):
                for d in definitions.definitions_in(shown):  # the site-wide definitions index (feedback S2)
                    self.def_rows.append({**d, "act": act_key, "cite": info.cite, "act_name": info.name, "label": a.label,
                                          "number": a.num.pretty(), "status": label,
                                          "url": self.base + url[a.label] + (f"#{d['anchor']}" if d["anchor"] else "")})
            self.search_stems.append(fulltext.stems(" ".join([shown.title or ""] + [b.text for b in shown.blocks])))
            self.search_roots.append(questions.counts(list_title(shown), [b.text for b in shown.blocks]))
            if (act_key, a.label) in self.sign_ends:
                self.sign_facts.append(((act_key, a.label), {"url": self.base + url[a.label], "cite": f"{info.cite} {a.num.pretty()} {u['short']}",
                                                             "fingerprint": printed_fingerprint(shown), "state": shown_state}))
            crumbs_ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Atviri teisės aktai", "item": self.base + "/"},
                {"@type": "ListItem", "position": 2, "name": info.name, "item": self.base + base_path},
                {"@type": "ListItem", "position": 3, "name": f"{a.num.pretty()} {u['nom']}"}]}
            fx = _facts(shown, meta) if shown_state != "repealed" else None  # per article: never carried over
            quotes = quoted(a.label, shown.blocks) if a.label in now else []
            near, short_for = beside(i, quotes) if shown_state == "current" else ([], [])
            side = side_nav(i)
            for it in side["arts"] or []:  # words that stand whole on the page are not said again beside it
                if (x := next((x for x in near if x["url"] == it["url"]), None)) is not None:
                    it["title"] = x["title"] or ""
            self.page("article.html", url[a.label], page_title=title, source_note=note, jsonld2=ld_json(crumbs_ld),
                      description=_description(shown, f"{info.cite} {a.num.pretty()} {u['short']} · {label}"),
                      cite=cite,
                      nav=side, eu_count=len(eu_list), eu_link=eu_link,
                      facts=fx,
                      practice=caselaw.block(cited.get(a.label, []), [fx["last"]["adopted"]] if fx else []),
                      etar_doc=ETAR_DOC,
                      explanation=explain.for_article(explained, a.label, printed_fingerprint(shown), shown_state, ex_records, self.day),
                      eu_mentioned=eu_here, eu_annex=annex_fact, defined_terms=terms_here, refs_here=refs_here,
                      pointed=quotes, near=near, short_for=short_for,
                      apply_rules=apply_rules.get(a.label) if shown_state != "repealed" else None,
                      findings=[f for f in found_here if f["tier"] == "patikrinta"], third_source=self.third_source, jsonld=ld_json(ld), expires=st.expires,
                      art={"pretty": a.num.pretty(), "title": shown.title, "label": a.label}, status=s if shown_state == dated or tt else with_changes(s, state="unknown"), status_label=label,
                      today_src=today_src if tt else None, future=future,
                      shown_state=shown_state, repeal_on=repeal_on, changes_on=changes_on, adopted_news=news_of.get(a.label), doubt=doubt.get(a.label) if dated == "current" else None,
                      future_change=fchange,
                      crumbs=path_titles, blocks=_blocks(shown.blocks, meta, link, a.label, record=True), art_notes=_refs(shown.notes, meta),
                      section_remarks=[f"{h.num} {h.kind}: {r}" for h in a.path for r in h.remarks],
                      other_variants=[{"period": f"Redakcija {('nuo ' + v.valid_from) if v.valid_from else ''}"
                                                 f"{(' iki ' + v.valid_to) if v.valid_to else ''}".replace("Redakcija  iki", "Redakcija iki"),
                                       "blocks": _blocks(v.blocks, meta, link, a.label)} for v in others]
                                     + [{"period": f"Kitas šio {u['gen']} tekstas, šaltinyje pateiktas be datų",
                                         "blocks": _blocks(v.blocks, meta)} for v in a.duplicates],
                      prev={"pretty": arts[i - 1].num.pretty(), "url": self.base + url[arts[i - 1].label],
                            "title": title_now.get(arts[i - 1].label, list_title(arts[i - 1]))} if i else None,
                      next={"pretty": arts[i + 1].num.pretty(), "url": self.base + url[arts[i + 1].label],
                            "title": title_now.get(arts[i + 1].label, list_title(arts[i + 1]))} if i + 1 < len(arts) else None,
                      **common)

        for x in today_only:
            path_u = f"{base_path}{u['seg']}/{x.article.label}/"
            pretty = x.article.num.pretty()
            src_ = _today_source(x)
            st_x = x.status
            x_dated = st_x.state
            if st_x.state == "current" and x.article.label in doubt:
                st_x.state, st_x.reasons = "unknown", doubt[x.article.label]
            x_state = st_x.state
            led[x.article.label] = (x_state, fingerprint(x.article))
            srcs["today"][x.article.label] = x.version_from
            if (act_key, x.article.label) in self.sign_ends:
                self.sign_facts.append(((act_key, x.article.label), {"url": self.base + path_u, "cite": f"{info.cite} {pretty} {u['short']}",
                                                                     "fingerprint": printed_fingerprint(x.article), "state": x_state}))
            lbl = self.label(x_state, st_x.applies_from)
            # its end: the stored future version's start, or its own known change (one value everywhere)
            x_changes = min([d for d in (act.version_from if act.version_from > self.day else None,
                                         st_x.changes_on if x_dated == "current" else None) if d] or [None])
            ld = {"@context": "https://schema.org", "@type": "Legislation", "name": f"{info.cite} {unit_name(u, pretty, x.article.title)}",
                  "legislationIdentifier": f"{info.number} {x.article.label} str.", "inLanguage": "lt", "legislationJurisdiction": "LT",
                  "url": self.base + path_u, "isBasedOn": info.etar_url, "license": DATA_LICENSE,
                  "legislationDateVersion": x.version_from}
            if x_state == "current":
                ld["legislationLegalForce"] = "https://schema.org/InForce"
                if x_changes:
                    ld["temporalCoverage"] = f"../{_day_before(x_changes)}"
            self.search_items.append([self.act_index, x.article.label, list_title(x.article), self.base + path_u, pretty, lbl])
            self.search_stems.append(fulltext.stems(" ".join([x.article.title or ""] + [b.text for b in x.article.blocks])))
            self.search_roots.append(questions.counts(list_title(x.article), [b.text for b in x.article.blocks]))
            self.upcoming.append({"url": self.base + path_u, "act": info.abbr, "article": pretty, "title": list_title(x.article), "on": x_changes, "state_now": x_dated,
                                  "change": "act_ends" if st.expires == x_changes else coming.kind(x_changes, x_dated, future_change=st_x.future_change)
                                  if st_x.changes_on == x_changes else "repealed"}) if x_changes and x_dated == "current" else None
            self.page("article.html", path_u, page_title=f"{info.cite} {unit_name(u, pretty, x.article.title)} | {info.name}",
                      description=_description(x.article), source_note="", cite=f"{info.cite} {unit_name(u, pretty, x.article.title)} "
                      f"({info.full_title}, {f'redakcija nuo {x.version_from}' if x.article.label in doubt else f'redakcija, galiojanti {self.day}'}).", nav=self.nav("article", info.abbr, contents=self.base + base_path),
                      eu_count=len(eu_list), eu_link=eu_link, eu_mentioned=[], jsonld=ld_json(ld), expires=st.expires,
                      art={"pretty": pretty, "title": x.article.title, "label": x.article.label}, status=st_x, status_label=lbl, today_src=src_, future=None,
                      shown_state=x_state, repeal_on=None, future_change=st_x.future_change, adopted_news=news_of.get(x.article.label), doubt=doubt.get(x.article.label),
                      changes_on=x_changes,
                      gone_from=act.version_from if act.version_from > self.day and x_state == "current" else None,
                      moved=moved_to(x.article) if x_state == "current" else None,
                      pointed=quoted(x.article.label, x.article.blocks) if x_state == "current" else [],
                      crumbs=[], blocks=_blocks(x.article.blocks, meta, link, x.article.label, record=True), art_notes=_refs(x.article.notes, meta),
                      other_variants=[], prev=None, next=None, **common)
            art_json.append({"label": x.article.label, "pretty": pretty, "title": x.article.title, "url": self.base + path_u, "path": [],
                             "status": {"state": x_state, "label": lbl, "day": self.day, "reasons": st_x.reasons,
                                        "label_valid_until": _day_before(x_changes) if x_changes else None,
                                        "future_change": {"from": st_x.future_change[0], "law": st_x.future_change[1],
                                                          "certain": st_x.future_change[2]} if st_x.future_change else None,
                                        **({"adopted_not_in_data": [{k: n[k] for k in ("adopted", "draft", "title", "vote")} for n in news_of[x.article.label]]} if x.article.label in news_of else {}),
                                        "not_in_stored_text": True},
                             "text": {"consolidation_valid_from": x.version_from, "consolidation_valid_to": x.version_to, "source": x.origin},
                             "blocks": _blocks(x.article.blocks, meta), "notes": _refs(x.article.notes, meta),
                             "future": None, "other_versions": [], "eu_mentioned": []})

        self.concepts += definitions.concepts(finder.terms, {r["url"]: r["definition"] for r in self.def_rows if r["act"] == act_key},
                                              lambda t: self.base + url[t.label] + "#" + t.anchor if t.label in url else None,
                                              used, act_key, info.cite)
        have = {a.label for a in arts} | {x.article.label for x in today_only}
        stubs = [n for n in st.added if n["label"] not in have]
        for n in {n["label"]: n for n in stubs}.values():
            path_u = f"{base_path}{u['seg']}/{n['label']}/"
            pretty = n["label"].split("-")[0] + ("".join("⁰¹²³⁴⁵⁶⁷⁸⁹"[int(c)] for c in n["label"].split("-")[1]) if "-" in n["label"] else "")
            why = f"šį {u['acc']} nuo {n['from']} įrašė {u['amender']} {nr_text(n['law'])}; jo teksto atviruose duomenyse dar nėra"
            st_x = type(next(iter(st.articles.values())))("unknown", [why])
            self.search_items.append([self.act_index, n["label"], "(teksto dar nėra)", self.base + path_u, pretty, self.label("unknown", None)])
            self.search_stems.append(set())
            self.search_roots.append("")
            self.page("article.html", path_u, page_title=f"{info.cite} {pretty} {u['nom']} | {info.name}",
                      description=f"{info.cite} {pretty} {u['nom']}: tekstas dar neparengtas atviruose duomenyse.", source_note="",
                      cite=None, nav=self.nav("article", info.abbr, contents=self.base + base_path), eu_count=0, eu_link=eu_link,
                      eu_mentioned=[], jsonld=None, expires=st.expires, art={"pretty": pretty, "title": "", "label": n["label"]}, status=st_x,
                      status_label=self.label("unknown", None), today_src=None, future=None, shown_state="unknown", repeal_on=None,
                      changes_on=None, gone_from=None, crumbs=[], blocks=[{"kind": "editorial", "text": f"Šio {u['gen']} teksto atviruose duomenyse dar nėra. Jį įrašė {u['amender']} {nr_text(n['law'])}, galiojantis nuo {n['from']}.", "anchor": None, "notes": []}],
                      art_notes=[], other_variants=[], prev=None, next=None, **common)
            art_json.append({"label": n["label"], "pretty": pretty, "title": None, "url": self.base + path_u, "path": [],
                             "status": {"state": "unknown", "label": self.label("unknown", None), "day": self.day, "reasons": [why]},
                             "text": {"source": None, "not_in_open_data": True, "added_by": n["law"], "from": n["from"]},
                             "blocks": [], "notes": [], "future": None, "other_versions": [], "eu_mentioned": []})
            art_json[-1]["status"]["not_in_stored_text"] = True

        for n in st.coming:  # no page of its own yet: the act's page names it and the law that adds it
            self.upcoming.append({"url": self.base + base_path, "act": info.abbr, "article": _pretty(n["label"]), "title": None, "on": n["from"],
                                  "state_now": "pending", "change": "added"})

        # table of contents, paginated by book when the act has books (CK)
        front = {a.label: today_map[a.label].article if a.label in title_now else a for a in arts}
        room = front_line(list(front.values()))

        def toc_items(articles: list[Article]) -> list[dict]:
            items = []
            for a, new in contents_order(articles):
                items += [{"kind": "heading", "depth": depth, "title": sc(h.title), "label": f"{h.num} {h.kind}", "id": hid}
                          for depth, h, hid in new]  # the ids: the side nav's outline, the article pages' links
                s = st.articles[a.label]
                items.append({"kind": "art", "depth": len(a.path), "url": self.base + url[a.label],
                              "pretty": a.num.pretty(), "title": list_title(front[a.label], room), "state": eff[a.label],
                              "state_label": self.label("unknown" if eff[a.label] == "unknown" else s.state, s.applies_from)})
                for h in a.gone_after:  # a repealed chapter or section, where the text has it
                    if h.title[-10:] <= self.day:
                        depth = max((k + 1 for k, x in enumerate(a.path) if x.rank < h.rank), default=0)
                        items.append({"kind": "heading", "depth": depth, "title": h.title, "label": f"{h.num} {h.kind}", "id": ""})
            return items

        eff = {x["label"]: x["status"]["state"] for x in art_json}
        counts = {k: sum(1 for x in eff.values() if x == k) for k in STATES}
        counts["changes_later"] = sum(1 for x in art_json if x["future"])
        # the annexes: from the consolidation in force today when the stored one is past or future and the open data
        # have today's (MPTMRT: the stored text ends 2025-11-30, today's annex 5 has an item 35 more); else the stored
        annex_list, ann_from, ann_to, ann_src = act.main.annexes, act.version_from, act.version_to, "Dokumentas"
        if not is_eu and st.version_state != "current" and act.main.annexes:
            r = _suvestine_valid_on(scope_act["dokumento_id"], self.day)
            other = parse(_with_header(r), scope_act.get("document")) if r else None
            if other and other.main.annexes:
                annex_list, ann_from, ann_to, ann_src = other.main.annexes, other.version_from, other.version_to, "Suvestine"
        ann_version = version_words(ann_from, ann_to)
        annex_key = dict(zip(map(id, annex_list), annex_keys([x.num for x in annex_list])))
        annexes = [{"url": self.base + f"{base_path}priedas/{annex_key[id(x)]}/", "label": annex_label(x),
                    "heading": annex_heading(x), "title": x.title} for x in annex_list]
        flags = st.act_level_flags

        # the act's legal basis ("Vadovaudamasi … įstatymo 17 straipsnio 1 dalies 5 punktu"): the article it was adopted
        # under lists it as a rule adopted under it (2026-12-14: GPMĮ 17 1 d. 5 p. did not list the business-trip rules;
        # 30/30 such links right in a blind sample of the ontology's basedOn edges, same resolver)
        if getattr(self, "others", None):
            root = self.base + base_path
            pre = [*act.main.preamble, *(l for sg in act.segments if sg.kind == "approval" for l in sg.preamble)]
            for line in pre:
                if re.search(r"vadovaudam|įgyvendindam|atsižvelgdam", line, re.I):
                    self.refs += [(root + "#pagrindas", url) for *_, url in self.others.find(line) if not url.startswith(root)]
        # what the act does, in the words of its first provision: only while that provision is in force today
        first = arts[0] if arts else None
        says = None
        if first is not None and first.label in now and eff.get(first.label) == "current" and not (st.expires and st.expires <= self.day):
            blocks = [b for b in now[first.label].blocks if b.kind in ("part", "para", "point", "sub") and b.text]
            says = purpose.says([_after_number(b) if i == 0 else display_text(b) for i, b in enumerate(blocks)])
        purpose_of = {"text": says, "url": self.base + url[first.label], "pretty": first.num.pretty()} if says else None
        order_docs = [d for d in self.order_docs.get("/".join(base_path.strip("/").split("/")[:2]) + "/", []) if "/" + d["path"] != base_path]
        transposed = self.transposition.directive(info.tar) if is_eu else None
        common["eu_checked"] = min((x["transposition"]["checked"] for x in eu_list if x.get("transposition")), default=None)
        if len(page_list) == 1:
            self.page("act.html", base_path, page_title=f"{info.name}{info.paren} – aktuali redakcija {u['ins_pl']}", jsonld=None,
                      description=act_description(info, u, says), purpose=purpose_of,
                      part_title=None, parts=None, toc=toc_items(arts), counts=counts, act_flags=flags, annexes=annexes, expires=st.expires,
                      preamble=act.main.preamble, header_notes=act.header_notes, approval=self._approval(act), order_docs=order_docs, notices=st.notices, implemented_by=self.eu_implemented_by.get(info.tar) if is_eu else None, transposed=transposed, today_only=[{"url": self.base + f"{base_path}{u['seg']}/{x.article.label}/", "pretty": x.article.num.pretty(),
                                                       "title": x.article.title} for x in today_only]
                      + [{"url": self.base + f"{base_path}{u['seg']}/{n['label']}/", "pretty": n["label"].replace("-", "^"),
                          "title": "(teksto dar nėra)"} for n in stubs], future_from=act.version_from,
                      eu_list=eu_list, nav=self.nav("act", info.abbr), **common)
        else:
            parts = []
            for hp, sub in page_list:
                p = toc_path(base_path, hp)
                label = ", ".join(f"{h.num} {h.kind}" for h in hp)
                ttl = " / ".join(sc(h.title) for h in hp)
                parts.append({"url": self.base + p, "label": label, "title": ttl, "n": len(sub)})
                self.page("act.html", p, page_title=f"{info.name}, {label} – {ttl}",
                          description=f"{info.name}{info.paren}, {label}: {u['gen_pl']} sąrašas.",
                          jsonld=None, part_title=label, parts=None, toc=toc_items(sub),
                          nav=self.nav("act", info.abbr, contents=self.base + base_path),
                          counts=counts, act_flags=flags, annexes=None, expires=st.expires, **common)
            self.page("act.html", base_path, page_title=f"{info.name}{info.paren} – aktuali redakcija {u['ins_pl']}", jsonld=None,
                      description=act_description(info, u, says), purpose=purpose_of,
                      part_title=None, parts=parts, toc=None, counts=counts, act_flags=flags, annexes=annexes, expires=st.expires,
                      preamble=act.main.preamble, header_notes=act.header_notes, approval=self._approval(act), order_docs=order_docs, notices=st.notices, implemented_by=self.eu_implemented_by.get(info.tar) if is_eu else None, transposed=transposed, today_only=[{"url": self.base + f"{base_path}{u['seg']}/{x.article.label}/", "pretty": x.article.num.pretty(),
                                                       "title": x.article.title} for x in today_only]
                      + [{"url": self.base + f"{base_path}{u['seg']}/{n['label']}/", "pretty": n["label"].replace("-", "^"),
                          "title": "(teksto dar nėra)"} for n in stubs], future_from=act.version_from,
                      eu_list=eu_list, nav=self.nav("act", info.abbr), **common)
        # the annexes are searchable and in the agents' API too, as "priedas-<n>" (2026-11-03: the meters that may be
        # verified by sampling are listed only in MPTMRT's annex 6); their status says that today's text is not checked
        annex_json = []
        for x, ax in zip(annex_list, annexes):
            short = sum(1 for b in x.blocks if len(b.text) < 25)
            x.flattened = len(x.blocks) >= 10 and short / len(x.blocks) > 0.4  # a table printed one cell per line
            a_url = self.base + f"{base_path}priedas/{annex_key[id(x)]}/"
            chs = annex_chapters(x.blocks) if sum(len(b.text) for b in x.blocks) > ANNEX_SPLIT_CHARS else []
            ch_list = [{"num": n, "title": t, "url": f"{a_url}skyrius/{n}/", "id": f"skyrius-{n}"} for _, n, t in chs]
            blocks = _blocks(x.blocks, meta)
            for (k, _, _), c in zip(chs, ch_list):
                blocks[k]["id"] = c["id"]
            self.page("annex.html", f"{base_path}priedas/{annex_key[id(x)]}/", page_title=f"{info.name} – {ax['heading']}",
                      description=_annex_description(ax["heading"], x), jsonld=None, annex=x, heading=ax["heading"], blocks=blocks, annex_today=ann_src == "Suvestine",
                      chapters=ch_list, nav=self.nav("annex", info.abbr, contents=self.base + base_path), **dict(common, version=ann_version))
            for j, ((k, n, t), c) in enumerate(zip(chs, ch_list)):  # each chapter on a page of its own, the whole annex stays
                end = chs[j + 1][0] if j + 1 < len(chs) else len(x.blocks)
                part = x.blocks[k:end]
                self.page("annex.html", f"{base_path}priedas/{annex_key[id(x)]}/skyrius/{n}/",
                          page_title=f"{info.name} – {ax['heading']}, {n} skyrius" + (f". {sentence_case(t)}" if t else ""),
                          description=_annex_description(f"{ax['heading']}, {n} skyrius", SimpleNamespace(title=t, blocks=part)), jsonld=None,
                          annex=x, heading=ax["heading"], blocks=_blocks(part, meta), annex_today=ann_src == "Suvestine",
                          chapter={**c, "whole": a_url, "count": len(chs), "prev": ch_list[j - 1] if j else None,
                                   "next": ch_list[j + 1] if j + 1 < len(ch_list) else None},
                          nav=self.nav("annex", info.abbr, contents=self.base + base_path), **dict(common, version=ann_version))
            alabel, a_path = f"priedas-{annex_key[id(x)]}", f"{base_path}priedas/{annex_key[id(x)]}/"
            annex_json.append({"label": alabel, "pretty": ax["label"], "title": x.title or x.header, "url": self.base + a_path,
                               "path": [], "status": {"state": "unknown", "label": ANNEX_LABEL, "day": self.day,
                                                      "note": ANNEX_NOTE + (" " + FLATTENED_NOTE if x.flattened else "")},
                               "text": {"consolidation_valid_from": ann_from, "consolidation_valid_to": ann_to, "source": ann_src},
                               "blocks": [{"kind": b.kind, "anchor": b.anchor, "text": display_text(b)} for b in x.blocks],
                               **({"chapters": [{"num": n, "title": t, "offset": k, "url": c["url"]}  # an agent's `offset` (D-069)
                                                for (k, n, t), c in zip(chs, ch_list)]} if chs else {}),
                               "cite": f"{info.cite} {ax['label']} ({info.full_title}" + (f", redakcija nuo {ann_from}" if ann_from else "") + ")."})
            self.search_items.append([self.act_index, alabel, x.title or x.header, self.base + a_path, ax["label"], ANNEX_LABEL])
            self.search_stems.append(fulltext.stems(" ".join([x.title or ""] + [b.text for b in x.blocks])))
            self.search_roots.append(questions.counts(x.title or x.header, [b.text for b in x.blocks]))

        data = self._json(info, act, st, row, fetched, art_json)
        if annex_list is not act.main.annexes:  # today's consolidation's annexes, as the pages show them
            data["annexes"] = [{"num": x.num, "header": x.header, "title": x.title, "blocks": [b.text for b in x.blocks], "history": x.history,
                                "status": "not checked", "consolidation_valid_from": ann_from, "consolidation_valid_to": ann_to} for x in annex_list]
        data["act"]["notices"] = st.notices
        data["act"] |= by_date
        if since:
            data["act"]["in_force_since"] = {"from": since["from"], "text": common["since"]}
        data["act"]["preamble"] = act.main.preamble
        data["act"]["header_notes"] = act.header_notes
        data["source"]["model"] = origin["origin"]
        data["eu_implemented"] = eu_list
        if transposed:
            data["transposition"] = transposed
        self.write(f"{base_path}data.json", json.dumps(data, ensure_ascii=False))
        # a small index for agents: every article with its status and URL, no text (CK's data.json is ~4 MB)
        self.write(f"{base_path}articles.json", json.dumps(
            {"unofficial": True, "act": data["act"], "status_day": self.day, "data_json": self.base + base_path + "data.json",
             **transposition.for_index(eu_list, transposed),
             "articles": [{"label": x["label"], "pretty": x["pretty"], "title": x["title"] or None, "url": x["url"],
                           "path": [f"{h['num']} {h['kind']}" for h in x.get("path") or []],
                           "state": x["status"]["state"], "status_label": x["status"]["label"],
                           "label_valid_until": x["status"].get("label_valid_until"),
                           "future_change_from": (x["status"].get("future_change") or {}).get("from")} for x in art_json],
             "annexes": [{"label": x["label"], "pretty": x["pretty"], "title": x["title"], "url": x["url"],
                          "status_label": ANNEX_LABEL} for x in annex_json]},
            ensure_ascii=False, separators=(",", ":")))
        # an act with no abbreviation in use gets its name as the alias (/viesuju-istaigu-istatymas/), not the key
        alias = act_alias(scope_act.get("slug"), info.name, info.abbr, info.tag)
        if alias in self.aliases:
            raise SystemExit(f"URL alias /{alias}/ used by both {self.aliases[alias]} and {info.abbr}: set `slug:` in the seed")
        self.aliases[alias] = info.abbr
        self.alias_of[info.abbr] = alias
        # the agents' API (D-028), under the act's key, not its alias: twelve acts have a slash in theirs ("(PCB/PCT)",
        # "(ES) 2021/887"), and programs that found them could not read them (2026-12-23)
        api_chunks = api.write_act(self.write, api_key(alias), art_json + annex_json)
        self.redirects.append(f"/{alias}/:n {base_path}{info.u['seg']}/:n/ 301")
        self.redirects.append(f"/{alias} {base_path} 301")
        # the bare alias ("/dk/") lands on "<act>/str/" through the account's Bulk Redirects (bin/cf_redirects.py): ACT_RULES
        return {"url": self.base + base_path, "path": base_path.lstrip("/"), "name": info.name, "abbr": info.abbr, "eu": is_eu, "tag": info.tag, "cite": info.cite, "unit": info.u["nom"], "seg": info.u["seg"],
                "n": len(arts), "counts": counts,
                "data_json": self.base + base_path + "data.json", "articles_json": self.base + base_path + "articles.json",
                "tar_kodas": info.tar, "number": info.number, "official_url": info.etar_url,
                "names": ACT_NAMES.get(info.abbr), "genitive": scope_act.get("genitive"),
                **({"kind": scope_act.get("kind", "Nutarimas"), "issuer": scope_act["issuer"]} if scope_act.get("issuer") else {}),
                "consolidation_valid_from": act.version_from, "consolidation_valid_to": act.version_to,
                "eu_implemented": len(eu_list), "fetched": fetched, "alias": self.base + f"/{alias}/",
                "expires": st.expires, **by_date, "unexplained": st.unexplained, "rewrites": [w for w, _ in act.rewrites], "restated": act.restated,
                "labels": [x.label for x in arts], "pages": len(art_json), "api_chunks": api_chunks,
                "origin": origin["origin"], "instead_of": origin.get("instead_of"), "today_only": len(today_only),
                "notices": st.notices, "tail_lines": sum(len(sg.tail) for sg in act.segments),
                "dropped_lines": len(dropped_lines(text, act, excluded := [])),
                "excluded_lines": len(excluded),  # signatures and old amendment histories, never shown
                "corrupt_chars": [x["label"] for x in art_json
                                  if any(re.search(r"\w\?\w|\ufffd", b["text"]) for b in x["blocks"])],
                "example": {"url": self.base + url[arts[min(51, len(arts) - 1)].label] + "#d2",
                            "label": f"{info.cite} {arts[min(51, len(arts) - 1)].num.pretty()} str. 2 dalis"}}

    def _approval(self, act: Act) -> list[dict]:
        """The approval law of a code ("… kodekso patvirtinimo, įsigaliojimo ir įgyvendinimo įstatymas"): its
        articles, shown on the code's contents page. They are law too (e.g. DK's entry provisions)."""
        pre = [{"label": "", "title": "", "blocks": list(seg.preamble), "notes": []}
               for seg in act.segments if seg.kind == "approval" and seg.preamble]  # a resolution's "Vadovaudamasi … nutaria:"
        return pre + [{"label": a.num.pretty(), "title": a.title, "blocks": [display_text(b) for b in a.blocks],
                 "notes": [f"{n.label}: " + ", ".join(r.nr for r in n.refs) for n in a.all_notes()]
                 if hasattr(a, "all_notes") else [f"{n.label}: " + ", ".join(r.nr for r in n.refs) for n in a.notes]}
                for seg in act.segments if seg.kind == "approval" for a in seg.articles]

    def _json(self, info: ActInfo, act: Act, st: ActStatus, row: dict, fetched: str, articles: list[dict]) -> dict:
        """The act as data, article by article exactly as the pages show it: `blocks` is the text
        shown, `status` its state on `status.day`, `future` an adopted later text (if any)."""
        return {"unofficial": True,
                "notice": "Neoficialus tekstas. Oficialiai skelbiama tik Teisės aktų registre (e-tar.lt).",
                "source": {"dataset": "https://data.gov.lt/datasets/2613/", "license": "CC BY 4.0", "license_url": DATA_LICENSE,
                           "publisher": "Lietuvos Respublikos Seimo kanceliarija", "fetched": fetched,
                           "official_url": info.etar_url},
                "act": {"abbr": info.abbr, "name": info.name, "number": info.number, "tar_kodas": info.tar,
                        "dokumento_id": info.doc, "consolidation_valid_from": act.version_from,
                        "consolidation_valid_to": act.version_to, "version_state_today": st.version_state,
                        "repealed_from": st.expires,
                        **({"ended_by": e} if st.expires and (e := ended_by(act.header_notes, info.tar, self.by_tar)) else {})},
                "laws_in_force_not_in_text": st.missing,
                "explain": DATA_EXPLAIN,
                "articles": articles,
                "approval_law": self._approval(act),
                "annexes": [{"num": x.num, "header": x.header, "title": x.title, "blocks": [b.text for b in x.blocks],
                             "history": x.history, "status": "not checked"}  # annexes get no label (feedback S12)
                            for x in act.main.annexes]}

    def decision_pages(self, fetched: str) -> None:
        """The energy regulator's electricity decisions (D-034): /vert/ and one page per decision; JSON for agents."""
        from markupsafe import Markup, escape

        from . import decisions
        rows = source.decision_rows()
        if not rows:
            return
        ds = decisions.build(rows, self.day)
        etar = lambda d: ETAR_ACT.format(d["dokumento_id"])  # noqa: E731
        by_series: dict[str, list[dict]] = {}
        for d in ds:
            d["url"] = f"{self.base}/vert/{d['tar_kodas']}/"
            d["etar"] = etar(d)
            d["company"] = (re.search(r"(?:AB|UAB|akcinės bendrovės|uždarosios akcinės bendrovės)\s*„([^“]+)“|(LITGRID AB)", d["pavadinimas"]) or [None, None, None])
            d["company"] = (d["company"][1] or d["company"][2] or "") if d["company"][0] else ""
            if d["series"]:
                by_series.setdefault(d["series"], []).append(d)
        # citations in a decision's text ("… 2015 m. sausio 15 d. nutarimu Nr. O3-3 …") → the rules' pages or other decisions
        rules = {f"{a['number']}/{a['adopted']}": a["url"] for a in self.acts_meta if a.get("adopted") and a.get("issuer")}
        targets = {f"{d['atv_dok_nr']}/{d['priimtas']}": d["url"] for d in ds} | rules  # the rules' own pages win
        months = {m: i + 1 for i, m in enumerate(source._GEN_MONTHS)}
        cite = re.compile(r"(\d{4}) m\. (\w+) (\d{1,2}) d\. (nutarim\w*|įsakym\w*) Nr\. ?([\w-]+(?:/[\w-]+)*)")

        def linked(line: str, d: dict) -> Markup:
            spans = []
            for m in cite.finditer(line):
                if m.group(2) not in months:
                    continue
                url = targets.get(f"{m.group(5)}/{m.group(1)}-{months[m.group(2)]:02d}-{int(m.group(3)):02d}")
                if url:
                    spans.append((m.start(), m.end(), url))
            # "Lietuvos Respublikos elektros energetikos įstatymo 9 straipsnio" → that article (xref.Others): today's
            # text for a decision that applies now; for an older one the article as it was on its adoption day (dated
            # pages: since 2020); before 2020 no link, as today's article can say something else
            here = f"{self.base}/vert/{d['tar_kodas']}/"
            self.refs += [(here, url) for *_, url in spans]  # the rules and decisions it cites (D-036)
            for a, b, url in (self.others.find(line) if getattr(self, "others", None) else []):
                self.refs.append((here, url))  # the article itself, whatever the page links to (D-036)
                if d["label"]["state"] in ("current", "pending"):
                    spans.append((a, b, url))
                elif d["priimtas"] >= "2020-01-01":
                    spans.append((a, b, f"{self.base}/kaip-buvo/?u={url[len(self.base):]}&data={d['priimtas']}"))
            out, last = [], 0
            for a, b, url in sorted(spans):
                if a < last:
                    continue
                out += [escape(line[last:a]), Markup(f'<a href="{escape(url)}">{escape(line[a:b])}</a>')]
                last = b
            return Markup("").join(out + [escape(line[last:])])
        for d in ds:
            self.decision_info[f"{self.base}/vert/{d['tar_kodas']}/"] = {"title": d["pavadinimas"], "number": d["atv_dok_nr"],
                                                                         "adopted": d["priimtas"], "status": d["label"]["text"]}
            text = source.decision_text(d["dokumento_id"])
            lines = [linked(l.strip(), d) for l in (text or "").split("\n") if l.strip()]
            series = sorted(by_series.get(d["series"] or "", []), key=lambda x: x["priimtas"], reverse=True) if d["series"] else []
            self.page("decision.html", f"/vert/{d['tar_kodas']}/", page_title=f"VERT nutarimas Nr. {d['atv_dok_nr']} ({d['priimtas']}) | Atviri teisės aktai",
                      jsonld=None, description=f"{d['pavadinimas'][:150]} – Valstybinės energetikos reguliavimo tarybos nutarimas; būsena: {d['label']['text']}.",
                      d=d, lines=lines, series=series, fetched=fetched, rules_url=rules.get(d["key"]))
        sectors = []
        for sec, name in decisions.SECTORS.items():
            mine = [d for d in ds if d["sector"] == sec]
            now = [d for d in mine if d["label"]["state"] in ("current", "pending")]
            reg = [d for d in mine if d["label"]["state"] == "register"]
            groups: dict[str, list[dict]] = {}
            for d in now:
                groups.setdefault(d["company"] or "Bendri sprendimai", []).append(d)
            order = sorted(groups, key=lambda c: (c == "Bendri sprendimai", c != "Energijos skirstymo operatorius", c))
            self.page("vert.html", f"/vert/{sec}/", page_title=f"VERT sprendimai: {name.lower()} – kainos ir tarifai",
                      jsonld=None, description=f"Valstybinės energetikos reguliavimo tarybos nutarimai ({name.lower()}): kurie taikomi šiandien, kurie ankstesni.",
                      sector=name, groups=[(c, groups[c]) for c in order], register=reg, n=len(mine), fetched=fetched)
            sectors.append({"slug": sec, "name": name, "n": len(mine), "now": len(now)})
        self.page("vert_index.html", "/vert/", page_title="Energetikos reguliavimo tarybos (VERT) sprendimai – elektra, dujos, šiluma",
                  jsonld=None, description="Valstybinės energetikos reguliavimo tarybos nutarimai dėl elektros, gamtinių dujų ir šilumos kainų, tarifų ir įkainių: kurie taikomi šiandien.",
                  sectors=sectors, fetched=fetched)
        self.write("/api/v1/vert.json", json.dumps({
            "unofficial": True, "status_day": self.day, "notice": "Labels are this site's reading of each decision's title and series; "
            "the register keeps every decision 'in force'. Price tables are annexes on e-tar.lt only.",
            "decisions": [{k: d.get(k) for k in ("atv_dok_nr", "priimtas", "isigalioja", "pavadinimas", "galioj_busena", "sector", "series", "url", "etar")}
                          | {"label": d["label"], "changed_by": [{"number": c["atv_dok_nr"], "adopted": c["priimtas"]} for c in d["changed_by"]]}
                          for d in ds]}, ensure_ascii=False, separators=(",", ":")))

    def _validation(self) -> dict | None:
        vdir = source.VALIDATION
        try:
            cur = json.loads((vdir / "currency.json").read_text())
            scp = json.loads((vdir / "scope.json").read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return None
        rows = []
        for abbr, c in cur["acts"].items():
            if c.get("original_only"):  # never consolidated: nothing on e-tar to compare with, so not "compared"
                continue
            sc = scp["acts"].get(abbr, {})
            rows.append({"abbr": abbr, "articles": c["articles"], "text_diff": sc.get("text_diff", "–"),
                         "current_ok": c.get("current_ok", 0), "flagged": c.get("flagged", c["articles"]),
                         "silent": c.get("silent_errors", c.get("current", 0)), "day": c.get("day", cur["day"])})  # not in force yet: all flagged, "current" are errors
        bt = None
        if (vdir / "backtest_history.json").exists():
            t = json.loads((vdir / "backtest_history.json").read_text())
            # wrong "Galioja šiandien" only (the list also holds articles called repealed while in force)
            wrong = sum(1 for x in t.get("silent", []) if x.get("said", "current") == "current")
            n = t["totals"].get("current_ok", 0) + wrong
            lt = lambda x: f"{x:,}".replace(",", "\u00a0").replace(".", ",")  # noqa: E731  Lithuanian: 120 319; 0,22
            bt = {"period": t["period"], "situations": lt(t["totals"].get("articles", 0)), "pairs": t["totals"].get("pairs", 0),
                  "silent": wrong, "silent_pct": lt(round(100 * wrong / max(n, 1), 2)),
                  "false_pct": lt(round(100 * t["totals"].get("false_alarm", 0) / max(t["totals"].get("articles", 1), 1), 1))}
        # rolling validation (bin/validate_rolling.py) checks a slice at a time: say the span of the checks
        first = cur.get("first_day") or cur["day"]
        return {"day": cur["day"], "days": cur["day"] if first == cur["day"] else f"{first}–{cur['day']}", "rows": rows, "compared": sum(r["articles"] for r in rows), "backtest": bt,
                "text_diffs": sum(r["text_diff"] for r in rows if isinstance(r["text_diff"], int)),
                "silent": cur["silent_errors"]}

    # where render.py's own blocks go on a built page: "Ką dar patikrinti" (article/point) and "Pastebėjimai" (act);
    # inserted just before the marker, which stays (UX redesign 2026-12: the layout may move, the marker moves with it)
    CHK_MARK = "<!--ctx:patikrinti-->"
    OBS_MARK = "<!--act:obs-->"
    REL_STUB = re.compile(r'<details class="rel" id="kur-minimas" hidden (data-rel-act="[^"]*" data-rel-n="[^"]*")><summary>([^<]*)</summary><div></div></details>')
    REL_MARK = "<!--onpage:rel-->"  # the side panel's "Šiame puslapyje" list: a line for the filled list
    # what an article's references are for, shown on its page (D-075): only roles whose hand check reached ≥ 95%
    #; (role, heading, what this article says of it, what the other says of this one)
    PAGE_ROLES: tuple = ("deadline",)  # fresh hand check 12-17 (seed 777001): deadline 50/50; the rest 66–90%
    ROLE_TEXT = {"exception": ("Išimtys", "išimtys nurodytos ten", "daro išimtį šiai nuostatai"),
                 "applies": ("Taikoma kartu", "taikomos jo nuostatos", "taiko šią nuostatą"),
                 "procedure": ("Tvarka", "tvarka nustatyta ten", "nustato tvarką pagal šią nuostatą"),
                 "deadline": ("Terminai", "terminas nustatytas ten", "nurodo šios nuostatos terminą"),
                 "requirements": ("Reikalavimai ir sąlygos", "reikalavimai nustatyti ten", "taiko šios nuostatos reikalavimus"),
                 "definition": ("Sąvokos", "sąvoka apibrėžta ten", "vartoja čia apibrėžtą sąvoką"),
                 "cases": ("Atvejai", "atvejai išvardyti ten", "remiasi čia išvardytais atvejais"),
                 "basis": ("Pagrindas", "remiamasi juo", "remiasi šia nuostata"),
                 "sanction": ("Atsakomybė", "atsakomybė nustatyta ten", "nustato atsakomybę pagal šią nuostatą")}
    REL_CAP = (("Priimti vadovaujantis šiuo straipsniu", 10), ("Mini kiti teisės aktai", 10), ("Mini reguliuotojo sprendimai", 5),
               ("Mini kiti šio akto straipsniai", 10))

    def _static_obs(self, obs: dict[str, list], acts: list[dict]) -> None:
        """Our rule-made observations about an act (D-075), on its page under the strip: what the texts show, in fixed
        words, with the evidence links; never a legal conclusion."""
        by_key = {a["alias"].rstrip("/").rsplit("/", 1)[-1]: a for a in acts}
        for key, items in obs.items():
            a = by_key.get(key)
            if not a or not a["url"].startswith(self.base):
                continue
            p = self.out / a["url"][len(self.base):].strip("/") / "index.html"
            try:
                page = p.read_text()
            except FileNotFoundError:
                continue
            if self.OBS_MARK in page:  # the act page says where (2026-12 layout); else under the strip, as before
                at = page.find(self.OBS_MARK) - 6
            else:
                at = page.find("</div>", page.find('<div class="strip">'))
                if at < 0 or '<div class="strip">' not in page:
                    continue
            li = "".join(f'<li>{escape(o["text"])} <a href="{escape(o["evidence"][0]["url"])}">{escape(o["evidence"][0]["cite"])} '
                         f'{escape(o["evidence"][0]["label"])} str.</a></li>' for o in items)
            box = (f'\n<div class="box box-unknown" id="pastebejimai"><strong>Pastebėjimai</strong><ul>{li}</ul>'
                   '<p class="aka">Nustatyta pagal taisykles iš teisės aktų tekstų (ne teisinė išvada). Tikrinkite e-tar.lt.</p></div>')
            p.write_text(page[:at + 6] + box + page[at + 6:])

    def _signposts(self) -> None:
        """The checked lines that say who should read on (signposts.py), above the text: once every act is built, since a
        line depends on the text and state of both its ends."""
        facts, shown, gone = dict(self.sign_facts), 0, 0
        for x in self.signs:
            lines = signposts.standing(x, facts)
            gone += len(x["lines"]) - len(lines)
            if x["arm"] != "shown" or not lines:
                continue
            p = self.out / facts[x["act"], x["label"]]["url"][len(self.base):].strip("/") / "index.html"
            page = p.read_text()
            assert self.CHK_MARK in page, f"no place for signposts on {p}"
            p.write_text(page.replace(self.CHK_MARK, signposts.html(lines) + self.CHK_MARK, 1))
            shown += 1
        if self.signs:
            print(f"signposts: on {shown} pages; {gone} lines rest (a text or a state changed)")
            if unseen := sorted(self.sign_ends - facts.keys()):  # no page reported its text: gone from the site, or a page path that forgot to
                print(f"signposts: no text seen for {len(unseen)} provisions: {unseen[:5]}")

    def _static_rel(self, incoming: dict[str, dict]) -> list[str]:
        """What cites an article, in its page's HTML (D-067): assistants read pages without running scripts, so the list
        app.js loaded on opening (D-049) never reached them, nor the rule that implements an article or the provision
        that makes an exception to it. A capped list (other acts first); when cut, app.js still loads the longer one."""
        done = 0
        for url, inc in incoming.items():
            if not url.startswith(self.base):
                continue
            p = self.out / url[len(self.base):].strip("/") / "index.html"
            try:
                page = p.read_text()
            except FileNotFoundError:
                continue
            m = self.REL_STUB.search(page)
            if not m:
                continue
            by = inc["by"]
            basis = lambda x: x.get("label") == "" and x.get("part") == "pagrindas"  # noqa: E731  adopted under it (its preamble)
            checks = []  # "Ką dar patikrinti": the acts adopted under it, then the references whose role passed the hand check
            impl = [x for x in by if basis(x)]
            if impl:
                li = "".join(f'<li><a href="{escape(x["url"])}">{escape(x["title"] if len(x["title"]) <= 160 else x["title"][:159].rsplit(" ", 1)[0] + " …")}</a></li>'
                             for x in impl[:5])
                more = f'<p class="aka">Rodoma 5 iš {len(impl)}; kiti – žemiau.</p>' if len(impl) > 5 else ""
                checks.append(f'<h3 class="chk-h3">Priimti vadovaujantis šiuo straipsniu</h3><ul>{li}</ul>{more}')
            for role in self.PAGE_ROLES:
                head, mine, theirs = self.ROLE_TEXT[role]
                xs = [(x, mine) for x in inc.get("out", []) if x.get("role") == role] + \
                     [(x, theirs) for x in by if x.get("role") == role and not basis(x)]
                if xs:
                    unit = lambda x: " p." if "/p/" in x["url"] else " str." if "/str/" in x["url"] else ""  # noqa: E731
                    li = "".join(f'<li><a href="{escape(x["url"])}">{escape(" ".join(filter(None, [x.get("cite"), x.get("number") or x.get("label")])) + unit(x))}'
                                 f'</a> – {w}</li>' for x, w in xs[:6])
                    checks.append(f'<h3 class="chk-h3">{head}</h3><ul>{li}</ul>')
            groups = [[x for x in by if basis(x)], [x for x in by if x.get("act") and x["act"] != inc["act"] and not basis(x)],
                      [x for x in by if x.get("kind") == "decision"], [x for x in by if x.get("act") == inc["act"] and not basis(x)]]
            # its own block above the collapsed list: open, so people see it, and never replaced by app.js's longer list
            roles_shown = any(self.ROLE_TEXT[r][0] in c for r in self.PAGE_ROLES for c in checks)
            chk = ('\n<div class="notes chk" id="patikrinti"><h2 class="chk-h">Ką dar patikrinti</h2>' + "".join(checks) +
                   ('<p class="aka">Nuorodų paskirtis nustatyta automatiškai pagal žodžius šalia nuorodos; tikrinkite patys.</p>'
                    if roles_shown else "") + "</div>") if checks else ""
            if chk:  # near the top, under the status strip: a fetcher that reads only the start of a long page still gets it
                if self.CHK_MARK in page:  # the template says where (2026-12 layout)
                    at = page.find(self.CHK_MARK) - 6
                else:
                    at = page.find("</div>", page.find('<div class="strip">'))
                    facts = page.find('<p class="facts">', at)  # after the one-line facts, which belong to the strip
                    if facts > 0 and page[at + 6:facts].strip() == "":
                        at = page.find("</p>", facts) + 4 - 6
                if '<div class="strip">' in page and at > 0:
                    page = page[:at + 6] + chk + page[at + 6:]
                    m = self.REL_STUB.search(page)
                chk = ""
            body, cut = [], False
            over = lambda x: str(x.get("status") or "").startswith(("Neteko", "Įsigalios", "Dar "))  # noqa: E731  not in force: said below
            above = {x["url"] for x in impl[:5] if not x.get("quote") and not over(x)}  # already in "Ką dar patikrinti": not named twice
            for (title, cap), items in zip(self.REL_CAP, groups):
                if not items:
                    continue
                cut = cut or len(items) > cap
                def text(x: dict) -> str:  # a rule set's citation form may be its whole name: 160 characters at most
                    t = x["title"] if x.get("kind") == "decision" or basis(x) else " ".join(
                        filter(None, [x.get("cite"), x.get("number") or x.get("label")])) + (". " + x["title"] if x.get("title") else "")
                    return t if len(t) <= 160 else t[:159].rsplit(" ", 1)[0] + " …"
                items = sorted(items, key=lambda x: not x.get("limits"))  # a sentence that limits or forbids comes first
                li = "".join(f'<li><a href="{escape(x["url"])}{"#" + escape(x["part"]) if x.get("quote") and x.get("part") else ""}">{escape(text(x))}</a>'
                             + (f' ({escape(x["status"][:1].lower() + x["status"][1:])})' if over(x) else "")
                             + (f'<span class="rq">„{escape(x["quote"])}“</span>' if x.get("quote") else "") + "</li>"
                             for x in items[:cap] if not (basis(x) and x["url"] in above))
                said = ' – <a href="#patikrinti">' + ("pirmieji " if li else "") + "išvardyti viršuje</a>" if above and basis(items[0]) else ""
                more = f'<p class="aka">Rodoma {cap} iš {len(items)}.</p>' if len(items) > cap else ""
                body.append(f"<p><strong>{title} ({len(items)})</strong>{said}</p>" + (f"<ul>{li}</ul>" if li else "") + more)
            if not body:
                if checks:  # the block went in under the strip; the list below has nothing
                    p.write_text(page)
                continue
            body.append('<p class="aka">Pagal nuorodas teisės aktų tekstuose; kitaip suformuluotų čia nėra. '
                        "Kabutėse – to akto sakinys, kuriame minimas šis tekstas; „…“ žymi praleistą dalį.</p>")
            n = sum(len(items) for items in groups)
            new = (f'<details class="rel" id="kur-minimas" {m.group(1)}{"" if cut else " data-done=\"1\""}><summary>{m.group(2)} ({n})</summary>'
                   f'<div>{"".join(body)}</div></details>')
            page = page[:m.start()] + new + page[m.end():]
            page = page.replace(self.REL_MARK, f'<li><a href="#kur-minimas">Kur minimas ({n})</a></li>' + self.REL_MARK, 1)
            p.write_text(page)
            done += 1
        return [] if done else ["no article page got its static 'cited by' list (D-067): the placeholder may have changed"]

    def finish(self, acts: list[dict]) -> None:
        v = self._validation()
        if v:  # say what the check covered: it is run on some acts, not on every build (2026-12-13 review, R1)
            v["acts_checked"], v["acts_total"] = (f"{n:,}".replace(",", " ") for n in (len(v["rows"]), sum(1 for a in acts if not a.get("eu"))))  # EU acts: checked against EUR-Lex (D-037)
        groups = _area_groups(acts)
        # a resolution approving several documents in scope (D-027): /ta/<TAR>/ lists them
        by_res: dict[str, list[dict]] = {}
        for a in acts:
            if a["path"].count("/") > 2:  # "ta/<TAR>/<docslug>/"
                by_res.setdefault("/".join(a["path"].split("/")[:2]) + "/", []).append(a)
        at = {a["path"] for a in acts}
        for path, docs in by_res.items():
            if path in at:  # the first document has the order's address: its page lists the others (`order_docs`)
                continue
            what = f"{docs[0].get('issuer') or 'Vyriausybės'} {'įsakymas' if docs[0].get('kind') == 'Įsakymas' else 'nutarimas'}"
            title = (f"{what} Nr. {docs[0]['number']}" if docs[0].get("number") else what)
            title = title[:1].upper() + title[1:]
            self.page("resolution.html", "/" + path, page_title=f"{title}: patvirtinti dokumentai", jsonld=None,
                      description=f"{title}: šioje svetainėje pateikiami jo patvirtinti dokumentai.", title=title,
                      docs=docs, order=docs[0].get("kind") == "Įsakymas", official=docs[0]["official_url"], nav=self.nav("home"))
        # the site's "data checked": the day by which 90% of the acts were checked. The single oldest act made every page
        # say "not updated since" when one act lagged (CK, 2026-10-27: B62); a lagging act's own pages still say so
        days = sorted(a["fetched"] for a in acts)
        checked = days[len(days) // 10]
        dates = coming.by_day(self.upcoming, acts, groups, self.day)
        top = coming.main_date(dates)
        self.page("index.html", "/", page_title="Atviri teisės aktai – Lietuvos teisės aktai straipsnis po straipsnio",
                  jsonld=json.dumps({"@context": "https://schema.org", "@type": "WebSite", "name": "Atviri teisės aktai",
                                     "inLanguage": "lt", "url": self.base + "/",
                                     "description": "Neoficialus, nemokamas Lietuvos teisės aktų tekstas straipsniais, su galiojimo žymomis ir nuorodomis į e-tar.lt."},
                                    ensure_ascii=False),
                  description="Lietuvos teisės aktai po vieną straipsnį, su žyma, ar tekstas galioja šiandien, ir nuoroda į oficialų tekstą e-tar.lt.",
                  acts=acts, groups=groups, validation=v, example=acts[0]["example"], fetched=checked, nav=self.nav("home"),
                  key_acts=[x for k in KEY_ACTS for x in acts if x.get("tag") == k][:12], coming_top=top)
        self.page("coming.html", "/pakeitimai/numatomi/", jsonld=None, nav=self.nav("coming"),
                  page_title=f"Kas keičiasi nuo {top['date']} – Lietuvos teisės aktai" if top else "Kas keisis Lietuvos teisės aktuose – Atviri teisės aktai",
                  description=(f"Nuo {top['date']} keičiasi, įsigalioja ar gali keistis {lt_count(top['n'], 'straipsnis ar punktas', 'straipsniai ir punktai', 'straipsnių ir punktų')} "
                               f"šios svetainės teisės aktuose. Sąrašas pagal sritis, su dabartiniu ir nauju tekstu." if top else
                               "Jau priimti, bet dar neįsigalioję Lietuvos teisės aktų pakeitimai pagal datas ir sritis."),
                  dates=[top] + [d for d in dates if d is not top] if top else [], main=top, adopted=self._adopted_list(acts), lagging=self.lagging, watermark_day=self.watermark, days=coming.DAYS, words=coming.WORDS, fetched=checked)
        # every act, by area: the list the home page held until 2026-12-21 (one hop for people, crawlers and agents)
        self.page("visi.html", "/visi/", page_title="Visi teisės aktai – Atviri teisės aktai", jsonld=None,
                  description=f"Visi {len(acts)} svetainės teisės aktai pagal sritis, su straipsnių galiojimo žymomis.",
                  acts=acts, groups=groups, fetched=checked, nav=self.nav("all"))
        for g in groups:  # one page per area (/sritis/energetika/): the acts of a topic, for people and search engines
            if not g.get("slug"):
                continue
            n_arts = sum(a["n"] for a in g["acts"])
            n_eu = sum(1 for a in g["acts"] if a.get("eu"))  # EU acts (D-037) are counted apart: not Lithuanian acts
            acts_count = " ir ".join(x for x in (
                lt_count(len(g["acts"]) - n_eu, "Lietuvos teisės aktas", "Lietuvos teisės aktai", "Lietuvos teisės aktų") if len(g["acts"]) > n_eu else "",
                lt_count(n_eu, "ES teisės aktas", "ES teisės aktai", "ES teisės aktų") if n_eu else "") if x)
            self.page("area.html", f"/sritis/{g['slug']}/", page_title=f"{g['name']} – teisės aktai straipsnis po straipsnio",
                      jsonld=None, description=(f"{g['name']}: {acts_count} "
                                                f"({lt_count(n_arts, 'straipsnis ar punktas', 'straipsniai ir punktai', 'straipsnių ir punktų')}), "
                                                "kiekvienas straipsnis su žyma, ar galioja šiandien, ir nuoroda į "
                                                + ("e-tar.lt ar EUR-Lex." if n_eu else "e-tar.lt.")),
                      group=g, n_arts=n_arts, n_eu=n_eu, acts_count=acts_count, fetched=checked, nav=self.nav("area", area=g["slug"]),
                      feed=f"{self.base}/sritis/{g['slug']}/atom.xml", feed_title=f"{g['name']}: pakeitimai", picked=self.picked_of(g["slug"]))
        # in files the host takes (25 MiB): the further ones named in the first
        parts = [self.def_rows[i:i + DEFS_PER_FILE] for i in range(0, len(self.def_rows), DEFS_PER_FILE)] or [[]]
        names = [f"/api/v1/definitions-{n}.json" for n in range(2, len(parts) + 1)]
        for name, rows in zip(names, parts[1:]):
            self.write(name, json.dumps({"unofficial": True, "status_day": self.day, "definitions": rows},
                                        ensure_ascii=False, separators=(",", ":")))
        self.write("/api/v1/definitions.json", json.dumps({
            "unofficial": True, "status_day": self.day, "count": len(self.def_rows), **({"continued_in": names} if names else {}),
            "notice": "Definitions as the pages show them today. kind 'definition': a definitions article or point; kind 'title': "
                      "a concept named by an article's title and defined in its first part (a candidate). The same word can mean "
                      "different things in different acts.",
            "definitions": parts[0],
            "by_reference": self.def_refs}, ensure_ascii=False, separators=(",", ":")))
        self.write("/api/v1/concepts.json", json.dumps({
            "unofficial": True, "status_day": self.day, "count": len(self.concepts),
            "notice": "A concept graph of the terms in each act's definitions article, as candidates (found by words, not "
                      "read by a lawyer). broader: the defined term of the same act that the definition starts with "
                      "(\"Pažeidžiamas vartotojas – buitinis elektros energijos vartotojas, …\" -> buitinis vartotojas), "
                      "a candidate. used_in: the act's articles (labels) where the term was found, inflection-tolerant; a "
                      "term written with another stem can be missed, and one-word terms found in over a quarter of the "
                      "act's articles are left out. Across acts: definitions_by_reference.json.",
            "concepts": self.concepts}, ensure_ascii=False, separators=(",", ":")))
        self.write("/api/v1/definitions_by_reference.json", json.dumps({
            "unofficial": True, "status_day": self.day, "count": len(self.def_refs),
            "notice": "Sentences that say where an act's terms are defined (\"sąvokos suprantamos taip, kaip jos apibrėžtos … "
                      "įstatyme\"). terms: the terms it names, or null for all the act's other terms. acts: the acts on this site "
                      "it names (found by their names; check the text). not_on_site: other acts it names, as written (EU acts "
                      "included; an act only mentioned in passing can be among them). also_other_acts: it also says \"kituose "
                      "teisės aktuose\" or similar.",
            "references": self.def_refs}, ensure_ascii=False, separators=(",", ":")))
        shards: dict[str, list[dict]] = {}
        for r in self.def_rows:
            for k in definitions.shard_keys(r):
                shards.setdefault(k, []).append(r)
        for k, rows in shards.items():
            self.write(f"/api/v1/defs/{k}.json", json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
        # the same in small files, which the Worker reads (a search spent more CPU on the ones above than on the law's text,
        # 2026-12-23); those above stay for the Worker of an older release (a rollback)
        small: dict[str, list[dict]] = {}
        for r in self.def_rows:
            for k in definitions.tail_keys(r):
                small.setdefault(f"defs4/{k}", []).append(r)
        for r in self.def_refs:
            small.setdefault(f"defs-by-reference/{r['act']}", []).append(r)
        for k, rows in small.items():
            self.write(f"/api/v1/{k}.json", json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
        try:  # an error here must not take the acts' pages down with it: the nightly reports it (site.soft_warnings)
            self.decision_pages(checked)
        except Exception as e:  # noqa: BLE001
            self.soft_warnings.append(f"regulator decision pages not built: {e!r}")
        names = {api_key(a["alias"]): a.get("tag") or a["name"] for a in acts}
        num = lambda x: x if isinstance(x, int) else 0  # noqa: E731  "–": the text wasn't compared
        sums = {k: f"{sum(num(r[k]) for r in v['rows']):,}".replace(",", "\u00a0")
                for k in ("articles", "text_diff", "current_ok", "flagged", "silent")} if v else {}
        if v:  # one row an act (2,682 on 2026-12-22: 93% of the about page until then), those with a finding first
            by = {a["abbr"]: {"name": f"{a['tag']} – {a['name']}" if a.get("tag") else a["name"], "url": a["alias"]} for a in acts}
            self.page("checks.html", "/apie/patikrinimai/", page_title="Patikrinimai pagal teisės aktą", jsonld=None, nav=self.nav("about"),
                      description="Kiekvieno patikrinto teisės akto rezultatai: teksto skirtumai ir žymos, palyginti su e-tar.lt.", validation=v,
                      fetched=checked, rows=sorted(({**r, **by.get(r["abbr"], {"name": r["abbr"], "url": None})} for r in v["rows"]),
                                                   key=lambda r: (-num(r["silent"]), -num(r["text_diff"]), r["name"])))
        if trial := valuetest.results():
            self.page("value_test.html", "/apie/bandymas/", page_title="Bandymas: ar ši svetainė padeda dirbtinio intelekto asistentui", jsonld=None,
                      description="50 klausimų apie Lietuvos teisę, keturi būdai atsakyti: kaip bandyta, rezultatas ir ribos.",
                      nav=self.nav("about"), t=trial, file=valuetest.FILE.name)
        self.page("about.html", "/apie/", page_title="Kaip veikia ši svetainė – šaltiniai, tikrinimas, ribojimai", jsonld=None,
                  description="Iš kur paimtas tekstas, kaip nustatoma, ar jis galioja šiandien, ir kaip tikrinama.",
                  validation=v, sums=sums, fetched=checked, ledger=self.ledger_totals, nav=self.nav("about"), trial=trial,
                  signs=signposts.audit(), explained=bool(explain.summary()),
                  ex_second={k: sum(r[k] for r in explain.published_records().values()) for k in ("claims", "errors")})
        index = {"name": "Atviri teisės aktai", "unofficial": True, "contact": CONTACT,
                 "notice": "Unofficial text. Official publication only in the Register of Legal Acts (e-tar.lt).",
                 "source": {"dataset": "https://data.gov.lt/datasets/2613/", "license": "CC BY 4.0",
                            "publisher": "Lietuvos Respublikos Seimo kanceliarija"},
                 "status_day": self.day, "data_checked": checked, "built": self.built,
                 "register_newest_publication": self.watermark,
                 "dates": "all dates are calendar dates in Lithuania (Europe/Vilnius); a label holds through label_valid_until",
                 "status_values": {"current": "text applies on status_day", "pending": "adopted text not yet in force (see applies_from); no text for today in the open data",
                                   "outdated": "an amendment already in force is not yet in this text",
                                   "unknown": "could not be established; check e-tar.lt",
                                   "repealed": "the article, or the whole act, is no longer in force (since applies_from)"},
                 "url_scheme": {"article": "/ta/<tar_kodas>/str/<number>/  (superscript as -n: 21-1, 6.228-1)",
                                "point": "/ta/<tar_kodas>/p/<number>/  (rules approved by a Government resolution, e.g. KET: one page per top-level point; sub-points #p3.1)",
                                "article_short": "/<alias>/<number>/ redirects to the article (alias per act below, e.g. /dk/52/)",
                                "part_anchor": "#d<part>", "point_anchor": "#d<part>-p<point>",
                                "act_json": "/ta/<tar_kodas>/data.json (articles exactly as shown on the pages: blocks = text shown, status, future)",
                                "act_index": "/ta/<tar_kodas>/articles.json (small: every article's number, title, status and URL; no text)",
                                "changes_feed": "/atom.xml (site-wide), /sritis/<area>/atom.xml (per area) and /ta/<tar_kodas>/atom.xml (per act): text and label changes, nightly, each saying why",
                                "dated_page": "/kaip-buvo/?u=/ta/<tar_kodas>/str/<number>/&data=YYYY-MM-DD (the official consolidation in force that day, since 2020)",
                                "area": "/sritis/<area>/ (acts by topic, e.g. energetika)",
                                "regulator_decisions": "/vert/ and /api/v1/vert.json (the energy regulator's electricity, gas and heat decisions with this site's labels; price annexes on e-tar.lt)",
                                "definitions": "/api/v1/definitions.json (every definition: term, alias, definition, act, article, part, URL, status)",
                                "concepts": "/api/v1/concepts.json (a concept graph, candidates: each defined term, the broader term its definition starts with, the articles using it)",
                                "definitions_by_reference": "/api/v1/definitions_by_reference.json (sentences saying an act's terms are understood as defined in other acts, with those acts)"},
                 "agents": {"mcp": self.base + "/mcp", "transport": "Streamable HTTP, JSON-RPC 2.0, no key",
                            "tools": ["search_law", "get_article", "get_articles", "related", "find_definition", "list_acts", "get_act_contents", "upcoming_changes",
                                      "what_changed", "check_still_valid"],
                            "endpoints": "/api",
                            "rest": {"search": "/api/search?q=", "article": "/api/article?act=&article=[&part=][&date=YYYY-MM-DD]",
                                     "definition": "/api/definition?term=[&act=]", "acts": "/api/acts",
                                     "contents": "/api/contents?act=", "upcoming": "/api/upcoming?days=",
                                     "what_changed": "/api/what-changed?act=&from=YYYY-MM-DD[&to=][&article=]",
                                     "still_valid": "/api/still-valid?act=&article=&date=YYYY-MM-DD[&part=]"}},
                 "validation": v,
                 "label_changes_next_30_days": sorted(
                     [u for u in self.upcoming if u["on"] <= (dt.date.fromisoformat(self.day) + dt.timedelta(days=30)).isoformat()],
                     key=lambda u: (u["on"], u["act"])),
                 "acts": [{k: a[k] for k in ("abbr", "cite", "name", "unit", "url", "alias", "data_json", "articles_json", "tar_kodas", "official_url", "n", "counts",
                                             "consolidation_valid_from", "consolidation_valid_to", "eu_implemented", "fetched",
                                             "expires")} | short_names(a, acts) for a in acts]}
        self.write("index.json", json.dumps(index, ensure_ascii=False, indent=1))
        assert len(self.search_stems) == len(self.search_roots) == len(self.search_items), "full-text index out of step with the search items"
        self.fulltext = fulltext.write(self.out, self.search_stems)
        # what the search page needs when /api/search fails, beside the files the service itself reads (D-115): a line per act
        self.write("/paieska/aktai.json", json.dumps(fulltext.acts_file(self.search_acts, self.search_items, self.fulltext["common"],
                                                                        api.ITEMS_PER_FILE), ensure_ascii=False, separators=(",", ":")))
        self.write("app.js", (pathlib.Path(__file__).parent / "templates" / "app.js").read_text())
        self.write("css/site.css", SITE_CSS)
        # titles only, for the agents' search: a match in an article's title ranks first (D-028)
        titles = fulltext.write(self.out, [fulltext.stems(it[2] or "") for it in self.search_items], max_share=0.05,
                                subdir="api/v1/titles")
        # search words written by an LLM for the situations an article governs (D-068): their own index, so a result found
        # only through them can say so; never shown as law text
        kw: dict[tuple[str, str], list[str]] = {}
        for f in sorted((SCOPE_DIR / "keywords").glob("*.json")):
            for lab, words in json.loads(f.read_text())["articles"].items():
                kw[(f.stem, lab)] = words
        key_of_name = {a["name"]: a["alias"].rstrip("/").rsplit("/", 1)[-1] for a in acts}
        kw_stems = [fulltext.stems(" ".join(kw.get((key_of_name.get(self.search_acts[it[0]][1]), it[1]), [])))
                    for it in self.search_items]
        kwi = fulltext.write(self.out, kw_stems, max_share=1.01, subdir="paieska/k")
        self.soft_warnings += api.write_topics(self.write, acts, SCOPE_DIR / "topics.yaml")
        api.write_site(self.write, acts, self.search_items, index["label_changes_next_30_days"],
                       {"unofficial": True, "status_day": self.day, "data_checked": checked, "notice": index["notice"],
                        "official_source": "https://www.e-tar.lt", "licence": "CC BY 4.0 (Lietuvos Respublikos Seimo kanceliarija)",
                        "register_newest_publication": index.get("register_newest_publication"),
                        "acts": len(acts), "fulltext": {"stem": fulltext.STEM, "path": "/paieska/t/", "common": self.fulltext["common"]},
                        "titles": {"path": "/api/v1/titles/", "common": titles["common"]},
                        "defs": {"path": "/api/v1/defs4/", "by_reference": "/api/v1/defs-by-reference/"},
                        "keywords": {"path": "/paieska/k/", "articles": sum(1 for x in kw_stems if x), "stems": kwi["stems"]},
                        "questions": {"path": "/api/v1/questions/", "files": questions.FILES, "best": questions.BEST, "words": "/api/v1/everyday.json"},
                        "validation": {k: v[k] for k in ("day", "compared", "text_diffs", "silent") if v and k in v} if v else None},
                       self.search_acts)
        incoming = api.write_refs(self.write, self.base, acts, self.search_items, self.search_acts, self.refs, self.decision_info)
        obs = incoming.pop("\0observations", {})
        # questions in everyday words (D-101)
        self.write("/api/v1/everyday.json", json.dumps(questions.everyday(SCOPE_DIR / "everyday.yaml"), ensure_ascii=False, separators=(",", ":")))
        qi = questions.write(self.out, self.search_roots, [self.search_acts[it[0]][1] for it in self.search_items])
        print(f"question index: {qi['roots']} roots, {qi['bytes'] / 1e6:.1f} MB in {qi['files']} files")
        self._signposts()
        self.soft_warnings += self._static_rel(incoming)
        self._static_obs(obs, acts)
        # a research recipe any agent can load (an Agent Skill; the MCP server's prompt says the same, D-036)
        self.write(SKILL_PATH, (pathlib.Path(__file__).parent / "templates" / "skill" / "SKILL.md").read_text().replace("{{BASE}}", self.base))
        self.write(f"/{INDEXNOW_KEY}.txt", INDEXNOW_KEY)
        wk = self.out / ".well-known"  # the MCP registry's domain check (written directly: write() would make it a page)
        wk.mkdir(parents=True, exist_ok=True)
        (wk / "mcp-registry-auth").write_text(f"v=MCPv1; k=ed25519; p={MCP_REGISTRY_PUBKEY}")
        self.write("/favicon.svg", FAVICON_SVG)
        self.write("/favicon.ico", _favicon_ico())
        self.write("/icon-512.png", _icon_png(512))  # the MCP registry entry's icon (bin/mcp_registry.py)
        # the card chat and social apps show for a pasted link (og:image; drawn once, 2026-11-26): the site, never a label
        self.write("/og.png", (pathlib.Path(__file__).parent / "templates" / "og.png").read_bytes())
        # a real 404 page: without one, Cloudflare Pages answers every unknown path with the home page and 200 (scanners'
        # "/.env", "/.git/config" got the home page: nothing leaked, but soft 404s for search engines). Never indexed.
        self.write("/404.html", env.get_template("404.html").render(
            root=self.base, canonical=self.base + "/404.html", indexable=False, day=self.day, stale=None,
            watermark=self.watermark, register_lag=None, page_title="Puslapis nerastas – Atviri teisės aktai",
            nav=self.nav("other"), fetched=checked))
        # the dated pages' shell (D-030): the site's look, filled by the Worker; never indexed (one URL per date)
        self.write("/api/v1/dated.html", env.get_template("dated.html").render(
            root=self.base, canonical=self.base + "/kaip-buvo/", indexable=False, day=self.day, stale=None,
            watermark=self.watermark, register_lag=None, page_title="%%TITLE%%", nav=self.nav("other"), fetched=checked))
        self.page("search.html", "/paieska/", page_title="Paieška – Atviri teisės aktai", jsonld=None,
                  description="Paieška pagal akto santrumpą, straipsnio numerį ir pavadinimą.", fetched=checked,
                  nav=self.nav("search"))
        llms = ["# Atviri teisės aktai (unofficial article-by-article mirror of Lithuanian law)", "",
                "> Lithuanian codes and laws, one page per article, each marked whether its text applies today "
                "(Galioja šiandien / Įsigalios <date> / Gali būti pasenęs / Neaišku, ar galioja / Neteko galios <date>). "
                f"Statuses are as of {self.day} (Lithuanian calendar dates, Europe/Vilnius); data last checked {checked}. Text taken unchanged from the Seimas "
                "Chancellery's Register of Legal Acts open data (CC BY 4.0); never consolidated by us. "
                f"Official publication: https://www.e-tar.lt. Errors and takedown requests: {CONTACT}", "",
                "## How to use", "",
                f"- A question? One request returns the best articles with their texts and labels: "
                f"{self.base}/api/search?q=<the question in Lithuanian, as people ask it>&read=3&limit=5, "
                f"e.g. {self.base}/api/search?q=Kas+gresia+u%C5%BE+vairavim%C4%85+neturint+teisi%C5%B3%3F&read=3&limit=5 (JSON, no key; `read`: how many "
                f"texts, 0-5). The same in the MCP server's search_law ({self.base}/mcp). Check that a text answers the question: the search ranks, it does not judge",
                f"- Article URL: {self.base}/ta/<tar_kodas>/str/<number>/ (superscripts as -n: 21-1, 6.228-1); part #d2, point #d2-p3",
                f"- Point URL (rules approved by a Government resolution, a minister's order or the energy regulator, e.g. Kelių eismo taisyklės): {self.base}/ta/<tar_kodas>/p/<number>/; sub-point #p3.1",
                f"- EU law (GDPR, NIS2 and its implementing rules, AI Act, Data Act, Cyber Resilience Act, eIDAS, the electricity "
                f"market regulation and directive and their cyber security and metering-data rules), in Lithuanian from EUR-Lex: "
                f"{self.base}/es/<CELEX>/str/<number>/ (inserted articles as 4a). Label 'Taikomas nuo <date>' = the act is in force, "
                f"this article applies only from that date (read from the act's final article). A directive binds the Member States: "
                f"people and companies follow the Lithuanian act transposing it (listed on the directive's page)",
                f"- Topics: {self.base}/sritis/<area>/ (e.g. {self.base}/sritis/energetika/, {self.base}/sritis/duomenys-it/)",
                f"- Short form: {self.base}/<alias>/<number>/ redirects there, e.g. {self.base}/dk/52/ (aliases below)",
                "- Each article page carries its status in the badge, in data-state/data-status-day on <main>, and in JSON-LD (legislationLegalForce, legislationDateVersion)",
                f"- Whole act as JSON (structure, text, amendment refs, statuses): {self.base}/ta/<tar_kodas>/data.json",
                f"- Index of acts: {self.base}/index.json",
                f"- What changed (Atom): {self.base}/atom.xml, per area /sritis/<area>/atom.xml, per act /ta/<tar_kodas>/atom.xml",
                "- When citing, give the article URL and say the official text is on e-tar.lt. Check the status label.", "",
                "## Guidelines for AI agents", "",
                "- Check the status before relying on a text: 'Galioja šiandien' = applies today; 'Įsigalios <date>' = adopted, not yet "
                "in force; 'Gali būti pasenęs' = an amendment in force isn't in this text yet; 'Neaišku, ar galioja' = could not be "
                "established; 'Neteko galios' = repealed. Statuses are recomputed every night.",
                "- Prefer the JSON (data.json, articles.json), the REST API or the MCP server below to scraping the HTML.",
                f"- Reliability: texts are never consolidated or rewritten by us. How the labels are checked, the results and the known limits: {self.base}/apie/",
                "- This is an unofficial mirror: cite the article URL and say the official publication is e-tar.lt.", "",
                "## For AI agents and programs", "",
                f"- MCP server (Streamable HTTP, JSON-RPC 2.0, no key): {self.base}/mcp; tools search_law, get_article (optional "
                "`part`: one part, e.g. \"107\"; optional `date` YYYY-MM-DD: the Chancellery's official consolidation in force that "
                "day, since 2020, gaps said so; optional `find`: only the paragraphs and table rows with these words; a very long annex "
                "comes in pieces, `offset`), get_articles (up to 20 references in one call: \"DK 52\", \"EEĮ 2 str. 15 d.\"), "
                "related (what an article cites, and the articles of other acts and the regulator's decisions that cite it), "
                "find_definition (where a term is defined, in every act), list_acts, get_act_contents, upcoming_changes, "
                "what_changed (the articles of an act whose text differs between two dates since 2020, from the official "
                "consolidations), check_still_valid (is an article's text on a past date the same as today's; if not, when it changed), "
                "search_votes, get_vote, mp_votes (how the Seimas and its members voted, since 2020)",
                f"- REST, with every endpoint and parameter: {self.base}/api · e.g. {self.base}/api/article?act=DK&n=52&part=2 · "
                f"{self.base}/api/definition?term=vartotojas · {self.base}/api/search?q=DK+52 · "
                f"{self.base}/api/articles?ref=DK+52&ref=EE%C4%AE+2+str.+15+d. · {self.base}/api/related?act=E%C4%AE&article=23",
                "- Acts are named by key, abbreviation, TAR code or name (\"DK\", \"2016-23709\", \"darbo kodeksas\"); `article` and `n` are the same",
                f"- How to research with these tools, as an Agent Skill (search wordings, definitions, batches, references both ways, "
                f"labels): {self.base}{SKILL_PATH}",
                f"- Every definition on the site: {self.base}/api/v1/definitions.json (term, alias, definition, act, article, part, URL, status)",
                f"- Where an act says its terms are defined in other acts (\"sąvokos suprantamos taip, kaip jos apibrėžtos … įstatyme\"): "
                f"{self.base}/api/v1/definitions_by_reference.json; find_definition(term, act) follows these",
                f"- A concept graph, as candidates: {self.base}/api/v1/concepts.json (term, broader term, articles using it)",
                f"- Static files the server reads: {self.base}/api/v1/acts.json, {self.base}/api/v1/meta.json",
                f"- An article as it was on a date, for people: {self.base}/kaip-buvo/?u=/ta/<tar_kodas>/str/<number>/&data=YYYY-MM-DD",
                f"- The energy regulator's (VERT) decisions on electricity prices and tariffs: {self.base}/vert/ (people), "
                f"{self.base}/api/v1/vert.json (programs). The register keeps every such decision 'in force', so each carries "
                "this site's label: 'Taikomas: <period>' = its period (from its title) includes today; 'Įsigalios' = not yet; "
                "'Ankstesnio laikotarpio' = its period is over; 'Vėliau priimtas tos pačios srities sprendimas' = replaced in a "
                "recurring price series; otherwise the register's status. The price tables are annexes on e-tar.lt only.",
                "- Every answer carries the notice, the status day and the newest publication in the open data.",
                "- Programs: please send a User-Agent header that names your program.",
                "- Official statistics and other Lithuanian open data: the Lithuanian Data Portal's own MCP server, "
                "https://api.dataportal.gov.lt/mcp (no key). Its legal-register documents are as published, not consolidated "
                "and not split into articles: for the text that applies today, use this site.", "",
                "## Acts", "",
                f"- {len(acts)} acts. The list with every act's address, alias and JSON: {self.base}/llms-full.txt; as JSON: {self.base}/index.json",
                "", "## About", "", f"- [Method, sources, validation]({self.base}/apie/)",
                f"- [Source code and the rules behind every label]({CODE_URL}) (MIT)", ""]
        self.write("llms.txt", "\n".join(llms))  # slim: an agent reads the rules before its context fills (feedback P14)
        full = llms[: llms.index("## Acts") + 2]
        full += [f"- [{a['abbr'] + ' – ' if a.get('tag') else ''}{a['name']}]({a['url']}): {a['n']} {'points' if a.get('unit') == 'punktas' else 'articles'}; "
                 f"short {a['alias']}; index {a['articles_json']}; full JSON {a['data_json']}" for a in acts]
        full += ["", "## About", "", f"- [Method, sources, validation]({self.base}/apie/)",
                f"- [Source code and the rules behind every label]({CODE_URL}) (MIT)", ""]
        self.write("llms-full.txt", "\n".join(full))
        dynamic = [r for r in self.redirects if ":n" in r]
        lines = redirect_lines(self.redirects)
        if taken := [u for u in self.sitemap if RE_ACT_RULE.match(u[len(self.base):])]:
            raise SystemExit(f"pages that a redirect rule for all acts would hide: {taken[:3]}")
        if len(dynamic) > 100:
            print(f"_redirects: {len(dynamic)} aliases > 100: left to Bulk Redirects (run bin/cf_redirects.py --apply)")
        self.write("_redirects", "\n".join(lines) + "\n")
        self.sitemap += [f"{self.base}/pakeitimai/"] + [f"{g['url']}pakeitimai/" for g in self.nav_areas]  # (written later: changes_pages)
        for name, content in sitemap_files([(u, self.lastmod.get(u[len(self.base):], [None, self.day])[1]) for u in self.sitemap], self.base, self.day):
            self.write(name, content)
        source.STATE.mkdir(parents=True, exist_ok=True)
        (source.STATE / "lastmod.json").write_text(json.dumps(self.lastmod, separators=(",", ":")))
        bots = ["Googlebot", "Bingbot", "OAI-SearchBot", "ChatGPT-User", "Claude-SearchBot", "Claude-User",
                "PerplexityBot", "Perplexity-User", "Bravebot", "CCBot"]
        # crawlers skip the dated pages (noindex, one per period of every
        # article); assistants fetching for a person (*-User) may read them
        rule = lambda b: "Allow: /\n" if b.endswith("-User") else "Disallow: /kaip-buvo/\nAllow: /\n"
        robots = ("".join(f"User-agent: {b}\n{rule(b)}\n" for b in bots) + f"User-agent: *\n{rule('*')}\n"
                  if self.indexable else "User-agent: *\nDisallow: /\n\n")
        self.write("robots.txt", robots + f"Sitemap: {self.base}/sitemap.xml\n")
        # Pages response headers: no framing by other sites (clickjacking); nothing that could break the pages
        self.write("_headers", "/*\n  Content-Security-Policy: frame-ancestors 'self'\n  X-Frame-Options: SAMEORIGIN\n"
                   "/.well-known/mcp-registry-auth\n  Content-Type: text/plain; charset=utf-8\n"  # no extension: no type
                   # the stylesheet's URL changes with its content (?v=, css_file): cache it for a year, never revalidate
                   "/css/*\n  Cache-Control: public, max-age=31536000, immutable\n")
