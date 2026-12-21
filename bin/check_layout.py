#!/usr/bin/env python3
"""Check the page markup contracts other code relies on, over a built site (UX redesign, 2026-12).

Usage: python3 bin/check_layout.py [out/site] [--quiet]

Other code reads or rewrites the built pages by plain string search, so the layout may change but these may not:
  - <h1> carries no attributes (bin/nightly.py gate: '<h1>[^<]*\\bNeteko galios nuo …');
  - today's text is the first '<div class="law">' (ltlaw.citerole.scan_page, the nightly gate, bin/check_mcp.mjs),
    with no '<details' before it;
  - article/point pages carry data-state on <main> (nightly gate, JSON-LD cross-check, app.js);
  - what an AI fetcher must read before the text comes before it, in this order: <h1>, the status label
    (data-law-status), the source strip, the facts line, "Ką dar patikrinti" (id="patikrinti"), then the law;
  - every warning box of an article page is above the text;
  - the plain-language explanation (id="paaiskinimas") comes after the text and keeps its "DI / AI – sugeneruota" label;
  - the "Kur … minimas" block is either the stub render.py fills (REL_STUB) or the filled list;
  - no id is used twice on a page;
  - the dated pages' shell (api/v1/dated.html, used by worker-mcp/dated.js) keeps its %%TITLE%% and %%MAIN%% markers;
  - the stylesheet is one file, css/site.css, linked as site.css?v=<hash of its content>; every page (the 404 page and
    the dated shell included) links exactly that file and none carries an inline <style> block (step 13);
  - _headers caches /css/* for a year ("immutable").
It also prints, for three sample pages, the bytes and the text characters before <h1>. Exit 1 when a check fails.
"""
from __future__ import annotations

import argparse
import hashlib
import html as htmllib
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))
from ltlaw.render import Site  # noqa: E402

SAMPLES = ("ta/2016-23709/str/57/index.html", "ta/1111010ISTA0XI-1491/str/62/index.html", "index.html",
           "ta/2016-23709/index.html")


def text_before_h1(page: str) -> int:
    i = page.find("<h1")
    head = re.sub(r"<style>.*?</style>|<script.*?</script>", "", page[:i], flags=re.S)
    return len(htmllib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", head))).strip())


def check_article(page: str) -> list[str]:
    bad = []
    law = page.find('<div class="law">')
    if law < 0:
        return ["no <div class=\"law\">"]
    if 0 <= page.find("<details") < law:
        bad.append("a <details> before today's text")
    if not re.search(r"<main[^>]* data-state=\"\w+\"", page):
        bad.append("no data-state on <main>")
    h1, label, strip = page.find("<h1>"), page.find("data-law-status="), page.find('<div class="strip">')
    for n, i in (("<h1>", h1), ("status label", label), ("strip", strip)):
        if i < 0:
            bad.append(f"no {n}")
    # the label and the strip may come in either order (the label was inside the strip before 2026-12)
    order = [("<h1>", h1), ("status label and strip", max(label, strip)), ("facts", page.find('<p class="facts">')),
             ("Ką dar patikrinti", page.find('id="patikrinti"')), ("law", law)]
    if min(label, strip) >= 0 and min(label, strip) < h1:
        bad.append("status label or strip before <h1>")
    seen = [(n, i) for n, i in order if i >= 0]
    for (n1, i1), (n2, i2) in zip(seen, seen[1:]):
        if i1 > i2:
            bad.append(f"{n1} after {n2}")
    for m in re.finditer(r'<div class="box box-', page):
        if m.start() > law:
            bad.append("a warning box below the text")
            break
    ex = page.find('id="paaiskinimas"')
    if ex >= 0:
        if ex < law:
            bad.append("explanation above the text")
        if "DI / AI – sugeneruota" not in page[ex:page.find("</section>", ex)]:
            bad.append("explanation without its 'DI / AI – sugeneruota' label")
    if "<details class=\"rel\"" in page and not (Site.REL_STUB.search(page) or re.search(r'<details class="rel"[^>]* data-rel-act="', page)):
        bad.append("'Kur minimas' block neither the stub nor filled")
    return bad


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", nargs="?", default="out/site")
    ap.add_argument("--quiet", action="store_true", help="only failures and the summary")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    fails: list[str] = []
    n = 0
    css = out / "css" / "site.css"
    if not css.exists() or len(list((out / "css").glob("*.css"))) != 1:
        fails.append("css/: expected exactly one stylesheet, css/site.css")
        link = None
    else:
        want = hashlib.sha1(css.read_bytes()).hexdigest()[:10]
        link = re.compile(r'<link rel="stylesheet" href="[^"]*/css/site\.css\?v=' + want + '">')  # the version = its content
    headers = (out / "_headers").read_text() if (out / "_headers").exists() else ""
    if not re.search(r"^/css/\*\n  Cache-Control: public, max-age=31536000, immutable$", headers, re.M):
        fails.append("_headers: /css/* is not cached immutable")
    pages = sorted(out.rglob("index.html")) + [out / "404.html", out / "api" / "v1" / "dated.html"]
    for p in pages:
        if not p.exists():
            continue
        page = p.read_text()
        rel = str(p.relative_to(out))
        n += 1
        bad = []
        if "<style" in page:
            bad.append("an inline <style> block")
        if link and len(link.findall(page)) != 1:
            bad.append("does not link the current stylesheet exactly once")
        if re.search(r"<h1\s[^>]*>", page):
            bad.append("<h1> with attributes")
        ids = re.findall(r'\sid="([^"]+)"', page)
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            bad.append(f"ids used twice: {dup[:5]}")
        if re.search(r"/(str|p)/[^/]+/index\.html$", rel):
            bad += check_article(page)
        fails += [f"{rel}: {b}" for b in bad]
    shell = out / "api" / "v1" / "dated.html"
    if shell.exists():
        s = shell.read_text()
        if "%%MAIN%%" not in s or "%%TITLE%%" not in s:
            fails.append("api/v1/dated.html: lost its %%TITLE%%/%%MAIN%% markers")
        if '<nav class="side" id="narsymas"' not in s:
            fails.append("api/v1/dated.html: no side nav (bin/check_mcp.mjs expects the site's stylesheet and nav)")
    else:
        fails.append("api/v1/dated.html missing")
    if not a.quiet:
        for s in SAMPLES:
            f = out / s
            if f.exists():
                page = f.read_text()
                print(f"{s}: {page.find('<h1')} bytes and {text_before_h1(page)} text characters before <h1> "
                      f"(page {len(page.encode())} bytes)")
    for f in fails[:40]:
        print("FAIL", f)
    print(f"{n} pages checked, {len(fails)} failures" + (f" (first 40 shown)" if len(fails) > 40 else ""))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
