"""Wind down session - save work and create notes

Implements: L468 (Session Script Re-entrancy Guard)
"""

import re
import subprocess
import json
from pathlib import Path
from datetime import datetime

DESCRIPTION = "Save work with commit and session notes"
CATEGORY = "session"

# The same block stands in every session script, because each one also has to work when it is copied alone
KEY_FILE = re.compile(r'(^|/)([^/]*\.env(\.[^/]*)?|\.env[^/]*|[^/]*\.pem|credentials\.json|\.netrc|id_(rsa|dsa|ecdsa|ed25519))(/|$)', re.I)
# What the session scripts write themselves: no reason to warn anybody
OWN_FILES = ['**/.session_state.json', '**/.session_state.backup', '**/.session_config.json', '**/.aget/.wind_down*']
# Notes, written by the scripts or by the person: always named, but no warning
NOTE_FILE = re.compile(r'(^|/)(SESSION_NOTES/(.*/)?|sessions/)session_[^/]*\.md$', re.I)


def git(*args, cwd=None):
    """Exit code and output of one git call; a file name may hold any character"""
    try:
        r = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, errors='replace', timeout=60)
    except (OSError, subprocess.SubprocessError):
        return 1, ''
    return r.returncode, r.stdout


def staged_files(cwd=None):
    """Names of the staged files, or None when git cannot tell"""
    code, out = git('diff', '--cached', '--name-only', '--no-renames', '-z', cwd=cwd)
    return None if code else out.split('\0')[:-1]


def is_key_file(name):
    """A file that by its name holds a password or a private key"""
    return bool(KEY_FILE.search(name)) and not name.lower().endswith(('.example', '.sample', '.template'))


def short_list(names):
    """At most twenty names, and how many more there are"""
    return ', '.join(names[:20]) + (f" and {len(names) - 20} more" if len(names) > 20 else '')


def say_left_behind(cwd=None):
    """Name the person's changes that are in no commit. True when there are any, None when they are only session notes."""
    where = ['--', ':(top)', *[f':(top,exclude,glob){p}' for p in OWN_FILES]]
    code, out = git('status', '--porcelain', '-z', '--no-renames', *where, cwd=cwd)
    if code:
        print("⚠ Cannot read which files are not committed; run git status")
        return True
    # git names a new folder as one entry; look inside, so that a key file in it is named too
    new = git('ls-files', '-z', '--others', '--exclude-standard', '--full-name', *where, cwd=cwd)[1].split('\0')
    top = git('rev-parse', '--show-prefix', cwd=cwd)[1].strip() and ':/'
    keys, notes, others = [], [], []
    for name in [row[3:] for row in out.split('\0') if row]:
        inside = [f for f in new if f and f.startswith(name)] if name.endswith('/') else []
        inside = inside or [name]
        keys += [f for f in inside if is_key_file(f)]
        rest = [f for f in inside if not is_key_file(f)]
        if rest and all(NOTE_FILE.search(f) for f in rest):
            notes += rest
        elif rest:
            others.append(top + name)
    if others:
        print(f"⚠ Not committed, only on this disk: {short_list(others)}")
        print("  To commit: git add <file>, then run this again")
    if keys:
        print(f"⚠ Not committed, and best kept out of Git: {short_list(keys)}")
    if notes:
        print(f"  Session notes, not committed: {short_list(notes)}")
    return True if others or keys else None if notes else False


# L468: Session guard for re-entrancy protection
_guard = None

def _get_guard(agent_path=None):
    """Get or create SessionGuard instance."""
    global _guard
    if _guard is None:
        try:
            from src.aget.patterns.session.session_guard import SessionGuard
            _guard = SessionGuard('wind_down', agent_path or Path.cwd())
        except ImportError:
            pass
    return _guard


def apply(dry_run=False, force=False):
    """Apply the wind down pattern

    Args:
        dry_run: If True, show what would be done without doing it
        force: If True, bypass re-entrancy guard cooldown (L468)

    Returns:
        True on success, False on failure, None if blocked by guard
    """

    if dry_run:
        print("  Would perform:")
        print("    - Commit the files you staged, with timestamp")
        print("    - Create session notes")
        print("    - Update session state")
        return True

    # L468: Re-entrancy guard check
    guard = _get_guard()
    if guard:
        allowed, message = guard.should_proceed(force=force)
        if not allowed:
            print(f"⚠️ Wind down blocked: {message}")
            return None
        if message:  # Warning (automation detection)
            print(message)
        if not guard.acquire_lock():
            print("⚠️ Wind down already running (concurrent invocation blocked)")
            return None

    print("\n" + "=" * 60)
    print("WIND DOWN SESSION")
    print("=" * 60)

    try:
        cwd = Path.cwd()
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

        # Find the git repository root
        git_root_result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, cwd=cwd
        )

        if git_root_result.returncode != 0:
            print("✗ Not in a git repository")
            return False

        git_root = Path(git_root_result.stdout.strip())
        print(f"📁 Repository root: {git_root}")

        # Check for changes
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,
            cwd=git_root,
        )

        if result.returncode != 0:
            print("✗ Failed to check git status")
            return False

        if result.stdout.strip():
            print("📝 Found uncommitted changes")

        # Commit only what the person staged; never add a file for them
        staged = staged_files(git_root)
        if staged is None:
            print("✗ Cannot read what is staged; run git status")
            return False
        if staged:
            commit_msg = f"Session save: {timestamp}"
            commit_result = subprocess.run(
                ["git", "commit", "-m", commit_msg],
                capture_output=True,
                text=True,
                cwd=git_root,
            )

            if commit_result.returncode == 0:
                # Extract commit SHA
                sha_result = subprocess.run(
                    ["git", "rev-parse", "HEAD"],
                    capture_output=True,
                    text=True,
                    cwd=git_root,
                )
                sha = (
                    sha_result.stdout.strip()[:7]
                    if sha_result.returncode == 0
                    else "unknown"
                )
                print(f"✅ Committed {sha}: {', '.join(staged)}")
            else:
                print("✗ Failed to commit; run git commit to see why")
                return False
        left = say_left_behind()
        if not staged and left is not None:
            print("⚠️ Nothing committed: no files are staged" if left else "✅ No changes to commit")

        # Create session notes
        notes_dir = cwd / "sessions"
        notes_dir.mkdir(exist_ok=True)

        session_date = datetime.now().strftime("%Y-%m-%d")
        notes_file = notes_dir / f"session_{session_date}.md"

        # Get session number
        session_file = cwd / ".session_state.json"
        session_num = 1
        if session_file.exists():
            try:
                data = json.loads(session_file.read_text())
                session_num = data.get("session_number", 1)
            except Exception:
                pass

        # Append to notes
        with open(notes_file, "a") as f:
            f.write(f"\n## Session #{session_num} - {timestamp}\n")
            f.write("- Ended with wind down protocol\n")

            # Add git log of recent commits
            log_result = subprocess.run(
                ["git", "log", "--oneline", "-5"],
                capture_output=True,
                text=True,
                cwd=git_root,
            )
            if log_result.returncode == 0 and log_result.stdout.strip():
                f.write("\nRecent commits:\n")
                for line in log_result.stdout.strip().split("\n"):
                    f.write(f"  - {line}\n")

        print(f"📝 Created session notes: {notes_file.name}")

        # Update session state
        if session_file.exists():
            try:
                data = json.loads(session_file.read_text())
                data["last_wind_down"] = datetime.now().isoformat()
                session_file.write_text(json.dumps(data, indent=2))
            except Exception:
                pass

        print("\n⚠️ Session notes saved; not all your changes are committed" if left
              else "\n✅ Session saved successfully")
        if staged:
            print("   • Staged files committed")
        print("   • Notes created")
        print("   • State updated")
        print("=" * 60)

        # L468: Record successful invocation. With changes left over, the second run this script asks for must not be blocked
        if guard and not left:
            guard.record_invocation()

        return True

    finally:
        # L468: Always release lock on exit
        if guard:
            guard.release_lock()
