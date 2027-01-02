"""Plain-language explanations (D-080): model-written prose in a separate, labelled block below the law text.

Source: explanations/<act key>.json (tracked; written and audited offline, never at build time):
  {"method": {...}, "batches": {"<id>": {"written_on", "writer", "audit": {"claims", "errors", "audited_on"}}},
   "articles": {"<label>": {"summary": "<Lithuanian text>", "fingerprint": "<text_fingerprint of the article as
   explained>", "batch": "<id>"}}}
An explanation is shown only while the article's text is the one it explains (same fingerprint): a changed article
loses its block until it is rewritten and audited again (never silently replaced). Never for an article that is
repealed, not yet in force or flagged (shown_state other than current). The audit status comes from the batch:
"patikrinta" only when it was checked in full and corrected, the corrected text was checked again by an auditor who saw
no earlier review, and those second checks of the writer's texts, over every act, meet the bound (149 claims with no
error, or 313 with at most 2; D-080, D-083, D-090); otherwise "neįvertinta". Each article also keeps "text": [[anchor, text], …] as explained, for the diff when it changes.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import pathlib

from . import reuse

DIR = pathlib.Path(__file__).resolve().parents[2] / "explanations"


def lower_bound(n: int, errors: int, alpha: float = 0.05) -> float:
    """The exact (Clopper–Pearson) one-sided lower confidence bound of the share of correct claims."""
    from math import comb
    if n <= 0 or errors > n:
        return 0.0
    lo, hi = 0.0, 1.0  # the error rate p at which P(X <= errors) = alpha
    for _ in range(60):
        p = (lo + hi) / 2
        cdf = sum(comb(n, k) * p ** k * (1 - p) ** (n - k) for k in range(errors + 1))
        lo, hi = (p, hi) if cdf > alpha else (lo, p)
    return 1 - lo


def passes(audit: dict | None) -> bool:
    """D-080: a one-sided 95% bound of at least 98% correct claims (e.g. 149 claims with no error, 313 with at most 2,
    399 with 3)."""
    if not audit:
        return False
    return lower_bound(audit.get("claims", 0), audit.get("errors", 10**9)) >= 0.98


def pooled(docs: list[dict]) -> dict[str, dict]:
    """Writer -> {claims, errors} over every batch, of every act, whose every claim was checked (D-083). A document is
    an act's explanations or one unpublished batch: {"writer", "audit"}."""
    out: dict[str, dict] = {}
    for b in [b for d in docs for b in (d["batches"].values() if "batches" in d else [d])]:
        if (b.get("audit") or {}).get("full"):
            r = out.setdefault(b.get("writer") or "", {"claims": 0, "errors": 0})
            for k in r:
                r[k] += b["audit"].get(k, 0)
    return out


def records() -> dict[str, dict]:
    """Each writer's whole record. The bound is a statement about the writer, so every act counts together (act by act,
    the best act would carry a mark the writer hasn't earned), and so do its checked drafts that were never published
    (explanations/unpublished/): dropping a bad batch must not improve the figure."""
    files = [*sorted(DIR.glob("*.json")), *sorted((DIR / "unpublished").glob("*.json"))] if DIR.exists() else []
    return pooled([json.loads(p.read_text()) for p in files])


def second_checks(docs: list[dict]) -> dict[str, dict]:
    """Writer -> {claims, errors} of the blind second audits (D-090): they judge the corrected text, the one readers get;
    `pooled` counts what the drafts had. A batch's second audit is stored whole with each of its acts: counted once."""
    seen: dict[tuple, dict] = {}
    for d in docs:
        for k, b in (d.get("batches") or {}).items():
            if (s := (b.get("audit") or {}).get("second")):
                seen[(b.get("writer") or "", k)] = s
    out: dict[str, dict] = {}
    for (w, _), s in seen.items():
        r = out.setdefault(w, {"claims": 0, "errors": 0})
        for k in r:
            r[k] += s.get(k, 0)
    return out


def published_records() -> dict[str, dict]:
    """Each writer's second checks over every act: what the 98% bar is judged by (D-090)."""
    reuse.saw("writers")
    with reuse.unseen():
        return second_checks([json.loads(p.read_text()) for p in sorted(DIR.glob("*.json"))] if DIR.exists() else [])


reuse.READ["writers"] = lambda site, act: published_records()


def shown_audited(audit: dict | None, rec: dict | None) -> bool:
    """Checked in full, its findings fixed, the corrected text checked again, and the writer's second checks meet the bound."""
    return bool(audit and audit.get("full") and audit.get("fixed") and audit.get("second")) and passes(rec)


def load(act_key: str) -> dict | None:
    p = DIR / f"{act_key}.json"
    return None if reuse.absent(p) else json.loads(p.read_text())


_DATED = re.compile(r"redakcija(?:, įsigaliojanti| nuo) (\d{4}-\d\d-\d\d)")


def overtaken(a: dict, written_on: str | None, day: str) -> bool:
    """The text prints a later wording of a part under its date ("1 dalies 7 punkto redakcija, įsigaliojanti
    2027-01-01:", Statybos įst. 27), and that date came after the explanation was written: the text is the same, but
    another wording of it applies now, so the explanation is stale."""
    return any((written_on or "") < d <= day for _, t in a.get("text") or [] for d in _DATED.findall(t))


def flat(t: str) -> str:
    """Raised digits as the open data print them: 42¹ -> 421."""
    return t.translate(_SUP)


def text_fingerprint(title: str | None, blocks: list[tuple[str | None, str]]) -> str:
    """Of an article's text as the site prints it, (kind, text) a block, its raised digits flat: how much of "42¹" the site
    can print raised changes with our rules (D-104), not with the law, so it hides no explanation."""
    from types import SimpleNamespace
    from .ledger import fingerprint
    return fingerprint(SimpleNamespace(title=flat(title or ""), blocks=[SimpleNamespace(kind=k, text=flat(t)) for k, t in blocks]))


def for_article(doc: dict | None, label: str, fingerprint: str, shown_state: str, recs: dict[str, dict] | None = None,
                day: str | None = None) -> dict | None:
    if not doc or shown_state != "current":
        return None
    a = doc.get("articles", {}).get(label)
    if not a or a.get("fingerprint") != fingerprint:
        return None
    b = doc.get("batches", {}).get(a.get("batch"), {})
    if overtaken(a, b.get("written_on"), day or dt.date.today().isoformat()):
        return None
    audit = b.get("audit")
    here = {k for k, _ in a["text"] if k} if a.get("text") else None  # the text it explains, stored with it
    return {"summary": a["summary"], "html": linked(a["summary"], here), "sentences": [linked(x, here) for x in sentences(a["summary"])],
            "written_on": b.get("written_on"), "writer": b.get("writer"),
            "audited": shown_audited(audit, (published_records() if recs is None else recs).get(b.get("writer") or "")), "audit": audit}


_NUM = r"\d+[⁰¹²³⁴⁵⁶⁷⁸⁹]*(?:\.\d+[⁰¹²³⁴⁵⁶⁷⁸⁹]*)*"
_LIST = rf"{_NUM}(?:(?:[–-]|, ){_NUM})*"  # "3", "3–4", "2, 5–6", "42¹.1–42¹.2"
_BASIS = re.compile(rf"\((?:punktas, )?{_LIST} [dp]\.(?:,? {_LIST} [dp]\.)*\)")
_FIRST = re.compile(rf"({_NUM})(?:(?:[–-]|, ){_NUM})* ([dp])\.(?: ({_NUM})(?:(?:[–-]|, ){_NUM})* p\.)?")
_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def _anchor_forms(num: str) -> list[str]:
    """A number's forms in the page's anchors: 8¹ -> "8-1"; a rule's sub-point 42¹.1 -> "421.1", as the data print it."""
    flat = num.translate(_SUP)
    dashed = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: "-" + m.group(0).translate(_SUP), num)
    return [flat, dashed] if "." in num else [dashed, flat]


def linked(summary: str, anchors: set[str] | None = None) -> "Markup":
    """The summary escaped, each basis linked to the first part or point it names: "(2 d. 3 p.)", "(3–4 d.)", "(8¹ d.)",
    "(3 p.)", "(42.1 p.)", "(1 d. 2, 5–6 p., 4 d.)". `anchors`: those on the page; a basis whose place has none there
    goes to its part, or stays plain. "(str.)", "(punktas)" (its own text) and "(—)" are plain."""
    from markupsafe import Markup, escape

    def one(m: "re.Match") -> str:
        num, unit, point = _FIRST.search(m.group(0)).groups()
        forms = [("d" if unit == "d" else "p") + x for x in _anchor_forms(num)]
        if unit == "d" and point:
            forms = [f"{f}-p{x}" for f in forms for x in _anchor_forms(point)] + forms
        href = forms[0] if anchors is None else next((f for f in forms if f in anchors), None)
        return f'(<a href="#{href}">{m.group(0)[1:-1]}</a>)' if href else m.group(0)
    return Markup(_BASIS.sub(one, str(escape(summary))))


def summary() -> list[dict]:
    """Per act with explanations: the batches and their audits, for the about page's "Kaip tai padaryta" (D-080)."""
    out = []
    for p in sorted(DIR.glob("*.json")) if DIR.exists() else []:
        d = json.loads(p.read_text())
        out.append({"act": p.stem, "articles": len(d.get("articles", {})), "batches": [{"id": k, **v} for k, v in d.get("batches", {}).items()]})
    return out


def sentences(summary: str) -> list[str]:
    """The summary split after each basis mark ("… (2 d.)." / "… (—).") for one sentence a line; the words unchanged."""

    parts = re.split(r"(?<=\))\.\s+(?=[A-ZĄČĘĖĮŠŲŪŽ„\d])", summary.strip())
    return [x if x.endswith(".") else x + "." for x in parts if x]
