#!/usr/bin/env python3
"""Merge an audited batch of plain-language explanations into explanations/<act>.json (D-080, D-083).

Usage: uv run bin/explain_apply.py private/explain/<batch> [--writer "Claude Opus"] [--dry-run]

The batch folder holds packets/ (from bin/explain_queue.py --packets), final.json (the corrected drafts: a list of
{"act", "label", "fingerprint", "summary"}) and audit.json ({"claims", "errors", "wrong", "misleading",
"unsupported", "grammar", "full": true, "fixed": true, "audited_on"}). Each explanation is stored with the
fingerprint and the text (by part) of the article it explains, so that a later change of the article can be shown to
the writer as a diff. An entry whose fingerprint differs from its packet's is refused: the article changed after
the packet was made, so the draft explains a text that is no longer shown. Checked drafts that are NOT published are
recorded all the same, by hand, in explanations/unpublished/<batch>.json: {"writer", "written_on", "why", "audit"}.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ltlaw import explain  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("batch", type=pathlib.Path)
    ap.add_argument("--writer", default="Claude Opus", help="who wrote it: each writer has its own accuracy record")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    final = json.loads((a.batch / "final.json").read_text())
    audit = json.loads((a.batch / "audit.json").read_text())
    if not (audit.get("full") and audit.get("fixed")):
        sys.exit("audit.json must say full: true (every claim checked) and fixed: true (its findings corrected)")
    batch_id = a.batch.name
    by_act: dict[str, list] = {}
    refused = []
    for e in final:
        pk = json.loads((a.batch / "packets" / f"{e['act']}-{e['label']}.json").read_text())
        if e.get("fingerprint") != pk["fingerprint"]:
            refused.append(f"{e['act']} {e['label']}: fingerprint {e.get('fingerprint')} is not the packet's {pk['fingerprint']}")
            continue
        by_act.setdefault(e["act"], []).append((e, pk))
    for k, items in sorted(by_act.items()):
        p = explain.DIR / f"{k}.json"
        doc = json.loads(p.read_text()) if p.exists() else {"method": {
            "writer": f"{a.writer} (general-purpose agent), given only the article's text and its defined terms",
            "auditor": "Claude Opus, independent agent: atomic claims checked against the official text",
            "rules": "every sentence ends with its basis; qualifiers kept; no advice; no outside knowledge"}, "batches": {}, "articles": {}}
        n = len(items)
        share = {f: round(audit.get(f, 0) * n / len(final)) for f in ("claims", "errors", "wrong", "misleading", "unsupported", "grammar")}
        by = audit.get("by_article") or {}
        if by:  # exact per-act counts when the auditor gave them per article
            for f in ("claims", "errors"):
                share[f] = sum(by.get(f"{k} {e['label']}", {}).get(f, 0) for e, _ in items)
        doc["batches"][batch_id] = {"written_on": audit.get("written_on") or dt.date.today().isoformat(), "writer": a.writer,
                                    "audit": {**share, "audited_on": audit.get("audited_on"), "full": True, "fixed": True,
                                              **({"second": audit["second"]} if audit.get("second") else {}),
                                              "note": "every claim checked; the errors found were corrected before publication"}}
        for e, pk in items:
            doc["articles"][e["label"]] = {"summary": e["summary"].strip(), "fingerprint": pk["fingerprint"],
                                           "batch": batch_id, "text": pk["blocks"]}
        print(f"{k}: {n} explanations, batch {batch_id}, audit {share['claims']} claims / {share['errors']} errors; "
              f"{len(doc['articles'])} in all")
        if not a.dry_run:
            p.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
    for w, r in explain.records().items():
        print(f"{w}'s drafts: {r['claims']} claims, {r['errors']} errors, bound {explain.lower_bound(r['claims'], r['errors']):.4f}"
              f" " + (" before this batch" if a.dry_run else ""))
    for w, r in explain.published_records().items():  # what the mark rests on (D-090)
        print(f"{w}'s corrected texts, second audits: {r['claims']} claims, {r['errors']} errors, bound "
              f"{explain.lower_bound(r['claims'], r['errors']):.4f} ({'meets' if explain.passes(r) else 'below'} 98 %)")
    for r in refused:
        print("REFUSED", r)


if __name__ == "__main__":
    main()
