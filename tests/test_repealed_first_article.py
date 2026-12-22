"""An act whose first rendered article is repealed must build (2026-12-22 nightly: the facts line's value leaked across
articles, crashing 13 acts and handing a repealed article the previous article's amendment date)."""
import pathlib
import subprocess
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_act_starting_with_a_repealed_article_builds(tmp_path):
    acts = [a for a in yaml.safe_load(open(ROOT / "scope/v1.yaml"))["acts"] if a["abbr"] == "ŽPT"]
    if not acts or not (ROOT / "data/dokumentas" / acts[0]["dokumento_id"]).exists():
        pytest.skip("ŽPT text not on this machine")
    scope = tmp_path / "scope.yaml"
    scope.write_text(yaml.safe_dump({"acts": acts}, allow_unicode=True))
    r = subprocess.run([sys.executable, "bin/build_site.py", str(scope), "--out", str(tmp_path / "site")],
                       cwd=ROOT, capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    assert "UnboundLocalError" not in r.stdout + r.stderr
