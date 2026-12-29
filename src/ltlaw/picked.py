"""Provisions named on an area's pages (/sritis/<area>/ and its page of changes): some of those that assistants open more often than others.

Source: scope/picked.json, {"areas": {"<area's slug>": ["/ta/<TAR>/str/<n>/", ...]}}. A provision is shown only on a night
when it has a page and its label is "Galioja šiandien"; otherwise it is left out, and is back when the label is."""
from __future__ import annotations

import json
import pathlib

FILE = pathlib.Path(__file__).resolve().parents[2] / "scope" / "picked.json"
MOST, LONGEST = 25, 120  # provisions an area; characters of a title (a point's is its first words)


def load(file: pathlib.Path = FILE) -> dict[str, list[str]]:
    return json.loads(file.read_text())["areas"] if file.exists() else {}


def standing(paths: list[str], items: list[list], acts: list[list], base: str, current: str) -> list[dict]:
    """The provisions of `paths` in force today, by act in the site's order: [{"name", "items": [{"n", "title", "url"}]}].
    `items`, `acts`: the search index's rows (render.Site.search_items, search_acts); `current`: the label in force."""
    want, out = {base + p for p in paths[:MOST]}, {}
    for i, _, title, url, pretty, label in items:
        if url in want and label == current:
            tag, name, unit = acts[i][:3]
            title = title if len(title) <= LONGEST else title[:LONGEST - 1].rsplit(" ", 1)[0].rstrip(" ,;:–") + "…"
            out.setdefault(i, {"name": f"{tag} – {name}" if tag and tag != name else name, "items": []})["items"].append(
                {"n": f"{pretty} {unit}", "title": title, "url": url})
    return [out[i] for i in sorted(out)]
