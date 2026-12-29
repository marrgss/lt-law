"""publish_code.py leaves internal/ (our full reasoning) out, refuses a tree that still has it, and refuses a published
*.md that names a folder outsiders don't have. Run as a whole on a small repository of its own, without --push."""
import pathlib
import shutil
import subprocess
import sys

import pytest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "bin/publish_code.py"
EXCLUDE = ' f":(exclude){UNPUBLISHED}",'


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


@pytest.fixture
def publish(tmp_path):
    """publish(files, script) -> (exit code, output, published paths): the script on a repository holding `files`."""
    def run(files, script=None):
        repo = tmp_path / "repo"
        (repo / "bin").mkdir(parents=True)
        (repo / "bin/publish_code.py").write_text(script or SCRIPT.read_text())
        (repo / ".gitignore").write_text("out/\nprivate/\n")
        for rel, text in files.items():
            f = repo / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        git(repo, "init", "-q", "-b", "main")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "x")
        r = subprocess.run([sys.executable, "bin/publish_code.py", "--ref", "main", "--author", "t <t@users.noreply.github.com>"],
                           cwd=repo, capture_output=True, text=True)
        out = repo / "out/public"
        done = git(out, "ls-tree", "-r", "--name-only", "HEAD").splitlines() if r.returncode == 0 else []
        return r.returncode, r.stdout + r.stderr, done
    if not shutil.which("git"):
        pytest.skip("needs git")
    return run


FILES = {"README.md": "Rules: docs/DECISIONS.md\n", "docs/DECISIONS.md": "D-001\n", "internal/DECISIONS.md": "why\n",
         "internal/research/a.txt": "x\n", "src/internal_links.py": "x = 1\n"}


def test_internal_is_left_out(publish):
    """Fails when the exclusion is removed: the run is then refused (next test)."""
    code, log, files = publish(FILES)
    assert code == 0, log
    assert files == [".gitignore", "README.md", "bin/publish_code.py", "docs/DECISIONS.md", "src/internal_links.py"]


def test_files_on_the_list_are_left_out_and_a_wrong_name_stops(publish):
    code, log, files = publish({**FILES, "bin/count.py": "x = 1\n", "internal/unpublished.txt": "# ours\nbin/count.py\n"})
    assert code == 0 and "bin/count.py" not in files and "docs/DECISIONS.md" in files, log


def test_a_listed_file_that_is_gone_stops_the_run(publish):
    code, log, _ = publish({**FILES, "internal/unpublished.txt": "bin/renamed.py\n"})
    assert code != 0 and "bin/renamed.py" in log


def test_refused_when_the_exclusion_is_gone(publish):
    script = SCRIPT.read_text()
    assert script.count(EXCLUDE) == 1
    code, log, _ = publish(FILES, script.replace(EXCLUDE, ""))
    assert code == 1 and "NOT published" in log and "internal/: unpublished files" in log


def test_refused_under_another_spelling(publish):
    code, log, _ = publish({"README.md": "x\n", "Internal/a.txt": "x\n"})
    assert code == 1 and "Internal/: unpublished files" in log


@pytest.mark.parametrize("line", ["[why](../internal/DECISIONS.md)", "see `internal/ROADMAP.md`", "log: private/checkups/"])
def test_md_naming_an_unpublished_path_is_refused(publish, line):
    code, log, _ = publish({**FILES, "docs/A.md": f"ok\n{line}\n"})
    assert code == 1 and "docs/A.md:2: names a path that isn't published" in log


def test_other_words_and_code_comments_pass(publish):
    code, log, _ = publish({**FILES, "docs/A.md": "an internal link, https://example.com/non-internal/x\n",
                            "src/a.py": "# measured in private/research/A.md\n"})
    assert code == 0, log
