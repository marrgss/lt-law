#!/usr/bin/env python3
"""Nightly update: fetch what changed, rebuild, check, and (later) deploy. Runs in GitHub Actions.

Usage: uv run bin/nightly.py [scope/v1.yaml] [--base-url URL] [--indexable] [--out out/site] [--no-fetch]
                             [--accept ABBR,ABBR]

Steps:
  1. merge the newest acts into data/state/laws.jsonl (new amending laws and their dates); the update
     must reach back to the newest act we already had, otherwise it pages back until it does;
  2. snapshot every scope act; a text is archived only when it changed (data/dokumentas/);
  3. build the whole site for today, Europe/Vilnius (labels change with the date even without new data);
  4. per-act checks against the last good build: articles parsed, no more than 2 % of them lost
     (unless the act was rewritten as a whole, or --accept names it), version not moving backwards.
     An act whose new text fails is rebuilt from its previous snapshot and reported; only if that
     fails too does the run fail (exit 1, nothing deployed);
  5. site checks: every article page has text; the laws list did not shrink;
  6. write out/site/status.json (data dates, warnings, health) and data/state/manifest.json.
No e-tar requests (D-004). data.gov.lt outages are warnings, not failures: the site is rebuilt
from the cached data (labels change with the date), and pages say when the data were last checked.
"""
import argparse
import collections
import datetime as dt
import importlib.util
import json
import os
import subprocess
import pathlib
import re
import shutil
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import yaml  # noqa: E402

from ltlaw import currency, pool, reuse, source, transposition  # noqa: E402
from ltlaw.currency import Laws  # noqa: E402
from ltlaw import feeds  # noqa: E402
from ltlaw.ledger import Ledger  # noqa: E402
from ltlaw.parse import parse  # noqa: E402
from ltlaw.render import STATIC_REDIRECTS, Site  # noqa: E402

MAX_DROP = 0.02
MIN_LAWS = 10_000  # the full law metadata has ~15k laws; far fewer means it's missing (fresh clone, lost state)
TEXT_ORIGIN_OK = {"Dokumentas"}
FETCH_BUDGET_S = 30 * 60  # all fetching together: building (~45 min) and the tail after it (~18 min: upcoming texts, votes,
#   checks, saving) must fit the job's 90 minutes; 40 left no room on a slow night (2026-12-09: two runs cancelled at 90)
BACKSTOP_S = 5 * 60  # unchanged texts re-fetched in full, the longest unfetched first (D-056): ~40–150 a night
SEARCH_FLOOR = 65  # bin/search_questions.json: questions whose right act must come first (of 80)


# the site as the Workers' static assets (D-032, D-051, vars.SITE_ON_WORKER): 100,000 files a Worker on Workers Paid
SITE_ON_WORKER = os.environ.get("SITE_ON_WORKER") == "true"
PAGES_FILE_LIMIT = 20000  # Cloudflare Pages (free), files a deployment: the way back while the site fit it
_spec = importlib.util.spec_from_file_location("split_site", pathlib.Path(__file__).with_name("split_site.py"))
split_site = importlib.util.module_from_spec(_spec)  # per-Worker limits (D-051); a stdlib script the deploy job runs too
_spec.loader.exec_module(split_site)


def count_laws() -> int:
    p = source.STATE / "laws.jsonl"
    return sum(1 for _ in p.open()) if p.exists() else 0


def check_act(b: dict, prev: dict | None, accept: set[str]) -> str | None:
    """Why the new build of one act must not be published, or None."""
    if b["n"] == 0:
        return "no articles parsed"
    # a rule set's points start at 1: one that starts further on lost its start (2026-11-09: MPT from 14, GDSVSET from 44,
    # SŽVVA from 36, 11 acts live so; the parser waited for a title in capitals). An independent check: validate_scope
    # parses e-tar's copy with the same parser, so both sides missed the same points.
    if b.get("unit") == "punktas" and b.get("labels") and b["labels"][0].split("-")[0] != "1":
        return f"points start at {b['labels'][0]}: the start of the document was not read"
    if not prev or b["abbr"] in accept:
        return None
    old_n, old_from = prev.get("articles"), prev.get("version_from")
    to = b.get("consolidation_valid_to")
    # an earlier version is a step back, unless it is a closed period that ends before the old one starts: a slice newly
    # prepared in front of it (CK 2026-10-27: "nuo 2027-01-01 iki 2027-10-31" before "nuo 2027-11-01", B62)
    if old_from and b["consolidation_valid_from"] and b["consolidation_valid_from"] < old_from and not (to and to < old_from):
        return f"version moved backwards ({old_from} -> {b['consolidation_valid_from']})"
    # one article lost from the same version is a broken text, however small the share (A8)
    lost = sorted(set(prev.get("labels") or []) - set(b["labels"]))
    if lost and b["consolidation_valid_from"] == old_from:
        return f"articles disappeared from the same version: {lost[:8]}"
    if old_n and b["n"] < old_n * (1 - MAX_DROP):
        rewritten = any(old_from and old_from < w <= (b["consolidation_valid_from"] or "") for w in b["rewrites"])
        # a rule set restated whole by a later order, stamped above its title (HIN 27 -> 22 points, 2026-12-01)
        rewritten = rewritten or any(old_from and old_from < w <= (b["consolidation_valid_from"] or "") for w in b.get("restated") or [])
        # D-058: a later official consolidation in place of an ended Dokumentas text (HN41 41 -> 15 points: a new wording)
        rewritten = rewritten or bool(b.get("instead_of") and old_from and (b["consolidation_valid_from"] or "") > old_from)
        if not rewritten:
            return f"articles {old_n} -> {b['n']} (more than {MAX_DROP:.0%} lost)"
    return None


def backtest_changed(scope: list[dict], changed: list[str], led: Ledger, day: str, warnings: list[str]) -> dict:
    """The ledger (D-024): compare what we said about each act whose text changed tonight with that text. A report, never a reason to
    stop: an act whose text can't be read tonight is the build's to judge, with its fallback to the last good text
    (2026-11-07: Suvestine down, an act with no cached consolidation stopped two runs here, before anything was built)."""
    out = {}
    for act in scope:
        if act["abbr"] not in changed:
            continue
        try:
            text, origin = source.act_text(act["dokumento_id"])
            if origin["origin"] == "Dokumentas":
                r = led.backtest(act["abbr"], parse(text, act.get("document")), day)
                if r["article_days"]:
                    out[act["abbr"]] = r
        except Exception as e:  # noqa: BLE001
            warnings.append(f"{act['abbr']}: back-test skipped tonight ({type(e).__name__}: {e})")
    return out


def _read_twice(act: dict) -> tuple[str, dict[str, str]]:
    from ltlaw import crosscheck
    try:
        text = source.act_text(act["dokumento_id"])[0]
        return act["abbr"], {f.code: f.why for f in crosscheck.reading(text, parse(text, act.get("document"))) if f.hold}
    except Exception as e:  # noqa: BLE001  a report, never a reason to stop
        return act["abbr"], {"not-read": f"{type(e).__name__}: {e}"[:200]}


def second_reading(scope: list[dict], day: str, simulated: bool, warnings: list[str]) -> dict:
    """Every Lithuanian act's text read a second time, apart from the parser (ltlaw.crosscheck, D-119): what the two readings
    don't agree on, by kind. What the parser does not know is reported, not left as the text of the provision before. A
    warning names what is new since the last night; it never stops a build (the page is no worse than the night before)."""
    import multiprocessing as mp
    t0, path = time.time(), source.STATE / "reading.json"
    last = json.loads(path.read_text())["acts"] if path.exists() else None
    jobs = int(os.environ.get("BUILD_WORKERS") or 0) or os.cpu_count() or 1
    with mp.get_context("fork").Pool(jobs) as p:
        found = {k: v for k, v in p.imap_unordered(_read_twice, [a for a in scope if not a["dokumento_id"].startswith("EU.")], 8) if v}
    new = {k: v for k, v in found.items() if last is not None and set(v) - set(last.get(k, []))}
    if new:
        warnings.append(f"the second reading of the texts disagrees in a new way (ltlaw.crosscheck): "
                        f"{ {k: v for k, v in list(new.items())[:10]} }")
    if not simulated:
        path.write_text(json.dumps({"day": day, "acts": {k: sorted(v) for k, v in sorted(found.items())}}, ensure_ascii=False))
    kinds: dict[str, dict[str, str]] = {}
    for k in sorted(found):
        for code, why in found[k].items():
            kinds.setdefault(code, {})[k] = why
    return {"acts": len(found), "new": sorted(new), "seconds": round(time.time() - t0), "kinds": kinds}


def refresh_texts(scope: list[dict], day: str, log: dict, warnings: list[str]) -> list[str]:
    """Step 2: every scope act's text checked, the changed ones fetched. Returns the acts whose fetch failed."""
    changed, failed, t_texts, late = [], [], time.time(), []
    due = source.awaiting_consolidation(scope, day)  # acts just amended: their new consolidation first
    log["steps"]["texts_due"] = len(due)
    # which texts changed at all: their rows' revisions, under a minute for every act (D-039). An act whose revision is
    # the one its last full fetch saw is checked without a request. Failing, every act's text is fetched as before.
    lt_ids = [a["dokumento_id"] for a in scope if not a["dokumento_id"].startswith("EU.")]
    try:
        revs = source.revisions(lt_ids)
        n_revs = len(revs)
    except Exception as e:
        revs, n_revs = {}, 0
        warnings.append(f"revisions not read ({type(e).__name__}): every act's text fetched")
    same = {i for i in lt_ids if source.revision_unchanged(i, revs.get(i))}
    try:  # EU acts: every version list and metadata in a few queries (D-056); failing, each act is asked for alone
        log["steps"]["eu_acts_in_batch"] = source.prefetch_eu([a["dokumento_id"] for a in scope])
    except Exception as e:
        warnings.append(f"EUR-Lex not read in one go ({type(e).__name__}): each EU act asked for alone")
    # the unchanged first (no request: all of them in a second), then the ones that need the network: amended acts,
    # Lithuanian before EU, the longest unchecked first, so a slow night's budget goes to changed texts and leaves
    # different acts for tomorrow, not always the same ones (D-056)
    for act in sorted(scope, key=lambda x: (x["dokumento_id"] not in same, x["dokumento_id"] not in due,
                                            x["dokumento_id"].startswith("EU."), source.last_checked(x["dokumento_id"]))):
        if time.time() - t_texts > 20 * 60:  # a slow source (2026-10-24: hours): the rest from yesterday's copies
            late.append(act["abbr"])
            continue
        if source.DOWN and not act["dokumento_id"].startswith("EU."):  # EU acts come from EUR-Lex
            late.append(act["abbr"])
            continue
        before = source.snapshots(act["dokumento_id"])
        try:
            p = source.snapshot(act["dokumento_id"], revision=revs.get(act["dokumento_id"]))
        except Exception as e:  # the reason, so a one-off (data.gov.lt's 500s) and a lasting failure can be told apart
            failed.append(f"{act['abbr']} ({type(e).__name__}: {str(e)[:80]})")
            continue
        if not before or p != before[-1]:
            changed.append(act["abbr"])
    # the backstop (D-056): unchanged revisions' texts fetched in full all the same, the longest unfetched first, for
    # BACKSTOP_S a night. A text that differs there under the revision we were told changed without a new revision:
    # revisions can't be trusted then, and the night says so (2026-11-17: 356 unchanged revisions over 17 days, 0 texts)
    t_back, n_back, unseen = time.time(), 0, []
    abbr = {x["dokumento_id"]: x["abbr"] for x in scope}
    for i in sorted(same, key=lambda i: (source.full_fetched(i), i)):
        if source.DOWN or time.time() - t_back > BACKSTOP_S or time.time() - t_texts > 20 * 60:
            break
        before = source.snapshots(i)
        try:
            p = source.snapshot(i, full=True)
        except Exception:
            continue  # the act is checked by its revision already; the backstop comes back to it
        n_back += 1
        if p != before[-1]:
            changed.append(abbr[i])
            if source.seen_revision(i) == revs[i]:  # else the row changed in these minutes: a new revision, as it should
                unseen.append(abbr[i])
    if unseen:
        warnings.append(f"texts changed without a new revision (found by the full re-fetch; D-056 counts on revisions): {unseen}")
    log["steps"]["texts_changed"] = changed
    log["steps"]["texts_by_revision"] = {"revisions": n_revs, "not_fetched": source.REVISION_SKIPS, "refetched_in_full": n_back}
    if late:
        warnings.append(f"data.gov.lt {'not answering' if source.DOWN else 'slow'}: {len(late)} acts' texts not refreshed tonight, built from the last copies")
    return failed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scope", nargs="?", default="scope/v1.yaml")
    ap.add_argument("--base-url", default="http://127.0.0.1:8765")
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("out/site"))
    ap.add_argument("--indexable", action="store_true")
    ap.add_argument("--no-fetch", action="store_true", help="build from what is already in data/ (offline test)")
    ap.add_argument("--accept", default="", help="comma-separated act abbreviations whose big change is expected")
    ap.add_argument("--day", help="build as of this date (tests only; needs --no-fetch)")
    ap.add_argument("--workers", type=int, default=int(os.environ.get("BUILD_WORKERS") or min(2, os.cpu_count() or 1)),
                    help="processes rendering the acts (ltlaw.pool, D-070); default BUILD_WORKERS or 2")
    ap.add_argument("--kept", type=pathlib.Path, default=os.environ.get("BUILD_KEPT") or None,
                    help="folder of the acts built on earlier nights, used again where nothing they were made from has changed "
                         "(ltlaw.reuse); default BUILD_KEPT, or every act built anew")
    ap.add_argument("--skip-if-done", action="store_true", help="exit if today's build already succeeded (scheduled runs)")
    a = ap.parse_args()
    accept = {x.strip() for x in a.accept.split(",") if x.strip()}
    if a.day and not a.no_fetch:
        ap.error("--day needs --no-fetch")
    # the workflow sets TZ=Europe/Vilnius; the texts are chosen for the same day (a simulation of 2027-01-01 made the day before
    # labelled the texts of 12-31 in 11 acts)
    day = source.BUILD_DAY = a.day or dt.date.today().isoformat()
    t0 = time.time()
    scope = yaml.safe_load(open(a.scope))["acts"]
    source.use_scope(scope)  # keep resolutions amending points acts (KET) in the law metadata
    log = {"day": day, "started": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "steps": {},
           "fetch_via": "cloudflare relay (D-019)" if source.RELAY else "direct"}
    manifest_path = source.STATE / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    prev = manifest.get("acts", {})
    pathlib.Path(".skip").unlink(missing_ok=True)
    if a.skip_if_done and manifest.get("day") == day:
        print(f"already built {day}: nothing to do")
        (pathlib.Path(".skip")).write_text(day)  # tells the workflow not to save or deploy again
        return

    warnings, problems, table_failed = [], [], False
    t_start = time.time()
    tick = lambda what: print(f"[{time.time() - t_start:6.0f} s] {what}", flush=True)  # noqa: E731  (where a slow night goes)
    source.REFRESH_SUVESTINE = not a.no_fetch
    if not a.no_fetch:
        source.limit_run(FETCH_BUDGET_S)  # an outage is a warning and a build from the last copies, never a cancelled job
        try:
            log["steps"]["new_laws"] = source.update_recent_laws(3000)
            log["steps"]["new_laws_query"] = source.UPDATE_LOG[-1:]
            log["steps"]["laws_coverage"] = dict(source.COVERAGE)
        except Exception as e:
            warnings.append(f"new laws not fetched: {e}")
        tick("new laws")
        try:  # first: without its text a recent amending law flags its whole act "Neaišku" (V-921, 2026-12-12)
            log["steps"]["amending_prefetch"] = currency.prefetch_amending(scope, budget_s=300)
            if log["steps"]["amending_prefetch"]["failed"]:
                warnings.append(f"amending texts not fetched before the build: {log['steps']['amending_prefetch']['failed'][:5]}")
        except Exception as e:
            warnings.append(f"amending texts not prefetched: {e}")
        tick("amending texts")
        try:
            log["steps"]["law_types_backfilled"] = source.update_missing_types()
        except Exception as e:  # tried again next night
            warnings.append(f"law types not backfilled: {e}")
        tick("law types")
        try:
            lt = [x for x in scope if not x["dokumento_id"].startswith("EU.")]
            log["steps"]["suvestine_versions_added"] = source.update_suvestine_lists(  # each act about every 4 nights: next weeks' versions known early
                lt, refresh_days=4, per_run=max(80, len(lt) // 4 + 1), budget_s=300)  # a quarter of the scope a night (its time budget still caps it)
        except Exception as e:  # without them fewer of today's texts are recovered; tried again next night
            warnings.append(f"Suvestine version lists not fetched: {e}")
        tick("Suvestine version lists")
        try:
            log["steps"]["rulings_backfilled"] = source.update_rulings()
        except Exception as e:  # tried again next night
            warnings.append(f"Constitutional Court rulings not backfilled: {e}")
        if source.POINT_ACTS:
            try:
                log["steps"]["point_amenders_added"] = source.update_point_amenders(budget_s=300)
            except Exception as e:  # the newest-n window still brings new ones; older ones come next night
                warnings.append(f"amending resolutions not fetched: {e}")
        try:  # amending acts the last build's texts named but the metadata lacked (D-057)
            log["steps"]["cited_acts"] = source.update_cited()
        except Exception as e:
            warnings.append(f"cited amending acts not looked up: {e}")
        tick("rulings, amending resolutions")
        try:  # the energy regulator's decisions (D-034): new ones each night, texts fetched once (2-minute budget)
            log["steps"]["regulator_decisions_added"] = source.update_decisions()
            from ltlaw import decisions as regdec
            t_dec, got, left = time.time(), 0, 0
            for d in regdec.build(source.decision_rows(), day):
                for x in ([d] + d["changed_by"]) if regdec.wants_text(d) else []:
                    if source.decision_text(x["dokumento_id"]) is not None:
                        continue
                    if time.time() - t_dec > 120:
                        left += 1
                        continue
                    try:
                        source.decision_text(x["dokumento_id"], fetch=True)
                        got += 1
                    except Exception:  # next night
                        left += 1
            log["steps"]["regulator_decision_texts"] = {"fetched": got, "left": left}
            if left:
                warnings.append(f"regulator decisions: {left} texts not fetched tonight; next night continues")
        except Exception as e:
            warnings.append(f"regulator decisions not updated: {e}")
        tick("regulator decisions")
        # Seimas votes (D-054): the newest term each night (~25 requests); earlier terms are closed and kept in the
        # state asset. A failure keeps yesterday's files: the acts' build never waits on the votes
        # its own process, outside the fetch budget: 5 minutes at most (162 s on 2026-11-15), none on a night already
        # slow, so a hung data.gov.lt costs the job's 90 minutes nothing it needs
        if pathlib.Path("data/seimas").exists() and time.time() - t_start > 15 * 60:
            warnings.append("Seimas votes not fetched (yesterday's kept): the night's fetches already took 15 minutes")
        elif pathlib.Path("data/seimas").exists():
            try:
                r = subprocess.run([sys.executable, "bin/fetch_votes.py", "--out", "data/seimas"], capture_output=True,
                                   text=True, timeout=300)  # ~200 s on a normal night; 600 hung on 2026-12-09
                last = (r.stdout.strip().splitlines() or [""])[-1]
                log["steps"]["seimas_votes"] = json.loads(last) if r.returncode == 0 and last.startswith("{") else None
                if r.returncode:
                    warnings.append(f"Seimas votes not fetched (yesterday's kept): {(r.stderr or r.stdout).strip()[-200:]}")
            except Exception as e:
                warnings.append(f"Seimas votes not fetched (yesterday's kept): {type(e).__name__}: {e}")
            tick("Seimas votes")
        failed = refresh_texts(scope, day, log, warnings)
        tick("act texts")
        # next weeks' versions, a few a night, so their first day needs no burst of downloads; before the build, which uses
        # them (at its end they came after the fetch budget, and none was asked for: 2026-12-31)
        from ltlaw import today as _today
        table_failed = source.SUVESTINE_DOWN  # (the step asks the table again: the reason is kept for the warning)
        try:
            up = log["steps"]["upcoming_texts"] = _today.prefetch_upcoming(
                [x["dokumento_id"] for x in scope if not x["dokumento_id"].startswith("EU.")], day)
            if up["soon"]:
                names = [x["abbr"] for x in scope if x["dokumento_id"] in up["soon"]]
                warnings.append(f"versions about to start have no stored text ({len(names)} acts): {names[:10]}")
        except Exception as e:  # tonight's site doesn't depend on it
            warnings.append(f"upcoming versions' texts not fetched: {type(e).__name__}: {e}")
        tick("upcoming versions' texts")
        # a new act whose first text didn't come (slow or failing source) waits for the next night (STSRĮ, 2026-10-26)
        nosnap = [x["abbr"] for x in scope if not source.snapshots(x["dokumento_id"]) and x["dokumento_id"] not in source.PINNED]
        if nosnap:
            warnings.append(f"new acts not added tonight, no text fetched yet: {nosnap}")
            scope = [x for x in scope if x["abbr"] not in nosnap]
        if failed:
            warnings.append(f"texts not refreshed (kept the previous copy): {failed}")
    n_laws = count_laws()
    if manifest.get("laws") and n_laws < manifest["laws"]:
        problems.append(f"laws list shrank: {manifest['laws']} -> {n_laws} (lost state?)")
    if n_laws < MIN_LAWS:  # labels would miss older amending laws: never build on a partial list
        problems.append(f"only {n_laws} laws in data/state/laws.jsonl: restore the state archive, or run "
                        "bin/fetch_meta.py (Dokumentas) and bin/compact_state.py first")

    # the ledger (D-024): today's new consolidations are the answer for past days: compare what we said then (ledger.py)
    led = Ledger()
    backtests = backtest_changed(scope, log["steps"].get("texts_changed") or [], led, day, warnings)
    if not a.day:
        led.save()
    if backtests and any(r["silent"] for r in backtests.values()):
        warnings.append(f"back-test found labels that were wrong: {[f for f in led.findings[-10:]]}")
    second = second_reading(scope, day, bool(a.day), warnings)

    if a.out.exists():
        shutil.rmtree(a.out)
    site = Site(a.out, a.base_url, day, a.indexable, Laws(fetch=not a.no_fetch))
    site.ledger_totals = dict(led.totals)
    # the directives' deadlines and reported acts (ltlaw.transposition): weekly, two minutes at most; failing, last week's stay
    def eu_refresh(directives: list[str]) -> None:
        try:
            got = log["steps"]["eu_transposition"] = transposition.refresh(directives, day)
        except Exception as e:  # noqa: BLE001  a disk or data error: the build goes on with what is stored
            warnings.append(f"EU directives' deadlines not refreshed: {type(e).__name__}: {e}")
            return
        tick(f"EU directives: {got['read']} of {got['due']} due read")
        if got["oldest"] and (dt.date.fromisoformat(day) - dt.date.fromisoformat(got["oldest"])).days > 30:
            warnings.append(f"EU directives' deadlines and reported acts: some not read since {got['oldest']} ({got['error']})")
    site.prepare(scope, None if a.no_fetch else eu_refresh)
    def one(act: dict) -> dict:
        """Build one act; on a failed check, from its previous snapshot (runs in a build worker, ltlaw.pool)."""
        t_act, net0, out = time.time(), list(source.NET), {"b": None, "warnings": [], "problems": [], "fallbacks": []}
        doc = act["dokumento_id"]
        act_dir = a.out / source.act_path(act, source.latest_snapshot(doc)["row"]["tar_kodas"])
        cp = site.checkpoint()
        try:
            b = site.act(act)
            why = check_act(b, prev.get(act["abbr"]), accept)
        except Exception as e:
            b, why = None, f"build failed: {e!r}"
        if why:
            # keep the last good text: rebuild this act from its previous snapshot
            site.rollback(cp, act_dir)
            snaps = source.snapshots(doc)
            older = snaps[-2] if len(snaps) >= 2 else None
            b2, why2 = None, "no previous snapshot"
            if older:
                source.PINNED[doc] = out["pinned"] = older  # the parent pins it too (later steps read the snapshot)
                cp = site.checkpoint()
                try:
                    b2 = site.act(act)
                    why2 = check_act(b2, prev.get(act["abbr"]), accept)
                except Exception as e:
                    why2 = f"build failed: {e!r}"
            if why2 and act["abbr"] not in prev:  # not on the site yet: left out tonight, the rest goes ahead
                site.rollback(cp, act_dir)
                out["warnings"].append(f"{act['abbr']}: new act not added tonight ({why})")
                return out
            if why2:
                out["problems"].append(f"{act['abbr']}: {why}; previous snapshot: {why2}")
                return out
            out["fallbacks"].append(f"{act['abbr']}: new text not used ({why}); showing the snapshot of {older.stem}")
            b = b2
        out["b"] = b
        if time.time() - t_act > 30:
            n = [x - y for x, y in zip(source.NET, net0)]  # 11-09: ANK 536 s, cause unknown
            tick(f"{act['abbr']} took {time.time() - t_act:.0f} s (data.gov.lt: {n[1]} requests, {n[0]:.0f} s, {n[2] / 1e6:.1f} MB)")
        return out

    # two acts on one path overwrite each other's pages (VAS 8/13/20/22, one resolution without `docslug:`, 2026-12-16)
    paths = collections.Counter(source.act_path(x, source.latest_snapshot(x["dokumento_id"])["row"]["tar_kodas"]) for x in scope)
    if clash := sorted(p for p, n in paths.items() if n > 1):
        problems.append(f"acts sharing a URL path (set `docslug:` in the seed): {clash[:5]}")
    store = reuse.Store(a.kept, site, scope, lambda act, r: r["b"] is not None and not (r["warnings"] or r["problems"] or r["fallbacks"])
                        and check_act(r["b"], prev.get(act["abbr"]), accept) is None) if a.kept else None
    tick(f"build starts ({a.workers} workers)")
    results = pool.build(site, scope, one, a.workers, tick=tick, note=warnings.append, store=store)
    if store:
        log["steps"]["reuse"] = store.said
    built = [r["b"] for r in results if r["b"] is not None]
    source.PINNED.update({act["dokumento_id"]: r["pinned"] for act, r in zip(scope, results) if r.get("pinned")})
    fallbacks = [f for r in results for f in r["fallbacks"]]
    warnings += [w for r in results for w in r["warnings"]]
    problems += [p for r in results for p in r["problems"]]
    tick("all acts built")
    xref_unlinked: list[str] = []
    if not problems:
        site.finish(built)
        warnings += site.soft_warnings
        if pathlib.Path("data/seimas").exists():  # the votes' JSON for the MCP tools (D-054); needs api/v1/acts.json
            r = subprocess.run([sys.executable, "bin/build_votes.py", "--out", str(a.out), "--data", "data/seimas"],
                               capture_output=True, text=True, timeout=600)
            if r.returncode:
                warnings.append(f"Seimas votes not built (the vote tools say so): {(r.stderr or r.stdout).strip()[-200:]}")
            else:
                log["steps"]["seimas_build"] = r.stdout.strip().splitlines()[-3:]
            tick("Seimas votes built")
        bad, mismatch, contradict, leftovers = [], [], [], []
        anchors: dict[pathlib.Path, set[str] | None] = {}  # a link target's ids (not its text: all pages were ~4 GB)
        broken = []

        def ids_of(tp: pathlib.Path) -> set[str] | None:
            if tp not in anchors:
                anchors[tp] = set(re.findall(r'id="([^"]*)"', tp.read_text())) if tp.exists() else None
            return anchors[tp]
        for p in [*a.out.glob("ta/*/str/*/index.html"), *a.out.glob("ta/*/p/*/index.html")]:  # articles, points
            h = p.read_text()
            # cross-reference links (xref.py): the target page must exist and carry the anchor. A link without one
            # (e.g. another act fell back to an older text tonight) is unwrapped: the words stay, the link goes
            def target_ok(m):
                href = m.group(1)
                path, _, frag = re.sub(r"^https?://[^/]+", "", href).partition("#")
                ids = ids_of(a.out / path.strip("/") / "index.html") if path else set(re.findall(r'id="([^"]*)"', h))
                if ids is None or (frag and frag not in ids):
                    broken.append(f"{p.parent.relative_to(a.out)} → {href}")
                    return m.group(2)
                return m.group(0)
            h2 = re.sub(r'<a class="xref" href="([^"]+)">((?:[^<]|</?sup>)*)</a>', target_ok, h)  # words may carry a raised ¹ (xref.sup)
            if h2 != h:
                p.write_text(h2)
                h = h2
            # a point can be one table row; a repealed article has no text, labelled "repealed", or under its own
            # heading "Neteko galios" when the stored version is a past one (CVVTV2Į 5 in a text to 2026-05-31: "may be
            # outdated", as every article of that version; the gate stopped on it 2026-11-11), or when the act is
            # "unknown" because an amendment isn't in the text yet; the heading may end with a full stop (PPATĮ 12¹–12³
            # "Neteko galios nuo 2016-08-01.", the act's new wording from 2026-12-16 not fetched: stopped the 12-18 build)
            if not re.search(r'class="law[^"]*">\s*(?:<p|<div class="tbl")|data-state="repealed"|<h1>[^<]*\bNeteko galios nuo \d{4}-\d\d-\d\d\.?\s*<', h):
                bad.append(str(p))
            if re.search(r'(?:nuo|redakcija) None\b|data-rel-n=""', h):
                leftovers.append(str(p))  # a value missing from a sentence ("redakcija nuo None" on 8,000 pages until 2026-11-05)
            # the label's end: data-changes-on (page) = JSON-LD temporalCoverage end + 1 day (E4, G4)
            on = re.search(r'data-changes-on="([\d-]+)"', h)
            tc = re.search(r'"temporalCoverage": "\.\./([\d-]+)"', h)
            st = re.search(r'data-state="(\w+)"', h)
            if st and st.group(1) == "current" and re.search(r'class="box box-outdated"|Nepavyko patvirtinti, kad šis tekstas', h):
                contradict.append(str(p))  # a "Galioja šiandien" page must not also warn that its text may be outdated
            if st and st.group(1) == "current" and bool(on) != bool(tc):
                mismatch.append(str(p))
            elif on and tc and (dt.date.fromisoformat(tc.group(1)) + dt.timedelta(days=1)).isoformat() != on.group(1):
                mismatch.append(str(p))
        if bad:
            problems.append(f"{len(bad)} article pages without text, e.g. {bad[:2]}")
        if leftovers:
            problems.append(f"{len(leftovers)} pages with a missing value in a sentence, e.g. {leftovers[:2]}")
        if mismatch:
            problems.append(f"{len(mismatch)} pages whose end date differs between HTML and JSON-LD, e.g. {mismatch[:2]}")
        if contradict:
            problems.append(f"{len(contradict)} pages labelled current that also warn the text may be outdated, e.g. {contradict[:2]}")
        # the page markup contracts other code reads by string search (UX redesign 2026-12, bin/check_layout.py)
        r = subprocess.run([sys.executable, "bin/check_layout.py", str(a.out), "--quiet"], capture_output=True, text=True, timeout=600)
        log["steps"]["layout_check"] = (r.stdout.strip().splitlines() or ["?"])[-1]
        if r.returncode:
            fails = "; ".join([l[5:] for l in r.stdout.splitlines() if l.startswith("FAIL ")][:5])
            # stops the build since 2026-12-22, after its first clean full build on GitHub (164,202 pages, 0 failures)
            problems.append("page layout check failed: " + (fails[:400] or (r.stderr.strip() or r.stdout.strip())[-300:]))
        # the agents' API files must answer through the MCP Worker's own code (D-028): run its checks on this build
        if shutil.which("node"):
            r = subprocess.run(["node", "bin/check_mcp.mjs", str(a.out)], capture_output=True, text=True, timeout=300)
            log["steps"]["mcp_check"] = (r.stdout.strip().splitlines() or ["?"])[-1]
            if r.returncode:
                fails = "; ".join(l for l in r.stdout.splitlines() if l.startswith("FAIL"))
                # no FAIL line: the check itself crashed; its error says where (2026-12-10: an empty message)
                problems.append("agents' API check failed: " + (fails[:300] or (r.stderr.strip() or r.stdout.strip())[-300:]))
            # the search benchmark (D-044): recorded each night, a warning below the floor (69 of 80 top-1 on 2026-11-03)
            r = subprocess.run(["node", "bin/check_search_ranking.mjs", str(a.out), "--quiet"], capture_output=True, text=True, timeout=300)
            if m := re.search(r"top-1 (\d+)/(\d+), top-3 (\d+)/\d+", r.stdout):
                log["steps"]["search_ranking"] = m.group(0)
                if int(m.group(1)) < SEARCH_FLOOR:
                    warnings.append(f"search benchmark {m.group(0)}: below {SEARCH_FLOOR} top-1 (bin/check_search_ranking.mjs)")
            else:
                warnings.append(f"search benchmark not run: {(r.stderr or r.stdout).strip()[-150:]}")
            # the search page without the service (D-115): an article by its number, and by two words of its title
            if any(b["abbr"] == "DK" for b in built):
                for q in ("DK 52", "DK nuotolinis darbas"):
                    r = subprocess.run(["node", "bin/check_search.js", str(a.out), q], capture_output=True, text=True, timeout=60)
                    if "DK 52 str." not in r.stdout:
                        warnings.append(f"the search page finds nothing without the service: “{q}”: {(r.stdout or r.stderr).strip()[-150:]}")
        else:
            warnings.append("node not found: the agents' API check (bin/check_mcp.mjs) was skipped")
        xref_unlinked = broken[:20] + ([f"… {len(broken)} in all"] if len(broken) > 20 else [])

    now = {b["abbr"]: {"articles": b["n"], "counts": b["counts"], "version_from": b["consolidation_valid_from"],
                       "version_to": b["consolidation_valid_to"], "fetched": b["fetched"], "labels": b["labels"]} for b in built}
    # a new version may legitimately drop articles; say which (the old URLs then show "not in this text")
    dropped = {k: sorted(set(prev.get(k, {}).get("labels") or []) - set(v["labels"]))[:20] for k, v in now.items()
               if prev.get(k, {}).get("labels") and set(prev[k]["labels"]) - set(v["labels"])}
    log["acts"] = now
    # the name we show is the text's heading, our document the first the order approves (ltlaw.scopecheck): a rename
    # by amendment shows up here the night it is consolidated (2026-11-03: 25 acts under their adopted names)
    from ltlaw import scopecheck
    names = {}
    for act in scope:
        try:
            if why := scopecheck.check(source.act_text(act["dokumento_id"])[0], act, day):
                names[act["abbr"]] = why[0]
        except Exception as e:  # noqa: BLE001  a report, never a reason to stop
            names[act["abbr"]] = f"not checked: {type(e).__name__}"
    if names:
        warnings.append(f"names or documents to check (scope/v1_seed.yaml): {names}")
    log["data_checked"] = min((b["fetched"] for b in built), default=None)
    log["register_newest_publication"] = source.register_watermark()  # acts published later are not visible yet (A19)
    if source.DOWN:
        warnings.append(f"data.gov.lt not answering ({source.DOWN}): nothing fetched after that, built from the last copies")
    if source.SUVESTINE_DOWN or table_failed:
        warnings.append(f"data.gov.lt's Suvestine table failed ({source.SUVESTINE_DOWN or table_failed}): version lists and today's texts from it skipped tonight")
    if source.RATE_LIMITED[0]:
        warnings.append(f"data.gov.lt answered HTTP 429 (Too Many Requests) to {source.RATE_LIMITED[0]} Suvestine queries")
    from ltlaw import today as _today
    if _today._FETCH["skipped"]:
        warnings.append(f"today's-text versions not fetched tonight (time budget or errors): {_today._FETCH['skipped']}; next night continues")
    log["warnings"] = warnings + fallbacks
    log["health"] = {"laws": n_laws, "fallbacks": fallbacks, "xref_unlinked": xref_unlinked, "second_reading": second,
                     "unexplained_version_dates": {b["abbr"]: b["unexplained"] for b in built if b["unexplained"]},
                     "repealed_or_expiring": {b["abbr"]: b["expires"] for b in built if b["expires"]},
                     "corrupt_characters": {b["abbr"]: b["corrupt_chars"][:20] for b in built if b["corrupt_chars"]},
                     "articles_dropped_by_new_version": dropped,
                     # source lines shown nowhere on the site (parser losses; A10)
                     "source_lines_not_shown": {b["abbr"]: b["dropped_lines"] for b in built if b["dropped_lines"]},
                     "signature_and_history_lines_excluded": sum(b["excluded_lines"] for b in built),
                     "amending_fetch_failed": currency.FETCH_FAILED[:20], "amending_refreshed": currency.REFRESHED[:50],
                     "cited_without_metadata": sorted(currency.UNKNOWN_REFS),
                     "suvestine_refresh_failed": source.SUVESTINE_FAILED[:20],
                     "articles_not_in_stored_text": {b["abbr"]: b["today_only"] for b in built if b["today_only"]},
                     "notices": {b["abbr"]: b["notices"] for b in built if b["notices"]},
                     "unrendered_tail_lines": {b["abbr"]: b["tail_lines"] for b in built if b["tail_lines"]},
                     # D-009 fallback: Dokumentas has no consolidation for these, the frozen Suvestine is used
                     "text_from_suvestine": [b["abbr"] for b in built if b["origin"] not in TEXT_ORIGIN_OK]}
    log["problems"] = problems
    log["seconds"] = round(time.time() - t0)
    for w in log["warnings"]:
        print("WARNING", w)
    if problems:
        print("GATES FAILED:\n  " + "\n  ".join(problems))
        source.STATE.mkdir(parents=True, exist_ok=True)
        (source.STATE / "last_failed.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
        sys.exit(1)
    # change feeds: tonight vs the last night on record (before tonight is recorded)
    urls = {(b["abbr"], None): b["url"] for b in built}
    urls.update({(b["abbr"], l): f"{b['url']}{b.get('seg', 'str')}/{l}/" for b in built for l in site.ledger_today.get(b["abbr"], {})})
    # where the texts came from, tonight and on the last earlier day (as the ledger compares): the feeds say why a text
    # changed. A second run on the same day compares with the same earlier day.
    src_path = source.STATE / "act_sources.json"
    src_file = json.loads(src_path.read_text()) if src_path.exists() else {}
    src_last = src_file.get("prev") if src_file.get("day") == day else (src_file if src_file.get("day") else None)
    src_prev = src_last["acts"] if src_last else None
    events = feeds.detect(led, site.ledger_today, day, urls, {b["abbr"]: b["name"] for b in built},
                          {b["abbr"]: "p." if b.get("unit") == "punktas" else "str." for b in built},
                          {b["abbr"]: b.get("cite") or b["abbr"] for b in built}, site.sources_today, src_prev)
    all_events = feeds.store(events) if not a.day else events
    if not a.day:
        src_path.write_text(json.dumps({"day": day, "acts": site.sources_today,
                                        "prev": {"day": src_last["day"], "acts": src_last["acts"]} if src_last else None},
                                       ensure_ascii=False, sort_keys=True))
    areas = yaml.safe_load(pathlib.Path("scope/areas.yaml").read_text())["areas"] if pathlib.Path("scope/areas.yaml").exists() else []
    feeds.write(a.out, a.base_url.rstrip("/"), all_events, {b["abbr"]: (b["path"], f"{b['tag']} – {b['name']}" if b.get("tag") else b["name"]) for b in built},
                day, areas)
    site.changes_pages(all_events, built, areas)
    log["changes_today"] = len(events)
    if not a.day:  # simulated days (tests) never go on record
        for abbr, labels in site.ledger_today.items():  # only a build that passed is on record
            for label, (state, fp) in labels.items():
                led.record(day, abbr, label, state, fp)
        led.save()
    log["ledger"] = {"totals": led.totals, "today": backtests}
    # the host's limits, checked before a deploy that would be refused (2026-11-04: _redirects): on the Workers
    # (D-032, D-051) per Worker, the site split as bin/split_site.py will split it; on Pages (free) 20,000 files in all
    n_files = sum(1 for f in a.out.rglob("*") if f.is_file()) + (0 if (a.out / "status.json").exists() else 1)
    log["files"] = n_files
    sizes = sorted(((f.stat().st_size, str(f.relative_to(a.out))) for f in a.out.rglob("*") if f.is_file()), reverse=True)[:20]
    big = [f"{name} ({n // 2**20} MiB)" for n, name in sizes if n > 25 * 2**20]
    if soon := [f"{name} ({n // 2**20} MiB)" for n, name in sizes if 20 * 2**20 < n <= 25 * 2**20]:
        log["warnings"].append(f"files near the host's 25 MiB: {soon} (they have to be split, D-115)")
        print("WARNING", log["warnings"][-1])
    if SITE_ON_WORKER:
        parts = split_site.counts(a.out)
        parts[0]["files"] += 0 if (a.out / "status.json").exists() else 1
        log["workers"] = parts
        over = split_site.over_limits(parts)
        near = [f"{p['worker']}: {p['files']} files" for p in parts if p["files"] > split_site.FILE_LIMIT - 5000] + \
               [f"{p['worker']}: {p['redirect_rules']} _redirects rules" for p in parts if p["redirect_rules"] > split_site.REDIRECT_LIMIT - 100]
    else:
        n_redirects = sum(1 for _ in (a.out / "_redirects").open()) if (a.out / "_redirects").exists() else 0
        over = ([f"{n_files} files, more than Pages' {PAGES_FILE_LIMIT}"] if n_files > PAGES_FILE_LIMIT else []) + \
               ([f"_redirects has {n_redirects} lines (limit {STATIC_REDIRECTS})"] if n_redirects > STATIC_REDIRECTS else [])
        near = [f"{n_files} files"] if n_files > PAGES_FILE_LIMIT - 300 else []
    # a file name the deploy's artifact upload refuses (2026-11-26: a colon from "M 1:5 000"; the build was lost)
    bad = [str(f.relative_to(a.out)) for f in a.out.rglob("*") if any(c in f.name for c in '":<>|*?\r\n\\')]
    over += [f"file names the artifact upload refuses: {bad[:5]}"] if bad else []
    if over or big:
        print(f"GATES FAILED:\n  the host would refuse this: {over}; files over 25 MiB: {big} (another Worker: docs/OPERATIONS.md, D-051)")
        sys.exit(1)
    if near:
        log["warnings"].append(f"near the host's limits: {near} (a new Worker: bin/split_site.py, D-051)")
        print("WARNING", log["warnings"][-1])
    (a.out / "status.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
    manifest_path.write_text(json.dumps({"day": day, "laws": n_laws, "acts": now}, ensure_ascii=False, indent=1))
    source.CITED_WANTED.write_text(json.dumps(sorted(currency.UNKNOWN_REFS), ensure_ascii=False, indent=0))  # D-057
    files = [f for f in a.out.rglob("*") if f.is_file()]
    print(f"OK {day}: {len(built)} acts, {len(files)} files, {log['seconds']} s; "
          f"new laws {log['steps'].get('new_laws', '-')}, texts changed {log['steps'].get('texts_changed', '-')}, "
          f"fallbacks {len(fallbacks)}")


if __name__ == "__main__":
    main()
