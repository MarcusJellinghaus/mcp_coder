# Step 3 — `epic_run` cross-repo bullet and docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Markdown-only edits to `epic_run` and three docs pages. Run the skill-file tests listed
> under "Checks", then format, pylint, mypy and the fast unit tests; all must pass.
> Produce exactly one commit for this step.

## WHERE

- `.claude/skills/epic_run/SKILL.md`
- `docs/processes-prompts/claude_cheat_sheet.md`
- `docs/repository-setup/claude-code.md`
- `docs/repository-setup/claude-permissions/tool-inventory.md`

## WHAT / HOW

1. `.claude/skills/epic_run/SKILL.md`, section `## Cross-repo`:
   - Replace
     `- Branch-bound skills (\`pr_comment_triage\`, \`check_branch_status\`, \`rebase\`, \`implementation_finalise\`) aren't extended → for another repo's issue, one line to the user.`
   - with two bullets:
     - `- \`check_branch_status\` takes \`<issue> --repo owner/repo\`, resolved the same way.`
     - `- Branch-bound skills (\`pr_comment_triage\`, \`rebase\`, \`implementation_finalise\`) aren't extended → for another repo's issue, one line to the user.`
   - No other change to `epic_run`. Body prose must not name Python tools
     (`test_init_deployed_neutral.py`).
2. `docs/processes-prompts/claude_cheat_sheet.md` line with `/check_branch_status`:
   command cell becomes `` `/check_branch_status [issue] [--repo owner/repo]` ``;
   purpose cell: `Check CI, rebase need, tasks and labels for the current branch, another issue's branch, or a reference project's issue; recommends next steps`.
   Leave the "All commands except …" sentence unchanged.
3. `docs/repository-setup/claude-code.md`, "Branch operations" table:
   `` | `/check_branch_status [issue] [--repo owner/repo]` | Check CI, rebase needs, tasks, labels (current branch, another issue's branch, or a reference project's issue) | ``.
   Leave the `Skill(check_branch_status)` permission example unchanged.
4. `docs/repository-setup/claude-permissions/tool-inventory.md`, `gh run view:*` row:
   MCP-replacement cell becomes
   `` `check_branch_status` (CI + log of the current branch, or of an issue's branch with `issue` / `reference_name`) ``.

## ALGORITHM

None (text edits).

## DATA

None.

## Checks

- `run_pytest_check` with `["-n", "auto", "tests/icoder/test_repo_skills.py",
  "tests/cli/commands/test_init_deployed_neutral.py"]`.
- Then `run_format_code`, `run_pylint_check`, `run_mypy_check`, and the fast unit test run
  from CLAUDE.md.
