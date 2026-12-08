# Step 2 — Docs: `/epic_run` descriptions and permission inventory

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> Step 1 has already rewritten `.claude/skills/epic_run/SKILL.md`. Update the five docs listed here so they match it.
> Run the checks, format, and make one commit. Don't touch any other file.

## Precondition

Step 1 is committed: `.claude/skills/epic_run/SKILL.md` no longer lists `"Bash(git rebase *)"`. If it still does, write one line to `pr_info/.blocked.txt` ("step 1 not applied") and stop.

## WHERE

- `docs/processes-prompts/claude_cheat_sheet.md` (line ~41, `/epic_run` row)
- `docs/processes-prompts/development-process.md` (line ~90, `/epic_run` sentence; line ~104, PR merge row)
- `docs/processes-prompts/processes/10-pr-merge.md` (line ~15, Actor)
- `docs/repository-setup/claude-code.md` (line ~84, `/epic_run` row)
- `docs/repository-setup/claude-permissions/tool-inventory.md` (line ~18 Git row, line ~34 guards row, line ~134 Bash row)

## WHAT — exact edits

No functions. These are text replacements.

1. `claude_cheat_sheet.md`, `/epic_run` row:
   - old: ``in strict order: early analysis, human steps, Jenkins watching, follow-up after each merge; merges through [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr); stops for reviews, refused merges and failures``
   - new: ``in epic order, gated by native blockers: early analysis, human steps, Jenkins watching, follow-up after each merge; merges through [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr) only when you allow it for the run; stops for reviews, merges, refused merges and failures``
2. `development-process.md`, line 90:
   - old: ``in one session, in sub-issue order, merges through [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr), and stops for plan and code review approval, refused merges and failures``
   - new: ``in one session, in epic order and gated by native blockers, merges through [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr) when you allow it for the run, and stops for plan and code review approval, merges, refused merges and failures``
3. `development-process.md`, line 104 (PR merge row):
   - old: ``or by `/epic_run` through [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr) |``
   - new: ``or by `/epic_run` through [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr) when you allow it for the run |``
4. `10-pr-merge.md`, line 15:
   - old: `` `/epic_run` merges through [`gh-tool merge-pr`](../../cli-reference.md#gh-tool-merge-pr), independent of `auto_merge`:``
   - new: ``With the run's merge opt-in, `/epic_run` merges through [`gh-tool merge-pr`](../../cli-reference.md#gh-tool-merge-pr), independent of `auto_merge`:``
5. `claude-code.md`, `/epic_run` row:
   - old: ``Jenkins watching; merges each PR through [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr); you review |``
   - new: ``Jenkins watching; you review and merge, unless you allow it to merge for the run (through [`gh-tool merge-pr`](../cli-reference.md#gh-tool-merge-pr)) |``
6. `tool-inventory.md`:
   - Line 18 (Git row): the Write cell `git_branch, git_branch_delete` with `A` = `–` splits like the `git_commit` / `git_push_force` rows below it:
     ```
     | Git | git (…unchanged…), get_base_branch, check_branch_status | L | ✓ | git_branch | S | ✓ |
     | | | | | git_branch_delete | – | ✓ |
     ```
   - Line 34 (guards table, `git_branch` row):
     - old: ``| git_branch | switch, or create from HEAD / local / `origin/` base | — never fetches |``
     - new: ``| git_branch | switch, or create from HEAD / local / `origin/` base; `update=True` fetches `origin`, then fast-forwards only (never merges, rebases or forces) | create when `origin/<name>` exists; any call during a rebase or merge |``
   - Line 134 (`git rebase/add/…` row), "Pre-approved by" cell:
     - old: `` `rebase` skill; `epic_run` skill (`git rebase` only) ``
     - new: `` `rebase` skill ``

Unchanged (still accurate): `08-pr-creation.md:46` ("can merge"), `config.md` (`gh-tool merge-pr` section and caveats), `label-setup.md` (`status-99:merged` row), `71-pr-follow-up.md`, `cli-reference.md` (`gh-tool merge-pr`), `design-concept.md`, `tool-inventory.md` `merge-pr` row.

## HOW

Docs aren't deployed by `mcp-coder init`, so the deploy-neutral tests don't apply. Keep each table row on one line.

## ALGORITHM

None (text edits).

## DATA

None.

## Checks (all must pass)

- `search_files(pattern="strict order|sub-issue order|git rebase. only|merges each PR", glob="docs/**/*.md")` → no hits.
- The fast unit test run from `.claude/CLAUDE.md` (includes the docs tests), `run_pylint_check`, `run_mypy_check`.
- `run_format_code`, then one commit, e.g. `docs: update /epic_run descriptions and permission inventory`.
