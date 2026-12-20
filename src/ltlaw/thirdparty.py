"""Others' open findings about the texts (D-081): possible drafting errors published by open projects with their code,
data and method, shown with attribution, the project's own tier and our check. Never our conclusion, never in the law
text (D-002).

Source today: external/ltlaw/findings.json (bin/import_ltlaw.py; ltlaw, data CC BY 4.0). Pages show the project's
top tier only ("Patikrinta": a stronger model compared the place with the official text); the article JSON and
get_article carry every imported tier with its name, so an agent can weigh them.

Our check, where the data allow one: a finding that says an article "neteko galios" (or is not there) is
"patikrinta mūsų duomenimis" when our text of the same act has that article repealed or lacks it. Otherwise
"nepatikrinta". The project read the texts by the date in the source (`as_of`): a later amendment may have fixed one.
"""
from __future__ import annotations

import json
import pathlib
import re

FILE = pathlib.Path(__file__).resolve().parents[2] / "external" / "ltlaw" / "findings.json"
TIER = {"patikrinta": "Patikrinta (stipresnis DI modelis sulygino su oficialiu tekstu)",
        "tiketina": "Tikėtina klaida (dvi patikros sutaria, su oficialiu tekstu nelyginta)",
        "ziureti": "Reikia pažiūrėti"}
CLASS = {"ref": "Bloga nuoroda", "text": "Teksto klaida", "term": "Nevienodos sąvokos", "contra": "Prieštaravimas",
         "date": "Blogas terminas ar data", "upd": "Neaiškus pakeitimas", "num": "Numeracijos klaida",
         "body": "Institucijų painiava", "other": "Kita"}
SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹"
RE_GONE = re.compile(r"(\d+(?:\.\d+)?)([⁰¹²³⁴⁵⁶⁷⁸⁹]*) straipsn\w*,?(?: kuris)? (?:neteko galios|panaikintas|nėra)")


def load(path: pathlib.Path = FILE) -> tuple[dict, dict[str, list[dict]]]:
    """(source, rows by TAR document id); nothing when the file is missing."""
    if not path.exists():
        return {}, {}
    doc = json.loads(path.read_text())
    by: dict[str, list[dict]] = {}
    for r in doc["rows"]:
        by.setdefault(r["dokumento_id"], []).append(r)
    return doc["source"], by


def _label(num: str, sup: str) -> str:
    return num + ("-" + "".join(str(SUP.index(c)) for c in sup) if sup else "")


def our_check(row: dict, labels: set[str], repealed: set[str]) -> str | None:
    """Our data's word on a finding of this act, or None (not checked)."""
    if row["class"] != "ref" or row.get("secondary"):
        return None
    gone = [_label(n, s) for n, s in RE_GONE.findall(row["explanation"])]
    if gone and all(g in repealed or g not in labels for g in gone):
        return "patikrinta mūsų duomenimis: " + ", ".join(
            f"{pretty(g)} str. šiame akte {'neteko galios' if g in repealed else 'nėra'}" for g in gone)
    return None


def pretty(label: str) -> str:
    n, _, s = label.partition("-")
    return n + "".join(SUP[int(c)] for c in s)


def for_article(rows: list[dict], label: str, labels: set[str], repealed: set[str], source: dict) -> list[dict]:
    """The findings that name this article, each with its tier's and class's names, our check and the source."""
    out = []
    for r in rows:
        if r["label"] != label:
            continue
        out.append({"tier": r["tier"], "tier_name": TIER.get(r["tier"], r["tier"]), "class": r["class"],
                    "class_name": CLASS.get(r["class"], r["class"]), "provision": r["provision"], "part": r["part"],
                    "explanation": r["explanation"], "our_check": our_check(r, labels, repealed) or "nepatikrinta",
                    "source": source.get("name"), "source_url": source.get("findings_page") or source.get("repository")})
    return out
