# Step 4 — Agent and skill text for sibling repos

Read `pr_info/steps/summary.md` first.

## LLM prompt

> Implement step 4 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_4.md`:
> update the text of `.claude/agents/epic-run-operator.md` and `.claude/skills/epic_run/`
> so they work in a sibling repo: the outdated-mcp-coder rule, the `read_reference_file`
> route to mcp_coder's docs, and no mcp_coder-only wording. Text only, no code; the
> repository's deployed-file tests pass; one commit.

## WHERE

- `.claude/agents/epic-run-operator.md` (description and body)
- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md` (review only; edit only what the review finds)

## WHAT

Agent:

- `description:` drop "; mcp-coder repository only" →
  "Runs one privileged operation for /epic_run — merge-pr, a branch switch or delete, or a
  status write. Launched by /epic_run."
- "Failures": new bullet — a refusal that names the hook command
  `mcp-coder gh-tool epic-run-hook` with `invalid choice` means the installed mcp-coder is too
  old: report "update the installed mcp-coder", quoting that line, and stop. Keep it separate
  from the existing `invalid choice: 'merge-pr'` rule under "Operations".

Skill `SKILL.md`:

- "Start", step 5: delete the sentence "No fallback to `tools/jenkins_watch.sh` in the
  mcp-coder repository."
- "Pointers" paragraph: add one sentence — a file named "in the mcp-coder repository" is read
  locally in the mcp_coder checkout; in any other repo with `read_reference_file` from the
  mcp_coder reference project (this covers `watch-contract.md`, `failure-handling.md` and
  `labels.json`).
- "Operator": new bullet — an operator report of a refusal with
  `invalid choice: 'epic-run-hook'` (the hook command; any operation) → tell the user to
  update the installed mcp-coder; stop the run. Separate from the `invalid choice: 'merge-pr'`
  rule in "Merging", which stays.

Review `SKILL.md`, `watch_list_mode.md` and the agent for anything else that exists only in
mcp_coder (paths outside `.claude`, `.github`, `.scratch`, `pr_info`, `src`, `tests`, or
statements that the skill runs only here). Qualify a path with "in the mcp-coder repository"
or phrase it generically; do not add sibling-repo setup lists here (they go in the docs,
step 5).

## HOW

Frontmatter of both files stays as it is, apart from the agent's `description:`. Do not
change `allowed-tools` (`test_epic_run_grants`).

## ALGORITHM / DATA

None.

## TESTS

No new tests. These must pass unchanged:
`tests/cli/commands/test_init_deployed_neutral.py` (no Python tool names in the bodies),
`tests/cli/commands/test_init_deployed_paths.py` (repo-specific paths qualified),
`tests/icoder/test_repo_skills.py`, `tests/icoder/test_repo_agents.py`.

Slow / integration tests: none.
