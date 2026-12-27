"""A read-only API for agents, as static files (D-028): what the MCP/REST Worker (worker-mcp/) reads.

Everything is small enough for a Worker on the free plan (10 ms CPU per request): no file has to be parsed whole
to answer one question.

  /api/v1/meta.json                status day, data dates, counts, the bar (what the site promises)
  /api/v1/acts.json                every act: key (its alias), cite, name, unit, URL, status counts, text chunks
  /api/v1/acts.txt                 the same and the acts' names, sorted, as the Worker's search reads it (acts_table)
  /api/v1/text/<alias>/<k>.json    the articles of one act, about 40 per file; article label L is in file
                                   fnv1a(L) % chunks (the Worker computes it, no index needed)
  /api/v1/items/<k>.json           the search items (one per article page) in blocks of 500, in the order of
                                   search-index.json, so the full-text shards' item numbers find them
  /api/v1/upcoming.json            label changes in the next 30 days
  /api/v1/refs/<alias>.json        per article: what it cites and what cites it (articles of other acts, points,
                                   regulator decisions), from the page's links (D-036)

The texts are exactly those of the pages (data.json's "blocks"), never edited (D-002).
"""
from __future__ import annotations

import itertools
import json
import pathlib
import re

import yaml

from . import citerole
from .fulltext import FOLD, stem

PER_CHUNK = 40
BIG_CHUNK = 400_000  # characters
ITEMS_PER_FILE = 500


def fnv1a(s: str) -> int:
    """32-bit FNV-1a over UTF-8 (the Worker has the same function)."""
    h = 0x811C9DC5
    for b in s.encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return h


def chunks_for(sizes: dict[str, int]) -> int:
    """In how many files an act's texts go ({label: size}): about PER_CHUNK articles each; more while a file of several
    articles is over BIG_CHUNK, as a search reads a whole file for one article's snippet (CLP's two long annexes shared
    one of 2.7 MB, 2026-12-23)."""
    n = start = max(1, -(-len(sizes) // PER_CHUNK))
    while n < 8 * start:
        files: dict[int, list[int]] = {}
        for label, size in sizes.items():
            files.setdefault(fnv1a(label) % n, []).append(size)
        # (what the others add to a file's longest article: that one is read whatever the number of files)
        if all(sum(f) <= BIG_CHUNK or sum(f) - max(f) <= BIG_CHUNK // 4 for f in files.values()):
            return n
        n += 1
    return start


def _amenders(x: dict) -> list[dict]:
    """Every ref in the article's notes and its parts' notes ("Straipsnio dalies pakeitimai" are on the part)."""
    return [r for n in (x.get("notes") or []) + [n for b in x.get("blocks") or [] for n in b.get("notes") or []]
            for r in n.get("refs") or [] if r.get("nr")]


def _source(src: dict | None, st: dict) -> dict | None:
    """Where the text comes from. A consolidation that starts after the status day, holding an article labelled current,
    read to an agent as a contradiction (PVMĮ 71: valid from 2029-07-01, "Galioja šiandien"; 2026-12-14 answer test)."""
    if src and st.get("state") == "current" and (src.get("consolidation_valid_from") or "") > (st.get("day") or "9999"):
        return {**src, "note": f"The text is read from the consolidation valid from {src['consolidation_valid_from']}; this "
                               "article's wording is the same in the text in force today, hence 'Galioja šiandien'."}
    if src and st.get("state") == "current" and (src.get("consolidation_valid_to") or "9999") < (st.get("day") or ""):  # the same, after its end
        return {**src, "note": f"The consolidation ended on {src['consolidation_valid_to']} and a newer one is not in our data yet; no later "
                               "amendment of this article was found, hence 'Galioja šiandien'."}
    return src


EU_ANNEX_NOTE = "The act that added or last changed this article also put these directives into this act's annex; it does not say that the article transposes them."


APPLY_NOTE = ("Rules the amending laws themselves give on how their change of this article applies (old contracts, pending cases, rights that begin "
              "later), word for word; the consolidated text above doesn't contain them. 'Šis įstatymas' in them is the amending law.")


def _article(x: dict) -> dict:
    st = x["status"]
    refs = _amenders(x)
    return {"label": x["label"], "number": x["pretty"], "title": x["title"] or None, "url": x["url"],
            "place": [" ".join(p for p in (h.get("num"), h.get("kind")) if p) + (f" – {h['title']}" if h.get("title") else "")
                      for h in x.get("path") or []],
            "status": {k: st.get(k) for k in ("state", "label", "day", "label_valid_until", "reasons", "note",
                                               "future_change", "repealed_from", "applies_from", "in_force_by_date", "adopted_not_in_data") if st.get(k)},
            "source": _source(x.get("text"), st),
            "text": [{"anchor": b.get("anchor"), "text": b["text"]} for b in x.get("blocks") or []],
            "amended_by": sorted({r["nr"] for r in refs}),
            # the Seimas vote that adopted each amending law, where one matches (D-054 step 2; seimas.adopted_votes)
            "adoption_votes": {r["nr"]: {k: r["vote"][k] for k in ("at", "for", "against", "abstain", "record")}
                               for r in refs if r.get("vote")} or None,
            "future": {"applies_from": x["future"]["applies_from"], "text": [b["text"] for b in x["future"]["blocks"]],
                       "changed_parts": x["future"].get("changed_parts") or [],
                       **({"same_text": True} if x["future"].get("same_text") else {})}
            if x.get("future") else None,
            "defined_terms": x.get("defined_terms") or [],
            # directives the act that added or last changed this article put into the annex, with their transposition
            # deadlines (D-096): a fact about that act, not that the article transposes them
            **({"eu_added_to_annex": {**x["eu_added_to_annex"], "note": EU_ANNEX_NOTE}} if x.get("eu_added_to_annex") else {}),
            # the amending laws' own rules on how their change applies, word for word (D-110)
            **({"application_rules": {"note": APPLY_NOTE, "rules": x["application_rules"]}} if x.get("application_rules") else {}),
            # others' open findings about this article, with the project's tier and our check (D-081)
            **({"third_party_findings": x["third_party_findings"]} if x.get("third_party_findings") else {}),
            # a labelled, audited plain-language explanation (D-080): AI-written, never the law text
            **({"explanation": x["explanation"]} if x.get("explanation") else {}),
            **({"chapters": x["chapters"]} if x.get("chapters") else {}),  # a long annex's chapters: text offsets (D-069)
            "cite": x.get("cite")}


def write_act(write, alias: str, art_json: list[dict]) -> int:
    """The act's article texts in chunk files; returns the number of chunks."""
    arts = {x["label"]: _article(x) for x in art_json}
    n = chunks_for({label: len(json.dumps(x, ensure_ascii=False)) for label, x in arts.items()})
    files: list[dict] = [{} for _ in range(n)]
    for label, x in arts.items():
        files[fnv1a(label) % n][label] = x
    for k, f in enumerate(files):
        write(f"/api/v1/text/{alias}/{k}.json", json.dumps(f, ensure_ascii=False, separators=(",", ":")))
    return n


def acts_table(rows: list[dict]) -> str:
    """acts.json for the Worker's search: a text it reads in place, a line at a time (the format and what a folded text
    stands for: worker-mcp/index.js, `register`, whose madeRegister makes the same; bin/check_mcp.mjs compares them)."""
    def fold(s: str) -> str:
        return s.lower().translate(FOLD)

    def ascii_(s: str) -> str:
        return re.sub(r"[^ -~]|%", lambda m: re.sub(r"(..)(..)", r"%\2\1%", m[0].encode("utf-16-le").hex()), s)

    places: dict[str, int] = {}
    words: dict[str, list[int]] = {}
    n_stems: dict[str, int] = {}
    for i, a in enumerate(rows):
        short = [fold(x) for x in (a["key"], a["abbr"], a["abbreviation"], a["cite"]) if x]
        name, genitive, tag = fold(a["name"]), fold(a.get("genitive") or ""), a["abbreviation"] or ""
        xs = ["@" + a["key"], *short, *("!" + x for x in short), "=" + name, *map(fold, a.get("names") or [])]
        if len(tag) >= 4 and tag[-1] in "įĮ":
            xs.append("~" + fold(tag)[:-1])
        if genitive:
            xs += ["=" + genitive, "=" + genitive.removeprefix("lietuvos respublikos ")]
        if m := re.search(r"/(?:ta|es)/([^/]+)", a["url"]):
            xs.append("/" + fold(m[1]))
        if m := re.search(r"/es/3(\d{4})[A-Z](\d{4})/", a["url"]):
            y, n = int(m[1]), int(m[2])
            for year in (y, y % 100) if y < 2000 else (y,):
                xs += [f"#{year}/{n}", f"#{n}/{year}"]
        for x in xs:
            places.setdefault(x, i)
        ws = {w for w in re.split(r"[^a-z]+", name) if len(w) >= 4}
        for w in ws:
            words.setdefault(w, []).append(i)
        for s in {stem(w) for w in ws}:
            n_stems[s] = n_stems.get(s, 0) + 1
    lines = [json.dumps(a, separators=(",", ":")) for a in rows]
    starts = itertools.accumulate((len(x) + 1 for x in lines[:-1]), initial=0)
    return "\n\n".join([" ".join(sorted(s for s, c in n_stems.items() if c * 4 > len(rows))),
                        "\n".join(sorted(f"{ascii_(x)}\t{i}" for x, i in places.items())),
                        "\n".join(sorted(f"{w}\t{','.join(map(str, v))}" for w, v in words.items())),
                        "".join(f"{n:08d}" for n in starts), "\n".join(lines)])


def write_topics(write, acts: list[dict], path: pathlib.Path) -> list[str]:
    """scope/topics.yaml as /api/v1/topics.json: everyday words → articles. Problems: an act or article that isn't there."""
    by_abbr = {a["abbr"]: a for a in acts}
    out, problems = [], []
    for t in yaml.safe_load(path.read_text())["topics"]:
        refs = []
        for r in t["refs"]:
            abbr, _, label = r.rpartition(" ")
            label, _, part = label.partition(":")  # "GPMĮ 17:d1-p5": the part whose text the search shows
            if abbr not in by_abbr or label not in by_abbr[abbr]["labels"]:
                problems.append(f"topics.yaml: no {r} (for “{t['when'][0]}”)")
            else:
                refs.append([by_abbr[abbr]["alias"].rstrip("/").rsplit("/", 1)[-1], label] + ([part] if part else []))
        out.append({"when": [w.split() for w in t["when"]], "refs": refs})
    write("/api/v1/topics.json", json.dumps({"topics": out}, ensure_ascii=False, separators=(",", ":")))
    return problems


def write_site(write, acts: list[dict], search_items: list[list], upcoming: list[dict], meta: dict,
               search_acts: list[list] | None = None) -> None:
    """`search_acts`: search-index.json's act list; an item's first field is an index into it."""
    rows = [{
        "key": a["alias"].rstrip("/").rsplit("/", 1)[-1], "abbr": a["abbr"], "abbreviation": a.get("tag") or None, "cite": a["cite"],
        "name": a["name"], "unit": a["unit"], "url": a["url"], "official_url": a["official_url"], "n": a["n"],
        "counts": a["counts"], "chunks": a["api_chunks"], "consolidation_valid_from": a.get("consolidation_valid_from"),
        "consolidation_valid_to": a.get("consolidation_valid_to"), "expires": a.get("expires"),
        **({"in_force_by_date": a["in_force_by_date"]} if a.get("in_force_by_date") else {}),
        **({"names": a["names"]} if a.get("names") else {}), **({"genitive": a["genitive"]} if a.get("genitive") else {})} for a in acts]
    write("/api/v1/acts.json", json.dumps({"unofficial": True, "acts": rows}, ensure_ascii=False, separators=(",", ":")))
    write("/api/v1/acts.txt", acts_table(rows))
    for k in range(0, len(search_items), ITEMS_PER_FILE):
        write(f"/api/v1/items/{k // ITEMS_PER_FILE}.json",
              json.dumps(search_items[k:k + ITEMS_PER_FILE], ensure_ascii=False, separators=(",", ":")))
    write("/api/v1/upcoming.json", json.dumps({"label_changes_next_30_days": upcoming}, ensure_ascii=False, separators=(",", ":")))
    by_abbr = {a["abbr"]: a["alias"].rstrip("/").rsplit("/", 1)[-1] for a in acts}
    item_acts = []
    for sa in search_acts or []:  # [abbreviation or "", name, unit, cited as]: matched back to the act by name
        key = next((by_abbr[a["abbr"]] for a in acts if a["name"] == sa[1]), None)
        item_acts.append(key)
    ranges: dict[str, list[int]] = {}  # an act's items are consecutive: [first, last]
    for i, it in enumerate(search_items):
        key = item_acts[it[0]] if it[0] < len(item_acts) else None
        if key:
            ranges.setdefault(key, [i, i])[1] = i
    write("/api/v1/meta.json", json.dumps(dict(meta, items_per_file=ITEMS_PER_FILE, items=len(search_items), item_acts=item_acts,
                                               item_ranges=ranges),
                                          ensure_ascii=False, separators=(",", ":")))


def write_refs(write, base: str, acts: list[dict], search_items: list[list], search_acts: list[list] | None,
               refs: list[tuple[str, str]], decisions: dict[str, dict]) -> dict[str, dict]:
    """References both ways, per act (D-036): {label: {"cites": [...], "cited_by": [...]}}; "" is the whole act (a decision
    citing the order that approved the rules). Only links the pages make: an article named with its act ("Lietuvos
    Respublikos … įstatymo 9 straipsnio", "šio kodekso 52 straipsnio", "Taisyklių 66 punkto"), so the lists are what the
    text says, never guessed; a reference in other words is missing, not wrong."""
    def key_of(a: dict) -> str:
        return a["alias"].rstrip("/").rsplit("/", 1)[-1]
    by_name = {a["name"]: a for a in acts}
    acts_of_items = [by_name.get(sa[1]) for sa in search_acts or []]
    pages: dict[str, dict] = {}  # page URL -> what an agent needs to know about it
    for it in search_items:
        a = acts_of_items[it[0]] if it[0] < len(acts_of_items) else None
        if a:
            pages[it[3]] = {"act": key_of(a), "cite": a["cite"], "label": it[1], "number": it[4], "title": it[2] or None,
                            "status": it[5], "url": it[3]}
    roots = {a["url"]: a for a in acts}

    def info(url: str) -> dict | None:
        page, _, anchor = url.partition("#")
        if page in pages:
            return dict(pages[page], part=anchor or None)
        if page in decisions:
            return {"kind": "decision", "url": page, **decisions[page]}
        if page in roots:
            a = roots[page]
            return {"act": key_of(a), "cite": a["cite"], "label": "", "title": a["name"], "url": page, "part": anchor or None}
        return None

    out: dict[str, dict[str, dict[str, list]]] = {}
    incoming: dict[str, dict] = {}  # an article page's URL -> {"act", "by": what cites it} (the page lists them, D-067)
    obs: dict[str, list] = {}  # an act key -> our rule-made observations about it (D-075)
    seen = set()
    # what each reference is for (citerole: exception, procedure, deadline …): an article citing another several times
    # keeps the strongest role (ROLES' order); "scope" and "mention" only name it and are left out
    best: dict[tuple, str] = {}
    # the sentence shown with a reference on the cited article's page (D-093): one per article pair, a limiting one first
    said: dict[tuple, tuple] = {}
    for src, dst, *why in refs:
        if why and why[0] not in ("mention", "scope"):
            k = (src.partition("#")[0], dst.partition("#")[0])
            if k not in best or citerole.ROLES.index(why[0]) < citerole.ROLES.index(best[k]):
                best[k] = why[0]
    for src, dst, *why in refs:
        if len(why) > 1 and why[1]:
            k, limits = (src.partition("#")[0], dst.partition("#")[0]), bool(citerole.LIMITS.search(why[1]))
            if k not in said or limits and not said[k][0]:
                said[k] = (limits, why[1], src.partition("#")[2])
    for src, dst, *why in refs:  # why: [role, sentence] for a link in an article's text (xref.Linker), none for basis/decisions
        s, d = info(src), info(dst)
        r0 = best.get((src.partition("#")[0], dst.partition("#")[0]))
        rl = {"role": r0} if r0 else {}
        if not s or not d or (s.get("url"), d.get("url")) in seen or s.get("url") == d.get("url"):
            continue
        seen.add((s.get("url"), d.get("url")))
        if s.get("act"):  # an article's own references (a decision's are listed only where they point)
            out.setdefault(s["act"], {}).setdefault(s["label"], {"cites": [], "cited_by": []})["cites"].append(
                {k: v for k, v in dict(d, from_part=s.get("part")).items() if v is not None} | rl)
        if d.get("act"):
            basis = s.get("label") == "" and s.get("part") == "pagrindas"  # the act was adopted under this article (render)
            out.setdefault(d["act"], {}).setdefault(d["label"], {"cites": [], "cited_by": []})["cited_by"].append(
                {k: v for k, v in dict(s, to_part=d.get("part")).items() if v is not None and k != "part"} | (
                    {"basis": True} if basis else {"from_part": s["part"]} if s.get("part") else {}) | rl)
            if d.get("label"):
                sq = said.get((s["url"], d["url"]))
                incoming.setdefault(d["url"], {"act": d["act"], "by": []})["by"].append(
                    dict(s, **rl, **({"quote": sq[1], "limits": sq[0], "part": sq[2] or None} if sq else {})))
            if rl and s.get("act") and s.get("label") and d.get("act"):  # what this article itself points to, and what for
                incoming.setdefault(s["url"], {"act": s["act"], "by": []}).setdefault("out", []).append(dict(d, **rl))
            if basis and d.get("label") and s.get("act") and str(d.get("status") or "").startswith("Neteko galios"):
                # R2 (D-075, OBSERVATIONS.md): an act whose preamble names a repealed article as its legal basis
                obs.setdefault(s["act"], []).append({
                    "rule": "R2", "kind": "basis_repealed",
                    "text": f"Priėmimo pagrindu nurodytas {d['cite']} {d.get('number') or d['label']} straipsnis "
                            f"šiandien nebegalioja ({d['status']}).",
                    "en": f"The legal basis this act names, {d['cite']} article {d.get('number') or d['label']}, is no longer "
                          f"in force ({d['status']}). The act may still apply until it is amended or repealed; check e-tar.lt.",
                    "evidence": [{"cite": d["cite"], "label": d["label"], "status": d["status"], "url": d["url"]},
                                 {"cite": s["cite"], "url": s["url"], "where": "preamble (pagrindas)"}]})
    for a in acts:  # every act has a file, so "nothing" is an answer and not a missing file
        write(f"/api/v1/refs/{key_of(a)}.json", json.dumps(out.get(key_of(a), {}), ensure_ascii=False, separators=(",", ":")))
    write("/api/v1/observations.json", json.dumps(obs, ensure_ascii=False, separators=(",", ":")))
    incoming["\0observations"] = obs  # for the act pages (Site._static_obs); not a URL
    # how often other acts cite each act (references to its articles or to it as a whole): search ranks the law a
    # question is most likely about first among equals (DK before the extra-leave rules, 2026-11-03)
    write("/api/v1/cited.json", json.dumps({k: n for k in out if (n := sum(1 for v in out[k].values() for x in v["cited_by"]
                                                                         if x.get("act") and x["act"] != k))},
                                           separators=(",", ":")))
    return incoming


