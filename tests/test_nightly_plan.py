"""The nightly workflow's `plan` step by day (D-084): a second build only when the live one missed its data and
data.gov.lt answers now. The step's own script is run, with curl replaced."""
import os
import pathlib
import shutil
import subprocess

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
WF = yaml.safe_load((ROOT / ".github/workflows/nightly.yml").read_text())
MISSED = '{"day": "2026-12-22", "warnings": ["data.gov.lt not answering (5 attempts): nothing fetched after that"]}'
SOON = '{"day": "2026-12-31", "warnings": ["versions about to start have no stored text (113 acts): [...]"]}'
FINE = '{"day": "2026-12-22", "warnings": ["data.gov.lt slow: 3 acts"]}'


def plan(tmp_path, status, codes, **env):
    (tmp_path / "status").write_text(status)
    curl = tmp_path / "curl"
    curl.write_text(f"""#!/bin/bash
case "$*" in
  *status.json*) cat {tmp_path}/status;;
  *Dokumentas*) printf %s {codes[0]};;
  *Suvestine*) printf %s {codes[1]};;
esac
""")
    curl.chmod(0o755)
    out = tmp_path / "out"
    out.write_text("")
    script = next(s for s in WF["jobs"]["plan"]["steps"] if s.get("id") == "plan")["run"]
    r = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], capture_output=True, text=True, env={
        "PATH": f"{tmp_path}:{os.environ['PATH']}", "GITHUB_OUTPUT": str(out), "EVENT": "schedule", "SCHEDULED_INPUT": "",
        "DEPLOY": "true", "EVERY": "1", "SITE_URL": "https://x", "DAYTIME": "true", "RELAY_KEY": "k", "RELAY_URL": "https://relay-name", **env})
    assert r.returncode == 0, r.stderr
    assert "relay-name" not in r.stdout + r.stderr  # the log is public
    return dict(l.split("=", 1) for l in out.read_text().splitlines())


@pytest.mark.skipif(not shutil.which("jq"), reason="needs jq")
def test_daytime_builds_only_for_missed_data_and_an_answering_source(tmp_path):
    assert plan(tmp_path, MISSED, ("200", "200")) == {"retry": "true", "build": "true"}
    assert plan(tmp_path, SOON, ("200", "200")) == {"retry": "true", "build": "true"}
    assert plan(tmp_path, SOON, ("200", "000")) == plan(tmp_path, MISSED, ("200", "000")) == {"build": "false"}
    assert plan(tmp_path, MISSED, ("504", "200")) == {"build": "false"}
    assert plan(tmp_path, FINE, ("200", "200")) == {"build": "false"}
    assert plan(tmp_path, "", ("200", "200")) == {"build": "false"}
    assert plan(tmp_path, MISSED, ("200", "200"), RELAY_URL="") == {"build": "false"}


def test_the_parts_agree():
    text = (ROOT / ".github/workflows/nightly.yml").read_text()
    cron = next(c["cron"] for c in WF[True]["schedule"] if "/2" in c["cron"])
    assert f"github.event.schedule == '{cron}'" in text
    assert 'warnings.append(f"data.gov.lt not answering (' in (ROOT / "bin/nightly.py").read_text()  # what the step looks for
    assert 'warnings.append(f"versions about to start have no stored text (' in (ROOT / "bin/nightly.py").read_text()
