# Step 2 — Docs: `/epic_run` descriptions and permission inventory

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> Step 1 has already rewritten `.claude/skills/epic_run/SKILL.md`. Update the four docs listed here so they match it.
> Run the checks, format, and make one commit. Don't touch any other file.

## Precondition

Step 1 is committed: `.claude/skills/epic_run/SKILL.md` no longer lists `"Bash(git rebase *)"`. If it still does, write one line to `pr_info/.blocked.txt` ("step 1 not applied") and stop.

## WHERE

- `docs/processes-prompts/claude_cheat_sheet.md` (line ~41, `/epic_run` row)
- `docs/processes-prompts/development-process.md` (line ~90, `/epic_run` sentence)
- `docs/repository-setup/claude-code.md` (line ~84, `/epic_run` row)
- `docs/repository-setup/claude-permissions/tool-inventory.md` (line ~18 Git row, line ~134 Bash row)

## WHAT — exact edits

No functions. These are text replacements.

1. `claude_cheat_sheet.md`, `/epic_run` row:
   - old: `Work through an epic's sub-issues in strict order: early analysis, human steps, …`
   - new: `Work through an epic's sub-issues in epic order: early analysis, human steps, …` (rest of the cell unchanged).
2. `development-process.md`, line 90:
   - old: `` `/epic_run <epic>` runs an epic's sub-issues in one session, in sub-issue order, and stops … ``
   - new: `` `/epic_run <epic>` runs an epic's sub-issues in one session, in epic order and gated by native blockers, and stops … `` (rest unchanged).
3. `claude-code.md`, `/epic_run` row:
   - old: `Work through an epic's sub-issues in one session: analysis, human steps, Jenkins watching; you review and merge`
   - new: `Work through an epic's sub-issues in one session: analysis, human steps, Jenkins watching; you review and merge, unless you allow merges for the run`
4. `tool-inventory.md`:
   - Line 18 (Git row): the Write cell `git_branch, git_branch_delete` with `A` = `–` splits like the `git_commit` / `git_push_force` rows below it:
     ```
     | Git | git (…unchanged…), get_base_branch, check_branch_status | L | ✓ | git_branch | S | ✓ |
     | | | | | git_branch_delete | – | ✓ |
     ```
   - Line 134 (`git rebase/add/…` row), "Pre-approved by" cell:
     - old: `` `rebase` skill; `epic_run` skill (`git rebase` only) ``
     - new: `` `rebase` skill ``

## HOW

Docs aren't deployed by `mcp-coder init`, so the deploy-neutral tests don't apply. Keep each table row on one line.

## ALGORITHM

None (text edits).

## DATA

None.

## Checks (all must pass)

- `search_files(pattern="strict order|sub-issue order|git rebase. only", glob="docs/**/*.md")` → no hits.
- The fast unit test run from `.claude/CLAUDE.md` (includes the docs tests), `run_pylint_check`, `run_mypy_check`.
- `run_format_code`, then one commit, e.g. `docs: update /epic_run descriptions and permission inventory`.
