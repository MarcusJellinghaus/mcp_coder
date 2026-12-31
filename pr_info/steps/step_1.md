# Step 1: Say that `/check_branch_status` accepts a pull request number

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`, then implement step 1.
> It changes text only: make the edits listed under WHAT, keep every other sentence as it is,
> and run the tests listed under TESTS.

## WHERE

- `.claude/skills/check_branch_status/SKILL.md`
- `.claude/skills/epic_run/SKILL.md`
- `docs/processes-prompts/claude_cheat_sheet.md`
- `docs/repository-setup/claude-code.md`
- `docs/repository-setup/claude-permissions/tool-inventory.md`

## WHAT

No functions. Edit phrases in place.

### `check_branch_status/SKILL.md`

1. Frontmatter `description`: add pull requests, e.g. "... for the current branch, the branch of another issue or pull request, or an issue or pull request in a reference project". Claude reads this when choosing a skill.
2. Frontmatter `argument-hint`: `"[<issue-or-pr-number>] [--repo owner/repo]"`.
3. Usage line: ``Usage: `/check_branch_status [<issue-or-pr-number>] [--repo owner/repo]` ``.
4. "Arguments", "Valid tokens" bullet: "one issue number" → "one issue or pull request number". It is still passed as `issue`.
5. "Arguments", `reference_name` without a number: "issue number required" → "issue or pull request number required".
6. Replace the tool-error sentence (after "Call the tool with `issue` and `reference_name` as resolved.") with:

   > A tool error (`Error: …`; rate-limit and retry messages have no prefix), e.g. "several linked branches", "no linked branch and no open PR that closes it", "PR #N is merged", "PR #N '\<head\>' cannot be checked (…)", "no issue or pull request #N" → report it verbatim; no follow-up action.

   Write `'<head>'` without the backslashes. Add no further examples.
7. "Remote targets", first paragraph: state that `N` in `Target: owner/repo#N → <branch>` can be a pull request number. Change "an issue whose branch is checked out" to cover also a pull request whose head branch is checked out. Keep the rule that the `Target:` line decides.
8. "Remote targets", new sentence:

   > For a pull request that closes no issue or several, the linked-branch line is missing, and the label is `unknown` if the branch name has no issue number either: both are informational, not a fault (`CI=UNKNOWN` still means retry later).

Do not change either table (the `OK via PR` row and the `Fix the ### Base Branch section in issue #N` row stay).

### Other files, one line each

- `epic_run/SKILL.md`, "Cross-repo": `` `check_branch_status` takes `<issue-or-pr-number> --repo owner/repo`, resolved the same way. ``
- `claude_cheat_sheet.md` and `claude-code.md`, the `/check_branch_status` table row: `[issue]` → `[issue or PR]`.
- `tool-inventory.md`, the `gh run view:*` row: "or of an issue's branch" → "or of an issue's or PR's branch".

## HOW

The skill is deployed to other repositories, so its body must have no Python tool names, no `.py`,
and no `docs/…` path, and its frontmatter must parse.

## ALGORITHM

None.

## DATA

None.

## TESTS

No new or changed tests: the edits are prose. Run the existing checks on deployed skill texts:

- `tests/cli/commands/test_init_deployed_neutral.py`
- `tests/cli/commands/test_init_deployed_paths.py`
- `tests/icoder/test_repo_skills.py`

Slow or integration tests: none.
