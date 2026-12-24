#!/usr/bin/env python3
"""
Wind Down Protocol Pattern - Save work and end session gracefully.
"""

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List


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


class WindDownProtocol:
    """Wind down protocol for ending agent sessions."""

    def __init__(self, project_path: Path = Path.cwd()):
        """Initialize wind down protocol."""
        self.project_path = Path(project_path)
        self.state_file = self.project_path / ".session_state.json"
        self.session_notes_dir = self.project_path / "SESSION_NOTES"

    # Color formatting methods
    def _green(self) -> str:
        """Return green color escape code."""
        return "\033[92m"

    def _yellow(self) -> str:
        """Return yellow color escape code."""
        return "\033[93m"

    def _red(self) -> str:
        """Return red color escape code."""
        return "\033[91m"

    def _dim(self) -> str:
        """Return dim color escape code."""
        return "\033[90m"

    def _reset(self) -> str:
        """Return reset color escape code."""
        return "\033[0m"

    def execute(self) -> Dict[str, Any]:
        """
        Execute wind down protocol.

        Returns:
            Status information about the session wrap-up
        """
        result = {
            'timestamp': datetime.now().isoformat(),
            'status': 'completed',
            'actions': []
        }

        print(f"{self._bold()}{self._blue()}## Wind Down - {datetime.now():%Y-%m-%d %H:%M}{self._reset()}")

        # Load session state with safe fallback
        state = self._load_state()

        # Ensure current_session exists
        if 'current_session' not in state:
            state['current_session'] = {'start_time': datetime.now().isoformat()}

        session_duration = self._get_session_duration(state)
        print(f"⏱️ Session duration: {session_duration}")

        # 1. Check for uncommitted changes
        git_status = self._check_git_status()
        if git_status['has_changes']:
            commit_result = self._commit_changes(git_status['changes'])
            result['actions'].append(commit_result)
            if commit_result['success']:
                print(f"{self._green()}✓ Committed: {', '.join(commit_result['files'])}{self._reset()}")
            left = say_left_behind(self.project_path)
            if not commit_result['success']:
                if commit_result.get('reason') == 'no files are staged' and not left:
                    if left is not None:
                        print(f"{self._green()}✓ No uncommitted changes{self._reset()}")
                else:
                    print(f"{self._yellow()}⚠ Nothing committed: {commit_result.get('reason')}{self._reset()}")
        else:
            print(f"{self._green()}✓ No uncommitted changes{self._reset()}")
            result['actions'].append({'action': 'git_commit', 'success': True, 'reason': 'no changes'})

        # 2. Create session notes
        notes_result = self._create_session_notes(state)
        result['actions'].append(notes_result)
        if notes_result['success']:
            print(f"{self._green()}✓ Session notes created{self._reset()}")
        else:
            print(f"{self._yellow()}⚠ Could not create notes{self._reset()}")

        # 3. Check Python 3.8 compatibility
        compat_result = self._check_compatibility()
        result['actions'].append(compat_result)
        if compat_result.get('success'):
            if compat_result.get('issues', 0) == 0:
                print(f"{self._green()}✓ Python 3.8 compatible{self._reset()}")
            else:
                print(f"{self._yellow()}⚠ {compat_result['issues']} compatibility issues found{self._reset()}")
        else:
            print(f"{self._dim()}○ Compatibility check skipped{self._reset()}")

        # 4. Run tests if available
        test_result = self._run_tests()
        result['actions'].append(test_result)
        if test_result['tests_found']:
            if test_result['success']:
                print(f"{self._green()}✓ Tests passed ({test_result['count']} files){self._reset()}")
            else:
                print(f"{self._yellow()}⚠ Some tests failed{self._reset()}")
        else:
            print("ℹ️ No tests found")

        # 4. Update session state safely
        state['last_wind_down'] = datetime.now().isoformat()

        # Ensure current_session exists before updating
        if 'current_session' not in state:
            state['current_session'] = {}

        state['current_session']['end_time'] = datetime.now().isoformat()
        state['current_session']['duration'] = session_duration

        # Save with error handling
        if not self._save_state(state):
            print(f"{self._yellow()}⚠ Could not save session state{self._reset()}")

        # Final message
        print(f"{self._green()}✅ Session preserved.{self._reset()}")

        result['session_number'] = state.get('session_count', 0)
        result['duration'] = session_duration
        return result

    def _load_state(self) -> Dict[str, Any]:
        """Load session state from disk."""
        if self.state_file.exists():
            try:
                return json.loads(self.state_file.read_text())
            except (json.JSONDecodeError, IOError):
                pass
        return {
            'session_count': 0,
            'current_session': {'start_time': datetime.now().isoformat()}
        }

    def _save_state(self, state: Dict[str, Any]) -> bool:
        """Save session state to disk.

        Returns:
            True if successful, False otherwise
        """
        try:
            self.state_file.write_text(json.dumps(state, indent=2, default=str))
            return True
        except (IOError, OSError) as e:
            # Log error for debugging but don't crash
            try:
                error_log = self.project_path / ".aget" / "errors.log"
                error_log.parent.mkdir(exist_ok=True)
                with open(error_log, 'a') as f:
                    f.write(f"{datetime.now()}: wind_down save_state error: {e}\n")
            except:
                pass
            return False

    def _get_session_duration(self, state: Dict[str, Any]) -> str:
        """Calculate session duration."""
        try:
            if 'current_session' in state and 'start_time' in state['current_session']:
                start = datetime.fromisoformat(state['current_session']['start_time'])
                duration = datetime.now() - start

                # Handle multi-day sessions
                if duration.days > 0:
                    return f"{duration.days}d {duration.seconds // 3600}h"

                hours = int(duration.seconds // 3600)
                minutes = int((duration.seconds % 3600) // 60)

                if hours > 0:
                    return f"{hours}h {minutes}m"
                elif minutes > 0:
                    return f"{minutes}m"
                else:
                    return "<1m"
        except (ValueError, TypeError):
            pass

        return "unknown"

    def _check_git_status(self) -> Dict[str, Any]:
        """Check for uncommitted changes."""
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
                change_list = changes.split('\n')
                return {
                    'has_changes': True,
                    'is_repo': True,
                    'changes': change_list,
                    'count': len(change_list)
                }

            return {'has_changes': False, 'is_repo': True}

        except (subprocess.TimeoutExpired, FileNotFoundError):
            return {'has_changes': False, 'is_repo': False}

    def _commit_changes(self, changes: List[str]) -> Dict[str, Any]:
        """Commit uncommitted changes."""
        try:
            # Commit only what the person staged; never add a file for them
            staged = subprocess.run(
                ['git', 'diff', '--cached', '--name-only', '--no-renames', '-z'],
                cwd=self.project_path,
                capture_output=True,
                text=True,
                errors='replace',
                timeout=30,
                check=True
            ).stdout.split('\0')[:-1]
            if not staged:
                return {
                    'action': 'git_commit',
                    'success': False,
                    'reason': 'no files are staged'
                }

            # Generate commit message
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
            message = f"session: Wind down at {timestamp}"

            # Commit
            result = subprocess.run(
                ['git', 'commit', '-m', message],
                cwd=self.project_path,
                capture_output=True,
                text=True,
                errors='replace',
                timeout=60
            )

            return {
                'action': 'git_commit',
                'success': result.returncode == 0,
                'reason': 'run git commit to see why',
                'message': message,
                'files': staged,
                'changes_count': len(staged)
            }

        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as e:
            return {
                'action': 'git_commit',
                'success': False,
                'reason': f"Git error: {e.__class__.__name__}"
            }

    def _create_session_notes(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Create session notes file."""
        try:
            # Create SESSION_NOTES directory if needed
            self.session_notes_dir.mkdir(exist_ok=True)

            # Create dated subdirectory
            date_dir = self.session_notes_dir / datetime.now().strftime("%Y-%m-%d")
            date_dir.mkdir(exist_ok=True)

            # Generate note filename
            session_num = state.get('session_count', 0)
            timestamp = datetime.now().strftime("%H%M")
            note_file = date_dir / f"session_{session_num:03d}_{timestamp}.md"

            # Create note content
            content = f"""# Session {session_num} Notes

**Date**: {datetime.now():%Y-%m-%d %H:%M}
**Duration**: {self._get_session_duration(state)}

## Activities
- Session completed

## Next Steps
- Continue from current state

---
*Auto-generated by wind down protocol*
"""

            with open(note_file, 'a') as f:  # a second run in the same minute must not replace a note
                f.write(content)

            return {
                'action': 'session_notes',
                'success': True,
                'file': str(note_file.relative_to(self.project_path))
            }

        except IOError as e:
            return {
                'action': 'session_notes',
                'success': False,
                'reason': str(e)
            }

    def _check_compatibility(self) -> Dict[str, Any]:
        """Check Python 3.8 compatibility if checker exists."""
        compat_script = self.project_path / "scripts" / "check_compatibility.py"

        if not compat_script.exists():
            return {
                'action': 'compatibility_check',
                'success': False,
                'reason': 'checker_not_found'
            }

        try:
            result = subprocess.run(
                ['python3', str(compat_script)],
                cwd=self.project_path,
                capture_output=True,
                text=True,
                timeout=5
            )

            # Count issues from output
            issues = 0
            if result.returncode != 0:
                # Look for issue count in output
                for line in result.stdout.splitlines():
                    if 'Found' in line and 'compatibility issues' in line:
                        # Extract number from "Found N Python 3.8 compatibility issues"
                        parts = line.split()
                        for i, part in enumerate(parts):
                            if part.isdigit():
                                issues = int(part)
                                break

            return {
                'action': 'compatibility_check',
                'success': True,
                'issues': issues,
                'compatible': result.returncode == 0
            }
        except (subprocess.TimeoutExpired, FileNotFoundError, Exception):
            return {
                'action': 'compatibility_check',
                'success': False,
                'reason': 'check_failed'
            }

    def _run_tests(self) -> Dict[str, Any]:
        """Run available tests."""
        # Look for test files
        test_patterns = ["test_*.py", "*_test.py"]
        test_files = []

        for pattern in test_patterns:
            test_files.extend(self.project_path.glob(pattern))

        tests_dir = self.project_path / "tests"
        if tests_dir.exists():
            test_files.extend(tests_dir.glob("*.py"))

        if not test_files:
            return {
                'action': 'run_tests',
                'tests_found': False
            }

        # Try to run pytest first, then unittest
        try:
            result = subprocess.run(
                ['python3', '-m', 'pytest', '-q'],
                cwd=self.project_path,
                capture_output=True,
                timeout=30
            )

            return {
                'action': 'run_tests',
                'tests_found': True,
                'success': result.returncode == 0,
                'count': len(test_files),
                'runner': 'pytest'
            }

        except (subprocess.TimeoutExpired, subprocess.CalledProcessError, FileNotFoundError):
            # Pytest not available, try unittest
            try:
                result = subprocess.run(
                    ['python3', '-m', 'unittest', 'discover', '-q'],
                    cwd=self.project_path,
                    capture_output=True,
                    timeout=30
                )

                return {
                    'action': 'run_tests',
                    'tests_found': True,
                    'success': result.returncode == 0,
                    'count': len(test_files),
                    'runner': 'unittest'
                }

            except:
                return {
                    'action': 'run_tests',
                    'tests_found': True,
                    'success': False,
                    'reason': 'No test runner available'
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
    Apply wind down pattern to project.

    This is called by `aget apply session/wind_down`.
    """
    protocol = WindDownProtocol(project_path)
    return protocol.execute()


if __name__ == "__main__":
    # Execute wind down protocol
    apply_pattern()