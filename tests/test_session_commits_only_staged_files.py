"""Session scripts commit only what the person staged, and never send a file nobody added."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CASES = [(f, a) for f, a in [
    ("scripts/session_protocol.py", ["wind-down"]), ("scripts/session_protocol.py", ["sign-off"]),
    ("scripts/aget_session_protocol.py", ["wind-down"]), ("scripts/aget_session_protocol.py", ["sign-off"]),
    ("templates/minimal/session_protocol.py", ["wind-down"]), ("templates/minimal/session_protocol.py", ["sign-off"]),
    ("patterns/session/wind_down.py", []), ("patterns/session/sign_off.py", []),
    (".aget/patterns/session/wind_down.py", []), (".aget/patterns/session/wind_down_safe.py", []),
    (".aget/patterns/session/commit_verification.py", ["save work"]),
    ("src/aget/patterns/session/wind_down.py", None),
] if (ROOT / f).is_file()]
_SEEN = {}  # two names for the same file are tested once
CASES = [c for c in CASES if _SEEN.setdefault((ROOT / c[0]).read_bytes() + repr(c[1]).encode(), c[0]) == c[0]]


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


MADE = tempfile.TemporaryDirectory()
WORLD = Path(MADE.name) / "world"  # made once per run, copied for each test


def _build_world(tmp_path):
    tmp_path.mkdir()
    repo, remote = tmp_path / "repo", tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    _git(tmp_path, "init", "-q", "-b", "main", str(repo))
    (repo / "draft.md").write_text("saved\n")
    _git(repo, "add", "draft.md")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "remote", "add", "origin", str(remote))
    _git(repo, "push", "-q", "-u", "origin", "main")
    (repo / ".env").write_text("KEY=made-up\n")
    (repo / "draft.md").write_text("half a sentence\n")
    (repo / "mine.md").write_text("finished\n")


def _world(tmp_path, monkeypatch):
    for key in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{key}_NAME", "t")
        monkeypatch.setenv(f"GIT_{key}_EMAIL", "t@example.invalid")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    if not WORLD.exists():
        _build_world(WORLD)
    shutil.copytree(WORLD, tmp_path, dirs_exist_ok=True)
    repo = tmp_path / "repo"
    _git(repo, "remote", "set-url", "origin", str(tmp_path / "remote.git"))
    return repo


def _run(repo, script, args):
    if args is None:
        cmd = [sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); "
               "from aget.patterns.session.wind_down import apply; apply(force=True)", str(ROOT / "src")]
    else:
        cmd = [sys.executable, str(ROOT / script), *args]
    r = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, timeout=60)
    base = _git(repo, "rev-list", "--max-parents=0", "HEAD").strip()
    names = set(_git(repo, "log", "--name-only", "--format=", f"{base}..HEAD").split())
    sent = set(_git(repo, "log", "--name-only", "--format=", f"{base}..origin/main").split())
    return names, sent, r.stdout + r.stderr


@pytest.mark.parametrize("script,args", CASES)
def test_nothing_staged_means_nothing_committed(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    names, sent, out = _run(repo, script, args)
    assert (names, sent) == (set(), set()), out
    assert "git add <file>" in out
    assert "saved successfully" not in out and "Changes committed" not in out
    assert not [n for n in repo.rglob("SESSION_NOTES/**/*.md") if "committed" in n.read_text().replace("Not committed", "")]
    assert (repo / "draft.md").read_text() == "half a sentence\n"


@pytest.mark.parametrize("script,args", CASES)
def test_only_the_staged_file_is_committed(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    _git(repo, "add", "mine.md")
    names, sent, out = _run(repo, script, args)
    assert names == {"mine.md"}, out
    assert sent <= {"mine.md"}
    assert "mine.md" in out and "FAILED" not in out


@pytest.mark.parametrize("script,args", CASES)
def test_a_first_commit_works(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    _git(repo, "update-ref", "-d", "HEAD")
    _git(repo, "read-tree", "--empty")
    _git(repo, "add", "mine.md")
    _run(repo, script, args)
    assert _git(repo, "ls-tree", "-r", "--name-only", "HEAD").split() == ["mine.md"]


@pytest.mark.parametrize("script,args", CASES)
def test_a_refused_commit_is_not_called_a_success(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    _git(repo, "add", "mine.md")
    names, _, out = _run(repo, script, args)
    assert names == set()
    assert "✓ Committed" not in out and "✓ Staged files committed" not in out and "✅ Committed" not in out
    assert "Changes committed" not in out and "Changes saved" not in out and "saved successfully" not in out


SENDERS = [c for c in CASES if c[1] == ["sign-off"] or "sign_off" in c[0] or "wind_down_safe" in c[0]]


@pytest.mark.parametrize("script,args", SENDERS)
def test_sign_off_sends_an_earlier_commit_and_names_it(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    _git(repo, "add", "mine.md")
    _git(repo, "commit", "-q", "-m", "by hand")
    _, sent, out = _run(repo, script, args)
    assert sent == {"mine.md"} and "mine.md" in out, out


NAMES = ["merge", "tab", "server.pem", "earlier commit", "on another remote", "upper case", "folder", "accent", "quote",
         "backslash", ".envrc", ".env copy", "credentials.json", "keys/id_rsa"]


# the senders share one block (last test), so one of them takes every name and the others three
@pytest.mark.parametrize("script,args,how", [(*c, how) for n, c in enumerate(SENDERS) for how in (NAMES if n == 0 else NAMES[:3])])
def test_a_key_file_is_not_sent(tmp_path, monkeypatch, script, args, how):
    repo = _world(tmp_path, monkeypatch)
    name = {"upper case": "prod.ENV", "folder": ".env.d/keys", "accent": "café/.env", "quote": 'Project "Phoenix"/.env', "tab": "a\tb/.env",
            "backslash": "a\\b/.env"}.get(how, how if "." in how or "/" in how else ".env")
    (repo / name).parent.mkdir(exist_ok=True)
    (repo / name).write_text("KEY=made-up\n")
    if how == "merge":
        _git(repo, "checkout", "-q", "-b", "side")
        _git(repo, "add", "mine.md")
        _git(repo, "commit", "-q", "-m", "side")
        _git(repo, "checkout", "-q", "main")
        _git(repo, "merge", "-q", "--no-ff", "--no-commit", "side")
    _git(repo, "add", name)
    _git(repo, "commit", "-q", "-m", "made by an older version")
    if how == "on another remote":
        _git(tmp_path, "init", "-q", "--bare", "-b", "main", "backup.git")
        _git(repo, "remote", "add", "backup", str(tmp_path / "backup.git"))
        _git(repo, "push", "-q", "backup", "main")
    _, sent, out = _run(repo, script, args)
    assert sent == set(), out
    assert name in out and "Pushed" not in out


@pytest.mark.parametrize("script,args", CASES)
def test_what_is_left_out_is_named(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    _git(repo, "add", "mine.md")
    (repo / "mine.md").write_text("finished\nand an afternoon more\n")
    (repo / "neué idea.md").write_text("new\n")
    _, _, out = _run(repo, script, args)
    line = next(l for l in out.splitlines() if "only on this disk" in l)
    assert "draft.md" in line and "neué idea.md" in line and "mine.md" in line
    assert ".env" not in line and "best kept out of Git: .env" in out


@pytest.mark.parametrize("script,args", CASES)
def test_the_scripts_own_files_raise_no_warning(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    (repo / ".env").unlink()
    if (ROOT / ".aget/patterns/session/commit_verification.py").is_file():
        (repo / ".gitignore").write_text((ROOT / ".gitignore").read_text())
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "all done")
    _run(repo, script, args)
    _, _, out = _run(repo, script, args)
    assert "only on this disk" not in out and "Nothing committed" not in out, out
    if "SESSION_NOTES" in _git(repo, "status", "--porcelain"):
        assert "Session notes, not committed: SESSION_NOTES/" in out and "No changes" not in out, out
    notes = repo / "SESSION_NOTES"
    notes.mkdir(exist_ok=True)
    (notes / "my own.md").write_text("a person's note\n")
    assert "SESSION_NOTES/" in _run(repo, script, args)[2]


@pytest.mark.parametrize("script,args", CASES)
def test_a_person_s_session_note_and_a_key_in_a_new_folder_are_named(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    (repo / "sessions").mkdir()
    (repo / "sessions" / "session_2026-12-24.md").write_text("first text\n")
    _git(repo, "add", "-f", ".")
    _git(repo, "rm", "-q", "-f", "--cached", ".env")
    _git(repo, "commit", "-q", "-m", "all done")
    (repo / "sessions" / "session_2026-12-24.md").write_text("an hour of notes\n")
    (repo / "SESSION_NOTES" / "2026-12-24").mkdir(parents=True)
    (repo / "SESSION_NOTES" / "2026-12-24" / "session_0930.md").write_text("written by hand\n")
    (repo / "client").mkdir()
    (repo / "client" / "server.pem").write_text("made-up key\n")
    _, _, out = _run(repo, script, args)
    line = next(l for l in out.splitlines() if "Session notes, not committed" in l)
    assert "sessions/session_2026-12-24.md" in line and "SESSION_NOTES/2026-12-24/session_0930.md" in line
    assert "client/server.pem" in next(l for l in out.splitlines() if "best kept out of Git" in l)
    assert "No changes" not in out and "No uncommitted changes" not in out, out


@pytest.mark.parametrize("script,args", CASES)
def test_in_a_subfolder_the_printed_name_works_with_git_add(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    agent = repo / "agent"
    agent.mkdir()
    (agent / "plan.md").write_text("one\n")
    _git(repo, "add", "agent/plan.md")
    _git(repo, "commit", "-q", "-m", "agent")
    (agent / "plan.md").write_text("two\n")
    _, _, out = _run(agent, script, args)
    line = next(l for l in out.splitlines() if "only on this disk: " in l and "plan.md" in l)
    name = next(n for n in line.split("only on this disk: ")[1].split(", ") if "plan.md" in n)
    _git(agent, "add", name)
    assert _git(repo, "diff", "--cached", "--name-only").split() == ["agent/plan.md"]


@pytest.mark.parametrize("where", ["https://name.invalid/x/y.git", "../nowhere.git"])
@pytest.mark.parametrize("script,args", SENDERS)
def test_a_push_that_did_not_arrive_is_not_called_pushed(tmp_path, monkeypatch, script, args, where):
    repo = _world(tmp_path, monkeypatch)
    _git(repo, "remote", "remove", "origin")
    _git(repo, "remote", "add", "origin", where)
    _git(repo, "add", "mine.md")
    r = subprocess.run([sys.executable, str(ROOT / script), *args], cwd=repo, capture_output=True, text=True, timeout=60)
    assert "Pushed" not in r.stdout and "only on this disk" in r.stdout
    assert "Push failed" in r.stdout or "Nothing pushed" in r.stdout


STATES = ["ordinary", "never sent", "no branch, never sent", "taken out again", "edited since", "no branch", "remote under another name", "no remote"]


@pytest.mark.parametrize("script,args,state", [(*c, s) for n, c in enumerate(SENDERS) for s in (STATES if n == 0 else STATES[:2])])
def test_a_key_file_is_answered_in_words(tmp_path, monkeypatch, script, args, state):
    """No command that rewrites commits: in some state of a repository each of them would lose something."""
    repo, remote = _world(tmp_path, monkeypatch), tmp_path / "remote.git"
    if "never sent" in state:
        _git(remote, "update-ref", "-d", "refs/heads/main")
        _git(repo, "update-ref", "-d", "refs/remotes/origin/main")
    if state == "remote under another name":
        _git(repo, "remote", "remove", "origin")
        _git(repo, "remote", "add", "github", str(remote))
    if state == "no remote":
        _git(repo, "remote", "remove", "origin")
    _git(repo, "add", "-f", ".env")
    _git(repo, "commit", "-q", "-m", "made by an older version")
    held = _git(repo, "rev-parse", "--short", "HEAD").strip()
    if state == "taken out again":
        _git(repo, "rm", "-q", "--cached", ".env")
        _git(repo, "commit", "-q", "-m", "take it out")
    if state == "edited since":
        (repo / ".env").write_text("KEY=a new one\n")
    if "no branch" in state:
        _git(repo, "checkout", "-q", "--detach")
    key = (repo / ".env").read_text()
    before = _git(repo, "rev-parse", "HEAD"), _git(remote, "for-each-ref")
    _, _, out = _run_any(repo, script, args)
    assert (_git(repo, "rev-parse", "HEAD"), _git(remote, "for-each-ref")) == before
    assert not [l for l in out.splitlines() if l.startswith("    git ")] and "update-ref" not in out and "reset" not in out, out
    assert "Pushed" not in out and "Nothing pushed" in out or "No remote configured" in out, out
    assert (repo / ".env").read_text() == key
    if "remote" not in state:
        assert held in out.split("Take .env out of the unsent commits ")[1].split(", keep")[0], out


@pytest.mark.parametrize("script,args", SENDERS)
def test_only_the_branch_that_was_looked_at_is_sent(tmp_path, monkeypatch, script, args):
    repo, remote = _world(tmp_path, monkeypatch), tmp_path / "remote.git"
    _git(repo, "config", "push.default", "matching")
    _git(repo, "checkout", "-q", "-b", "other")
    _git(repo, "push", "-q", "origin", "other")
    _git(repo, "add", "-f", ".env")
    _git(repo, "commit", "-q", "-m", "a key on another branch")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "add", "mine.md")
    _, sent, out = _run(repo, script, args)
    assert sent == {"mine.md"} and ".env" not in _git(remote, "log", "--all", "--name-only", "--format=").split(), out


def _run_any(repo, script, args):
    r = subprocess.run([sys.executable, str(ROOT / script), *args], cwd=repo, capture_output=True, text=True, timeout=60)
    return None, None, r.stdout + r.stderr


@pytest.mark.parametrize("script,args", SENDERS)
def test_a_template_for_keys_and_a_public_key_are_sent(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    for name in (".env.example", "id_rsa.pub", "environment.md"):
        (repo / name).write_text("no secret\n")
        _git(repo, "add", "-f", name)
    _, sent, out = _run(repo, script, args)
    assert sent == {".env.example", "id_rsa.pub", "environment.md"}, out


@pytest.mark.parametrize("script,args", SENDERS)
def test_a_removal_is_named_when_it_is_sent(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    _git(repo, "rm", "-q", "--cached", "draft.md")
    _, sent, out = _run(repo, script, args)
    assert sent == {"draft.md"} and "removal of: draft.md" in out and "Nothing new to send" not in out, out


@pytest.mark.parametrize("script,args", SENDERS)
def test_a_branch_without_a_place_on_the_remote(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    _git(repo, "checkout", "-q", "-b", "feature")
    _git(repo, "add", "mine.md")
    _, _, out = _run(repo, script, args)
    arrived = "feature" in _git(tmp_path / "remote.git", "for-each-ref")
    assert arrived == ("Pushed" in out)
    assert arrived or "Nothing pushed" in out, out


def test_the_copies_of_the_shared_block_are_equal():
    blocks = set()
    for script in sorted({c[0] for c in CASES}):
        text = (ROOT / script).read_text()
        start = text.index("# The same block stands in every session script")
        blocks.add(text[start:text.index("    return True if others or keys", start)])
    assert len(blocks) == 1


BARE = [c for c in SENDERS if c[0].endswith(("sign_off.py", "wind_down_safe.py")) or (ROOT / ".aget/patterns/session/wind_down_safe.py").is_file()]


@pytest.mark.parametrize("script,args", SENDERS)
def test_a_merged_branch_that_was_sent_before_is_still_listed(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    _git(repo, "checkout", "-q", "-b", "draft")
    (repo / "letter.md").write_text("dear\n")
    _git(repo, "add", "letter.md")
    _git(repo, "commit", "-q", "-m", "letter")
    _git(repo, "push", "-q", "origin", "draft")
    _git(repo, "checkout", "-q", "main")
    _git(repo, "merge", "-q", "draft")
    _, sent, out = _run(repo, script, args)
    assert sent == {"letter.md"} and "Sending: letter.md" in out, out


@pytest.mark.parametrize("script,args", SENDERS)
def test_a_key_file_that_is_on_that_remote_already_does_not_stop_the_push(tmp_path, monkeypatch, script, args):
    repo, remote = _world(tmp_path, monkeypatch), tmp_path / "remote.git"
    _git(repo, "checkout", "-q", "-b", "topic")
    _git(repo, "push", "-q", "-u", "origin", "topic")
    _git(tmp_path, "clone", "-q", str(remote), "other")
    (tmp_path / "other" / ".env.test").write_text("shared on purpose\n")
    _git(tmp_path / "other", "add", "-f", ".env.test")
    _git(tmp_path / "other", "commit", "-q", "-m", "a colleague's")
    _git(tmp_path / "other", "push", "-q", "origin", "main")
    _git(repo, "fetch", "-q")
    _git(repo, "merge", "-q", "origin/main")
    _, _, out = _run_any(repo, script, args)
    assert "Nothing pushed" not in out and "Sending: .env.test" in out, out
    assert "a colleague's" in _git(remote, "log", "--format=%s", "topic")


@pytest.mark.parametrize("script,args", BARE)
def test_through_a_fork_the_work_goes_to_the_fork(tmp_path, monkeypatch, script, args):
    repo, fork = _world(tmp_path, monkeypatch), tmp_path / "fork.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(fork))
    _git(repo, "remote", "add", "fork", str(fork))
    _git(repo, "config", "remote.pushDefault", "fork")
    _git(repo, "checkout", "-q", "-b", "topic", "--track", "origin/main")
    _git(repo, "push", "-q", "fork", "topic")
    _git(repo, "add", "mine.md")
    _, _, out = _run_any(repo, script, args)
    assert "mine.md" in _git(fork, "ls-tree", "--name-only", "topic").split() and "Sending: mine.md" in out, out
    assert "topic" not in _git(tmp_path / "remote.git", "for-each-ref")
    _git(repo, "checkout", "-q", "-b", "new(1)", "--track", "origin/main")
    (repo / "b.md").write_text("b\n")
    _git(repo, "add", "b.md")
    _, _, out = _run_any(repo, script, args)
    assert "new(1)" in _git(fork, "for-each-ref") or "git push -u fork 'new(1)'" in out, out


@pytest.mark.parametrize("script,args", SENDERS)
def test_odd_names_do_no_harm(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    _git(repo, "checkout", "-q", "-b", "fix(login)&it's>notes.txt")
    _git(repo, "push", "-q", "-u", "origin", "HEAD")
    (repo / "notes.txt").write_text("my notes\n")
    _git(repo, "add", "mine.md")
    _, _, out = _run_any(repo, script, args)
    assert "Pushed" in out and "Sending: mine.md" in out, out
    for name in ("-.env", ":prod.env", "app[1].env"):
        (repo / name).write_text("KEY=made-up\n")
        _git(repo, "add", "-f", "--", f":(top,literal){name}")
    _git(repo, "commit", "-q", "-m", "oops")
    _, _, out = _run_any(repo, script, args)
    assert "Nothing pushed" in out and _git(repo, "rev-parse", "--short", "HEAD").strip() in out, out
    assert (repo / "notes.txt").read_text() == "my notes\n"


@pytest.mark.parametrize("script,args", [c for c in CASES if c[1] != ["sign-off"]])
def test_a_second_run_in_the_same_minute_keeps_the_note(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    _run(repo, script, args)
    notes = [p for folder in ("SESSION_NOTES", "sessions") for p in (repo / folder).rglob("*.md")]
    for p in notes:
        p.write_text("what I found out today\n")
    _run(repo, script, args)
    assert all("what I found out today" in p.read_text() for p in notes)


@pytest.mark.parametrize("script,args", BARE)
def test_a_new_branch_is_not_published_when_git_pushes_matching_ones(tmp_path, monkeypatch, script, args):
    repo = _world(tmp_path, monkeypatch)
    _git(repo, "config", "push.default", "matching")
    _git(repo, "checkout", "-q", "-b", "private-notes")
    _git(repo, "add", "mine.md")
    _, _, out = _run_any(repo, script, args)
    assert "private-notes" not in _git(tmp_path / "remote.git", "for-each-ref"), out
    assert "has no place on origin yet" in out and "Pushed" not in out, out


def test_a_commit_may_take_longer_than_a_minute():
    # a commit hook may run a whole test suite; a stopped one must not be called a failed commit
    for script in sorted({c[0] for c in CASES}):
        text = (ROOT / script).read_text()
        if "def commit_staged(" in text:
            body = text.split("def commit_staged(")[1].split("\ndef ")[0]
            assert "subprocess.run(['git', 'commit'" in body and "timeout" not in body, script
