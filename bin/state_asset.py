#!/usr/bin/env python3
"""The nightly's state asset (release `state`, state.tar.zst): pack data/ into a new one, compare, upload.

Usage: uv run bin/state_asset.py [--repo OWNER/NAME] pack [--state DIR] [--allow-removals]
       uv run bin/state_asset.py [--repo OWNER/NAME] upload
       uv run bin/state_asset.py copy --from OWNER/NAME --repo OWNER/NAME

pack     downloads the asset now on GitHub into private/backups/<date>/ (the way back), packs data/{state, dokumentas,
         amending, suvestine, decisions} as the workflow does into out/state.tar.zst, and lists what changed. A file in
         the old asset but not in the new one stops it (the nightly would lose it): --allow-removals when that is meant.
         --state: the state folder to pack (bin/add_acts.py's out/add/<batch>/state.before-gate: data/state before the
         gate wrote tonight's ledger and manifest into it).
upload   uploads out/state.tar.zst with --clobber, refusing while a nightly runs or waits (it restores the asset at its
         start and saves it at its end: an upload in between is lost, or loses the night's).
copy     the asset as it is from one repository to another (the public build, PUBLIC_BUILD_PLAN C1/D2): creates the
         `state` release there if missing; refuses while a nightly runs or waits in either.
--repo   the repository to read and write (default: the public one, where the nightly runs since D-079).
"""
import argparse
import datetime as dt
import json
import pathlib
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / "state.tar.zst"
PARTS = ["dokumentas", "amending", "suvestine", "decisions"]
# packed only when present: the Seimas votes (D-054) are on once data/seimas is in the asset (the nightly fetches the newest
# term when it finds the folder; earlier terms are closed and kept here)
OPTIONAL = ["seimas"]


NIGHTLY_REPO = "marrgss/lt-law"  # where the nightly runs and keeps its state since 2026-12-20 (D-079)
REPO: list[str] = ["--repo", NIGHTLY_REPO]  # --repo overrides


def gh(*args: str, repo: list[str] | None = None) -> str:
    return subprocess.run(["gh", *args, *(REPO if repo is None else repo)], cwd=ROOT, check=True, capture_output=True,
                          text=True).stdout


def busy(repo: list[str] | None = None) -> list[str]:
    """Nightly runs that are running or waiting (they restore the asset at their start and save it at their end)."""
    return [r for s in ("in_progress", "queued") for r in gh("run", "list", "--workflow", "nightly", "--status", s,
                                                             "--json", "databaseId", "--jq", ".[].databaseId",
                                                             repo=repo).split()]


def members(path: pathlib.Path) -> dict[str, int]:
    """name -> size of every file in a .tar.zst."""
    with tempfile.TemporaryDirectory() as d:
        tar = pathlib.Path(d) / "x.tar"
        subprocess.run(["zstd", "-q", "-d", str(path), "-o", str(tar)], check=True)
        with tarfile.open(tar) as t:
            return {m.name.removeprefix("./"): m.size for m in t.getmembers() if m.isfile()}


def manifest_day(path: pathlib.Path) -> str:
    """The last build's day in a .tar.zst (state/manifest.json)."""
    r = subprocess.run(["tar", "--zstd", "-xOf", str(path), "state/manifest.json"], capture_output=True, text=True)
    return json.loads(r.stdout).get("day", "") if r.returncode == 0 and r.stdout else ""


def pack(state: pathlib.Path, allow_removals: bool) -> None:
    backup = ROOT / "private" / "backups" / dt.date.today().isoformat()
    backup.mkdir(parents=True, exist_ok=True)
    old = backup / f"state-{dt.datetime.now().strftime('%H%M%S')}.tar.zst"
    with tempfile.TemporaryDirectory() as d:
        gh("release", "download", "state", "--pattern", "state.tar.zst", "--dir", d)
        shutil.move(pathlib.Path(d, "state.tar.zst"), old)  # /tmp may be another file system (tmpfs): no rename
    print(f"the asset on GitHub: {old} ({old.stat().st_size / 1e6:.1f} MB)")
    data = ROOT / "data"
    with tempfile.TemporaryDirectory() as d:  # the state folder under its published name, whatever its path here
        root = pathlib.Path(d)
        (root / "state").symlink_to(state.resolve())
        for p in PARTS:
            (data / p).mkdir(exist_ok=True)
            (root / p).symlink_to((data / p).resolve())
        extra = [p for p in OPTIONAL if (data / p).is_dir() and any((data / p).iterdir())]
        for p in extra:
            (root / p).symlink_to((data / p).resolve())
        OUT.parent.mkdir(exist_ok=True)
        subprocess.run(["tar", "-I", "zstd -19 -T0", "-chf", str(OUT), "-C", d, "state", *PARTS, *extra], check=True)
    a, b = members(old), members(OUT)
    # a night ran since data/ was read: packing would put its ledger, manifest and texts back to the older ones
    if (mine := manifest_day(OUT)) < (theirs := manifest_day(old)):
        OUT.unlink()
        sys.exit(f"the asset on GitHub is from {theirs}, data/ from {mine}: extract the asset into data/ first (a nightly ran)")
    gone = sorted(set(a) - set(b))
    added = sorted(set(b) - set(a))
    changed = sorted(k for k in set(a) & set(b) if a[k] != b[k])
    print(f"new: {OUT} ({OUT.stat().st_size / 1e6:.1f} MB): {len(added)} files added, {len(changed)} changed, {len(gone)} gone")
    for k in changed[:15]:
        print(f"  changed {k}: {a[k]} -> {b[k]} B")
    if gone:
        print("  gone: " + ", ".join(gone[:20]) + (" …" if len(gone) > 20 else ""))
        if not allow_removals:
            OUT.unlink()
            sys.exit("files would be lost from the asset: not packed (--allow-removals if that is meant)")


def upload() -> None:
    if not OUT.exists():
        sys.exit(f"{OUT} missing: run pack first")
    if b := busy():
        sys.exit(f"a nightly runs or waits ({', '.join(b)}): not uploaded; try after it ends")
    gh("release", "upload", "state", str(OUT), "--clobber")
    print(f"uploaded {OUT.stat().st_size / 1e6:.1f} MB to release 'state'")


def copy(src: str) -> None:
    if src == REPO[1]:
        sys.exit(f"copy: --from and the target are both {src}")
    for r in (["--repo", src], REPO):
        if b := busy(r):
            sys.exit(f"a nightly runs or waits in {r[1]} ({', '.join(b)}): not copied; try after it ends")
    with tempfile.TemporaryDirectory(dir=ROOT / "out") as d:
        gh("release", "download", "state", "--pattern", "state.tar.zst", "--dir", d, repo=["--repo", src])
        f = pathlib.Path(d, "state.tar.zst")
        day, mb = manifest_day(f), f.stat().st_size / 1e6
        try:
            gh("release", "view", "state", "--json", "tagName")
        except subprocess.CalledProcessError:
            gh("release", "create", "state", "--title", "state", "--latest=false",
               "--notes", "The nightly build's data cache (open data and records derived from it): restored at the start "
                          "of each build, saved at its end.")
        gh("release", "upload", "state", str(f), "--clobber")
    print(f"copied state.tar.zst ({day}, {mb:.0f} MB) {src} -> {REPO[1]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["pack", "upload", "copy"])
    ap.add_argument("--state", type=pathlib.Path, default=ROOT / "data" / "state")
    ap.add_argument("--allow-removals", action="store_true")
    ap.add_argument("--repo", help="OWNER/NAME to read and write (default: %s)" % NIGHTLY_REPO)
    ap.add_argument("--from", dest="src", help="copy: the repository to copy the asset from")
    a = ap.parse_args()
    if a.repo:
        REPO[:] = ["--repo", a.repo]
    if a.what == "copy":
        if not a.src:
            ap.error("copy needs --from")
        copy(a.src)
    else:
        pack(a.state, a.allow_removals) if a.what == "pack" else upload()


if __name__ == "__main__":
    main()
