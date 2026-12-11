# Step 3 — Redirect fallback: `merge-pr` writes a log, the operator reads it

The live test (summary, "Live-test outcome") recorded `live test: redirect-fallback`: a
background task's completion notice gives the agent only the exit code and an output-file
path outside the project, so the result line never reaches it. Steps 1 and 2 are committed;
this step changes both.

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only.
> TDD: update `tests/tools/hooks/test_epic_run_operator_allow.py` and
> `tests/icoder/test_repo_agents.py` first, then the script and the agent.
> Run mypy, ruff and the targeted pytest (unit-marker filter from CLAUDE.md, `extra_args=[
> "tests/tools/hooks/test_epic_run_operator_allow.py", "tests/icoder/test_repo_agents.py",
> "tests/cli/commands/test_init_deployed_neutral.py",
> "tests/cli/commands/test_init_deployed_paths.py"]`), format, commit once.

## WHERE

- modify `tools/hooks/epic_run_operator_allow.py`
- modify `tests/tools/hooks/test_epic_run_operator_allow.py`
- modify `.claude/agents/epic-run-operator.md`
- `tests/icoder/test_repo_agents.py` — no change expected (see below); run it

## WHAT — hook script

```python
MERGE_PR: re.Pattern[str] = re.compile(
    r"mcp-coder gh-tool merge-pr ([0-9]+) > \.scratch/merge_pr_\1\.log 2>&1"
)
```

- Still `fullmatch`, still `[0-9]`. The back-reference `\1` ties the log name to the PR
  number, so one run cannot overwrite another issue's log.
- The bare `mcp-coder gh-tool merge-pr <N>` is no longer allowed.
- Module docstring and the comment above `MERGE_PR` name the redirect form and why: the
  agent reads the result from the log, because a background completion notice carries only
  the exit code.

## WHAT — tests (`test_epic_run_operator_allow.py`)

- **allowed:** `mcp-coder gh-tool merge-pr 12 > .scratch/merge_pr_12.log 2>&1`.
- **no decision**, added:
  - the bare `mcp-coder gh-tool merge-pr 12` (was allowed);
  - number mismatch: `... merge-pr 12 > .scratch/merge_pr_13.log 2>&1`;
  - other path: `... merge-pr 12 > /tmp/merge_pr_12.log 2>&1`, `... > .scratch/../x.log 2>&1`;
  - no `2>&1`; append `>>`;
  - the redirect form followed by `; rm -rf x`, by `\nrm -rf x`, and by a trailing `\n`.
- **no decision**, kept: every existing refusal case, rewritten to the redirect form where it
  tests a suffix (`; rm -rf x`, `\nrm -rf x`, `--project-dir x`, Arabic-Indic digits).
- `main()` end-to-end cases: the allowed payload uses the redirect form.

## WHAT — agent (`.claude/agents/epic-run-operator.md`)

- `tools:` gains `mcp__mcp-workspace__read_file` (allow-listed, not an extra — the hook
  matcher and `HOOKED_AGENTS` stay unchanged; `test_hooked_agent_allow_hook` still holds).
- **`merge <N>`** →
  - run **exactly one** Bash call, exactly
    `mcp-coder gh-tool merge-pr <N> > .scratch/merge_pr_<N>.log 2>&1` (no `cd`, nothing
    else), with `run_in_background`; never start a second one;
  - wait for its completion notice; take the exit code from it;
  - then `read_file(".scratch/merge_pr_<N>.log")`;
  - report the line starting `merged PR #` or `refused: `, the exit code, and — on exit 2, or
    when neither line appears — the last log line, verbatim; a line with
    `invalid choice: 'merge-pr'` → report it.
- Role line: "no other tool call" → "no tool call beyond the operation's own".
- Prose tests: no "python", ".py", "pytest"; no backticked `tools/…` path.

## Done when

Targeted tests pass; mypy and ruff clean; one commit:
`fix(epic_run): operator reads merge-pr result from a log file`.
