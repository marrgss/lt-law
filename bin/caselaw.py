#!/usr/bin/env python3
"""Court practice (VISION §4): derive which articles on the site each Supreme Court (LAT) and Supreme Administrative
Court (LVAT) ruling cites, from ruling texts fetched locally (out/caselaw/texts.jsonl, never published), into
derived facts only: data/state/caselaw.jsonl, one ruling a line:

  {"id": <TAR document id>, "court": "LAT"|"LVAT", "kind": <rusis>, "date": <adopted>, "case": <case or document no>,
   "tar": <TAR code>, "cites": [[<act key>, <article label>, <part or null>], …]}

No ruling text, no names: the e-tar link is built from the id. Template selection-panel rulings ("DOK-…") are kept
but marked kind "atranka" (counted, never listed). Re-run after a backfill or an increment; the file is rewritten.

Usage: uv run bin/caselaw.py [--texts out/caselaw/texts.jsonl] [--acts <the site's api/v1/acts.json>] [--out …]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ltlaw.caselaw import Extractor, numbers_from  # noqa: E402


def court_of(inst: str) -> str | None:
    if inst.startswith("Lietuvos Aukščiausiasis Teismas"):
        return "LAT"
    if inst.startswith("Lietuvos vyriausiasis administracinis teismas"):
        return "LVAT"
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--texts", type=pathlib.Path, default=ROOT / "out/caselaw/texts.jsonl")
    ap.add_argument("--acts", type=pathlib.Path, required=True, help="a build's acts list (<out>/api/v1/acts.json, its data.json files beside it)")
    ap.add_argument("--out", type=pathlib.Path, default=ROOT / "data/state/caselaw.jsonl")
    a = ap.parse_args()
    acts = [x for x in json.loads(a.acts.read_text())["acts"] if "/es/" not in x["url"]]
    site = a.acts.resolve().parents[2]
    for x in acts:  # from which day its numbers mean today's provisions
        data = json.loads((site / x["url"].split("/", 3)[3] / "data.json").read_text())
        x["numbers_from"] = numbers_from(data["act"].get("in_force_since"))
    X = Extractor(acts)
    n = kept = 0
    seen = set()
    rows = []
    with a.texts.open() as f:
        for line in f:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue  # a line cut by an interrupted backfill
            m = r["meta"]
            if r["dokumento_id"] in seen or not (court := court_of(m.get("priemusi_inst") or "")):
                continue
            seen.add(r["dokumento_id"])
            n += 1
            cites = X.cites(r.get("tekstas_lt") or "", m["priimtas"])
            if not cites:
                continue
            kept += 1
            nr = re.sub(r"^\d{4}-\d{2}-\d{2}\s*", "", m.get("atv_dok_nr") or "")  # "2026-12-02 Nr. AB-…": the date is shown apart
            rows.append({"id": r["dokumento_id"], "court": court, "kind": "atranka" if "DOK-" in nr else m.get("rusis"),
                         "date": m["priimtas"], "case": nr, "tar": m.get("tar_kodas"),
                         "cites": sorted({(c["act"], c["article"], c["part"]) for c in cites}, key=lambda x: (x[0], x[1], x[2] or ""))})
    rows.sort(key=lambda x: (x["date"], x["id"]))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"{n} rulings read, {kept} cite the site's articles ({sum(len(r['cites']) for r in rows)} citations) -> {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
