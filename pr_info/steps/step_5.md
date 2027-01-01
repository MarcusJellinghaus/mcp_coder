# Step 5: `check_pr_health` takes `repo_url`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`. Implement step 5
> only, tests first. Run the project's checks until they pass.

## WHERE

- `src/mcp_coder/workflows/pr_health/checks.py`
- `src/mcp_coder/workflows/coordinator/cycle.py`
- `src/mcp_coder/hub/core/actions/hand_to_bot.py`

## WHAT

```python
def check_pr_health(
    repo_name: str, all_cached_issues: list[IssueData], *, repo_url: str
) -> dict[int, str]:
```

## HOW

- `RepoIdentifier.from_repo_url(repo_url)` stays inside the existing `try`.
- Update the docstring `Args`.
- `cycle.py`: `repo_url=validated_config["repo_url"]`.
- `hand_to_bot.py`: `check_pr_health(ref.name, [fresh], repo_url=ref.repo_url)`.

## ALGORITHM

Unchanged.

## DATA

Unchanged.

## TESTS

- All `tests/workflows/pr_health/test_checks*.py` callers (incl. the parametrized
  case in `test_checks_escalations.py`).
- `tests/hub/core/actions/test_hand_to_bot.py`: the fake `check` signature and
  what it records.
- `tests/cli/commands/coordinator/test_commands_pr_health.py`: the expected
  `call(...)` list, and `_set_escalations`'s lambda must accept keyword arguments.
- Slow / integration: none.
