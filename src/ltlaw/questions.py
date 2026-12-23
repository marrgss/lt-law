"""Search for questions asked in everyday words (D-101): ranked by relevance (BM25), not by "every word is in it".

A question of eight words is in no article whole, and each of its words is in thousands: what counts is how rare a word is,
and how often an article says it for its length; its title and its act's name count too. All that is known at the
build, so it is computed here: for each word its articles with a weight of one byte, in small binary files the Worker adds up.

  api/v1/questions/<n>.bin   a line of JSON {root: [articles, weight of one unit, where its bytes start]}, then for each
                             root the articles (distances between their positions, 7 bits a byte) and their weights
  api/v1/everyday.json       the words of scope/everyday.yaml, the words left out, the endings: the Worker cuts a word as
                             root() does, from the same list
"""
from __future__ import annotations

import heapq
import json
import math
import pathlib
import re
from array import array
from collections import Counter

from ltlaw.fulltext import FOLD

FILES = 2048        # one word's file is ~7 KB
BEST = 30_000       # a word in more articles keeps those where it weighs most (8,000 lost one right answer in ten)
# the textbook's values, on purpose: others tuned on our own questions did worse on 110 questions written by others (D-101)
K1, B = 1.2, 0.75   # how fast a repeated word stops counting; how much a long text is held against it
TITLE = 2           # a word in the title counts as two in the text; one in the act's name as one
WORD = re.compile(r"[a-z]{3,}")
LETTERS = 6

# the endings of nouns, adjectives, participles and verbs, folded: the longest is cut, three letters stay at least
ENDINGS = frozenset("""
a e i o s u y ai am as au ei es ia in io is iu jo ju os ou si ta ti to tu ui um uo us ys aja aji ame ams ant
ate aus cia cio ciu eje ejo eme ese ete iai iam ias iau ies ima ime imi imo imu ine ios ite iui ius jai jau
oje oji ojo oju ome omi oms ose ote siu tai tam tas tis tos tum tus uje uju uma ume umi umo ums umu uos yje
yma yme ymo ymu yse ajai ajam anti asis ciai ciam cias ciau ciui cius dama dami davo dzia dzio dziu ejau iais
iaja iame iams iaus iems iese imai imas imui imus inei ines inio inis iniu inti ioje ioji iojo iose iuju jome
jote kite ojau omis sime site tais tame toje toji tojo toms tose tume umai umas umis umui umus uoju uose ymai
ymas ymui ymus ysis yste ajame ancio anciu antis antys ciais ciams cioje cioms ciose damas damos davau dziai
dziam dzias dziui dzius ejoje ejome imais imams incio inciu inems inese iniai iniam inius intis intys ojoje
osios siant tasis tiems tomis tumem tumet tuose umais umams ymais ymams anciai anciam ancias ancios ancius
ciomis ciuose dziais dziams dzioje dzioms dziose imuose inciai inciam incios incius inemis iniais iosios
osioms osiose tosios tumete uosius anciais ancioje dziomis dziuose iesiems inciais uosiuose iuosiuose
""".split())
LONGEST = max(map(len, ENDINGS))

# a question's words that say how it is asked, not what about (folded)
SKIP = frozenset("""
aciu ant apie apskritai ar arba as atsitiks atsitinka be bei bet buna bus buti butu buvo dabar dar darau daro
darote daryti daug dazniausiai del diena elgtis esa esame esant esi esu gal galeciau galetu galetume gali
galim galima galime galite galiu gauna gaunu gaus gausiu gauti gavau gavo greta i iki imtis ir is ja jai jam
jas jau jei jeigu ji jie jiems jis jo joms jos ju jums juo juos jus jusu ka kad kada kaip kam kame kas kazka
kazkas kazkoks kelintas kiek kita kitam kitas kiti kito kitos kitu ko kodel kokia kokiai kokiam kokias kokie
kokio kokioje kokios kokiu kokius koks kuo kur kuri kuriai kuriam kuriame kurias kurie kurio kurioje kurios
kuris kuriu kuriuo kuriuos laba labai link man mane manes manimi mano mazai mes mums mus musu ne nebent negali
negalima negalime negaliu nei nera nereikia nes net neturi neturiu niekada niekas nieko niekur noreciau noretu
nori norima norime norint noriu nors nuo nutiks o paciai paciam pacio pacios padaryti pagal paprastai pas pati
pats patys per po prasau prie pries privalau privalo privaloma privalome pvz reikalinga reikes reiketu reikia
sau save saves savimi savo si siai siam siame sie sio sioje sios sis sita sitas siu su suzinoti sveiki ta tada
tai taip tam tarp tas tau tave taves tavo tie tiesiog tik to todel tokia tokie tokio tokios tokiu toks tos tu
tuomet tureciau turejau turejo turetu turi turime turint turite turiu uz veikti virs visa visada visas visi
viska viskas viso visos visu vyksta yra zemiau zinoti
""".split())
_roots: dict[str, str] = {}


def words(text: str) -> list[str]:
    return WORD.findall((text or "").lower().translate(FOLD))


def root(word: str) -> str:
    """'atlyginimas', 'atlyginimo' → 'atlygi'; 'sutartis', 'sutarčiai' → 'sutar'; 'medis', 'medžio' → 'med' (a folded word)."""
    r = _roots.get(word)
    if r is None:
        r = word
        for n in range(min(LONGEST, len(word) - 3), 0, -1):
            if word[-n:] in ENDINGS:
                r = word[:-n]
                break
        r = r[:LETTERS]
        if len(r) >= 5 and r[-1] in "tc":  # sutart-is, sutarč-iai
            r = r[:-1]
        elif r.endswith("dz"):  # med-is, medž-io
            r = r[:-1]
        _roots[word] = r
    return r


def counts(title: str, texts: list[str]) -> str:
    """An article's roots with how often each is said, as text (small to pass between processes): "atosto 12 darbuo 7"."""
    n: Counter[str] = Counter()
    for w, k in Counter(words("\n".join(texts))).items():
        n[root(w)] += k
    for w in words(title):
        n[root(w)] += TITLE
    return " ".join(f"{r} {k}" for r, k in n.items())


def fnv1a(s: str) -> int:
    h = 0x811C9DC5
    for b in s.encode():
        h = (h ^ b) * 0x01000193 & 0xFFFFFFFF
    return h


def _pack(ids: list[int], weights: bytes) -> bytes:
    out, last = bytearray(), 0
    for i in ids:
        d, last = i - last, i
        while d > 127:
            out.append(d & 127 | 128)
            d >>= 7
        out.append(d)
    return bytes(out) + weights


def write(out: pathlib.Path, items: list[str], names: list[str]) -> dict:
    """The index files; `items`: counts() of each search item, `names`: the name of each item's act."""
    post: dict[str, array] = {}
    size = []
    named = {x: [root(w) for w in words(x)] for x in set(names)}
    for i, line in enumerate(items):
        f = line.split(" ") if line else []
        said = dict(zip(f[::2], map(int, f[1::2])))
        if said:
            for r in named[names[i]]:
                said[r] = said.get(r, 0) + 1
        total = 0
        for r, k in said.items():
            total += k
            a = post.get(r)
            if a is None:
                a = post[r] = array("Q")
            a.append(i << 24 | min(k, 0xFFFFFF))
        size.append(total)
    n = len(items)
    average = sum(size) / max(1, n) or 1
    length = [K1 * (1 - B + B * s / average) for s in size]
    files: list[list] = [[] for _ in range(FILES)]
    for r, a in post.items():
        rare = math.log(1 + (n - len(a) + 0.5) / (len(a) + 0.5))
        found = [((k := x & 0xFFFFFF) / (k + length[i := x >> 24]) * (K1 + 1), i) for x in a]
        if len(found) > BEST:
            found = sorted(heapq.nlargest(BEST, found), key=lambda x: x[1])
        most = max(found)[0]
        files[fnv1a(r) % FILES].append((r, len(found), rare * most / 255,
                                        _pack([i for _, i in found], bytes(math.ceil(w / most * 255) for w, _ in found))))
    d = out / "api/v1/questions"
    d.mkdir(parents=True, exist_ok=True)
    written = 0
    for k, rows in enumerate(files):
        head, at = {}, 0
        for r, num, unit, data in rows:
            head[r] = [num, float(f"{unit:.4g}"), at]
            at += len(data)
        blob = json.dumps(head, separators=(",", ":")).encode() + b"\n" + b"".join(x[3] for x in rows)
        (d / f"{k}.bin").write_bytes(blob)
        written += len(blob)
    return {"roots": len(post), "bytes": written, "files": FILES}


def everyday(path: pathlib.Path) -> dict:
    """scope/everyday.yaml for the Worker: [[the roots of each phrase, …], the law's words]; "=word": only that form (a
    question's word like "be", or one that is another word's twin without its diacritics: "=suns", not "sūnus")."""
    import yaml

    def key(w: str) -> str:
        return w if w.startswith("=") else "=" + w if w in SKIP else root(w)
    rows = []
    for e in yaml.safe_load(path.read_text())["words"]:
        when = [sorted({key(w) for w in re.findall(r"=?[a-z]{2,}", p.lower().translate(FOLD))}) for p in e["when"]]
        assert all(when) and words(e["law"]), f"everyday.yaml: an empty phrase in {e}"
        rows.append([[list(x) for x in dict.fromkeys(map(tuple, when))], e["law"]])
    return {"skip": sorted(SKIP), "endings": sorted(ENDINGS), "words": rows}
