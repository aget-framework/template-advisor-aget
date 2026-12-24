"""organize_docs.py never moves a file over another one, forwards or on rollback."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = ROOT / ".aget" / "patterns" / "organization" / "organize_docs.py"


def _run(root, flag):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), flag, "--path", str(root)], capture_output=True, text=True)


def _texts(root):
    return {p.read_text() for p in root.rglob("*") if p.is_file()}


def test_a_file_of_the_same_name_is_not_replaced(tmp_path):
    (tmp_path / "NOTES.md").write_text("first")
    assert _run(tmp_path, "--execute").returncode == 0
    (tmp_path / "NOTES.md").write_text("second")
    moved = next(p for p in tmp_path.rglob("NOTES.md") if ".aget" not in p.parts and p.parent != tmp_path)
    moved.write_text("first, edited since")
    r = _run(tmp_path, "--execute")
    assert moved.read_text() == "first, edited since"
    assert (tmp_path / "NOTES.md").read_text() == "second"
    assert "Not moved: NOTES.md" in r.stdout


def test_a_backup_is_not_replaced(tmp_path):
    for text in ("first", "second"):
        (tmp_path / "NOTES.md").write_text(text)
        _run(tmp_path, "--execute")
        for p in tmp_path.rglob("NOTES.md"):
            if ".aget" not in p.parts:
                p.unlink()
    assert {"first", "second"} <= _texts(tmp_path)


def test_rollback_does_not_replace_a_new_root_file(tmp_path):
    (tmp_path / "NOTES.md").write_text("first")
    (tmp_path / "OTHER.md").write_text("other")
    _run(tmp_path, "--execute")
    (tmp_path / "NOTES.md").write_text("written since")
    r = _run(tmp_path, "--rollback")
    assert (tmp_path / "NOTES.md").read_text() == "written since"
    assert (tmp_path / "OTHER.md").read_text() == "other"
    assert r.returncode == 1
    (tmp_path / "NOTES.md").rename(tmp_path / "NEW.md")
    assert _run(tmp_path, "--rollback").returncode == 0
    assert (tmp_path / "NOTES.md").read_text() == "first"


def test_a_second_backup_stays_out_of_git(tmp_path):
    (tmp_path / ".gitignore").write_text("*_STATUS.md\n")
    for text in ("private one", "private two", "private three"):
        (tmp_path / "CLIENT_STATUS.md").write_text(text)
        _run(tmp_path, "--execute")
        for p in tmp_path.rglob("CLIENT_STATUS.md"):
            if ".aget" not in p.parts:
                p.unlink()
    assert {"private one", "private two", "private three"} <= _texts(tmp_path)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    assert "STATUS" not in subprocess.run(["git", "ls-files"], cwd=tmp_path, capture_output=True, text=True).stdout
