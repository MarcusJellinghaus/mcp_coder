# Step 2 — `check_branch_status` skill: arguments, `--repo`, remote mode

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Rewrite `.claude/skills/check_branch_status/SKILL.md` as specified below. No Python
> code changes. Run the skill-file tests listed under "Checks", then format, pylint,
> mypy and the fast unit tests; all must pass. Produce exactly one commit for this step.

## WHERE

- `.claude/skills/check_branch_status/SKILL.md` (only file changed)

## WHAT

Markdown skill; no functions. Changes:

- **Frontmatter**
  - `description`: also mentions another issue's branch and an issue in a reference project.
  - `argument-hint: "[<issue-number>] [--repo owner/repo]"`.
  - `allowed-tools`: keep `mcp__mcp-workspace__check_branch_status`; add
    `mcp__mcp-workspace__get_reference_projects`, `mcp__mcp-workspace__git`,
    `mcp__mcp-workspace__read_file`.
  - No `disable-model-invocation` (the `code-engineer` agent preloads this skill).
- **New `## Arguments` section** (`$ARGUMENTS` parsing, written from scratch).
- **New `## Remote targets` section**: one rule + three rows.
- **Existing `## Follow-Up Actions` table**: unchanged except the re-run row reads
  "Re-run `check_branch_status` with the same arguments".

## HOW

- `--repo` resolution is not copied: the skill tells the model to read the
  "Cross-Repo Issues" section of `.claude/skills/issue_approve/SKILL.md` (deployed to
  every repo by `mcp-coder init`).
- The `origin` read uses the MCP `git` tool (`ls_remote --get-url origin`) as described
  there. Never mention a Bash `remote get-url` grant.
- Body prose must not name Python tools or conventions
  (`tests/cli/commands/test_init_deployed_neutral.py`).

## ALGORITHM (as prose in the skill)

```
tokens = split($ARGUMENTS)
for t: "--repo" → take next token as repo; digits or "#"+digits → issue (once); else → usage stop
if repo: resolve per issue_approve "Cross-Repo Issues": origin → drop; ref project → reference_name; none → "not a reference project" stop
if reference_name and no issue: "issue number required" stop
call check_branch_status(issue?, reference_name?); tool error → report verbatim
remote target (first line "Target: … (remote — not checked out)") → report only + remote rows; else Follow-Up table
```

## DATA

Tool call arguments: `issue: int` (optional), `reference_name: str` (optional).

## Target content

Use this as the new file (adjust wording only if a test requires it):

````markdown
---
description: Check branch readiness (CI, rebase needs, tasks, labels) for the current branch, another issue's branch, or an issue in a reference project
argument-hint: "[<issue-number>] [--repo owner/repo]"
allowed-tools:
  - mcp__mcp-workspace__check_branch_status
  - mcp__mcp-workspace__get_reference_projects
  - mcp__mcp-workspace__git
  - mcp__mcp-workspace__read_file
---

# Check Branch Status

Checks CI status, rebase needs, task completion, and GitHub labels. Reports actionable recommendations.

Usage: `/check_branch_status [<issue-number>] [--repo owner/repo]`

## Arguments

Parse `$ARGUMENTS`:

- Empty → call `mcp__mcp-workspace__check_branch_status` without arguments: the checked-out branch. Don't look up an issue number anywhere else.
- Valid tokens: one issue number, `N` or `#N` (strip the `#`, pass as `issue`), and `--repo owner/repo`. Anything else — a non-numeric token, a second number, a token starting with `-` other than `--repo` (e.g. `-5`, unknown flags) → stop and print the usage line.
- `--repo owner/repo` is resolved first, as in the "Cross-Repo Issues" section of `.claude/skills/issue_approve/SKILL.md` (read it):
  - Same repo as `origin` → drop `--repo`; pass no `reference_name` (the tool would treat it as a remote target). `--repo` naming `origin` alone is a call without arguments.
  - Matching reference project → pass its `name` as `reference_name`.
  - No match → stop and report "not a reference project".
  - Known edge: if `origin` can't be read, the repo is treated as cross-repo.
- `reference_name` resolved but no issue number → stop and report "issue number required". Don't ask: this skill may run with no user present.
- Only `--repo owner/repo` is supported; no `owner/repo#N` shorthand.

Call the tool with `issue` and `reference_name` as resolved. A tool error (`Error: …`, or a resolution message such as "several linked branches" or "no linked branch and no open PR that closes it") → report it verbatim; no follow-up action.

## Remote targets

A report is a remote target when it starts with `Target: owner/repo#N → <branch> (remote — not checked out)`. Decide by that line, not by whether an issue was given: an issue whose branch is checked out gets the full local check and no `Target:` line.

On a remote target, report the recommendations and run nothing branch-bound: `/rebase`, `/commit_push`, `/pr_comment_triage` and fixes need the branch checked out in the right repo. This covers CI failures, rebase needed, `Rebase=UNKNOWN` / `CI=UNKNOWN` (retry later or check out the branch), `Rebase onto origin/X`, `Pull origin/<default>`, `Address review comments`, and `Not ready to merge — non-green checks: …` (waiting is fine). A remote target never reports `Ready to merge`; the `Ready to merge` and "CI green + tasks done" rows below don't apply.

| Status (remote target) | Action |
|--------|--------|
| `Tasks=NOT_CHECKED (remote target)` | Informational; check out the branch for the full check |
| `GitHub checks clean — task tracker not checked` | No action, or run locally on the branch to confirm `Ready to merge` |
| `Fix the ### Base Branch section in issue #N` | Actionable: an issue edit, not branch-bound |

## Follow-Up Actions

| Status | Action |
|--------|--------|
| CI failures | Fix the issues shown in CI error details |
| Rebase needed | `/rebase` |
| Tasks incomplete | Complete remaining tasks manually |
| Linked branch `MISMATCH` / `NOT_LINKED` / `AMBIGUOUS` / `UNKNOWN` | Relink the branch in the issue's Development panel, or open a PR on this branch with `Closes #N` in its body |
| Linked branch `OK via PR` | Already satisfies the check — no action needed |
| CI green + tasks done | `/commit_push` or create PR |
| Ready to merge | Create PR or merge via GitHub |
| `mergeable_state=unstable — likely stale, re-check` | Re-run `check_branch_status` with the same arguments |
| `Not ready to merge — non-green checks: …` | Wait for, or fix, the named checks |
| `mergeable_state=unstable — could not list checks: …` | Grant the token "Checks: read" / "Commit statuses: read", or wait for the rate-limit reset shown |
````

## Precondition

`test_preloaded_skill_tools_in_agent_tools` needs all four `allowed-tools` in
`.claude/agents/code-engineer.md`'s `tools:` (they are, as of planning). If it fails
because one is missing, write one line to `pr_info/.blocked.txt` and stop — changing the
agent's tool list is out of scope.

## Checks

- `run_pytest_check` with `["-n", "auto", "tests/icoder/test_repo_agents.py",
  "tests/icoder/test_repo_skills.py", "tests/cli/commands/test_init_deployed_neutral.py"]`.
- Then `run_format_code`, `run_pylint_check`, `run_mypy_check`, and the fast unit test run
  from CLAUDE.md.
