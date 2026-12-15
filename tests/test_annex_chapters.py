"""A long annex's chapters get pages of their own (STR 2.01.02 annex 2, 2026-12-15)."""
import pathlib
import sys
from types import SimpleNamespace as NS

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from ltlaw.render import annex_chapters  # noqa: E402


def _b(*lines):
    return [NS(text=t) for t in lines]


def test_chapters_in_turn_alone_inline_and_roman():
    blocks = _b("Metodika", "I skyrius", "Bendrosios nuostatos", "1. Tekstas.", "II SKYRIUS ATITVAROS", "2. Tekstas.",
                "IV. PASTATO PARAMETRAI", "3. Tekstas.")  # III repealed: one may be missing
    assert annex_chapters(blocks) == [(1, "I", "Bendrosios nuostatos"), (4, "II", "ATITVAROS"), (6, "IV", "PASTATO PARAMETRAI")]


def test_out_of_turn_rows_and_too_few_are_not_chapters():
    rows = _b("I skyrius", "Bendrosios", "II skyrius", "Kita", "VII. GYVENAMOSIOS PASKIRTIES PASTATAI", "III. Mažosios raidės")
    assert annex_chapters(rows) == []  # two in turn only: VII out of turn, "III. Mažosios raidės" not in capitals
