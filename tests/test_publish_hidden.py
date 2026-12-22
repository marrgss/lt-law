"""publish_code.py refuses hidden files and folders: an editor's settings were once committed with `git add docs`."""
import importlib.util
import pathlib


def test_hidden_files_are_refused(tmp_path):
    spec = importlib.util.spec_from_file_location("pc", pathlib.Path(__file__).resolve().parents[1] / "bin/publish_code.py")
    pc = importlib.util.module_from_spec(spec); spec.loader.exec_module(pc)
    for rel in (".github/workflows/a.yml", ".gitignore", "docs/A.md", "docs/.obsidian/app.json", ".env"):
        f = tmp_path / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_text("x\n")
    assert sorted(h.split(":")[0] for h in pc.scan(tmp_path, "m")) == [".env", "docs/.obsidian/app.json"]
