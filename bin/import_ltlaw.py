#!/usr/bin/env python3
"""Import the open findings of the ltlaw project (possible drafting errors in Lithuanian laws) for the acts on this
site, as third-party findings shown with attribution and their own tier (D-081).

Usage: uv run bin/import_ltlaw.py [--commit SHA] [--meta data/raw/dokumentas.jsonl] [--out external/ltlaw/findings.json]

Reads, at one pinned commit of github.com/MykolasMi/ltlaw (code MIT, data CC BY 4.0):
  docs/radiniai/sarasas.json  the findings: [tier, class, secondary, act title, provision, issuer/number/date, explanation, example]
  data/titles.csv             the laws' TAR document ids by title
and joins them to scope/v1.yaml by TAR document id: a law by its title, a government or ministry act (a "secondary"
row: it cites a law provision that is gone) by its number and adoption date in the register's metadata dump, the title
deciding between several. Rejected findings (their tier "atmesta") are left out. Nothing from the project is run: the
two files are read as data.

Writes external/ltlaw/findings.json: the source (repository, commit, licence, date read) and one row per finding with
the act's TAR document id, the article label the provision names (None when it names none) and the explanation with
superscripts as characters. The build shows them (render.py, D-081); re-run to refresh, the commit is in the file.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import pathlib
import re
import urllib.request

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = "MykolasMi/ltlaw"
COMMIT = "660828c6f2d7ce70b0300c0addeaa009d68d6963"  # 2026-12-18
TIERS = ["patikrinta", "tiketina", "ziureti", "atmesta"]
CLASSES = ["ref", "text", "term", "contra", "date", "upd", "num", "body", "other"]
SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def fetch(path: str, commit: str) -> bytes:
    req = urllib.request.Request(f"https://raw.githubusercontent.com/{REPO}/{commit}/{path}",
                                 headers={"User-Agent": "atviri-teises-aktai import"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def norm(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"^lietuvos respublikos\s+", "", (t or "").strip().lower()))


def plain(t: str) -> str:
    """Their HTML holds only <sup>: superscript digits as characters, any other tag dropped."""
    t = re.sub(r"<sup>\s*(\d+)\s*</sup>", lambda m: m.group(1).translate(SUP), t or "")
    return re.sub(r"<[^>]+>", "", t).strip()


def label_of(provision: str) -> tuple[str | None, str | None]:
    """'140<sup>8</sup> str. 2 d.' -> ('140-8', 'd2'); '3.38 str. 5 d.' -> ('3.38', 'd5'); '2 skyrius' -> (None, None)."""
    m = re.match(r"\s*(\d+(?:\.\d+)?)(?:<sup>(\d+)</sup>)?\s*str\.(?:\s*(\d+)(?:<sup>(\d+)</sup>)?\s*d\.)?", provision or "")
    if not m:
        return None, None
    label = m.group(1) + (f"-{m.group(2)}" if m.group(2) else "")
    part = f"d{m.group(3)}" + (f"-{m.group(4)}" if m.group(4) else "") if m.group(3) else None
    return label, part


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--commit", default=COMMIT)
    ap.add_argument("--meta", type=pathlib.Path, default=ROOT / "data/raw/dokumentas.jsonl",
                    help="the register's Dokumentas metadata (bin/fetch_meta.py), for the secondary acts")
    ap.add_argument("--out", type=pathlib.Path, default=ROOT / "external/ltlaw/findings.json")
    a = ap.parse_args()

    rows = json.loads(fetch("docs/radiniai/sarasas.json", a.commit))["rows"]
    titles: dict[str, list[str]] = {}
    for r in csv.DictReader(io.StringIO(fetch("data/titles.csv", a.commit).decode())):
        titles.setdefault(norm(r["title"]), []).append(r["doc_id"])
    scope = {x["dokumento_id"] for x in yaml.safe_load((ROOT / "scope/v1.yaml").read_text())["acts"]}
    meta: dict[tuple, list[dict]] = {}
    if a.meta.exists():
        with a.meta.open() as f:
            for line in f:
                d = json.loads(line)
                if d.get("atv_dok_nr") and d.get("priimtas"):
                    meta.setdefault((d["atv_dok_nr"].strip(), d["priimtas"]), []).append(d)

    out = []
    for tier, cls, secondary, title, provision, source, explanation, example in rows:
        if TIERS[tier] == "atmesta":
            continue
        if secondary:
            m = re.search(r"Nr\.\s*([^,]+),\s*(\d{4}-\d{2}-\d{2})", source or "")
            cands = meta.get((m.group(1).strip(), m.group(2)), []) if m else []
            ids = [d["dokumento_id"] for d in cands if norm(d["pavadinimas"]) == norm(title)] or [d["dokumento_id"] for d in cands]
        else:
            ids = titles.get(norm(title), [])
        on_site = [i for i in ids if i in scope]
        if len(set(on_site)) != 1:
            continue
        label, part = (None, None) if secondary else label_of(provision)
        out.append({"dokumento_id": on_site[0], "tier": TIERS[tier], "class": CLASSES[cls], "secondary": bool(secondary),
                    "provision": plain(provision) or None, "label": label, "part": part,
                    "explanation": plain(explanation), "example": example or None})
    with urllib.request.urlopen(urllib.request.Request(f"https://api.github.com/repos/{REPO}/commits/{a.commit}",
                                headers={"User-Agent": "atviri-teises-aktai import"}), timeout=60) as r:
        as_of = json.load(r)["commit"]["committer"]["date"][:10]  # the texts were read by then
    doc = {"source": {"name": "ltlaw", "repository": f"https://github.com/{REPO}", "commit": a.commit, "as_of": as_of,
                      "findings_page": "https://mykolasmi.github.io/ltlaw/radiniai.html",
                      "licence": "CC BY 4.0 (data), MIT (code)", "read_on": dt.date.today().isoformat(),
                      "note": "Possible drafting errors found by the project's rules and AI models; not reviewed by lawyers."},
           "rows": out}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text("{\"source\": " + json.dumps(doc["source"], ensure_ascii=False) + ",\n\"rows\": [\n"
                     + ",\n".join(json.dumps(r, ensure_ascii=False) for r in out) + "\n]}\n")  # a row a line: diffs stay readable
    by = {}
    for r in out:
        by[r["tier"]] = by.get(r["tier"], 0) + 1
    print(f"{len(out)} findings for {len({r['dokumento_id'] for r in out})} acts on the site: {by}; "
          f"with an article: {sum(1 for r in out if r['label'])} -> {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
