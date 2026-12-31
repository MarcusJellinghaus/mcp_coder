# Summary: `/check_branch_status` accepts a pull request number (#2035)

## Goal

`/check_branch_status 531` works when 531 is a pull request number, and the skill and the docs say so.

## Architectural / design changes

None. `check_branch_status(issue=N)` in mcp-workspace already resolves a pull request number
(MarcusJellinghaus/mcp-workspace#537). This repo only changes the text that tells Claude and users
about it: no code, no new module, no new tests. The tool parameter keeps the name `issue`.

## Files to modify

No files or folders are created outside `pr_info/`.

| File | Change |
|------|--------|
| `.claude/skills/check_branch_status/SKILL.md` | Argument is an issue or PR number; error and remote-target texts |
| `.claude/skills/epic_run/SKILL.md` | "Cross-repo" line on `check_branch_status` |
| `docs/processes-prompts/claude_cheat_sheet.md` | `[issue]` → `[issue or PR]` |
| `docs/repository-setup/claude-code.md` | `[issue]` → `[issue or PR]` |
| `docs/repository-setup/claude-permissions/tool-inventory.md` | `gh run view` row names PRs |

## Constraints

- Edit only the source copies in this repo, not deployed copies elsewhere.
- Keep the `OK via PR` row of the follow-up table.
- Remote or local is still decided by the `Target:` line, not by whether a number was given.
- Don't reword `Fix the ### Base Branch section in issue #N`.
- `/pr_comment_triage` stays issue-only.

## Steps

1. [Step 1](./step_1.md): update the skill and the four one-line references (one commit).
