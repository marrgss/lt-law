#!/usr/bin/env python3
"""Checked signpost lines -> signposts/<name>.json, half of the pages chosen by lot not to show them (D-102).

  uv run bin/signpost_lot.py lines.json --reads reads.json --site out/<build> --name test-2027-01 --seed 20261224

lines.json: {"batch": {"id", "written_on", "writer", "audit"}, "pages": [{"act", "label", "lines": [{"when", "act", "label", "part", "kind", "also"?: [{"act", "label"}]}]}]}
reads.json: {"paths": {"<path>": reads}}. The pages are paired by reads within a kind (article, point), so that both
halves are read about equally; a coin with a written-down seed decides within each pair. The left-over page of a kind
shows its lines and is not part of the test. Nor is a page whose every line gives the answer itself (kind "answer"):
whoever reads it needs to open nothing, so it is shown; only lines of the kind "leads" are drawn and counted. The fingerprints are taken from the build's data (what the writer read).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ltlaw.explain import text_fingerprint  # noqa: E402
from ltlaw.signposts import LONGEST, MOST  # noqa: E402


def lot(pages: list[dict], seed: int) -> list[dict]:
    """Each page with "arm" and "pair". `pages`: {"act", "label", "kind", "reads", ...}."""
    leads = lambda x: any(n["kind"] == "leads" for n in x["lines"])  # noqa: E731
    rng, out = random.Random(seed), [{**x, "arm": "shown", "pair": None} for x in pages if not leads(x)]
    pages = [x for x in pages if leads(x)]
    for kind in sorted({x["kind"] for x in pages}):
        xs = sorted((x for x in pages if x["kind"] == kind), key=lambda x: (-x["reads"], x["act"], x["label"]))
        for i in range(0, len(xs) - 1, 2):
            first = rng.random() < 0.5
            out += [{**xs[i + k], "arm": "shown" if (k == 0) == first else "held", "pair": f"{kind}-{i // 2 + 1}"} for k in (0, 1)]
        if len(xs) % 2:
            out.append({**xs[-1], "arm": "shown", "pair": None})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lines"), ap.add_argument("--reads", required=True), ap.add_argument("--site", required=True)
    ap.add_argument("--name", required=True), ap.add_argument("--seed", type=int, required=True)
    a = ap.parse_args()
    site, doc = pathlib.Path(a.site), json.loads(pathlib.Path(a.lines).read_text())
    reads, data = json.loads(pathlib.Path(a.reads).read_text())["paths"], {}
    keys = {x["key"]: x for x in json.loads((site / "api/v1/acts.json").read_text())["acts"]}

    def end(act: str, label: str) -> dict:
        if act not in data:
            path = "/" + keys[act]["url"].split("/", 3)[3]
            data[act] = {x["label"]: x for x in json.loads((site / path.strip("/") / "data.json").read_text())["articles"]}
        x = data[act][label]
        if x["status"]["state"] != "current":
            raise SystemExit(f"{act} {label}: {x['status']['state']}, not in force today")
        return x

    def fp(x: dict) -> str:
        return text_fingerprint(x["title"], [(b["kind"], b["text"]) for b in x["blocks"]])

    pages = []
    for x in doc["pages"]:
        here = end(x["act"], x["label"])
        path = "/" + here["url"].split("/", 3)[3]
        if not 1 <= len(x["lines"]) <= MOST:
            raise SystemExit(f"{path}: {len(x['lines'])} lines")
        lines = []
        for n in x["lines"]:
            to = end(n["act"], n["label"])
            if len(n["when"]) > LONGEST or n["when"].endswith((".", ":")):
                raise SystemExit(f"{path}: at most {LONGEST} characters, no full stop or colon at the end: {n['when']}")
            if n.get("part") and n["part"] not in {b["anchor"] for b in to["blocks"]}:
                raise SystemExit(f"{path}: {to['url']} has no #{n['part']}")
            if n["kind"] not in ("answer", "leads"):
                raise SystemExit(f"{path}: kind {n['kind']}")
            if to["url"] == here["url"]:
                raise SystemExit(f"{path}: points at itself")
            lines.append({"when": n["when"], "act": n["act"], "label": n["label"], "part": n.get("part") or "", "kind": n["kind"], "fingerprint": fp(to),
                          **({"also": [{**y, "fingerprint": fp(end(y["act"], y["label"]))} for y in n["also"]]} if n.get("also") else {})})
        pages.append({"act": x["act"], "label": x["label"], "kind": "point" if "/p/" in path else "article", "reads": reads.get(path, 0),
                      "fingerprint": fp(here), "batch": doc["batch"]["id"], "lines": lines})
    done = lot(pages, a.seed)
    b = {k: v for k, v in doc["batch"].items() if k != "id"}
    out = ROOT / "signposts" / f"{a.name}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"seed": a.seed, "batches": {doc["batch"]["id"]: b}, "pages": done}, ensure_ascii=False, indent=1) + "\n")
    for arm in ("shown", "held"):
        xs = [x for x in done if x["arm"] == arm and x["pair"]]
        print(f"{arm}: {len(xs)} pages, {sum(x['reads'] for x in xs)} reads, {sum(len(x['lines']) for x in xs)} lines")
    print(f"outside the test: {sum(not x['pair'] for x in done)} pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
