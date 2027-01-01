"""LTLAW_DAY=2027-01-02 runs the tests as if it were that day: a test on real data must not depend on the day it runs
(on 2027-01-01 a new consolidation became "today's", one test failed, and no build passed until it was mended)."""
import datetime as dt
import os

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
