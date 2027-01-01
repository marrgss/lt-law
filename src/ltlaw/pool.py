"""Build the acts in a few processes (D-070).

Rendering the acts, one at a time on one core, is most of the nightly job: ~80 of its 120 minutes on the 2-core runner
for 3,039 acts (2026-12-15), and the ceiling for the scope's growth. Each worker is a fork of the nightly taken after
Site.prepare(). It takes acts from a shared counter, builds them, and records what each act added to the Site's
shared state: the lists, the URL aliases, the ledger, the texts' sources (feeds), the lastmod entries, the terms
count. A new attribute act() fills must be added here (tests/test_pool.py). The parent applies the
records in scope order, so the output is the one a single process gets building the acts in that order.

Lithuanian acts are built first and EU acts after them. An EU act's page lists the Lithuanian acts that transpose it
(Site.eu_implemented_by), and in one pass in scope order an EU act missed those built after it (8 links, 2026-12-15).

The run's health lists (source/currency module globals) are merged from every worker. A worker that dies leaves its
acts unrecorded: they are built once more in one fresh worker, and a second death stops the build.
"""
from __future__ import annotations

import gc
import multiprocessing as mp
import os
import pickle
import resource
import tempfile
import time
from typing import Callable

from ltlaw import currency, eurlex, source, today

LISTS = ("sitemap", "redirects", "search_items", "search_stems", "search_roots", "search_acts", "upcoming", "refs",
         "def_refs", "def_rows", "concepts", "soft_warnings", "sign_facts")
CARRIED = set(LISTS) | {"aliases", "alias_of", "eu_implemented_by", "ledger_today", "sources_today", "lastmod",
                        "terms_total", "act_index", "eu_act"}  # what a record carries, or per-act scratch
_GONE = "\0gone"  # a lastmod key the act removed (a rollback of a page it wrote)


def _health() -> dict:
    return {"suvestine_failed": list(source.SUVESTINE_FAILED), "fetch_failed": list(currency.FETCH_FAILED),
            "refreshed": list(currency.REFRESHED), "unknown_refs": set(currency.UNKNOWN_REFS), "net": list(source.NET),
            "rate_limited": source.RATE_LIMITED[0], "texts_skipped": today._FETCH["skipped"], "down": source.DOWN, "suvestine_down": source.SUVESTINE_DOWN}


def _health_delta(before: dict) -> dict:
    now = _health()
    return {"suvestine_failed": now["suvestine_failed"][len(before["suvestine_failed"]):],
            "fetch_failed": now["fetch_failed"][len(before["fetch_failed"]):],
            "refreshed": now["refreshed"][len(before["refreshed"]):],
            "unknown_refs": now["unknown_refs"] - before["unknown_refs"],
            "net": [x - y for x, y in zip(now["net"], before["net"])],
            "rate_limited": now["rate_limited"] - before["rate_limited"],
            "texts_skipped": now["texts_skipped"] - before["texts_skipped"],
            "down": now["down"] if now["down"] != before["down"] else None,
            "suvestine_down": now["suvestine_down"] if now["suvestine_down"] != before["suvestine_down"] else None}


def _merge_health(d: dict) -> None:
    source.SUVESTINE_FAILED.extend(d["suvestine_failed"])
    currency.FETCH_FAILED.extend(d["fetch_failed"])
    currency.REFRESHED.extend(d["refreshed"])
    currency.UNKNOWN_REFS.update(d["unknown_refs"])
    source.NET[:] = [x + y for x, y in zip(source.NET, d["net"])]
    source.RATE_LIMITED[0] += d["rate_limited"]
    today._FETCH["skipped"] += d["texts_skipped"]  # (2026-12-31: the night's warning about them never appeared)
    if d["down"] and not source.DOWN:
        source.DOWN = d["down"]
    if d["suvestine_down"] and not source.SUVESTINE_DOWN:
        source.SUVESTINE_DOWN = d["suvestine_down"]


def _shape(site) -> dict:
    """The size of every Site attribute a record does not carry: act() must leave them as they are."""
    return {k: len(v) if isinstance(v, (list, dict, set)) else id(v) for k, v in vars(site).items() if k not in CARRIED}


def _mark(site) -> tuple:
    site.lastmod.journal = set()
    return (_shape(site),) + ({k: len(getattr(site, k)) for k in LISTS}, dict(site.aliases), dict(site.alias_of),
            {c: len(v) for c, v in site.eu_implemented_by.items()}, getattr(site, "terms_total", 0))


def _record(site, mark: tuple, abbr: str) -> dict:
    shape, lens, aliases, alias_of, eu, terms = mark
    journal, site.lastmod.journal = site.lastmod.journal, None
    now = _shape(site)
    return {"uncarried": sorted(k for k in set(shape) | set(now) if shape.get(k) != now.get(k)),"lists": {k: getattr(site, k)[lens[k]:] for k in LISTS}, "base": lens["search_acts"],
            "aliases": {k: v for k, v in site.aliases.items() if aliases.get(k) != v},
            "alias_of": {k: v for k, v in site.alias_of.items() if alias_of.get(k) != v},
            "eu": {c: v[eu.get(c, 0):] for c, v in site.eu_implemented_by.items() if len(v) > eu.get(c, 0)},
            "terms": getattr(site, "terms_total", 0) - terms, "abbr": abbr,
            "ledger": site.ledger_today.get(abbr, _GONE), "sources": site.sources_today.get(abbr, _GONE),
            "lastmod": {k: site.lastmod.get(k, _GONE) for k in journal}}


def _apply_eu(site, rec: dict) -> None:
    for c, new in rec["eu"].items():
        mine = site.eu_implemented_by.setdefault(c, [])
        mine += [x for x in new if not any(y["url"] == x["url"] for y in mine)]


def _apply(site, rec: dict) -> None:
    """One act's record onto the parent's Site, as if the act had been built here, now."""
    base = len(site.search_acts)
    for k in LISTS:
        seq = rec["lists"][k]
        if k == "search_items":
            assert all(it[0] >= rec["base"] for it in seq), "a search item points at another act"
            seq = [[base + it[0] - rec["base"], *it[1:]] for it in seq]
        getattr(site, k).extend(seq)
    for alias, abbr in rec["aliases"].items():
        if site.aliases.get(alias, abbr) != abbr:
            raise SystemExit(f"URL alias /{alias}/ used by both {site.aliases[alias]} and {abbr}: set `slug:` in the seed")
        site.aliases[alias] = abbr
    site.alias_of.update(rec["alias_of"])
    if rec["ledger"] != _GONE:
        site.ledger_today[rec["abbr"]] = rec["ledger"]
    if rec["sources"] != _GONE:
        site.sources_today[rec["abbr"]] = rec["sources"]
    site.terms_total = getattr(site, "terms_total", 0) + rec["terms"]
    for k, v in rec["lastmod"].items():
        if v == _GONE:
            site.lastmod.pop(k, None)
        else:
            dict.__setitem__(site.lastmod, k, v)


def _worker(site, items: list, one: Callable, counter, path: str, tick: Callable) -> None:
    before, recs = _health(), []
    while True:
        with counter.get_lock():
            i = counter.value
            counter.value += 1
        if i >= len(items):
            break
        k, act = items[i]
        if i and i % 25 == 0:
            tick(f"built {i} of {len(items)}")
        mark = _mark(site)
        result = one(act)
        rec = _record(site, mark, act["abbr"])
        rec["k"], rec["result"] = k, result
        recs.append(rec)
    with open(path, "wb") as f:
        pickle.dump((recs, _health_delta(before)), f, protocol=pickle.HIGHEST_PROTOCOL)


def _fork(site, items: list, one: Callable, workers: int, tick: Callable, note: Callable) -> dict[int, dict]:
    """Build `items` [(scope index, act)] in `workers` forks; their records by scope index (a dead worker's: none)."""
    ctx = mp.get_context("fork")
    counter = ctx.Value("i", 0)
    tmp = tempfile.mkdtemp(prefix="ltlaw-pool-")
    paths = [os.path.join(tmp, f"w{n}.pkl") for n in range(workers)]
    gc.collect()
    gc.freeze()  # the forks share the parent's objects; the collector would otherwise touch (copy) every page
    procs = [ctx.Process(target=_worker, args=(site, items, one, counter, p, tick)) for p in paths]
    ru0, t0 = resource.getrusage(resource.RUSAGE_CHILDREN), time.time()
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    gc.unfreeze()
    # CPU seconds the workers used per wall second: ~workers when they ran side by side, ~1 when the machine had one
    # core's worth for them (the 12-15 run on the 2-vCPU runner: no faster than one process)
    ru, wall = resource.getrusage(resource.RUSAGE_CHILDREN), time.time() - t0
    cpu = ru.ru_utime - ru0.ru_utime + ru.ru_stime - ru0.ru_stime
    tick(f"{len(items)} acts in {wall:.0f} s by {workers} workers: {cpu:.0f} CPU s ({cpu / max(wall, 1):.2f} per s; "
         f"{os.cpu_count()} CPUs, {len(os.sched_getaffinity(0))} usable; max worker RSS {ru.ru_maxrss // 1024} MB)")
    recs: dict[int, dict] = {}
    for p, path in zip(procs, paths):
        if p.exitcode != 0 or not os.path.exists(path):
            note(f"a build worker stopped (exit {p.exitcode})")
            continue
        with open(path, "rb") as f:
            got, health = pickle.load(f)
        _merge_health(health)
        recs.update((r["k"], r) for r in got)
    for path in paths:
        if os.path.exists(path):
            os.unlink(path)
    os.rmdir(tmp)
    return recs


def _run(site, items: list, one: Callable, workers: int, tick: Callable, note: Callable) -> dict[int, dict]:
    if not items:
        return {}
    recs = _fork(site, items, one, workers, tick, note)
    left = [x for x in items if x[0] not in recs]
    if left:  # a dead worker's acts (its finished ones too: they came back with it), once more in one worker
        note(f"{len(left)} acts built again in one worker")
        recs.update(_fork(site, left, one, 1, tick, note))
        if any(x[0] not in recs for x in left):
            raise SystemExit("a build worker died twice on the same acts: the build stopped")
    return recs


def build(site, scope: list[dict], one: Callable[[dict], dict], workers: int, tick: Callable = print,
          note: Callable = print) -> list[dict]:
    """Every act of `scope` built with `one(act)` (which returns a picklable result); the results in scope order.

    Lithuanian acts first, then EU acts (with every Lithuanian act's EU links applied), each group spread over
    `workers` forks; the Site's shared state is applied in scope order at the end."""
    items = list(enumerate(scope))
    is_eu = {k for k, a in items if eurlex.is_eu(a["dokumento_id"])}
    recs = _run(site, [x for x in items if x[0] not in is_eu], one, workers, tick, note)
    for k in sorted(recs):
        _apply_eu(site, recs[k])
    recs.update(_run(site, [x for x in items if x[0] in is_eu], one, workers, tick, note))
    uncarried = sorted({k for r in recs.values() for k in r["uncarried"]})
    if uncarried:  # the pages are right, the Site's shared state may not be: add them to pool.CARRIED and _record
        note(f"build workers: act() changed Site state the pool does not carry: {uncarried}")
    for k in sorted(recs):
        _apply(site, recs[k])
        if k in is_eu:
            _apply_eu(site, recs[k])
    return [recs[k]["result"] for k in sorted(recs)]
