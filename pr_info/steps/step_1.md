# Step 1 — `parse_build`: one build-name parser for hub and services

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
> Write the tests first, then the code. Make one commit with tests + code, all checks passing.

## WHERE

- `src/mcp_coder/jenkins_operations/executor.py`: add `parse_build`.
- `src/mcp_coder/hub/core/sources/jenkins.py`: `build_issue` uses it.
- `tests/jenkins_operations/test_executor.py`: tests for `parse_build`.

## WHAT

```python
def parse_build(build: BuildInfo) -> BuildName | None:
    """Return repo, issue and step of an Executor build: its LABEL, else its display name."""
    return parse_build_name(build.label or build.display_name)
```

In `hub/core/sources/jenkins.py`:

```python
def build_issue(build: BuildInfo, repos: RepoRegistry) -> tuple[IssueKey, str] | None:
    parsed = parse_build(build)
    if parsed is None:
        return None
    ref = repos.by_name(parsed.repo)
    return None if ref is None else ((ref.full_name, parsed.issue), parsed.step)
```

`_issue_of(text, repos)` stays, because queue labels are plain strings. It may reuse a tiny shared
helper or stay as is. Behaviour must not change.

## HOW

- `BuildInfo` is already imported in `executor.py` (from `.models`).
- Import `parse_build` in `hub/core/sources/jenkins.py` next to `is_unnamed` and
  `parse_build_name`.
- Existing `build_issue` tests in `tests/hub/core/sources/test_jenkins.py` must pass unchanged.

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
