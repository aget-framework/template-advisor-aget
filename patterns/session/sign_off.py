#!/usr/bin/env python3
"""
Sign Off Protocol Pattern - Quick save and exit without prompts.
"""

import json
import re
import shlex
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, Any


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


def unsent_files(*commits, cwd=None):
    """What a push would send: names of new or changed files, names of removed files. None when git cannot tell."""
    found = []
    for kind in ('d', 'D'):
        code, out = git('log', '-z', '-c', '--name-only', '--no-renames', f'--diff-filter={kind}', '--format=', *commits, cwd=cwd)
        if code:
            return None
        found.append(sorted(set(out.split('\0')) - {''}))
    return found[0], [n for n in found[1] if n not in found[0]]


def push_goal(cwd=None):
    """Where a bare git push goes: this branch, the remote, and the local copy of the branch there ('' when there is none yet)"""
    here = git('branch', '--show-current', cwd=cwd)[1].strip()
    if not here:
        return '', 'origin', ''
    remote = git('for-each-ref', '--format=%(push:remotename)', f'refs/heads/{here}', cwd=cwd)[1].strip() or 'origin'
    code, there = git('rev-parse', '--symbolic-full-name', '@{push}', cwd=cwd)
    if code or not there.strip():
        # in a project worked on through a fork, git cannot name the place, but a push keeps the branch name
        fork = remote != (git('config', f'branch.{here}.remote', cwd=cwd)[1].strip() or 'origin')
        there = f'refs/remotes/{remote}/{here}'
        if not fork or git('rev-parse', '-q', '--verify', there, cwd=cwd)[0]:
            there = ''
    return here, remote, there.strip()


def look_at_push(remote, there, cwd=None):
    """The commits this remote does not have; the key files in them; and what the push adds to the branch it goes to,
    which can be more: a merged branch is often on the remote already. The last two are None when git cannot tell."""
    commits = ['HEAD', '--not', f'--remotes={remote}']
    fresh = unsent_files(*commits, cwd=cwd)
    added = unsent_files(f'{there}..HEAD', cwd=cwd) if there else fresh
    if fresh is None or added is None:
        return commits, None, None
    return commits, [f for f in fresh[0] if is_key_file(f)], added


def say_sending(files, removed):
    """A person sees which files leave this computer"""
    if files:
        print(f"  Sending: {short_list(files)}")
    if removed:
        print(f"  Sending the removal of: {short_list(removed)}")


def way_out(keys, commits, cwd=None):
    """Why nothing was sent. Words only: a command that rewrites commits would be wrong in some state of a repository."""
    held = short_list(git('log', '--format=%h', *commits, '--', *[f':(top,literal){k}' for k in keys], cwd=cwd)[1].split())
    return (f"a commit to be sent holds {short_list(keys)}\n"
            f"  It is in: {held or 'one of the unsent commits'}. Nothing was sent; your files and commits are all on this disk.\n"
            "  Do not push. A new commit that removes the file is not enough: the older commit is sent as well.\n"
            "  You can give your coding agent this sentence:\n"
            f"  Take {short_list(keys)} out of the unsent commits {held}, keep the file on my disk, and change no commit that a remote already has.\n"
            "  Only if it holds nothing secret: git push sends it.")


def push_command(cwd=None):
    """A bare git push, but only of this branch: with push.default=matching it would send others that nobody looked at"""
    matching = git('config', 'push.default', cwd=cwd)[1].strip() == 'matching'
    return ['git', *(['-c', 'push.default=current'] if matching else []), 'push']


class SignOffProtocol:
    """Sign off protocol for quick session exit."""

    def __init__(self, project_path: Path = Path.cwd()):
        """Initialize sign off protocol."""
        self.project_path = Path(project_path)
        self.state_file = self.project_path / ".session_state.json"

    def execute(self) -> Dict[str, Any]:
        """
        Execute sign off protocol - quick save and exit.

        Returns:
            Status information about the quick save
        """
        result = {
            'timestamp': datetime.now().isoformat(),
            'status': 'signed_off',
            'actions': []
        }

        print(f"{self._bold()}{self._blue()}## Sign Off - {datetime.now():%Y-%m-%d %H:%M}{self._reset()}")

        # Quick commit if there are changes
        git_status = self._check_git_status()
        if git_status['has_changes']:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

            try:
                # Commit only what the person staged; never add a file for them
                staged = staged_files(self.project_path)
                message = f"checkpoint: Quick save at {timestamp} ({len(staged or [])} files)"

                saved = bool(staged) and subprocess.run(
                    ['git', 'commit', '-m', message],
                    cwd=self.project_path,
                    capture_output=True,
                    timeout=60
                ).returncode == 0

                if saved:
                    print(f"{self._green()}✓ Committed: {', '.join(staged)}{self._reset()}")
                elif staged:
                    print(f"{self._yellow()}⚠ Commit failed; run git commit to see why{self._reset()}")
                left = say_left_behind(self.project_path)
                if staged is None:
                    print(f"{self._yellow()}⚠ Nothing committed: cannot read what is staged; run git status{self._reset()}")
                elif not staged and left is not None:
                    print(f"{self._yellow()}⚠ Nothing committed: no files are staged{self._reset()}" if left
                          else f"{self._green()}✓ No changes to save{self._reset()}")
                result['actions'].append({
                    'action': 'quick_commit',
                    'success': saved,
                    'changes': len(staged or [])
                })

            except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as e:
                print(f"{self._yellow()}⚠ Could not save changes: {e.__class__.__name__}{self._reset()}")
                say_left_behind(self.project_path)
                result['actions'].append({
                    'action': 'quick_commit',
                    'success': False,
                    'error': e.__class__.__name__
                })
        else:
            print(f"{self._green()}✓ No changes to save{self._reset()}")
            result['actions'].append({
                'action': 'quick_commit',
                'skipped': True,
                'reason': 'no_changes'
            })

        # Try to push if origin exists
        push_result = self._try_push()
        if push_result['attempted']:
            result['actions'].append(push_result)
            if push_result['success']:
                print(f"{self._green()}✓ Pushed to remote{self._reset()}")
            else:
                reason = push_result.get('reason') or 'the push failed (may be offline); your commits are only on this disk'
                print(f"{self._yellow()}⚠ Nothing pushed: {reason}{self._reset()}")
        elif push_result.get('reason') == 'no_remote':
            print(f"ℹ️ No remote configured (local only)")
        elif push_result.get('reason') == 'nothing_to_push':
            print("✓ Nothing new to send")
        else:
            print(f"{self._yellow()}⚠ Nothing pushed: {push_result.get('reason')}{self._reset()}")

        # Quick state update with error handling
        state = self._load_state()
        state['last_sign_off'] = datetime.now().isoformat()

        # Track quick saves for metrics
        if 'quick_saves' not in state:
            state['quick_saves'] = 0
        state['quick_saves'] += 1

        if not self._save_state(state):
            print(f"{self._yellow()}⚠ Could not save state (continuing anyway){self._reset()}")

        # Final message - always brief
        print(f"{self._green()}✅ Signed off.{self._reset()}")

        return result

    def _load_state(self) -> Dict[str, Any]:
        """Load session state from disk with recovery."""
        if self.state_file.exists():
            try:
                content = self.state_file.read_text()
                if content.strip():
                    return json.loads(content)
            except (json.JSONDecodeError, IOError) as e:
                # Try backup recovery
                backup_file = self.state_file.with_suffix('.backup')
                if backup_file.exists():
                    try:
                        return json.loads(backup_file.read_text())
                    except:
                        pass
        return {}

    def _save_state(self, state: Dict[str, Any]) -> bool:
        """Save session state to disk with backup.

        Returns:
            True if successful, False otherwise
        """
        try:
            # Create backup if state exists
            if self.state_file.exists():
                try:
                    backup_file = self.state_file.with_suffix('.backup')
                    backup_file.write_text(self.state_file.read_text())
                except:
                    pass

            # Save new state
            self.state_file.write_text(json.dumps(state, indent=2, default=str))
            return True
        except (IOError, OSError):
            return False

    def _check_git_status(self) -> Dict[str, Any]:
        """Quick check for uncommitted changes."""
        try:
            result = subprocess.run(
                ['git', 'status', '--porcelain'],
                cwd=self.project_path,
                capture_output=True,
                text=True,
                errors='replace',
                timeout=30
            )

            if result.returncode != 0:
                return {'has_changes': False, 'is_repo': False}

            changes = result.stdout.strip()
            if changes:
                return {
                    'has_changes': True,
                    'is_repo': True,
                    'count': len(changes.split('\n'))
                }

            return {'has_changes': False, 'is_repo': True}

        except:
            return {'has_changes': False, 'is_repo': False}

    def _try_push(self) -> Dict[str, Any]:
        """Try to push to remote if available."""
        try:
            # Check if remote exists
            branch, remote, there = push_goal(self.project_path)
            result = subprocess.run(
                ['git', 'remote', 'get-url', remote],
                cwd=self.project_path,
                capture_output=True,
                timeout=1
            )

            if result.returncode != 0:
                return {
                    'action': 'push',
                    'attempted': False,
                    'reason': 'no_remote'
                }

            # A person sees which files leave this computer; a key file never leaves by itself
            if git('rev-parse', '-q', '--verify', 'HEAD', cwd=self.project_path)[0]:
                return {'action': 'push', 'attempted': False, 'reason': 'nothing_to_push'}  # no commit yet
            commits, key_files, unsent = look_at_push(remote, there, self.project_path)
            waiting = git('rev-list', '--count', *([f'{there}..HEAD'] if there else commits), cwd=self.project_path)[1].strip()
            if waiting == '0':
                return {
                    'action': 'push',
                    'attempted': False,
                    'reason': 'nothing_to_push'
                }
            if unsent is None or key_files:
                return {
                    'action': 'push',
                    'attempted': True,
                    'success': False,
                    'reason': way_out(key_files, commits, self.project_path) if key_files else 'cannot read what would be sent'
                }
            if not there:
                return {
                    'action': 'push',
                    'attempted': False,
                    'reason': (f"{waiting} commits are only on this disk, because the branch {branch} has no place on {remote} yet. "
                               f"To send them: git push -u {shlex.quote(remote)} {shlex.quote(branch)}") if branch else 'no branch is checked out'
                }
            say_sending(*unsent)

            # Try to push
            result = subprocess.run(
                push_command(self.project_path),
                cwd=self.project_path,
                capture_output=True,
                timeout=60
            )

            return {
                'action': 'push',
                'attempted': True,
                'success': result.returncode == 0
            }

        except subprocess.TimeoutExpired:
            return {
                'action': 'push',
                'attempted': True,
                'success': False,
                'reason': 'the push did not finish in 60 seconds. To see whether it arrived: git fetch, then git status -sb'
            }
        except:
            return {
                'action': 'push',
                'attempted': False,
                'reason': 'error'
            }

    # ANSI color helpers
    def _blue(self) -> str:
        return '\033[94m'

    def _green(self) -> str:
        return '\033[92m'

    def _yellow(self) -> str:
        return '\033[93m'

    def _bold(self) -> str:
        return '\033[1m'

    def _reset(self) -> str:
        return '\033[0m'


def apply_pattern(project_path: Path = Path.cwd()) -> Dict[str, Any]:
    """
    Apply sign off pattern to project.

    This is called by `aget apply session/sign_off`.
    """
    protocol = SignOffProtocol(project_path)
    return protocol.execute()


if __name__ == "__main__":
    # Execute sign off protocol
    apply_pattern()