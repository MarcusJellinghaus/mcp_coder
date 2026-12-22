# Step 3 — `init` deploys `/epic_run` and `epic-run-operator`

Read `pr_info/steps/summary.md` first. Step 2 must be done: the agent's hook command is
`mcp-coder gh-tool epic-run-hook`. If it still names `tools/hooks/`, write one line to
`pr_info/.blocked.txt` and stop.

## LLM prompt

> Implement step 3 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_3.md`:
> remove `MCP_CODER_ONLY` from `src/mcp_coder/cli/commands/init.py` so `init` deploys
> `agents/epic-run-operator.md` and `skills/epic_run/`, turn the exclusion tests into
> deploy / refresh tests (tests first), and
> update the matching sentence in `docs/cli-details.md`. All checks pass; one commit.

## WHERE

- `src/mcp_coder/cli/commands/init.py`
- `tests/cli/commands/test_init_deploy_skills.py`
- `docs/cli-details.md`

## WHAT

`init.py`:

- Delete the `MCP_CODER_ONLY` constant and its three-line comment. No empty constant stays.
- `_source_files(source_dir: Path, skip_python: bool) -> list[Path]`: delete the
  `if rel.as_posix().startswith(MCP_CODER_ONLY): continue` branch; docstring:
  "Leaves out, with *skip_python*, ``knowledge_base/python.md``."

`test_init_deploy_skills.py`:

- `class TestMcpCoderOnlyExclusions`: rename it to `TestSourceFiles` (docstring: "Tests for
  `_source_files` and the deploy of every source file"). Its `_make_source` keeps the same
  six files.
  - Delete `test_excluded_files_not_deployed` and `test_excluded_files_not_counted`. The new
    deploy test below replaces them.
  - `test_source_files_sorted_and_filtered`: keep it, rename it to
    `test_source_files_sorted_without_python`, and change the expected list to all six
    files, sorted, without `knowledge_base/python.md`.
  - `test_source_files_keeps_python_without_skip`: keep it unchanged.
  - New `test_deploys_epic_run_files`: `_deploy_skills(source, project)` creates
    `.claude/agents/epic-run-operator.md`, `.claude/skills/epic_run/SKILL.md` and
    `.claude/skills/epic_run/watch_list_mode.md` with the source content, and returns
    `(6, 0)`.
- `TestUpdateSkills::test_excluded_file_not_in_source` (lines ~484-497): rewrite it as
  `test_epic_run_file_overwritten` (docstring: "A deployed `skills/epic_run/` file is
  refreshed like any other"). Same setup (source `b"new epic run\n"`, target
  `b"old epic run\n"`). Assert `result["skills/epic_run/SKILL.md"] == "overwritten"` and
  `dest.read_bytes() == b"new epic run\n"`.
- No import becomes unused (`_source_files` and `_deploy_skills` are still used).

`docs/cli-details.md`, section `init`: replace the sentence
"`agents/epic-run-operator.md` and `skills/epic_run/` are mcp-coder-only and never deployed;
a copy in the target is reported as `not in source`." — delete it; keep the following
sentence about the mcp-coder repository itself.

## HOW

No new imports or integration points.

## ALGORITHM

None (a filter removed).

## DATA

`_source_files` now also returns `agents/epic-run-operator.md`, `skills/epic_run/SKILL.md`
and `skills/epic_run/watch_list_mode.md`.

## TESTS (write first)

Change the tests in `tests/cli/commands/test_init_deploy_skills.py` first, as in WHAT. Then
`test_deploys_epic_run_files`, `test_source_files_sorted_without_python` and
`test_epic_run_file_overwritten` fail against the filter. After the filter is removed, they
pass. Together they cover the issue's "Done when": `init` deploys both files, and a later
`--update` refreshes them.

- The rest of `tests/cli/commands/test_init_deploy_skills.py` must pass unchanged.
- `tests/cli/commands/test_init_deployed_neutral.py`, `test_init_deployed_paths.py` and
  `tests/icoder/test_repo_skills.py` already scan the `epic_run` files; they must pass
  unchanged.

Slow / integration tests: none.
