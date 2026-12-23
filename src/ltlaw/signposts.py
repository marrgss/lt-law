"""Signposts (D-102): up to three lines above a provision's text that say who should read on, and why.

"Jei auginate vaiką iki 3 metų, šis pagrindas netaikomas: DK 61 str." A bare link gives a path, not a reason to take it.

Source: signposts/<name>.json (tracked; written and checked offline, never at build time):
  {"batches": {"<id>": {"written_on", "writer", "audit"}},
   "pages": [{"act", "label", "fingerprint", "arm": "shown" | "held", "batch",
              "lines": [{"when": "<who should read on, and why>", "act", "label", "part", "fingerprint",
                         "also": [{"act", "label", "fingerprint"}]}]}]}
A line is shown only while both ends are the texts it was written from (render.printed_fingerprint) and both are in force
today: otherwise it goes away until it is written and checked again. "also": other provisions the line rests on ("tik
teismo tvarka" beside a link to CK 6.611 is said in CK 6.610); they must stand too. "held" pages are the test's other half: they have
lines, so what a reader would have been pointed to is known, but the page doesn't show them (bin/signpost_lot.py).
"""
from __future__ import annotations

import json
import pathlib
from html import escape

DIR = pathlib.Path(__file__).resolve().parents[2] / "signposts"
MOST, LONGEST = 3, 180  # lines a page; characters a line


def load(folder: pathlib.Path = DIR) -> list[dict]:
    """Every page's lines, in file order; a page named twice stops the build (one of the two would silently win)."""
    pages, seen = [], set()
    for p in sorted(folder.glob("*.json")) if folder.exists() else []:
        for x in json.loads(p.read_text())["pages"]:
            if (k := (x["act"], x["label"])) in seen:
                raise SystemExit(f"signposts: {k} is named twice")
            seen.add(k)
            pages.append(x)
    return pages


def audit(folder: pathlib.Path = DIR) -> dict | None:
    """Every batch's checks together, for /apie/: {"lines", "claims", "errors", "wrong", "first": {"lines", "wrong", "misleading"}}."""
    found = [b["audit"] for p in (sorted(folder.glob("*.json")) if folder.exists() else []) for b in json.loads(p.read_text())["batches"].values()]
    if not found:
        return None
    add = lambda xs, k: sum(x[k] for x in xs)  # noqa: E731
    return {**{k: add(found, k) for k in ("lines", "claims", "errors", "wrong")},
            "first": {k: add([x["first"] for x in found], k) for k in ("lines", "wrong", "misleading")}}


def wanted(pages: list[dict]) -> set[tuple[str, str]]:
    """The provisions whose text and state the lines depend on: (act, label) of both ends and of what else a line rests on."""
    return {(x["act"], x["label"]) for x in pages} | {(n["act"], n["label"]) for x in pages for y in x["lines"] for n in [y, *y.get("also", [])]}


def standing(x: dict, facts: dict[tuple[str, str], dict]) -> list[dict]:
    """The page's lines that may be shown, each with its target's facts {"url", "cite", "fingerprint", "state"}."""
    ok = lambda f, fp: bool(f) and f["state"] == "current" and f["fingerprint"] == fp  # noqa: E731
    if not ok(facts.get((x["act"], x["label"])), x["fingerprint"]):
        return []
    return [{**n, "to": t} for n in x["lines"] if ok(t := facts.get((n["act"], n["label"])), n["fingerprint"])
            and all(ok(facts.get((y["act"], y["label"])), y["fingerprint"]) for y in n.get("also", []))][:MOST]


def html(lines: list[dict]) -> str:
    li = "".join(f'<li>{escape(n["when"])}: <a href="{escape(n["to"]["url"])}{"#" + escape(n["part"]) if n.get("part") else ""}">'
                 f'{escape(n["to"]["cite"])}</a></li>' for n in lines)
    return ('\n<div class="notes chk" id="kada-skaityti" data-ai-generated="true"><h2 class="chk-h">Kada skaityti dar '
            f'<span class="badge b-ai">DI / AI – sugeneruota</span></h2><ul>{li}</ul></div>')
