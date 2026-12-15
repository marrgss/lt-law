#!/usr/bin/env python3
"""Usage: uv run bin/scan_text_ahead.py [YYYY-MM-DD]

Articles whose text lists an amending law all of whose dates for that article lie after the text's own end (or after
today for an open-ended text): the consolidation may hold a change not yet in force (CPK 82, XIV-2317 / XV-1028)."""
import sys, yaml, json
sys.path.insert(0, 'src')
from ltlaw import source
from ltlaw.currency import Laws
from ltlaw.parse import parse
import datetime as dt
day = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat()
source.REFRESH_SUVESTINE = False
laws = Laws(fetch=False)
out = []
for sa in yaml.safe_load(open('scope/v1.yaml'))['acts']:
    if sa['dokumento_id'].startswith('EU.'): continue
    try:
        t, info = source.act_text(sa['dokumento_id'])
        a = parse(t, sa.get('document'))
    except Exception as e:
        continue
    S, T = a.version_from or '', a.version_to or ''
    end = T or max(S, day)
    for art in a.main.articles:
        for r in art.all_refs():
            law = laws.get(r.nr)
            if law is None: continue
            ds = law.dates_for(art.label)
            if ds and all(x > end for x in ds) and (r.adopted or '') < S:
                out.append((sa['abbr'], art.label, r.nr, tuple(sorted(ds)), S, T))
out = sorted(set(out))
print(len(out))
for x in out: print(x)
