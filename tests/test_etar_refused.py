"""D-092: no program asks e-tar for a page; if that ever changes, a refusal stops the day."""
import urllib.error

import pytest

from ltlaw import etar


def test_a_refusal_stops_the_day(tmp_path, monkeypatch):
    asked = []

    class Opener:
        def open(self, req, timeout):
            asked.append(req.full_url)
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, None)
    monkeypatch.setattr(etar, "ROOT", tmp_path); monkeypatch.setattr(etar, "_opener", Opener())
    with pytest.raises(etar.Refused):
        etar._get("https://www.e-tar.lt/x")
    assert not asked  # as shipped
    monkeypatch.setattr(etar, "FETCH", True)
    for _ in range(3):
        with pytest.raises(etar.Refused):
            etar._get("https://www.e-tar.lt/x")
    assert len(asked) == 1
    (tmp_path / "refused.txt").write_text("2020-01-01 HTTP 429")  # another day: asked again
    with pytest.raises(etar.Refused):
        etar._get("https://www.e-tar.lt/x")
    assert len(asked) == 2
