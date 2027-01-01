# Step 6: `validate_repo_config` returns the config

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_6.md`. Implement step 6
> only, tests first. Run the project's checks until they pass.

## WHERE

- `src/mcp_coder/utils/repo_config.py`
- `src/mcp_coder/workflows/coordinator/cycle.py`, `dry_run.py`

## WHAT

```python
def validate_repo_config(
    repo_name: str, config: dict[str, str | bool | int | list[str] | None]
) -> dict[str, str]:
```

## HOW

- The checks and messages are unchanged; add `Returns:` to the docstring.
- `cycle.py`: `validated_config = validate_repo_config(repo_name, repo_config)`
  replaces the asserts and the dict; log "Processing repository" from it.
- `dry_run.start_test_job`: same; `executor_os` also comes from the returned dict,
  so all its asserts go.
- `issue_conversation` is still read from the loaded `repo_config`.
- `hub/core/cycles/bot_config.py` ignores the return value: no change.
- The config reader already rejects non-string values, so `str()` only narrows
  the type.

## ALGORITHM (after the existing checks)

```
return {key: str(config[key]) for key in (the three required fields)}
       | {"executor_os": str(executor_os)}   # the value just validated
```

## DATA

`dict` with `repo_url`, `executor_job_path`, `github_credentials_id`, `executor_os`.

## TESTS

- `tests/utils/test_repo_config.py`: returned dict (four keys, extra flags left
  out, missing `executor_os` → `linux`).
- Coordinator tests that patch `cycle.validate_repo_config` would now get a
  `MagicMock` config: remove the patch (`test_commands_capacity_gate.py`,
  `test_commands_dispatch_lock.py`, `test_commands_output_lines.py`,
  `test_commands_pr_health.py`, `test_cycle.py`, `test_cycle_lock.py`,
  `test_cycle_park.py`).
- `test_commands_dispatch_order.py` sets `side_effect` on the mock: patch with
  `wraps=validate_repo_config` instead.
- Slow / integration: none.
