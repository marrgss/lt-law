"""LTLAW_DAY=2027-01-02 runs the tests as if it were that day: a test on real data must not depend on the day it runs
(on 2027-01-01 a new consolidation became "today's", one test failed, and no build passed until it was mended)."""
import datetime as dt
import os
import pathlib

import pytest

if os.environ.get("LTLAW_DAY"):
    _date, _datetime = dt.date, dt.datetime
    _SHIFT = _date.fromisoformat(os.environ["LTLAW_DAY"]) - _date.today()

    class _Any(type):  # dates made before and after this file are the same kind
        def __instancecheck__(cls, x):
            return isinstance(x, cls.__mro__[1])

    class date(_date, metaclass=_Any):
        @classmethod
        def today(cls):
            return cls.fromordinal((_date.today() + _SHIFT).toordinal())

    class datetime(_datetime, metaclass=_Any):
        @classmethod
        def now(cls, tz=None):
            return _datetime.now(tz) + _SHIFT

    dt.date, dt.datetime = date, datetime


def _state() -> dict:
    d = pathlib.Path(__file__).resolve().parents[1] / "data/state"
    return {str(f.relative_to(d)): (f.stat().st_size, f.stat().st_mtime_ns) for f in d.rglob("*") if f.is_file()} if d.exists() else {}


@pytest.fixture(autouse=True)
def the_real_state_stays_as_it_is(request):
    """The nightly runs the tests right before it builds from data/state: a test that writes there changes the site."""
    before = _state()
    yield
    now = _state()
    assert now == before, f"{request.node.nodeid} changed data/state: {sorted(k for k in now.keys() | before.keys() if now.get(k) != before.get(k))}"
