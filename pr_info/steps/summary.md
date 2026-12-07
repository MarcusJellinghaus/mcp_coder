# Summary — #1608 `/check_branch_status`: optional `<issue>` and `--repo owner/repo`

## Goal

`/check_branch_status` can check another issue's branch, or an issue in a reference
project, without switching branch or session:

```
/check_branch_status                          → current branch (unchanged)
/check_branch_status 123                      → issue #123 in this repo
/check_branch_status 123 --repo owner/repo    → issue #123 in a reference project
```

The MCP tool `mcp__mcp-workspace__check_branch_status` already accepts `issue` and
`reference_name` (mcp-workspace#456 / PR #465, unpinned git dependency — no version bump).
The skill only parses `$ARGUMENTS` and forwards them.

## Architectural / design changes

1. **The skill parses and forwards; it adds no logic of its own.** Branch resolution,
   resolution errors and remote-mode semantics stay in the tool. Tool errors are
   reported verbatim.
2. **`--repo` resolution is reused, not copied.** The skill reads the "Cross-Repo
   Issues" section of `.claude/skills/issue_approve/SKILL.md` (same as `issue_analyse`,
   `issue_update`, `epic_run`). `--repo` matching `origin` is dropped before the call
   (the tool would otherwise force remote mode).
3. **Remote mode is detected from the report**, by its first line
   `Target: owner/repo#N → <branch> (remote — not checked out)`, not from whether an
   issue was given. One rule in the skill covers it: in remote mode, report only and
   never run branch-bound follow-ups (`/rebase`, `/commit_push`,
   `/pr_comment_triage`, fixes). Three remote rows cover the cases that differ.
4. **vscodeclaude stops appending the issue number to `/check_branch_status`.**
   Sessions keep checking the checked-out branch (with an appended number the skill would
   now switch to strict GitHub resolution). Implemented as a module-level
   `frozenset` of commands that take no issue number plus one helper
   `_first_prompt()` in `session_setup.py`, used by both first-command paths
   (`orchestrate` single-command, `build_step_argv` first step). No `labels.json`
   schema change.
5. `epic_run` no longer treats `check_branch_status` as branch-bound for cross-repo issues.

## Files modified

| File | Change |
|------|--------|
| `src/mcp_coder/workflows/vscodeclaude/session_setup.py` | `_COMMANDS_WITHOUT_ISSUE`, `_first_prompt()`, used in `build_step_argv` and `orchestrate`; docstrings |
| `tests/workflows/vscodeclaude/test_session_setup_flow.py` | Two flow tests (single-command, multi-command first step) |
| `.claude/skills/check_branch_status/SKILL.md` | Frontmatter, `$ARGUMENTS` handling, remote-mode rule and rows |
| `.claude/skills/epic_run/SKILL.md` | "Cross-repo" bullet |
| `docs/processes-prompts/claude_cheat_sheet.md` | Command row shows arguments |
| `docs/repository-setup/claude-code.md` | Skill table shows arguments |
| `docs/repository-setup/claude-permissions/tool-inventory.md` | `gh run view:*` row's MCP-replacement cell |

No files or modules are created (apart from these plan files).

## Steps

1. `step_1.md` — vscodeclaude: no issue number after `/check_branch_status` (TDD).
2. `step_2.md` — `check_branch_status` skill: arguments, `--repo` resolution, remote-mode follow-ups.
3. `step_3.md` — `epic_run` cross-repo bullet and the three docs pages.

## Out of scope / unchanged

- Callers that check their own branch: `implementation_review`, `implementation_approve`,
  `pr_comment_triage`, `implement_direct`, `code-engineer` (skill without arguments).
- `epic_run` same-repo use without a branch switch.
- `docs/coordinator-vscodeclaude.md` (lists command names only).
- `owner/repo#N` shorthand (not supported).

## After merge (not part of this PR)

- Update the coordinator's mcp-coder install with the release that ships this change.
- Refresh the MCP server environment and local `.venv` (pre-#465 mcp-workspace) to try
  the new arguments by hand.
