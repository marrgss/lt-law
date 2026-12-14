"""A whole-act rewrite is held by a later official consolidation that doesn't name it (NTMĮ 6, 2026-12-14)."""
from types import SimpleNamespace as NS

from ltlaw.today import _rewrites_held


class _Laws:
    meta = {"XV-344": {"paskelbta_tar": "2025-06-30"}}


def _act(version_from, rewrites=()):
    return NS(version_from=version_from, rewrites=list(rewrites))


def test_rewrite_held_when_consolidation_prepared_after_publication():
    stored = _act("2031-01-01", [("2026-01-01", "XV-344")])
    cand = _act("2026-05-01T00:00:00")
    assert _rewrites_held(stored, cand, "2025-07-01T10:25:58", _Laws()) == {"XV-344"}


def test_rewrite_not_held_when_prepared_before_publication_or_valid_before_rewrite():
    stored = _act("2031-01-01", [("2026-01-01", "XV-344")])
    assert _rewrites_held(stored, _act("2026-05-01"), "2024-05-03T07:57:48", _Laws()) == set()
    assert _rewrites_held(stored, _act("2025-07-01"), "2025-07-01T10:25:58", _Laws()) == set()
    assert _rewrites_held(stored, _act("2026-05-01"), None, _Laws()) == set()
