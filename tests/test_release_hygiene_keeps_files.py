"""--fix removes rebuildable caches only; it never deletes or overwrites a person's files."""
import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "aget_release_hygiene.py"
spec = importlib.util.spec_from_file_location("aget_release_hygiene", SCRIPT)
hygiene = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hygiene)

OWNED = [
    "sessions/s1.md", "SESSION_NOTES/n1.md", "workspace/w.txt", "products/p.txt",
    ".session_state.json", ".session_state.backup", "notes.old", "docs/plan.backup",
    "report.original", "draft.moved",
]


def _project(root):
    for rel in OWNED + ["__pycache__/x.cpython-311.pyc", "lib/y.pyc", ".pytest_cache/v"]:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("content of " + rel)
    (root / "tests").mkdir(exist_ok=True)
    (root / "tests" / "test_a.py").write_text("kept")
    (root / "test_a.py").write_text("other")
    (root / "test_b.py").write_text("movable")


def test_fix_keeps_every_owned_file(tmp_path):
    _project(tmp_path)
    hygiene.HygieneChecker(tmp_path).auto_clean(dry_run=False)
    for rel in OWNED:
        assert (tmp_path / rel).read_text() == "content of " + rel, rel


def test_fix_never_overwrites_a_test_file(tmp_path):
    _project(tmp_path)
    hygiene.HygieneChecker(tmp_path).auto_clean(dry_run=False)
    assert (tmp_path / "tests" / "test_a.py").read_text() == "kept"
    assert (tmp_path / "test_a.py").read_text() == "other"
    assert (tmp_path / "tests" / "test_b.py").read_text() == "movable"


def test_fix_still_removes_caches(tmp_path):
    _project(tmp_path)
    hygiene.HygieneChecker(tmp_path).auto_clean(dry_run=False)
    assert not (tmp_path / "__pycache__").exists()
    assert not (tmp_path / "lib" / "y.pyc").exists()
    assert not (tmp_path / ".pytest_cache").exists()
