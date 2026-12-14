#!/usr/bin/env python3
"""Check a slice of the scope against e-tar and merge it into validation/ (rolling validation).

Usage: uv run bin/validate_rolling.py [scope/v1.yaml] [--acts N] [--day YYYY-MM-DD] [--dry-run]

The whole scope takes ~12 h at e-tar's polite pace (D-004: 3 s between requests), so the homepage's check went stale
or covered a tenth of the acts (2026-12-13 review, R1). This runs the three validators (validate_scope,
validate_currency, validate_today_text) on the N acts never checked, or checked longest ago, writes their results to
out/rolling/, and merges them into validation/*.json with each act's own "day". The totals are recomputed from the
merged rows; acts no longer in the scope are dropped. A weekly slice of ~1/7 keeps every act checked within weeks.
Results already in validation/ without a day take the file's day. Exit code 1 if the merged result has a silent error
or a wrong today's text.
"""
import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
VAL = ROOT / "validation"
NAMES = ("scope", "currency", "today_text")


def load(name: str) -> dict:
    p = VAL / f"{name}.json"
    d = json.loads(p.read_text()) if p.exists() else {"acts": {}}
    for row in d["acts"].values():
        row.setdefault("day", d.get("day"))
    return d


def pick(acts: list[dict], done: dict[str, dict], n: int, first: list[str] = ()) -> list[dict]:
    """Never checked first, then the oldest checks; within each, the acts in `first` (e.g. the most read) first, in its
    order, then scope order."""
    lt = [a for a in acts if not a["dokumento_id"].startswith("EU.")]  # EU acts: checked against EUR-Lex (D-037)
    rank = {abbr: k for k, abbr in enumerate(first)}
    order = sorted(range(len(lt)), key=lambda i: ((done.get(lt[i]["abbr"]) or {}).get("day") or "",
                                                  rank.get(lt[i]["abbr"], len(rank)), i))
    return [lt[i] for i in order[:n]]


def merge(old: dict, new: dict, picked: set[str], keep: set[str], day: str) -> dict:
    rows = {k: v for k, v in old["acts"].items() if k in keep and k not in picked}
    for k, v in new["acts"].items():
        rows[k] = {**v, "day": day}
    out = {k: v for k, v in old.items() if k != "acts"}
    out.update({k: v for k, v in new.items() if k not in ("acts", "day")})
    days = sorted(r["day"] for r in rows.values() if r.get("day"))
    out["day"], out["first_day"] = (days[-1], days[0]) if days else (day, day)
    out["acts"] = dict(sorted(rows.items()))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scope", nargs="?", default="scope/v1.yaml")
    ap.add_argument("--acts", type=int, default=400, help="how many acts to check (default 400, ~1/7 of the scope)")
    ap.add_argument("--day", default=dt.date.today().isoformat())
    ap.add_argument("--dry-run", action="store_true", help="list the acts that would be checked, run nothing")
    ap.add_argument("--first", help="a file of act abbreviations, one per line, to check first (e.g. the most read)")
    a = ap.parse_args()
    acts = yaml.safe_load(open(ROOT / a.scope))["acts"]
    old = {n: load(n) for n in NAMES}
    first = [l.strip() for l in open(a.first) if l.strip()] if a.first else []
    sel = pick(acts, old["currency"]["acts"], a.acts, first)
    never = sum(1 for x in sel if x["abbr"] not in old["currency"]["acts"])
    print(f"{len(sel)} acts: {never} never checked, {len(sel) - never} oldest "
          f"({min(((old['currency']['acts'].get(x['abbr']) or {}).get('day') or '-') for x in sel) if sel else '-'})")
    if a.dry_run:
        print(" ".join(x["abbr"] for x in sel))
        return
    work = ROOT / "out" / "rolling"
    work.mkdir(parents=True, exist_ok=True)
    (work / "scope.yaml").write_text(yaml.safe_dump({"acts": sel}, allow_unicode=True, sort_keys=False))
    runs = {"scope": ["bin/validate_scope.py", "--show", "0"],
            "currency": ["bin/validate_currency.py", "--day", a.day, "--show", "2"],
            "today_text": ["bin/validate_today_text.py", "--day", a.day, "--show", "2"]}
    new = {}
    for name, cmd in runs.items():  # scope first: it fetches the version lists and pages the others then read cached
        (work / f"{name}.json").unlink(missing_ok=True)
        with open(work / f"{name}.log", "w") as log:
            rc = subprocess.run([sys.executable, cmd[0], str(work / "scope.yaml"), *cmd[1:], "--out", str(work)],
                                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT).returncode
        if not (work / f"{name}.json").exists():
            sys.exit(f"{name}: no result (exit {rc}), see {work / name}.log; validation/ left as it was")
        new[name] = json.loads((work / f"{name}.json").read_text())
        print(f"{name}: exit {rc}, {len(new[name]['acts'])} rows, log {work / name}.log")
    picked = {x["abbr"] for x in sel}
    keep = {x["abbr"] for x in acts}
    cur = merge(old["currency"], new["currency"], picked, keep, a.day)
    cur["silent_errors"] = sum(r.get("silent_errors", 0) for r in cur["acts"].values())
    cur["unverified"] = sorted(k for k, r in cur["acts"].items() if r.get("unverified"))
    scp = merge(old["scope"], new["scope"], picked, keep, a.day)
    tt = merge(old["today_text"], new["today_text"], picked, keep, a.day)
    tt["total"] = {k: sum(r.get(k, 0) for r in tt["acts"].values()) for k in ("flagged", "found", "ok", "wrong")}
    for name, d in (("currency", cur), ("scope", scp), ("today_text", tt)):
        (VAL / f"{name}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
    lt = sum(1 for x in acts if not x["dokumento_id"].startswith("EU."))
    fails = sorted(k for k, r in scp["acts"].items() if r.get("ok") is False)
    print(f"merged: {len(cur['acts'])} of {lt} Lithuanian acts checked, {cur['first_day']}..{cur['day']}; "
          f"silent errors {cur['silent_errors']} {[k for k, r in cur['acts'].items() if r.get('silent_errors')]}; "
          f"unverified {cur['unverified']}; parser differences in {len(fails)} acts; today's text wrong {tt['total']['wrong']}")
    sys.exit(1 if cur["silent_errors"] or tt["total"]["wrong"] else 0)


if __name__ == "__main__":
    main()
