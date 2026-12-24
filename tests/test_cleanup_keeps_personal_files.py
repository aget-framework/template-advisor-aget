"""cleanup.py names every path it would delete, and deletes only what a tool makes again."""
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "patterns" / "housekeeping" / "cleanup.py"
PERSONAL = ["docs/decisions.log", "docs/contract.old", "docs/letter.bak", "docs/half.tmp", "docs/idea.temp",
            ".session_state.backup", "docs/build/how_we_build.md", "dist/flyer.md", "out/letter.md",
            ".vscode/settings.json", ".idea/notes.xml", "site.sublime-project", ".settings/mine.prefs",
            "docs/.draft.md.swp", "docs/draft.md~", "lib/driver.pyd", "lib/tool.egg"]
REMADE = ["src/__pycache__/mod.pyc", "htmlcov/index.html", ".mypy_cache/x.json"]


def _run(cwd, *args):
    r = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True,
                       env={"PYTHONIOENCODING": "utf-8", "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0, r.stderr
    return r.stdout


def _project(tmp_path):
    for name in [*PERSONAL, *REMADE, "main.py", "package.json"]:
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("mine\n")
    return tmp_path


def test_personal_files_survive_both_calls(tmp_path):
    p = _project(tmp_path)
    _run(p)
    _run(p, "--no-dry-run")
    assert [n for n in PERSONAL if not (p / n).is_file()] == []
    assert [n for n in REMADE if (p / n).exists()] == []


def test_the_preview_names_every_path_and_deletes_nothing(tmp_path):
    p = _project(tmp_path)
    before = sorted(str(f.relative_to(p)) for f in p.rglob("*"))
    out = _run(p)
    assert "src/__pycache__/" in out and "htmlcov/" in out and ".mypy_cache/" in out
    assert not [n for n in PERSONAL if n in out]
    assert sorted(str(f.relative_to(p)) for f in p.rglob("*")) == before
