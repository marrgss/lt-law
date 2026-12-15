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


def test_the_version_before_a_law_held_early_is_the_last_that_ended_before_it(tmp_path, monkeypatch):
    # FKPPĮ 10: XV-851 (from 2026-04-29; 10 d. 7 only from 2030-01-10) is in every version from 2026-04-29
    import json
    from ltlaw import source, today
    rows = [{"dokumento_id": "D", "suvestines_id": sid, "galioja_nuo": f"{a}T00:00:00",
             "galioja_iki": f"{b}T00:00:00" if b else None, "suv_duom_atnaujinimas": f"{p}T10:00:00"}
            for sid, a, b, p in (("old", "2022-01-02", "2024-10-31", "2024-06-25"), ("before", "2024-11-01", "2026-04-28", "2026-04-30"),
                                 ("early1", "2026-04-29", "2026-06-29", "2026-05-28"), ("early2", "2026-06-30", None, "2026-05-28"))]
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "suvestine_scope.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    (tmp_path / "suvestine" / "D").mkdir(parents=True)
    (tmp_path / "suvestine" / "D" / "before.json").write_text(json.dumps(dict(rows[1], tekstas_lt="tekstas")))
    monkeypatch.setattr(source, "STATE", tmp_path / "state")
    monkeypatch.setattr(source, "DATA", tmp_path)
    assert today._suvestine_before("D", "2026-04-29")["suvestines_id"] == "before"
    assert today._suvestine_before("D", "2022-01-01") is None
