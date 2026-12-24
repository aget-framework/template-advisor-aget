"""The installer never replaces or removes anything a project already has."""
import importlib.util
import re
import subprocess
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


def test_an_older_script_that_is_kept_is_named(tmp_path, capsys):
    """A project set up with an earlier release keeps its old session script; the installer has to say so."""
    installer.TemplateInstaller(str(tmp_path), template="standard").install()
    capsys.readouterr()
    installer.TemplateInstaller(str(tmp_path), template="standard").install()
    assert "differs" not in capsys.readouterr().out
    (tmp_path / "scripts" / "session_protocol.py").write_text('run_command("git add -A")')
    installer.TemplateInstaller(str(tmp_path), template="standard").install()
    out = capsys.readouterr().out
    line = next(l for l in out.splitlines() if "Kept yours" in l and "session_protocol.py" in l)
    assert "differs from this release's copy" in line and "commits and sends every file" in out
    (tmp_path / "scripts" / "session_protocol.py").rename(tmp_path / "scripts" / "session_protocol.py.before")
    installer.TemplateInstaller(str(tmp_path), template="standard").install()
    assert "def commit_staged" in (tmp_path / "scripts" / "session_protocol.py").read_text()
    assert "every file" not in capsys.readouterr().out


@pytest.mark.parametrize("name", ["scripts/aget_session_protocol.py", "scripts/session_protocol.old.py", "patterns/session/sign_off.py"])
def test_an_old_sending_script_is_named_under_any_name(tmp_path, capsys, name):
    (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / name).write_text("subprocess.run(['git', 'add', '-A'])")
    installer.TemplateInstaller(str(tmp_path), template="standard").install()
    out = capsys.readouterr().out
    assert name in out.split("These scripts still use")[1].split("To replace them")[0]


@pytest.mark.parametrize("linked", [False, True])
def test_phase_2_of_the_guide_replaces_every_old_script_and_loses_no_edit(tmp_path, linked):
    template = Path(__file__).resolve().parents[1]
    block = next(b for b in re.findall(r"```bash\n(.*?)```", (template / "UPGRADING.md").read_text(), re.S) if "while IFS" in b)
    block = block.replace("~/github/aget-cli-agent-template", f"'{template}'")
    old = {"scripts/aget_session_protocol.py", "patterns/session/sign_off.py"} | (set() if linked else {"scripts/session_protocol.py"})
    for name in old | {"scripts/health_check.py"}:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(f"# my own edit in {name}\nsubprocess.run(['git', 'add', '-A'])\n")
    if linked:
        (tmp_path / "scripts" / "session_protocol.py").symlink_to("aget_session_protocol.py")
    own = tmp_path / "scripts" / "my own backup.py"
    own.write_text("run('git add -A')")

    def paste():
        subprocess.run(["bash", "-c", block], cwd=tmp_path, check=True, capture_output=True)
    paste()
    for name in old | {"scripts/health_check.py"}:
        assert (tmp_path / name).read_bytes() == (template / name).read_bytes(), name
        assert "my own edit in " + name in (tmp_path / (name + ".before-v3.40.2")).read_text()
    (tmp_path / "scripts" / "aget_session_protocol.py").write_text("# merged by hand\n" + (template / "scripts/aget_session_protocol.py").read_text())
    paste()
    assert (tmp_path / "scripts" / "aget_session_protocol.py").read_text().startswith("# merged by hand")
    assert "my own edit" in (tmp_path / "scripts" / "aget_session_protocol.py.before-v3.40.2").read_text()
    assert own.read_text() == "run('git add -A')"


@pytest.mark.parametrize("own", [True, False])
def test_the_closing_message_names_a_file_with_the_commands(tmp_path, capsys, own):
    if own:
        (tmp_path / "AGENTS.md").write_text("mine")
    installer.TemplateInstaller(str(tmp_path), template="standard").install()
    out = capsys.readouterr().out
    assert ("Your own AGENTS.md was kept" in out) == own and ("Review AGENTS.md" in out) != own


@pytest.mark.parametrize("level", ["minimal", "standard"])
def test_the_installed_instructions_name_scripts_that_are_there(tmp_path, level):
    installer.TemplateInstaller(str(tmp_path), template=level).install()
    named = set(re.findall(r"scripts/\w+\.py", (tmp_path / "AGENTS.md").read_text()))
    assert named and all((tmp_path / n).is_file() for n in named), named


def _phase_2():
    template = Path(__file__).resolve().parents[1]
    blocks = re.findall(r"```bash\n(.*?)```", (template / "UPGRADING.md").read_text(), re.S)
    replace = next(i for i, b in enumerate(blocks) if "while IFS" in b)
    return template, blocks[replace - 1], blocks[replace]


def _named(line, folder):
    return subprocess.run(["bash", "-c", line], cwd=folder, capture_output=True, text=True).stdout.split()


def test_the_search_line_names_nothing_in_this_release():
    template, line, _ = _phase_2()
    assert _named(line, template) == []


def test_the_search_line_follows_links_and_the_block_repairs_a_linked_folder(tmp_path):
    template, line, block = _phase_2()
    shared, project = tmp_path / "shared", tmp_path / "project"
    shared.mkdir()
    (project / "patterns" / "session").mkdir(parents=True)
    for name in ("session_protocol.py", "one_file.py"):
        (shared / name).write_text("subprocess.run(['git', 'add', '-A'])\n")
    (project / "scripts").symlink_to("../shared")
    (project / "patterns" / "session" / "sign_off.py").symlink_to("../../../shared/one_file.py")
    assert "./patterns/session/sign_off.py" in _named(line, project) and "./scripts/session_protocol.py" in _named(line, project)
    subprocess.run(["bash", "-c", block.replace("~/github/aget-cli-agent-template", f"'{template}'")], cwd=project, capture_output=True)
    left = _named(line, project)
    assert "./scripts/session_protocol.py" not in left and "./patterns/session/sign_off.py" in left


def test_a_paste_with_an_old_template_folder_does_not_block_the_real_one(tmp_path):
    template, line, block = _phase_2()
    old, project = tmp_path / "old", tmp_path / "project"
    for root in (old, project):
        (root / "scripts").mkdir(parents=True)
        (root / "scripts" / "session_protocol.py").write_text("subprocess.run(['git', 'add', '-A'])\n")
    (project / "scripts" / "session_protocol.py").chmod(0o444)
    subprocess.run(["bash", "-c", block.replace("~/github/aget-cli-agent-template", f"'{old}'")], cwd=project, capture_output=True)
    assert [p.name for p in (project / "scripts").iterdir()] == ["session_protocol.py"]
    subprocess.run(["bash", "-c", block.replace("~/github/aget-cli-agent-template", f"'{template}'")], cwd=project, capture_output=True)
    assert _named(line, project) == []
    assert "'-A'" in (project / "scripts" / "session_protocol.py.before-v3.40.2").read_text()
    assert not list((project / "scripts").glob("*.new-v3.40.2"))


@pytest.mark.parametrize("ending", [".new-v3.40.2", ".before-v3.40.2"])
@pytest.mark.parametrize("kind", ["file", "aget_session_protocol.py", "nowhere"])
def test_a_copy_that_is_there_already_is_never_written_over(tmp_path, kind, ending):
    """A file, a link to the old script, or a link to nothing: the old script and what stands beside it stay as they are."""
    block = _phase_2()[2].replace("~/github/aget-cli-agent-template", f"'{Path(__file__).resolve().parents[1]}'")
    old = tmp_path / "scripts" / "aget_session_protocol.py"
    old.parent.mkdir()
    old.write_text("# my own edit\nsubprocess.run(['git', 'add', '-A'])\n")
    there = Path(str(old) + ending)
    if kind == "file":
        there.write_text("mine too")
    else:
        there.symlink_to(kind)
    subprocess.run(["bash", "-c", block], cwd=tmp_path, capture_output=True)
    assert old.read_text().startswith("# my own edit") and not old.is_symlink()
    assert there.is_symlink() if kind != "file" else there.read_text() == "mine too"
    assert not (tmp_path / "scripts" / "nowhere").exists()
