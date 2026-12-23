#!/usr/bin/env python3
"""Carry the stored explanations over to the fingerprint that ignores raised digits (D-104, explain.text_fingerprint).

Usage: uv run bin/explain_carry.py <a published site's folder> [--write]

An explanation whose stored fingerprint is, by the earlier rule, that of its article as published in that folder gets the
new fingerprint of the same text. Any other is left as it is and listed (its text had changed already, or it is carried
over). Nothing but the fingerprint changes; a second run changes nothing. For packets written before the change, too.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ltlaw.explain import DIR, text_fingerprint  # noqa: E402
from ltlaw.ledger import fingerprint  # noqa: E402


def earlier(a: dict) -> str:
    return fingerprint(SimpleNamespace(title=a["title"] or "", blocks=[SimpleNamespace(text=b["text"], kind=b.get("kind")) for b in a["blocks"]]))


def carry(doc: dict, articles: dict[str, dict]) -> tuple[int, list[str]]:
    """Changes `doc`; (how many got a new fingerprint, the labels left as they were though theirs is not the new one)."""
    n, left = 0, []
    for label, e in doc.get("articles", {}).items():
        a = articles.get(label)
        new = a and text_fingerprint(a["title"], [(b.get("kind"), b["text"]) for b in a["blocks"]])
        if a and e["fingerprint"] == new:
            continue
        if a and e["fingerprint"] == earlier(a):
            e["fingerprint"] = new
            n += 1
        else:
            left.append(label)
    return n, left


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("site", type=pathlib.Path)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    index = {x["key"]: x for x in json.loads((a.site / "api/v1/acts.json").read_text())["acts"]}
    for p in sorted(DIR.glob("*.json")):
        doc = json.loads(p.read_text())
        f = a.site / unquote(urlsplit(index[p.stem]["url"]).path).strip("/") / "data.json"
        n, left = carry(doc, {x["label"]: x for x in json.loads(f.read_text())["articles"]})
        print(f"{p.stem}: {len(doc.get('articles', {}))} stored, {n} carried over" + (f", left: {', '.join(left)}" if left else ""))
        if a.write and n:
            p.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
