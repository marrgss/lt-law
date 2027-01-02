"""The nightly workflow's steps that fetch and save the kept acts (D-113): the steps' own scripts are run, with `gh` replaced. On
2026-12-29 the state's upload hung for half an hour and the build was lost with it. Nothing about the kept acts may cost a build:
without them every act is built anew."""
import os
import pathlib
import re
import subprocess
import time

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
STEPS = yaml.safe_load((ROOT / ".github/workflows/nightly.yml").read_text())["jobs"]["build"]["steps"]
NAMES = [s.get("name") or "" for s in STEPS]
RESTORE, SAVE, FORGET = (next(s for s in STEPS if (s.get("name") or "").startswith(x)) for x in ("Restore the acts", "Save the acts", "After a failed build"))


def run(step: dict, folder: pathlib.Path, gh: str) -> tuple[str, list[str]]:
    """What the step printed and the files in out/kept after it; `gh`: what the program does instead (bash)."""
    (folder / "bin").mkdir(exist_ok=True), (folder / "tmp").mkdir(exist_ok=True)
    (folder / "bin/gh").write_text(f"#!/bin/bash\necho \"$*\" >> {folder}/asked\n{gh}\n")
    (folder / "bin/gh").chmod(0o755)
    script = re.sub(r"timeout -k 10 \d+", "timeout -k 1 1", step["run"]).replace("/tmp", str(folder / "tmp"))
    t = time.time()
    r = subprocess.run(["bash", "-e", "-c", script], cwd=folder, capture_output=True, text=True, timeout=20,
                       env={"PATH": f"{folder}/bin:{os.environ['PATH']}", "REPO": "x/y"})
    assert r.returncode == 0 and time.time() - t < 10, r.stderr
    assert not list((folder / "tmp").iterdir())  # the disk is needed for the site
    return r.stdout, sorted(p.name for p in (folder / "out/kept").glob("*"))


@pytest.fixture
def asset(tmp_path):
    """A kept.tar of three acts, as the release has it."""
    (tmp_path / "acts").mkdir()
    for n in "abc":
        (tmp_path / "acts" / f"{n}.z").write_bytes(os.urandom(50_000))
    subprocess.run(["tar", "-cf", tmp_path / "asset.tar", "-C", tmp_path / "acts", "."], check=True)
    return tmp_path


HANG = "trap '' TERM; for i in $(seq 100); do sleep 0.2; done"  # and doesn't stop when asked to


@pytest.mark.parametrize("gh, files", [
    ("cp {0}/asset.tar {0}/tmp/kept.tar", ["a.z", "b.z", "c.z"]),
    ("echo 'no assets match'; exit 1", []),
    ("head -c 90000 {0}/asset.tar > {0}/tmp/kept.tar", []),             # cut off, and gh says nothing
    ("head -c 90000 {0}/asset.tar > {0}/tmp/kept.tar; " + HANG, []),    # hangs halfway
    ("true > {0}/tmp/kept.tar", []),
])
def test_without_a_whole_asset_the_build_starts_from_nothing(asset, gh, files):
    said, got = run(RESTORE, asset, gh.replace("{0}", str(asset)))
    assert got == files and ("built anew" in said) == (not files)


@pytest.mark.parametrize("gh, kept", [("cat ${4:-/dev/null} > /dev/null", True), ("exit 1", False), (HANG, False)])
def test_an_upload_that_fails_or_hangs_costs_only_the_kept_acts(asset, gh, kept):
    (asset / "out").mkdir()
    (asset / "acts").rename(asset / "out/kept")
    said, files = run(SAVE, asset, gh)
    assert ("::warning::" in said) != kept and files == ["a.z", "b.z", "c.z"]


def test_an_archive_that_could_not_be_written_is_not_uploaded(asset):
    (asset / "out/kept").mkdir(parents=True)
    (asset / "out/kept/a.z").write_text("x")
    (asset / "bin").mkdir()
    (asset / "bin/tar").write_text("#!/bin/bash\nhead -c 10 /dev/zero > $2; exit 2\n")  # a full disk
    (asset / "bin/tar").chmod(0o755)
    assert "::warning::" in run(SAVE, asset, "")[0] and not (asset / "asked").exists()


def test_the_kept_acts_cannot_hold_up_the_state_or_the_site():
    assert NAMES.index(SAVE["name"]) > max(NAMES.index("Save state"), NAMES.index("Keep the built site for the deploy job"))
    for s in (RESTORE, SAVE):
        assert s["continue-on-error"] is True and s["timeout-minutes"] <= 10
    assert "kept.tar" not in "".join(s.get("run") or "" for s in STEPS if s not in (RESTORE, SAVE, FORGET))
    for s in (RESTORE, SAVE, FORGET):  # every call has its limit
        assert all(re.search(r"timeout -k 10 \d+ $", s["run"][:m.start()]) for m in re.finditer(r"\bgh release", s["run"]))
