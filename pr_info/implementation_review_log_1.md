# review-implementation review log 1

## Round 1 — 2026-12-21

**Findings**:

I found one problem: a count in the permissions doc is wrong. The rest of the branch removes the old watcher cleanly and matches what issue #1878 asks for. tach, lint-imports, vulture and ruff pass, and the 653 unit tests for the changed modules pass. I didn't run mypy or the full unit suite. The only remaining mentions of the old modules are in the snapshot docs the issue says to keep.

The count is off because `.claude/settings.local.json` on `main` already has a seventh Bash entry, `Bash(mcp-coder watch --follow:*)`, which the doc never counted. Once you remove the two old launcher entries, five are left, not four.

docs/repository-setup/claude-permissions/tool-inventory.md:132 — low — The doc now says "4 entries in `settings.local.json`, plus `Bash(mcp-coder watch:*)` once the user adds it". After the two `jenkins_watch*` entries are removed, the file still has 5 Bash entries, because `Bash(mcp-coder watch --follow:*)` is already there, so both the count and the "once the user adds it" wording are wrong.

**Decisions**:

tasks

- In docs/repository-setup/claude-permissions/tool-inventory.md:132, correct the Bash entry count for `.claude/settings.local.json`: once the two `jenkins_watch*` entries are removed, 5 entries remain, because `Bash(mcp-coder watch --follow:*)` is already present on main. Replace the 'plus `Bash(mcp-coder watch:*)` once the user adds it' wording so it names the existing `Bash(mcp-coder watch --follow:*)` entry. Make the count and the entry list match the actual file.

**Changes**:

applied
applied

## Round 2 — 2026-12-21

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
