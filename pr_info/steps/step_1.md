# Step 1 — Remove the `integration` marker, its use and its filter clauses

See [summary.md](./summary.md) for context. This step is the whole change, in one commit.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1 exactly:
> remove the pytest marker `integration` (registration, single decorator use) and the
> ` and not integration` clause from every unit-filter string, the "Markers:" line in
> `.claude/CLAUDE.md`, and the `UNIT` test string. Make no other changes. From the moment
> the registration is gone, run pytest only with the **new** unit filter (below). The old
> filter now fails with exit code 4. Then run the checks listed in this file and commit
> once.

## Precondition

Search the repo (`search_files`, pattern `mark\.integration\b|not integration\b(?!-)|"integration:`).
Ignore hits under `pr_info/` (these plan files). The expected remaining hits are exactly
7 lines: `pyproject.toml:186`, `.claude/CLAUDE.md:101` and `:104`,
`.run/pytest in tests - just unit tests.run.xml:14`,
`tools/get_pytest_performance_stats.bat:62`,
`tests/integration/test_claude_cwd_integration.py:43`,
`tests/tools/workflow_timing/test_llm_timing.py:39`. If any other file or test uses the
marker `integration`, write one line to `pr_info/.blocked.txt` naming the extra location
and stop.

## WHERE / WHAT

No functions are added or changed. These are line edits only:

1. `tests/integration/test_claude_cwd_integration.py` (line 43): delete the line
   `@pytest.mark.integration`. Keep `@pytest.mark.claude_cli_integration` on
   `class TestSubprocessCwdParameter`.
2. `pyproject.toml` (line 186): delete `    "integration: general integration tests",`.
   Keep the next line, the `# Regenerate snapshot baselines…` comment.
3. `.claude/CLAUDE.md`:
   - lines 101 and 104: in the `markers=[...]` string, `… and not hub_ui_integration and not integration"`
     → `… and not hub_ui_integration"`.
   - line 110: `` …, `hub_ui_integration`, `integration`. `` → `` …, `hub_ui_integration`. ``
   - Leave line 97 ("excludes every marker ending in `integration`") unchanged.
4. `.run/pytest in tests - just unit tests.run.xml` (line 14): in the escaped value,
   `and not hub_ui_integration and not integration\&quot;&quot;` →
   `and not hub_ui_integration\&quot;&quot;`. Leave the rest of the XML escaping unchanged.
5. `tools/get_pytest_performance_stats.bat` (line 62): `… and not hub_ui_integration and not integration" --durations=20 …`
   → `… and not hub_ui_integration" --durations=20 …`.
6. `tests/tools/workflow_timing/test_llm_timing.py` (line 39): the last fragment of `UNIT`
   `" and not hub_probe_integration and not hub_ui_integration and not integration"` →
   `" and not hub_probe_integration and not hub_ui_integration"`. Keep the comment above
   `UNIT` as it is (the string is still > 200 chars).

## HOW

There are no new imports, decorators or integration points. The marker registry in `pyproject.toml`
is the source of truth that mcp-tools-py's `test@unattended` reads.

## ALGORITHM

None. These are static text edits.

## DATA

`UNIT` stays a `str` of roughly 350 characters, longer than the 200-character `args` cut. All
`test_pytest_columns` parametrized expectations stay unchanged: `_pytest_columns`
classifies by the presence of `\bnot\b` and of relative test paths.

## TDD note

No new tests. The existing tests cover the change:

- Under `--strict-markers`, a leftover `@pytest.mark.integration` fails at import/collection
  of `test_claude_cwd_integration.py`. The full unit run collects every file under `tests/`
  before `-m` deselection, so it catches this.
- `tests/tools/workflow_timing/test_llm_timing.py` verifies that the trimmed `UNIT` still classifies
  as before.

## Checks (new unit filter)

New unit filter:

```
not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration
```

1. `run_pytest_check(markers=[<new filter>], extra_args=["tests/tools/workflow_timing/test_llm_timing.py"])`
2. `run_pytest_check(markers=[<new filter>])`: the full unit suite, once.
3. `run_mypy_check`, `run_ruff_check`.
4. Re-run the precondition search: no hits outside `pr_info/`.
5. Read the `.claude/CLAUDE.md` "Markers:" line (around line 110): it ends with
   `` `hub_ui_integration`. `` and no longer lists `` `integration` ``. The check 4 pattern
   does not match that text.
6. `run_format_code`, then `git_commit` with explicit `paths` (the six files above).

## Commit message

```
test: retire unused pytest marker `integration`

The marker selected no tests: its only use was a second tag on a
claude_cli_integration class. test@unattended ran an empty group for it
on every run. Remove the registration, the decorator and the
`and not integration` clause from the unit filters (required under
--strict-markers).
```
