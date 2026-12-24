# Upgrading Guide for CLI Agent Template

This guide explains how to update repositories that use the CLI Agent Template after the template itself has been enhanced. It covers the scripts that the template's installer copies, and the renaming of scripts in 2025.

**To bring a whole agent to a new release**, follow the framework's guide instead: [docs/UPGRADING.md](https://github.com/aget-framework/aget/blob/main/docs/UPGRADING.md).

## Migrating to AGET Architecture

The CLI Agent Template has transitioned to the AGET (Agent Template) naming convention for clearer architecture.

### What Changed
- All protocol scripts now use `aget_` prefix
- `session_protocol.py` → `aget_session_protocol.py`
- `housekeeping_protocol.py` → `health_check.py`

### Migration Steps

1. **Update script references in your AGENTS.md or CLAUDE.md**:
   replace `python3 scripts/session_protocol.py wake` by `python3 scripts/aget_session_protocol.py wake`. Both names work once phase 2 below is done.

2. **Update Makefile targets** (if customized):
   ```makefile
   # Old
   WAKE_CMD := python3 scripts/session_protocol.py wake

   # New
   WAKE_CMD := python3 scripts/aget_session_protocol.py wake
   ```

3. **Create compatibility symlinks** (optional for transition period):
   ```bash
   cd scripts
   ln -s aget_session_protocol.py session_protocol.py
   ln -s health_check.py housekeeping_protocol.py
   ```

### Benefits of AGET Architecture
- Clearer separation between template and user files
- Prevents naming conflicts with user scripts
- Easier updates without breaking user customizations
- Consistent naming convention across all template files

## The Challenge

Once you've used this as a template, your repository has its own copy of the files. Updates to the template don't automatically flow to your project. However, CLI agents can intelligently merge updates rather than blindly overwriting your customizations.

## Five-Phased Update Approach

This approach allows CLI agents to cautiously update your repository while preserving your customizations.

The commands expect the current release of your template in `~/github/aget-cli-agent-template`:

```bash
git clone https://github.com/aget-framework/template-advisor-aget ~/github/aget-cli-agent-template
```

If Git says that the folder exists already, it may hold an older release: rename that folder, then run the line again.

### Phase 1: Assess Changes (Non-destructive)

First, understand what has changed between your version and the latest template:

Compare the scripts, look for new ones, and see the template's version. "No such file" means that your project does not have that script yet:

```bash
diff scripts/session_protocol.py ~/github/aget-cli-agent-template/scripts/aget_session_protocol.py
diff scripts/health_check.py ~/github/aget-cli-agent-template/scripts/health_check.py
ls ~/github/aget-cli-agent-template/scripts/ | grep -v "$(ls scripts/)"
git -C ~/github/aget-cli-agent-template log --oneline -5
```

### Phase 2: Update Core Scripts Only

Up to v3.40.1, several session scripts commit every file in the folder, and at sign off they send them. Which of them a project has, and under which name, depends on how it was set up. In the top folder of your project, the one that holds `scripts/`, this line finds them by their content:

```bash
find -L . -name '*.py' -not -path '*/tests/*' -exec grep -lE 'add[^a-z]+-A' {} +
```

The next block replaces every script it named, and the health check, with this release's copy. Your own version stays beside it as `<name>.before-v3.40.2`. A script is left alone when a `.before-v3.40.2` or `.new-v3.40.2` file already stands beside it; you can delete a `.new-v3.40.2` file that an interrupted run left:

```bash
T=~/github/aget-cli-agent-template
{ printf '%s\n' scripts/session_protocol.py scripts/aget_session_protocol.py scripts/health_check.py; find -L . -name '*.py' -not -path '*/tests/*' -exec grep -lE 'add[^a-z]+-A' {} +; } | while IFS= read -r f; do
  if [ -f "$T/$f" ] && [ ! -L "$f" ] && [ ! -e "$f.before-v3.40.2" ] && [ ! -L "$f.before-v3.40.2" ] && [ ! -e "$f.new-v3.40.2" ] && [ ! -L "$f.new-v3.40.2" ] && ! grep -qE 'add[^a-z]+-A' "$T/$f"; then
    command cp "$T/$f" "$f.new-v3.40.2" || continue
    if [ -f "$f" ]; then command mv "$f" "$f.before-v3.40.2" || continue; fi
    command mv "$f.new-v3.40.2" "$f" && echo "new: $f"
  fi
done
python3 scripts/session_protocol.py status
```

The block names each file it puts in place. If it names none and no such file stands there, the folder in its first line is missing or holds an older release: fetch it as shown above phase 1.

Now run the first line again. It should print nothing. A script it still names is one you wrote or renamed, keep in a submodule or in another copy of the template, or a link to a file elsewhere (replace that file): do not run it for a sign off before you have looked at it.

If you had changed a script, copy your changes over from its `.before-v3.40.2` file, then delete that file. If your project has a `.aget/` folder, also run `python3 scripts/health_check.py`.

### Phase 3: Merge AGENTS.md Changes (Manual)

Your AGENTS.md (or CLAUDE.md) likely contains project-specific content. Don't overwrite it; instead, selectively merge updates. Put the protocol sections of the template into one file and read it:

```bash
grep -A 20 "Session Management Protocols" ~/github/aget-cli-agent-template/AGENTS.md > /tmp/new_protocols.txt
grep -A 20 "Housekeeping Protocols" ~/github/aget-cli-agent-template/AGENTS.md >> /tmp/new_protocols.txt
cat /tmp/new_protocols.txt
```

Then merge by hand into your AGENTS.md, updating only:
- Trigger phrases (e.g., "hey" instead of "wake up")
- Command syntax
- Protocol descriptions

Keep your project-specific sections intact.

### Phase 4: Add New Features (Optional)

Check for new features and add only what you need:

```bash
ls ~/github/aget-cli-agent-template/scripts/
ls ~/github/aget-cli-agent-template/patterns/
```

For example, if you need pattern validation:

```bash
cp ~/github/aget-cli-agent-template/scripts/validate_patterns.py scripts/
```

### Phase 5: Validate & Document

Run your project's own tests (and `python3 scripts/health_check.py` if it has a `.aget/` folder), and write down which template version you are aligned with:

```bash
python3 scripts/session_protocol.py wake
echo "Template version: $(cd ~/github/aget-cli-agent-template && git rev-parse --short HEAD)" > .template_version
echo "Updated: $(date)" >> .template_version
git status --short
```

Look at the list first: keys and private files stay out of Git. Add only the files this update changed, by name (phase 2 printed them after `new:`). For example:

```bash
git add scripts/session_protocol.py scripts/aget_session_protocol.py scripts/health_check.py .template_version
git commit -m "chore: Update CLI agent patterns from template"
```

## Common Update Scenarios

### Updating Trigger Phrases Only

If you just need to update trigger phrases (e.g., recent change from "wake up" to "hey"):

1. Edit your AGENTS.md or CLAUDE.md
2. Update the trigger phrase descriptions
3. The scripts themselves usually read from environment or use multiple phrases

### Adding a New Protocol

To add a new protocol from the template:

1. Copy the specific protocol script from `~/github/aget-cli-agent-template/scripts/`
2. Add its documentation section to your AGENTS.md
3. Test it works in your environment

### Fixing Bugs in Protocol Scripts

If there's a bug fix in the template's protocol scripts:

1. Check the diff to understand the fix
2. Either apply the fix manually or copy the entire script
3. Test thoroughly as the fix might have dependencies

## Future-Proofing Your Repository

To make future updates easier:

1. **Minimize modifications to core scripts** - Instead of modifying `session_protocol.py`, create wrapper scripts
2. **Use configuration files** - Put project-specific settings in separate config files
3. **Document your customizations** - Keep a CUSTOMIZATIONS.md noting what you've changed
4. **Track template version** - Maintain a `.template_version` file

## Alternative Approaches

### Git Remote Approach

Add the template as a remote and cherry-pick updates:

```bash
git remote add template https://github.com/aget-framework/template-advisor-aget.git
git fetch template
git log template/main --oneline
```

Then apply the updates you want, one at a time: `git cherry-pick COMMIT`.

### Submodule Approach

Use the template as a git submodule (more complex but cleaner updates):

```bash
git submodule add https://github.com/aget-framework/template-advisor-aget.git .cli-agent
mv -n scripts/session_protocol.py scripts/session_protocol.py.before-v3.40.2
ln -s ../.cli-agent/scripts/aget_session_protocol.py scripts/session_protocol.py
```

## When NOT to Update

Don't update if:
- Your current setup is working well
- The update doesn't offer features you need
- You've heavily customized the scripts
- You're in the middle of critical work

## Getting Help

If an update breaks something:
1. Restore from your backups (`.bak` files)
2. Check the template's CHANGELOG.md for breaking changes
3. Run `python3 scripts/health_check.py` for diagnostics
4. Open an issue on the template repository

Remember: The goal is to get improvements while preserving your customizations. When in doubt, make backups and test thoroughly.