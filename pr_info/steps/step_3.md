# Step 3 — `init` deploys `/epic_run` and `epic-run-operator`

Read `pr_info/steps/summary.md` first. Step 2 must be done: the agent's hook command is
`mcp-coder gh-tool epic-run-hook`. If it still names `tools/hooks/`, write one line to
`pr_info/.blocked.txt` and stop.

## LLM prompt

> Implement step 3 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_3.md`:
> remove `MCP_CODER_ONLY` from `src/mcp_coder/cli/commands/init.py` so `init` deploys
> `agents/epic-run-operator.md` and `skills/epic_run/`, remove the exclusion tests, and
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

- Delete `class TestMcpCoderOnlyExclusions` entirely. No replacement test: removing the
  filter is the whole change, and the generic deploy tests cover the rest.
- Remove imports that become unused (e.g. `_source_files`, if nothing else uses it).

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

## TESTS

- `tests/cli/commands/test_init_deploy_skills.py` (class removed; the rest must pass).
- `tests/cli/commands/test_init_deployed_neutral.py`, `test_init_deployed_paths.py` and
  `tests/icoder/test_repo_skills.py` already scan the `epic_run` files; they must pass
  unchanged.

Slow / integration tests: none.
