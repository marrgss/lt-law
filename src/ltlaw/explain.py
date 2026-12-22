"""Plain-language explanations (D-080): model-written prose in a separate, labelled block below the law text.

Source: explanations/<act key>.json (tracked; written and audited offline, never at build time):
  {"method": {...}, "batches": {"<id>": {"written_on", "writer", "audit": {"claims", "errors", "audited_on"}}},
   "articles": {"<label>": {"summary": "<Lithuanian text>", "fingerprint": "<ledger.fingerprint of the article as
   explained>", "batch": "<id>"}}}
An explanation is shown only while the article's text is the one it explains (same fingerprint): a changed article
loses its block until it is rewritten and audited again (never silently replaced). Never for an article that is
repealed, not yet in force or flagged (shown_state other than current). The audit status comes from the batch:
"patikrinta" only when it was checked in full and corrected and the writer's whole record, over every act, meets
D-080's bound (149 claims with no error, or 313 with at most 2; D-083); otherwise
"neįvertinta". Each article also keeps "text": [[anchor, text], …] as explained, for the diff when it changes.
"""
from __future__ import annotations

import json
import pathlib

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


def pooled(docs: list[dict]) -> tuple[int, int]:
    """Claims and errors of every batch, of every act, whose every claim was checked (D-083)."""
    au = [b["audit"] for d in docs for b in d.get("batches", {}).values() if (b.get("audit") or {}).get("full")]
    return sum(x.get("claims", 0) for x in au), sum(x.get("errors", 0) for x in au)


def record() -> dict:
    """The writer's whole record. The bound is a statement about the writer, and the writer and its rules are the same
    for every act: counted act by act, the best act would carry a mark the method as a whole hasn't earned."""
    c, e = pooled([json.loads(p.read_text()) for p in sorted(DIR.glob("*.json"))] if DIR.exists() else [])
    return {"claims": c, "errors": e}


def shown_audited(audit: dict | None, rec: dict) -> bool:
    """Checked in full, its findings fixed, and the writer's whole record meets D-080's bound."""
    return bool(audit and audit.get("full") and audit.get("fixed")) and passes(rec)


def load(act_key: str) -> dict | None:
    p = DIR / f"{act_key}.json"
    return json.loads(p.read_text()) if p.exists() else None


def for_article(doc: dict | None, label: str, fingerprint: str, shown_state: str, rec: dict | None = None) -> dict | None:
    if not doc or shown_state != "current":
        return None
    a = doc.get("articles", {}).get(label)
    if not a or a.get("fingerprint") != fingerprint:
        return None
    b = doc.get("batches", {}).get(a.get("batch"), {})
    audit = b.get("audit")
    return {"summary": a["summary"], "html": linked(a["summary"]), "sentences": [linked(x) for x in sentences(a["summary"])],
            "written_on": b.get("written_on"), "writer": b.get("writer"),
            "audited": shown_audited(audit, rec if rec is not None else record()), "audit": audit}


def linked(summary: str) -> "Markup":
    """The summary escaped, each basis "(2 d.)", "(2 d. 3 p.)", "(3–4 d.)", "(1 d. 2, 5–6 p.)", "(3 p.)" linked to its
    part or point on the page; "(str.)" (an article without parts) and "(—)" stay plain."""
    import re
    from markupsafe import Markup, escape

    def one(m: "re.Match") -> str:
        part, point = m.group(1), m.group(2)
        href = f"#d{part}" + (f"-p{point}" if point else "")
        return f'(<a href="{href}">{escape(m.group(0)[1:-1])}</a>)'

    def pts(m: "re.Match") -> str:  # points straight under the article, no parts: "(3 p.)", "(1–2 p.)"
        return f'(<a href="#p{m.group(1)}">{escape(m.group(0)[1:-1])}</a>)'
    pl = r"(\d+)(?:[–-]\d+)?(?:, \d+(?:[–-]\d+)?)* p\."  # "2 p.", "1–2 p.", "2, 5–6 p." (linked to the first)
    rx = re.compile(r"\((\d+)(?:[–-]\d+)? d\.(?: " + pl + r")?\)")
    out = rx.sub(one, str(escape(summary)))
    return Markup(re.compile(r"\(" + pl + r"\)").sub(pts, out))


def summary() -> list[dict]:
    """Per act with explanations: the batches and their audits, for the about page's "Kaip tai padaryta" (D-080)."""
    out = []
    for p in sorted(DIR.glob("*.json")) if DIR.exists() else []:
        d = json.loads(p.read_text())
        out.append({"act": p.stem, "articles": len(d.get("articles", {})), "batches": [{"id": k, **v} for k, v in d.get("batches", {}).items()]})
    return out


def sentences(summary: str) -> list[str]:
    """The summary split after each basis mark ("… (2 d.)." / "… (—).") for one sentence a line; the words unchanged."""
    import re
    parts = re.split(r"(?<=\))\.\s+(?=[A-ZĄČĘĖĮŠŲŪŽ„])", summary.strip())
    return [x if x.endswith(".") else x + "." for x in parts if x]
