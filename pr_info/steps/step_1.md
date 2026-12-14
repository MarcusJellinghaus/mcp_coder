# Step 1 — `parse_build`: one build-name parser for hub and services

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
> Write the tests first, then the code. Make one commit with tests + code, all checks passing.

## WHERE

- `src/mcp_coder/jenkins_operations/executor.py`: add `parse_build`.
- `src/mcp_coder/hub/core/sources/jenkins.py`: `build_issue` uses it.
- `src/mcp_coder/hub/core/assess/jenkins_cell.py`: `parsed = parse_build(build)` replaces
  `parse_build_name(label)` (around line 67); the `label` variable stays, the cell still stores it.
- `src/mcp_coder/hub/core/assess/jenkins_mismatch.py`: `_running` uses `parse_build(build)` instead
  of `parse_build_name(build.label or build.display_name)` (around line 60).
- `tests/jenkins_operations/test_executor.py`: tests for `parse_build`.

After this step `parse_build` is the only place that applies the LABEL-else-display-name rule.
Calls that parse a plain string (the queue-label loop, `columns/jenkins.py` on the stored cell
label, `jenkins_tools/watch_stuck.py` on the display name only) keep `parse_build_name`. In both
assess modules, drop the `parse_build_name` import if nothing else uses it.

## WHAT

```python
def parse_build(build: BuildInfo) -> BuildName | None:
    """Return repo, issue and step of an Executor build: its LABEL, else its display name."""
    return parse_build_name(build.label or build.display_name)
```

In `hub/core/sources/jenkins.py`:

```python
def _issue_of(
    parsed: BuildName | None, repos: RepoRegistry
) -> tuple[IssueKey, str] | None:
    """Return the issue key and step of a parsed LABEL or display name."""
    if parsed is None:
        return None
    ref = repos.by_name(parsed.repo)
    return None if ref is None else ((ref.full_name, parsed.issue), parsed.step)


def build_issue(build: BuildInfo, repos: RepoRegistry) -> tuple[IssueKey, str] | None:
    return _issue_of(parse_build(build), repos)
```

`_issue_of` is the one lookup (parse result → `repos.by_name` → `(full_name, issue), step`). The
queue-label caller (`summary.queued_labels` loop) passes `_issue_of(parse_build_name(label),
ctx.repos)`. Behaviour must not change.

## HOW

- `BuildInfo` is already imported in `executor.py` (from `.models`).
- Import `parse_build` and `BuildName` in `hub/core/sources/jenkins.py` next to `is_unnamed`
  and `parse_build_name`.
- Existing `build_issue` tests in `tests/hub/core/sources/test_jenkins.py` must pass unchanged, as
  must the existing tests of `jenkins_cell` and `jenkins_mismatch` (behaviour does not change).

## DATA

`BuildName(repo: str, issue: int, step: str)` (existing NamedTuple) or `None`.

## Tests (write first)

In `tests/jenkins_operations/test_executor.py`, parametrized over `BuildInfo` values built with
`dataclasses.replace`:

- LABEL `"repo - #1 - implement"` with display name `"#7"` → `BuildName("repo", 1, "implement")`
  (LABEL wins, unnamed build).
- No LABEL, display name `"repo - #2 - plan - #8"` → `BuildName("repo", 2, "plan")`.
- No LABEL, display name `"repo - main - test"` → `None` (test build).
- No LABEL, display name `"#9"` → `None`.
