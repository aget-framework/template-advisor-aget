"""cleanup.py keeps every path its README calls protected, also when it deletes for real."""

import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from patterns.housekeeping import cleanup  # noqa: E402

# Each path matches a cleanup pattern, and each lies in something the README protects.
PROTECTED = [
    ".git/refs/heads/htmlcov/feature",    # the branch htmlcov/feature: deleting the folder loses the branch
    ".git/hooks/pre-commit.pyc",
    ".env.pyc",
    ".env-backup.pyc",
    "node_modules/left-pad/.cache/index.js",
    "venv/lib/site-packages/pkg/__pycache__/mod.pyc",
    ".venv/lib/notes.pyc",
    "tooling/lib/mod.pyc",                # a virtual environment under another name
    "data/htmlcov/results.csv",
    "sessions/2026-01-01.pyc",
    ".aget/evolution/lesson.pyc",
]
# These match a pattern and are not protected.
ORDINARY = ["src/__pycache__/mod.pyc", "htmlcov/index.html", "lib/old.pyc"]


def make_project(root):
    for rel in PROTECTED + ORDINARY + ["keep.py", "build_tools/keep.txt", "tooling/pyvenv.cfg"]:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")


class TestCleanupProtectedPaths(unittest.TestCase):

    def clean(self, extra=()):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name) / "data" / "project"  # a protected word above the project must not matter
        make_project(root)
        for rel in extra:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text("x", encoding="utf-8")
        result = cleanup.CleanupProtocol(root).execute(dry_run=False)
        return root, result

    def test_protected_paths_survive_a_real_cleanup(self):
        root, _ = self.clean()
        self.assertEqual([rel for rel in PROTECTED if not (root / rel).exists()], [], "protected paths were deleted")

    def test_a_matched_folder_holding_protected_content_is_kept(self):
        inside = ["htmlcov/data/results.csv", ".tox/sessions/notes.md", ".cache/node_modules/pkg/index.js",
                  "Data/run.pyc", "Sessions/old.pyc", ".mypy_cache/Knowledge/plan.txt"]
        root, _ = self.clean(extra=inside)
        self.assertEqual([rel for rel in inside if not (root / rel).exists()], [], "protected content was deleted")

    def test_ordinary_leftovers_are_still_deleted(self):
        root, result = self.clean()
        self.assertEqual([rel for rel in ORDINARY if (root / rel).exists()], [])
        self.assertTrue((root / "keep.py").exists() and (root / "build_tools/keep.txt").exists())
        self.assertEqual(result["status"], "cleaned")

    def test_a_matching_folder_that_holds_a_repository_or_env_file_is_kept(self):
        root, _ = self.clean([".cache/vendored/.git/HEAD", "htmlcov/.env"])
        self.assertTrue((root / ".cache/vendored/.git/HEAD").exists())
        self.assertTrue((root / "htmlcov/.env").exists())

    def test_readme_and_code_name_the_same_folders(self):
        readme = (ROOT / "patterns/housekeeping/README.md").read_text(encoding="utf-8")
        section = readme.split("### Exclusion Lists", 1)[1].split("\n## ", 1)[0]
        named = {name for line in section.splitlines() if line.startswith("- ") for name in re.findall(r"`([^`]+)/`", line)}
        self.assertEqual(named, set(cleanup.PROTECTED_DIRS))


if __name__ == "__main__":
    unittest.main()
