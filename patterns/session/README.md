# Session Management Patterns

Patterns for managing development sessions across CLI agent conversations.

## Available Patterns

### wake_up
**Trigger**: "wake up"
**Purpose**: Initialize a new development session
**Actions**:
- Display working directory and git status
- Show recent session history
- List available patterns
- Report test status
- Check documentation grade

### wind_down
**Trigger**: "wind down"
**Purpose**: Gracefully end a development session
**Actions**:
- Commit the files you staged with `git add`; all other files stay as they are
- Create session notes with summary
- Run test suite
- Update session metrics
- Archive old session notes (>30 days)

### sign_off
**Trigger**: "sign off"
**Purpose**: Commit the staged files and push them
**Actions**:
- Commit the files you staged with `git add`; without any, nothing is committed
- Push to remote repository, including earlier commits that were not pushed yet
- Update session state
- No tests or extensive checks

## Usage Examples

```bash
# Start your day
You: wake up
Agent: [Shows project status, recent changes, ready for work]

# Take a break
You: wind down
Agent: [Commits the files you staged, names the rest, saves notes, runs tests]

# End of day
You: sign off
Agent: [Commits the files you staged, names the rest, pushes]
```

**Stage first.** Both protocols commit only the files you staged with `git add`; everything else stays on this computer only. It is in no commit, on no remote and on no second machine. The output names those files.

## When to Use Each Protocol

### Wind Down vs Sign Off Decision Guide

#### Use `wind down` ONLY when:
- **Taking a short break** (lunch, meeting, will continue soon)
- **Experimental/risky changes** (not ready for team visibility)
- **Incomplete work** (tests failing, feature half-done)
- **Feature branch work** (working privately, not ready to share)
- **No internet connection** (the staged files are committed; nothing leaves this computer)

#### Use `wind down` THEN `sign off` when:
- **End of work day** (done for today, work is stable)
- **Completed milestone** (feature done, tests passing)
- **Before extended break** (weekend, vacation, holidays)
- **Switching machines** (first `git add` every file you need there)
- **Important checkpoint** (just fixed difficult bug: `git add` the fix first)

#### Use `sign off` ONLY when:
- **Tiny changes** (typo fix, one-line change)
- **Already committed manually** (just need to push)
- **Emergency departure** (need to leave immediately; only staged files are sent)

### Common Scenarios

| Scenario | Command(s) | Why |
|----------|-----------|-----|
| "Going to lunch" | `wind down` | Will continue after; staged files are committed, the rest stays on this disk |
| "Done for the day" | `git add` your files → `wind down` → `sign off` | Sends the staged files; the rest stays on this computer only |
| "Fixed a typo" | `sign off` | Quick push, no need for full process |
| "Risky refactor attempt" | `wind down` | Keep experimental work local |
| "Power outage warning!" | `git add` your files → `sign off` | Sends only what is staged |
| "Weekend starting" | `git add` your files → `wind down` → `sign off` | Only what is staged reaches the remote |
| "Switching to laptop" | `git add` your files → `wind down` → `sign off` | The laptop gets only what was staged and sent |

### Key Differences

| Aspect | wind down | sign off |
|--------|-----------|----------|
| **Commits** | Staged files only | Staged files only |
| **Tests** | Runs full test suite | No tests |
| **Session notes** | Creates detailed notes | Minimal notes |
| **Push to remote** | No | Yes |
| **Time taken** | ~30 seconds | ~5 seconds |
| **Use case** | Checkpoint the staged files | Send the staged files |

## State Management

Session state is persisted in `.session_state.json`:
```json
{
  "session_count": 42,
  "total_commits": 156,
  "last_session_time": "2025-09-21T10:30:00",
  "last_session_end": "2025-09-21T18:45:00",
  "project_created": "2025-09-01T08:00:00"
}
```

## Session Notes

Session notes are organized by date:
```
SESSION_NOTES/
├── 2025-09-21/
│   ├── session_1030.md
│   └── session_1845.md
└── archive/
    └── 2025-08-15/
```

## Customization

Edit `scripts/aget_session_protocol.py` to:
- Add custom status checks
- Modify commit message format
- Change session note template
- Add project-specific commands

## Integration Points

- **Git**: Commits the staged files; sign off also pushes them
- **Testing**: Runs test suite on wind-down
- **Documentation**: Checks documentation quality
- **Metrics**: Tracks session duration and productivity