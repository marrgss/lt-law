#!/usr/bin/env python3
"""Is each act of a batch read and labelled right? Pass or hold, with the reason (D-114).

Usage: uv run bin/check_new_acts.py <batch.yaml> [--day YYYY-MM-DD] [--abbr X ...] [--out FILE] [--sample N] [--jobs N]

<batch.yaml> is a resolved scope file (scope/v1.yaml's format; bin/add_acts.py writes out/add/<batch>/subset.yaml). Every act
is checked against the register's own open data, all of it already on this computer: a second reading of the source text, and
what the register says about the act apart from the amending acts' texts (ltlaw.crosscheck). No request is made.
Prints a line per act that is held and the acts a person should open on e-tar.lt by hand, with links. --out writes everything
as JSON. Exit code 1 if any act is held.
"""
import argparse
import datetime as dt
import json
import multiprocessing as mp
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import yaml  # noqa: E402

from ltlaw import crosscheck, source  # noqa: E402
from ltlaw.currency import Laws  # noqa: E402

SAMPLE = 30  # drawn acts opened by hand a batch: with none wrong, fewer than 1 in 10 of the batch is (95 %)
LAWS: list = []
REGISTER = pathlib.Path(__file__).resolve().parents[1] / "out" / "universe" / "raw"


def one(job: tuple[dict, str]) -> dict:
    act, day = job
    try:
        r = crosscheck.check(act, LAWS[0], day)
    except Exception as e:  # noqa: BLE001  an act that can't be checked is not a checked act
        r = crosscheck.Report(act["abbr"], [crosscheck.Finding("not-checked", f"the check itself failed: {type(e).__name__}: {str(e)[:150]}")])
    return {"abbr": r.abbr, "dokumento_id": act["dokumento_id"], "ok": r.ok, "weak": r.weak,
            "findings": [{"code": f.code, "why": f.why, "where": f.where[:40], "hold": f.hold} for f in r.findings]}


def run(acts: list[dict], day: str, jobs: int) -> list[dict]:
    """One report per act, in the batch's order."""
    source.DOWN = "bin/check_new_acts.py reads only what is on this computer"
    source.SUVESTINE_RETRY_S = 0
    LAWS[:] = [Laws(fetch=False)]
    todo = [(a, day) for a in acts if not a["dokumento_id"].startswith("EU.")]  # EU acts: against EUR-Lex when fetched (D-037)
    if jobs < 2 or len(todo) < 4:
        return [one(j) for j in todo]
    with mp.get_context("fork").Pool(min(jobs, len(todo))) as pool:  # the register's list of acts is read once, before the fork
        return pool.map(one, todo, chunksize=1)


def changed_since(acts: list[dict], register: pathlib.Path) -> tuple[dict[str, list], str]:
    """({abbr: findings}, the list's newest publication day): amendments adopted after each stored text was fetched."""
    rows, abbr = {}, {}
    for a in acts:
        try:
            s = source.latest_snapshot(a["dokumento_id"])
        except FileNotFoundError:
            continue  # held as not checked
        if not a["dokumento_id"].startswith("EU.") and s["row"].get("priimtas") and s["row"].get("atv_dok_nr"):
            rows[a["dokumento_id"]], abbr[a["dokumento_id"]] = s, a["abbr"]
    newest = ""

    def every():
        nonlocal newest
        with open(register) as f:
            for line in f:
                r = json.loads(line)
                newest = max(newest, (r.get("paskelbta_tar") or "")[:10])
                yield r
    found = crosscheck.changed_since(rows, every())
    return {abbr[d]: v for d, v in found.items()}, newest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scope")
    ap.add_argument("--day", default=dt.date.today().isoformat())
    ap.add_argument("--abbr", nargs="*")
    ap.add_argument("--out", type=pathlib.Path)
    ap.add_argument("--sample", type=int, default=SAMPLE)
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    ap.add_argument("--register", type=pathlib.Path, help="the register's list of all acts (JSON lines, bin/fetch_meta.py fetches it): holds an act "
                    "amended after our text of it was fetched; by default the newest one in out/universe/raw")
    a = ap.parse_args()
    register = a.register or max(REGISTER.glob("dokumentas-*.jsonl"), default=None)
    acts = [x for x in yaml.safe_load(open(a.scope))["acts"] if not a.abbr or x["abbr"] in a.abbr]
    got = run(acts, a.day, a.jobs)
    if register:
        late, newest = changed_since(acts, register)
        print(f"amendments after our texts were fetched: looked for in the register's list up to {newest}")
        for r in got:
            if fs := late.get(r["abbr"]):
                r["findings"] += [{"code": f.code, "why": f.why, "where": f.where, "hold": f.hold} for f in fs]
                r["ok"] = False
    else:
        print("amendments after our texts were fetched: NOT looked for (no list of the register's acts here)")
    reports = [crosscheck.Report(r["abbr"], [crosscheck.Finding(**f) for f in r["findings"]], r["weak"]) for r in got]
    weakest, drawn = crosscheck.sample(reports, a.sample)
    held = [r for r in reports if not r.ok]
    for r in held:
        print(f"HOLD {r.abbr}: " + "; ".join(f"{f.code}: {f.why}" for f in r.findings if f.hold))
    print(f"{len(reports) - len(held)} pass, {len(held)} hold of {len(reports)} acts, labels for {a.day}")
    ids, why = {r["abbr"]: r["dokumento_id"] for r in got}, {r.abbr: r.weak for r in reports}
    for title, some in (("open by hand on e-tar.lt, the weakest evidence", weakest), ("and these, drawn from the rest", drawn)):
        if some:
            print(f"{title} ({len(some)}):")
        for x in some:
            print(f"  {x}  https://www.e-tar.lt/portal/lt/legalAct/{ids[x]}/asr" + "".join(f"\n      {w}" for w in why[x][:3]))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps({"day": a.day, "acts": {r["abbr"]: r for r in got}, "by_hand": weakest + drawn}, ensure_ascii=False, indent=1))
    sys.exit(1 if held else 0)


if __name__ == "__main__":
    main()
