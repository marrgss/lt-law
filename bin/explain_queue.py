#!/usr/bin/env python3
"""The plain-language explanations' work queue (D-080, D-083): what to rewrite because the law changed, and what to
explain next. Reads the live site's own published data, so it sees exactly what the last build showed.

Usage: uv run bin/explain_queue.py [--acts dk,ck] [--backlog 40] [--reads private/usage/reads.json]
                                   [--packets DIR] [--site https://atviri-teises-aktai.lt]

  1. Stale: every stored explanation (explanations/<act>.json) whose article text changed since it was written (the
     text fingerprint differs), or whose article is no longer in force. The site already hides those (explain.py);
     here each gets the old and new text and a diff, so the rewrite only has to follow the change.
  2. Backlog: articles in force without an explanation, best first: read most (--reads: path -> [assistant, browser], from
     Cloudflare; bin/explain_queue.py --fetch-reads writes it), then amended most, codes first. Articles that need
     none are left out and counted: short ones (the text is its own explanation), entry-into-force and purpose
     articles, and definition lists (the terms block covers them).
  3. --packets DIR writes one JSON work packet per queued article (text by part, the old text and explanation when
     stale), for the writer; bin/explain_apply.py takes the audited results back.

Writes private/explain/queue-<date>.json and .md. Read only: it changes nothing on the site or in explanations/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import json
import pathlib
import re
import sys
import types
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ltlaw.ledger import fingerprint  # noqa: E402

SITE = "https://atviri-teises-aktai.lt"
EXPL = ROOT / "explanations"
OUT = ROOT / "private" / "explain"
MIN_CHARS = 280  # shorter than this, the article says it plainly enough itself
NONE_TITLE = re.compile(r"įsigalio|^(įstatymo|kodekso|aprašo|taisyklių) (paskirtis|tikslas|taikymas)|^paskirtis$|"
                        r"sąvokos$|sąvokų apibrėžimai|^baigiamosios nuostatos$", re.I)
CODES = {"dk", "ck", "bk", "ank", "cpk", "bpk", "apk", "konstitucija", "mk", "pvmi"}


def get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "lt-law-explain-queue"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def fp(a: dict) -> str:
    o = types.SimpleNamespace(title=a["title"], blocks=[types.SimpleNamespace(text=b["text"], kind=b.get("kind")) for b in a["blocks"]])
    return fingerprint(o)


def law_blocks(a: dict) -> list[list[str]]:
    """[anchor, text] of the article's own words (no editorial notes): what an explanation explains."""
    return [[b.get("anchor") or "", b["text"]] for b in a["blocks"] if b.get("kind") != "editorial"]


def needs_none(a: dict) -> str | None:
    words = " ".join(t for _, t in law_blocks(a))
    if len(words) < MIN_CHARS:
        return "trumpas"
    if NONE_TITLE.search((a.get("title") or "").strip()):
        return "įsigaliojimas, paskirtis ar sąvokos"
    return None


def amended(a: dict) -> int:
    return len({r.get("nr") for n in a.get("notes") or [] for r in (n.get("refs") or [])})


def diff(old: list[list[str]], new: list[list[str]]) -> list[str]:
    o = [f"[{k}] {t}" for k, t in old]
    n = [f"[{k}] {t}" for k, t in new]
    return [l for l in difflib.unified_diff(o, n, "buvo", "dabar", lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]


def fetch_reads(days: int) -> dict:
    """Article page reads by people's browsers and assistants fetching for a person, per path, from Cloudflare."""
    import collections
    sys.path.insert(0, str(ROOT / "bin"))
    import traffic as t
    cf = t.cf_client()
    zone = cf("zones?name=atviri-teises-aktai.lt")["result"][0]["id"]
    tot: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0])  # [assistants for a person, browser-like]
    for k in range(1, days + 1):
        day = (dt.date.today() - dt.timedelta(days=k)).isoformat()
        q = ('{ viewer { zones(filter:{zoneTag:"%s"}) { a: httpRequestsAdaptiveGroups(limit:10000, filter:{date:"%s", '
             'edgeResponseStatus:200, clientRequestPath_like:"/ta/%%"}) { count dimensions { clientRequestPath userAgent } } } } }') % (zone, day)
        for x in cf(q=q)["data"]["viewer"]["zones"][0]["a"]:
            f = t.family(x["dimensions"]["userAgent"])
            if f[0] == "assistants" or f == ("browserlike", "browser"):
                tot[x["dimensions"]["clientRequestPath"]][0 if f[0] == "assistants" else 1] += x["count"]
    return dict(tot)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", default=SITE)
    ap.add_argument("--acts", default="", help="act keys for the backlog, comma separated (default: the codes)")
    ap.add_argument("--backlog", type=int, default=40, help="how many backlog articles to queue")
    ap.add_argument("--reads", type=pathlib.Path, default=ROOT / "private/usage/reads.json")
    ap.add_argument("--fetch-reads", type=int, metavar="DAYS", help="refresh --reads from Cloudflare first")
    ap.add_argument("--packets", type=pathlib.Path, help="write one work packet per queued article here")
    a = ap.parse_args()

    if a.fetch_reads:
        a.reads.parent.mkdir(parents=True, exist_ok=True)
        a.reads.write_text(json.dumps({"days": a.fetch_reads, "as_of": dt.date.today().isoformat(),
                                       "paths": fetch_reads(a.fetch_reads)}, ensure_ascii=False))
    reads = json.loads(a.reads.read_text())["paths"] if a.reads.exists() else {}
    index = {x["key"]: x for x in get(f"{a.site}/api/v1/acts.json")["acts"]}
    stored = {p.stem: json.loads(p.read_text()) for p in sorted(EXPL.glob("*.json"))}
    backlog_acts = [k for k in (a.acts.split(",") if a.acts else sorted(CODES)) if k in index]
    data: dict[str, dict] = {}
    for k in sorted(set(stored) | set(backlog_acts)):
        if k in index:
            data[k] = {x["label"]: x for x in get(index[k]["url"] + "data.json")["articles"]}

    stale, none, backlog = [], {}, []
    for k, doc in stored.items():
        for label, e in doc.get("articles", {}).items():
            art = data.get(k, {}).get(label)
            now_fp = fp(art) if art else ""
            state = (art or {}).get("status", {}).get("state", "missing")
            if now_fp == e.get("fingerprint") and state == "current":
                continue
            stale.append({"act": k, "label": label, "why": "tekstas pakeistas" if art and now_fp != e.get("fingerprint") else f"būsena: {state}",
                          "state": state, "old_fingerprint": e.get("fingerprint"), "fingerprint": now_fp,
                          "url": (art or {}).get("url"), "old_summary": e.get("summary"),
                          "diff": diff(e.get("text") or [], law_blocks(art)) if art and e.get("text") else None})
    for k in backlog_acts:
        for label, art in data[k].items():
            if label in stored.get(k, {}).get("articles", {}) or (art.get("status") or {}).get("state") != "current":
                continue
            if why := needs_none(art):
                none[why] = none.get(why, 0) + 1
                continue
            path = art["url"].split(a.site, 1)[-1]
            ai, br = reads.get(path, [0, 0])
            # an assistant's fetch is a person asking; "browser" is mostly crawlers in disguise, so it counts little
            backlog.append({"act": k, "label": label, "title": art["title"], "url": art["url"], "assistant_reads": ai,
                            "browser_reads": br, "amended": amended(art),
                            "score": round(5 * ai + br / 5 + amended(art) + (5 if k in CODES else 0), 1)})
    backlog.sort(key=lambda x: (-x["score"], x["act"], x["label"]))
    queued = backlog[:a.backlog]
    day = dt.date.today().isoformat()
    OUT.mkdir(parents=True, exist_ok=True)
    out = {"as_of": day, "site": a.site, "stale": stale, "backlog": queued, "backlog_total": len(backlog),
           "needs_none": none, "reads_from": str(a.reads) if reads else None}
    (OUT / f"queue-{day}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    md = [f"# Paaiškinimų eilė {day}", "", f"Pasenę: {len(stale)}. Laukia: {len(backlog)} (eilėje {len(queued)}). "
          f"Nereikia: {sum(none.values())} {none}.", "", "## Pasenę"]
    md += [f"- {s['act']} {s['label']}: {s['why']}" + (f" ({len(s['diff'])} eil. skirtumų)" if s["diff"] else "") for s in stale] or ["- nėra"]
    md += ["", "## Toliau"] + [f"- {b['act']} {b['label']} {b['title']} — DI asistentai {b['assistant_reads']}, naršyklės {b['browser_reads']}, keista {b['amended']}" for b in queued]
    (OUT / f"queue-{day}.md").write_text("\n".join(md) + "\n")

    if a.packets:
        a.packets.mkdir(parents=True, exist_ok=True)
        for s in stale:
            if s["state"] == "current":
                art = data[s["act"]][s["label"]]
                packet(a.packets, s["act"], art, mode="update", old=stored[s["act"]]["articles"][s["label"]], diff_=s["diff"])
        for b in queued:
            packet(a.packets, b["act"], data[b["act"]][b["label"]], mode="new")
    print(f"stale {len(stale)}, backlog {len(backlog)} (queued {len(queued)}), needs none {sum(none.values())}: "
          f"{OUT / f'queue-{day}.md'}")


def packet(d: pathlib.Path, act: str, art: dict, mode: str, old: dict | None = None, diff_: list | None = None) -> None:
    p = {"act": act, "label": art["label"], "pretty": art.get("pretty"), "title": art["title"], "url": art["url"],
         "cite": art.get("cite"), "mode": mode, "fingerprint": fp(art), "blocks": law_blocks(art),
         "defined_terms": [{k: t.get(k) for k in ("term", "definition", "act", "label") if t.get(k)} for t in art.get("defined_terms") or []]}
    if old:
        p |= {"old_summary": old.get("summary"), "old_text": old.get("text"), "diff": diff_}
    (d / f"{act}-{art['label']}.json").write_text(json.dumps(p, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
