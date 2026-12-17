#!/usr/bin/env python3
"""The universe: every national normative act in force, ranked (ROADMAP Phase 1, step 1). Local data only.

Usage: python bin/universe.py [--dump data/raw/dokumentas.jsonl] [--scope scope/v1.yaml] [--out out/universe]

Reads the register's metadata dump (no texts) and the published scope; writes <out>/universe.jsonl (one object per
act) and <out>/UNIVERSE.md (counts, coverage, the top 300 not in scope, issuers without a citation form, filters).

In the universe: in force ("galioja"), national (no municipality, county governor, regional council or a national
body's local office), and normative:
- laws: the Constitution, codes (their approval laws, as resolve_scope.py takes them), constitutional laws, the Seimas
  statute and laws, less amending, ratification, budget-indicator, entry-into-force and one-off laws (LAW_SKIP, D-042);
- rules: resolutions, orders and decisions titled "Dėl … taisyklių / tvarkos aprašo / nuostatų / metodikos /
  reikalavimų / normų / reglamento / tvarkos / instrukcijos / standarto … patvirtinimo" (optionally "… ir <an old act>
  pripažinimo netekusiu galios"), by any issuer, less internal administration: rank_candidates.FILLER (D-060) and the
  named filters below, each counted.
Per act: the issuer and its genitive as amending titles write it ("Dėl <genitive> 2004 m. birželio 1 d. įsakymo
Nr. V-1 „Dėl … patvirtinimo“ pakeitimo": ORDER_ISSUERS generalised), amendments (all-time, since 2022) counted from
amending titles by number and date (laws: by the genitive title), a sector guess (rank_candidates.AREA), whether it is
in the scope or queued, and whether its title approves several documents.
"""
import argparse
import collections
import json
import pathlib
import re
import sys

import yaml

from rank_candidates import FILLER, LAW_SKIP, TWO, guess_area  # bin/ is the script's directory
from resolve_scope import ORDER_ISSUERS, RESOLUTION_ISSUERS, genitive

LAW_TYPES = {"Įstatymas", "Kodeksas", "Konstitucija", "Konstitucinis įstatymas", "Statutas"}
RULE_TYPES = {"Nutarimas", "Įsakymas", "Sprendimas", "Potvarkis"}
NATIONAL_LAW_ISSUERS = ("Lietuvos Respublikos Seimas", "LIETUVOS RESPUBLIKOS AUKŠČIAUSIOJI TARYBA", "Piliečių referendumas")
LOCAL = re.compile(r"savivaldyb|seniūnij|apskrities viršinink|regiono plėtros taryb|^\S+ (?:miesto|rajono|apskrities|regiono)\b|"
                   r"ministerijos \S+ regiono|nacionalinio parko direktor",
                   re.I | re.M)
NOUNS = ["tvarkos aprašo", "tvarkos aprašų", "aprašo", "aprašų", "taisyklių", "nuostatų", "reglamento", "reglamentų",
         "metodikos", "metodikų", "reikalavimų", "normų", "normatyvų", "tvarkos", "instrukcijos", "instrukcijų",
         "standarto", "standartų", "normos"]
# documents a title may approve along with the rule set ("… modelių sąrašo bei … taisyklių patvirtinimo")
DOCS = NOUNS + ["sąrašo", "sąrašų", "plano", "programos", "formos", "formų", "kainyno", "dydžių", "klasifikatoriaus",
                "schemos", "kriterijų"]
PLURAL = {"tvarkos aprašų", "aprašų", "reglamentų", "metodikų", "instrukcijų", "standartų"}
# "… taisyklių patvirtinimo" (or "tvirtinimo"), also with a designation and a quoted name ("… normos HN 15:2021 „Maisto
# higiena“ patvirtinimo", "… normų HN 50:2003 "…" ir HN 51:2003 "…" patvirtinimo")
CODE = r"[A-ZĄČĘĖĮŠŲŪŽ]{2,}[\w .:()-]*?"
QUOTE = r"[„\"“].+?[“\"]"
TAG = rf"(?:\s+{CODE})?(?:\s+{QUOTE})?(?:\s*(?:,|ir)\s+{CODE}\s*{QUOTE})*"
RULE = re.compile(r"^Dėl ((?:.*?\s)?(?:%s)%s),?\s*(?:pa)?tvirtinimo(?:\s+ir\s+(.+))?$" % ("|".join(NOUNS), TAG))
NOUN_AT = re.compile(r"\b(%s)%s$" % ("|".join(sorted(NOUNS, key=len, reverse=True)), TAG))
# the noun first ("Dėl Reikalavimų naudojimosi … terminalu taisyklėms patvirtinimo")
RULE_FIRST = re.compile(r"^Dėl ((Reikalavimų|Taisyklių|Nuostatų|Tvarkos aprašo|Tvarkos|Metodikos|Normų|Aprašo|Instrukcijos)\s.+?)"
                        r",?\s+(?:pa)?tvirtinimo$")
# a resolution implementing a law, approving the documents it calls for at once ("Dėl … kibernetinio saugumo įstatymo
# įgyvendinimo": KSRA, KSSIM, VUPTA, NKIVP)
IMPLEMENTING = re.compile(r"^Dėl (.*(?:įstatymo|kodekso|statuto|Konstitucijos)(?: .{0,40})?) įgyvendinimo$")
AMENDING = re.compile(r"(?:pakeitimo|papildymo)[“\"]?$")
INST = (r"ministerijos|departamento|tarnybos|tarnybų|inspekcijos|agentūros|centro|instituto|valdybos|biuro|komisijos|"
        r"tarybos|administracijos|muziejaus|bibliotekos|mokyklos|įstaigos|archyvo|teatro|ligoninės|komisariato|rinktinės|"
        r"kolegijos|gimnazijos|skyriaus|padalinio|direkcijos|pajėgų|štabo|laboratorijos|stoties|"
        r"universiteto|akademijos|įmonės|filharmonijos|ansamblio|sanatorijos|namų|komiteto|fondo|dalinio|bataliono|"
        r"brigados|kanceliarijos|atstovybės|ambasados|konsulato|kasos|prokuratūros|policijos|kariuomenės|seminarijos|"
        r"teismo|grupės|tinklo|rūmų|vadovybės|būrio|kuopos|eskadrilės|flotilės|valdybų|įstaigų|kontrolės|sekretoriato")
# internal administration beyond FILLER (2026-12-17): name -> pattern on the rule set's name; the first match counts
FILTERS = [
    ("committees and working groups", re.compile(r"(?:komisijos|komiteto|tarybos|grupės|kolegijos|pakomitečio|"
                                                 r"pakomisės)(?:\s+[„\"“][^„\"“]*[“\"])?\s+(?:darbo\s+|veiklos\s+)?"
                                                 r"(?:reglamento|nuostatų|tvarkos aprašo|taisyklių)$", re.I)),
    ("institutions' own statutes", re.compile(r"\b(?:%s)(?:\s+[„\"“][^„\"“]*[“\"])?\s+(?:veiklos\s+)?nuostatų$" % INST, re.I)),
    ("staff and internal management", re.compile(
        r"pareigybės aprašo$|pareigybių aprašų$|pareiginių nuostatų|darbo apmokėjimo sistemos|darbo tvarkos taisyklių|"
        r"tarnybinių (?:lengvųjų )?automobilių|nuotolinio darbo|darbo nuotoliniu|budėjimo|dokumentų valdymo|"
        r"raštvedyb|interesų konflikt|dovanų|korupcij|pranešėj|psichologinio smurto|mobing|lygių galimybių politik|"
        r"etikos kodeks|elgesio kodeks|turto inventorizacij|turto nurašym|strateginio planavimo|"
        r"\b(?:%s) (?:vidaus |vidaus darbo |darbo )tvarkos taisyklių$" % INST, re.I)),
    ("one-off: a single past year", re.compile(r"\b(?:19\d\d|20(?:0\d|1\d|2[0-4])) (?:metais|metams)\b")),
    ("information-system statutes", re.compile(
        r"(?:informacin\w+ sistem\w+|duomenų baz\w+|tinklo|portalo|platformos)(?:\s*\([^)]*\))?\s+(?:duomenų saugos\s+)?"
        r"nuostatų$|duomenų saugos nuostatų$", re.I)),
    ("closed funding periods beyond FILLER (2009–2014 EEA and Norway grants)", re.compile(r"2009[–-]2014")),
]
JUDICIARY = re.compile(r"teismas$|^Seimo valdyba$|^Lietuvos Respublikos Seimo kanceliarija$", re.M)
MONTHS = {m: i + 1 for i, m in enumerate("sausio vasario kovo balandžio gegužės birželio liepos rugpjūčio rugsėjo spalio "
                                          "lapkričio gruodžio".split())}
# one reference in an amending title: "<genitive issuer> 2004 m. birželio 1 d. įsakymo Nr. V-1 „Dėl … “"
REF = re.compile(r"(\d{4}) m\. (\w+) (\d{1,2}) d\. (įsakymo|nutarimo|sprendimo|potvarkio|įsakymu|nutarimu)\s+Nr\.\s*"
                 r"([\w./()-]+?)[,.]?\s*[„\"“]")
SINCE = "2022-01-01"


def sp(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def split_top(pattern: str) -> list[str]:
    """FILLER's alternatives at the top level, to count each one."""
    out, depth, cur, i = [], 0, "", 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\":
            cur += pattern[i:i + 2]
            i += 2
            continue
        depth += ch == "("
        depth -= ch == ")"
        if ch == "|" and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    return out + [cur]


def insts(inst: str) -> list[str]:
    return [re.sub(r"\s*\(\d{4}-\d{4}\)$", "", x.strip()) for x in (inst or "").split("\n") if x.strip()]


def issuer_type(rusis: str, inst: list[str]) -> str:
    if rusis in LAW_TYPES or inst == ["Lietuvos Respublikos Seimas"]:
        return "Seimas"
    if inst and inst[0].startswith("Lietuvos Respublikos Vyriausyb"):
        return "Vyriausybė"
    if inst and all(x.endswith("ministerija") and " prie " not in x for x in inst):
        return "ministras"
    return "agentūra"


FILLER_PARTS = [(p, re.compile(p, re.I)) for p in split_top(FILLER.pattern)]
STATUSES = ("galioja", "neįsigaliojęs")  # adopted, with an entry date, not in force yet: the scope takes these too


def classify(d: dict) -> tuple[dict | None, str]:
    """One register row -> (the act for the universe, "") or (None, why not). Reasons starting with a digit or L/R/F/N
    are filters and are counted; the others ("-…") are just not this kind of act."""
    if d["galioj_busena"] not in STATUSES:
        return None, "-not in force"
    t, inst, r = sp(d["pavadinimas"]).rstrip("."), insts(d["priemusi_inst"]), d["rusis"]
    if r not in LAW_TYPES and r not in RULE_TYPES:
        return None, f"-type {r}"
    base = {"dokumento_id": d["dokumento_id"], "tar_kodas": d["tar_kodas"], "number": d["atv_dok_nr"], "rusis": r,
            "status": d["galioj_busena"], "adopted": d["priimtas"], "title": t, "issuer": ", ".join(inst),
            "issuer_type": issuer_type(r, inst)}
    if r in LAW_TYPES:
        if not inst or inst[0] not in NATIONAL_LAW_ISSUERS:
            return None, "L0 laws: international or non-state (signatory parties, associations)"
        low = t.lower()
        m = re.match(r"lietuvos respublikos (.+?) kodekso patvirtinimo(?:,| ir) .*?(?:įstatymas|konstitucinis įstatymas)"
                     r"(?:\. .*)?$", low)
        if m and not re.search(r"pakeitimo|papildymo|straipsni|pripažinimo", low):
            return {**base, "kind": "code", "gen_title": f"{m.group(1)} kodekso"}, ""
        if re.search(r"pakeitimo|papildymo|pripažinimo netekusi", low):
            return None, "L1 laws: amending or repealing"
        if not low.startswith("lietuvos respublikos"):
            return None, "L2 laws: titled 'Dėl …' or without 'Lietuvos Respublikos' (one-off, 1990s)"
        if "įstatymas dėl" in low or "ratifikav" in low:
            return None, "L3 laws: ratification or international agreement"
        if LAW_SKIP.search(t):
            return None, "L4 laws: LAW_SKIP (budget, entry into force, implementation, reorganisation, loan…)"
        kind = {"Konstitucija": "constitution", "Statutas": "statute", "Konstitucinis įstatymas": "constitutional law",
                "Kodeksas": "code"}.get(r, "law")
        return {**base, "kind": kind, "gen_title": genitive(re.sub(r"^lietuvos respublikos\s+", "", low))}, ""
    m, first, impl = RULE.match(t), None, None
    if not m:
        first = RULE_FIRST.match(t)
        impl = None if first else IMPLEMENTING.match(t)
        if not first and not impl:
            return None, "-not an approval of rules (individual acts, plans, lists, forms, programmes…)"
    name, tail = sp((m or first or impl).group(1)), (m.group(2) if m else "") or ""
    if LOCAL.search("\n".join(inst)):
        return None, "0 local: municipalities, county governors, regional councils, national bodies' local offices"
    if re.search(r"Nr\.\s*\S+\s*[„\"“]Dėl ", name) or AMENDING.search(t) and not tail:
        return None, "R0 rules: an amending act quoting an approval title"
    if tail and re.search(r"sudarymo|paskyrimo|skyrimo|įgaliojimų", tail) and not re.search(r"galios$", tail):
        return None, "R1 rules: approval together with a committee or appointment"
    if JUDICIARY.search("\n".join(inst)):
        return None, "R2 rules: courts' and the Seimas' own administration (a court, the Seimas board or chancellery)"
    hit = next((f"F FILLER: {p[:70]}" for p, rx in FILLER_PARTS if rx.search(name)), None) or \
        next((f"N {label}" for label, rx in FILTERS if rx.search(name)), None)
    if hit:
        return None, hit
    if impl:
        return {**base, "kind": "implementing resolution", "noun": "įgyvendinimo", "name": name, "several": True}, ""
    if first:
        noun = first.group(2).lower()
        at = len(noun)
    else:
        na = NOUN_AT.search(name)
        noun, at = na.group(1), na.start()
    several = bool(TWO.search(name) or noun in PLURAL or re.search(r"\b(?:%s)(?:,| ir| bei) " % "|".join(DOCS), name[:at]))
    return {**base, "kind": "rules", "noun": noun, "name": name, "several": several}, ""


def load(dump: str) -> list[dict]:
    keep = ("dokumento_id", "tar_kodas", "atv_dok_nr", "rusis", "galioj_busena", "priemusi_inst", "priimtas", "pavadinimas")
    return [{k: d.get(k) for k in keep} for d in map(json.loads, open(dump))]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dump", default="data/raw/dokumentas.jsonl")
    ap.add_argument("--scope", default="scope/v1.yaml")
    ap.add_argument("--queued", default="scope/queued_seed.yaml")
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("out/universe"))
    ap.add_argument("--top", type=int, default=300)
    a = ap.parse_args()
    rows = load(a.dump)
    scope = yaml.safe_load(open(a.scope))["acts"]
    in_scope = {x.get("dokumento_id") for x in scope}
    queued = set(re.findall(r"resolution: ([\w.]+)", open(a.queued).read())) if pathlib.Path(a.queued).exists() else set()
    fc: collections.Counter = collections.Counter()  # filter -> acts left out
    other: collections.Counter = collections.Counter()  # approvals of other documents, by their noun
    why: dict[str, str] = {}  # dokumento_id -> why it is not in the universe (for the scope's acts)
    acts: list[dict] = []
    for d in rows:
        x, reason = classify(d)
        if x:
            acts.append(x)
        else:
            why[d["dokumento_id"]] = reason
            t = sp(d["pavadinimas"]).rstrip(".")
            if reason.startswith("-not an approval") and re.search(r"\s(?:pa)?tvirtinimo$", t) and \
                    not LOCAL.search(d["priemusi_inst"] or "") and not re.search(r"[„\"“]\s*pakeitimo|Nr\.\s*\S+\s*[„\"“]Dėl ", t):
                other[re.search(r"(\S+),?\s+(?:pa)?tvirtinimo$", t).group(1).lower()] += 1
            if reason[0] in "0LRFN":  # a filter (not: out of force, another type, not an approval title)
                fc[reason] += 1
    # amendments and the issuer's genitive, from every amending title in the dump (any status)
    by_ref: dict[tuple, list[dict]] = collections.defaultdict(list)
    all_by_ref: dict[tuple, tuple] = {}  # every act of the register: (number, date) -> (issuer, type), for genitives
    for d in rows:
        if d["atv_dok_nr"] and d["priimtas"] and d["rusis"] in RULE_TYPES:
            all_by_ref.setdefault((d["atv_dok_nr"].strip(), d["priimtas"]), (", ".join(insts(d["priemusi_inst"])), d["rusis"]))
    for x in acts:
        x["amendments"], x["amendments_since_2022"] = 0, 0
        if (x["issuer_type"] != "Seimas" or x["kind"] == "rules") and x["number"]:  # laws: by their genitive title below
            by_ref[(x["number"].strip(), x["adopted"])].append(x)
    by_nr: dict[str, list[dict]] = collections.defaultdict(list)
    for x in acts:
        if x["number"] and "name" in x:
            by_nr[x["number"].strip()].append(x)
    by_name_key = lambda x: re.sub(r"[„“\"]", "", x["name"]).lower()
    gen_by_issuer: dict[tuple, collections.Counter] = collections.defaultdict(collections.Counter)
    gen_by_act: dict[tuple, collections.Counter] = collections.defaultdict(collections.Counter)
    law_gen = {x["gen_title"]: x for x in acts if "gen_title" in x}
    law_keys = sorted(law_gen, key=len, reverse=True)
    for d in rows:
        t = sp(d["pavadinimas"])
        if "pakeitimo" not in t and "papildymo" not in t:
            continue
        recent = (d["priimtas"] or "") >= SINCE
        if d["rusis"] in LAW_TYPES:
            low = t.lower()
            if low.startswith("lietuvos respublikos "):
                rest = low[len("lietuvos respublikos "):]
                k = next((k for k in law_keys if rest.startswith(k + " ") or rest == k), None)
                if k:
                    law_gen[k]["amendments"] += 1
                    law_gen[k]["amendments_since_2022"] += recent
            continue
        refs = list(REF.finditer(t))
        seen = set()
        for i, m in enumerate(refs):
            mon = MONTHS.get(m.group(2).lower())
            if not mon:
                continue
            key = (m.group(5).rstrip(".,"), f"{m.group(1)}-{mon:02d}-{int(m.group(3)):02d}")
            if key in seen:
                continue
            seen.add(key)
            if len(refs) == 1 and t.startswith("Dėl "):
                g = sp(t[4: m.start()])
                if g and key in all_by_ref and not re.search(r"\d|[„\"“]", g):
                    gen_by_issuer[all_by_ref[key]][g] += 1
                    gen_by_act[key][g] += 1
            targets, q = by_ref.get(key, []), re.sub(r"[„“\"]", "", t[m.end():]).lower()
            if len(targets) > 1:  # two acts of one number and date: the quoted name decides
                targets = [x for x in targets if q.startswith("dėl " + by_name_key(x))]
            if not targets:  # a date written wrong: the number and the name (rank_candidates' key)
                targets = [x for x in by_nr.get(key[0], []) if q.startswith("dėl " + by_name_key(x) + " patvirtinimo")]
            for x in targets:
                x["amendments"] += 1
                x["amendments_since_2022"] += recent
    no_gen = collections.Counter()
    for x in acts:
        x["sector"] = guess_area(x.get("name") or x["title"], x["issuer"] if x["kind"] == "rules" else "")
        x["in_scope"] = x["dokumento_id"] in in_scope
        x["queued"] = x["dokumento_id"] in queued
        if x["issuer_type"] == "Seimas" and x["kind"] != "rules":
            continue
        own = gen_by_act.get((str(x["number"]).strip(), x["adopted"]))
        iss = gen_by_issuer.get((x["issuer"], x["rusis"]))
        if iss:  # every form amending titles use for this issuer (≥ 5% of them, at most 3): citations vary
            tot = sum(iss.values())
            x["issuer_genitive_variants"] = [g for g, n in iss.most_common(3) if n >= 0.05 * tot]
        if own:
            x["issuer_genitive"], x["genitive_source"] = own.most_common(1)[0][0], "own amendments"
        elif iss:
            x["issuer_genitive"], x["genitive_source"] = iss.most_common(1)[0][0], "issuer's amendments"
        elif (RESOLUTION_ISSUERS if x["rusis"] == "Nutarimas" else ORDER_ISSUERS).get(x["issuer"]):
            x["issuer_genitive"] = (RESOLUTION_ISSUERS if x["rusis"] == "Nutarimas" else ORDER_ISSUERS)[x["issuer"]]
            x["genitive_source"] = "resolve_scope"
        elif x["issuer_type"] == "ministras":
            parts = [i[: -len("ministerija")] + "ministro" for i in x["issuer"].split(", ")]
            x["issuer_genitive"] = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " ir " + parts[-1]
            x["genitive_source"] = "rule (ministerija -> ministro)"
        else:
            x["issuer_genitive"], x["genitive_source"] = None, None
            no_gen[x["issuer"]] += 1
    same = collections.Counter((x.get("name") or x["title"]).lower() for x in acts)
    for x in acts:
        x["same_title_in_force"] = same[(x.get("name") or x["title"]).lower()] > 1
        x.pop("gen_title", None)
    acts.sort(key=lambda x: (-x.get("amendments_since_2022", 0), -x.get("amendments", 0), x["title"]))
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "universe.jsonl", "w") as f:
        for x in acts:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    # checks of the derived genitives against the hand-written ones in resolve_scope.py
    check = []
    for rusis, table in (("Įsakymas", ORDER_ISSUERS), ("Nutarimas", RESOLUTION_ISSUERS)):
        for nom, gen in table.items():
            got = gen_by_issuer.get((nom, rusis))
            check.append((f"{nom} ({rusis})", gen, got.most_common(1)[0][0] if got else None))
    a.newest = max(d["priimtas"] or "" for d in rows)
    report(a, acts, fc, no_gen, check, scope, why, gen_by_issuer, other)
    print(f"{len(acts)} acts -> {a.out}/universe.jsonl, {a.out}/UNIVERSE.md")


def report(a, acts, fc, no_gen, check, scope, why, gen_by_issuer, other) -> None:
    C = collections.Counter
    L = ["# Universe of national normative acts in force", "",
         f"Built by `bin/universe.py` from the register metadata dump `{pathlib.Path(a.dump).name}` (newest act adopted "
         f"{a.newest}) and `{a.scope}`; local data only. Per-act data: universe.jsonl.", ""]
    ins = [x for x in acts if x["in_scope"]]
    nyet = sum(x["status"] != "galioja" for x in acts)
    L += [f"**{len(acts):,} acts** ({len(acts) - nyet:,} in force, {nyet} adopted but not yet in force); "
          f"in the scope {len(ins):,} ({len(ins) / len(acts):.0%}); queued {sum(x['queued'] for x in acts)}; "
          f"titles approving several documents {sum(x.get('several', False) for x in acts):,}; "
          f"same title in force more than once {sum(x['same_title_in_force'] for x in acts):,}.", ""]

    def table(title: str, key, rows=None, n=40) -> None:
        rows = rows or acts
        c, s = C(key(x) for x in rows), C(key(x) for x in rows if x["in_scope"])
        r22 = C()
        for x in rows:
            r22[key(x)] += x.get("amendments_since_2022", 0)
        L.extend([f"## {title}", "", "| | acts | in scope | not in scope | amendments since 2022 |", "|---|---:|---:|---:|---:|"])
        for k, v in c.most_common(n):
            L.append(f"| {k} | {v:,} | {s[k]:,} | {v - s[k]:,} | {r22[k]:,} |")
        if len(c) > n:
            L.append(f"| … {len(c) - n} more | {sum(v for k, v in c.most_common()[n:]):,} | | | |")
        L.append("")
    table("By kind", lambda x: x["kind"] + (f" ({x['noun']})" if x.get("noun") else ""))
    table("By issuer type", lambda x: x["issuer_type"])
    table("By sector (guessed, rank_candidates.AREA)", lambda x: x["sector"])
    table("By issuer (top 60)", lambda x: x["issuer"], n=60)
    out = [x for x in acts if not x["in_scope"]]
    table("Not in scope, by issuer (top 40 by acts)", lambda x: x["issuer"], rows=out)
    L += [f"## Top {a.top} not in scope, by amendments since 2022", "",
          "| # | since 2022 | all | issuer type | number | adopted | sector | title | issuer | several |",
          "|---:|---:|---:|---|---|---|---|---|---|---|"]
    for i, x in enumerate(out[: a.top], 1):
        L.append(f"| {i} | {x.get('amendments_since_2022', 0)} | {x.get('amendments', 0)} | {x['issuer_type']} | {x['number']} | "
                 f"{x['adopted']} | {x['sector']} | {x['title'][:160].replace('|', '/')} | {x['issuer'][:70]} | "
                 f"{'yes' if x.get('several') else ''} |")
    amended = C("amended since 2022" if x.get("amendments_since_2022") else "amended before 2022 only" if x.get("amendments")
                else "never amended (by title)" for x in out)
    L += ["", "Not in scope by amendment history: " + ", ".join(f"{k} {v:,}" for k, v in amended.most_common()), ""]
    L += ["## Issuers without a derivable genitive", "",
          "No amending title in the dump names any act of these issuers with a date and number (and resolve_scope.py has "
          "none); a human writes it before their acts can be cited.", "", "| acts | issuer |", "|---:|---|"]
    L += [f"| {v} | {k} |" for k, v in no_gen.most_common()]
    srcs = C(x.get("genitive_source") for x in acts if x["issuer_type"] != "Seimas" or x["kind"] == "rules")
    L += ["", "Genitive source per act: " + ", ".join(f"{k} {v:,}" for k, v in srcs.most_common()), "",
          "### Derived genitives against resolve_scope.py (ORDER_ISSUERS, RESOLUTION_ISSUERS)", "",
          "| issuer | resolve_scope | derived | same |", "|---|---|---|---|"]
    for nom, gen, got in check:
        L.append(f"| {nom} | {gen} | {got or '—'} | {'yes' if got == gen else 'no'} |")
    L += ["", "### Derived genitives, top 40 issuers by acts", "", "| issuer | genitive (most common) | seen |", "|---|---|---:|"]
    for (k, r), _ in C((x["issuer"], x["rusis"]) for x in acts if x["kind"] == "rules").most_common(40):
        g = gen_by_issuer.get((k, r))
        L.append(f"| {k} ({r}) | {g.most_common(1)[0][0] if g else '—'} | {g.most_common(1)[0][1] if g else 0} |")
    ids = {x["dokumento_id"] for x in acts}
    miss = [s for s in scope if s.get("dokumento_id") not in ids]
    reason = lambda s: "EU act (EUR-Lex)" if str(s.get("dokumento_id", "")).startswith("EU.") else why.get(s.get("dokumento_id"), "-not in the dump")
    L += ["", "## Scope acts outside the universe", "",
          f"{len(miss)} of {len(scope)} scope entries ({len({s.get('dokumento_id') for s in scope})} distinct ids), by reason:", "",
          "| reason | entries |", "|---|---:|"]
    L += [f"| {k} | {v} |" for k, v in C(map(reason, miss)).most_common()]
    L += ["", "Non-EU ones:", ""]
    L += [f"- {s.get('abbr')} {s.get('number')} {s.get('name', '')[:100]} — {reason(s)[:60]}" for s in miss
          if not str(s.get("dokumento_id")).startswith("EU.")]
    L += ["", "## Approvals of other documents (not in the universe)", "",
          f"National acts in force titled \"Dėl … patvirtinimo\" whose document is not a set of rules: {sum(other.values()):,}. "
          "Some are normative (lists, forms, classifiers a law refers to); a later step may take the ones other acts cite.", "",
          ", ".join(f"{k} {v:,}" for k, v in other.most_common(25)), ""]
    L += ["", "## Filters (acts left out; in force or adopted)", "", "| filter | acts |", "|---|---:|"]
    L += [f"| {k} | {v:,} |" for k, v in sorted(fc.items())]
    L += ["", f"Total left out by these filters: {sum(fc.values()):,}.", ""]
    (a.out / "UNIVERSE.md").write_text("\n".join(L))


if __name__ == "__main__":
    sys.exit(main())
