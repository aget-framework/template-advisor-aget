"""The installer never replaces or removes anything a project already has."""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "installer" / "install.py"
spec = importlib.util.spec_from_file_location("template_installer", SCRIPT)
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)

MINE = ["AGENTS.md", "CLAUDE.md", "scripts/session_protocol.py", "scripts/health_check.py",
        "scripts/documentation/mine.md", "scripts/recovery/mine.md", ".cli-agent.yaml", "Makefile"]


@pytest.mark.parametrize("level", ["minimal", "standard", "advanced"])
def test_existing_files_survive(tmp_path, level):
    for rel in MINE:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("mine: " + rel)
    installer.TemplateInstaller(str(tmp_path), template=level).install()
    for rel in MINE:
        assert (tmp_path / rel).read_text() == "mine: " + rel, rel


def test_empty_project_is_still_installed(tmp_path):
    installer.TemplateInstaller(str(tmp_path), template="standard").install()
    assert "{{PROJECT_NAME}}" not in (tmp_path / "AGENTS.md").read_text()


def test_fresh_standard_install_gets_the_standard_instructions(tmp_path):
    templates = SCRIPT.parent.parent / "templates"
    minimal = (templates / "minimal" / "AGENTS.md").read_text()
    only_standard = [line for line in (templates / "standard" / "AGENTS.md").read_text().splitlines()
                     if line.startswith("## ") and "{{" not in line and line not in minimal]
    installer.TemplateInstaller(str(tmp_path), template="standard").install()
    installed = (tmp_path / "AGENTS.md").read_text()
    assert only_standard and all(line in installed for line in only_standard)


def test_a_linked_folder_is_left_alone(tmp_path):
    outside, project = tmp_path / "outside", tmp_path / "project"
    outside.mkdir()
    (project / "scripts").mkdir(parents=True)
    (project / "scripts" / "recovery").symlink_to(outside, target_is_directory=True)
    installer.TemplateInstaller(str(project), template="advanced").install()
    assert list(outside.iterdir()) == []
