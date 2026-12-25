# Step 1 — `has_repo_sections()` reader

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Write the tests first, then the function. One commit.

## WHERE

- `src/mcp_coder/utils/repo_config.py`
- `tests/utils/test_repo_config.py`

## WHAT

```python
def has_repo_sections() -> bool:
    """Return True when [coordinator.repos] has at least one entry.

    Any entry counts, also one without a usable repo_url. Errors loading the
    config propagate as ValueError.
    """
```

Add `"has_repo_sections"` to `__all__` and mention it in the module docstring next to
`configured_executor_jobs`.

## HOW

Pattern of `configured_executor_jobs`: `load_config().get("coordinator", {}).get("repos", {})`.
No new imports.

## ALGORITHM

```
repos = load_config().get("coordinator", {}).get("repos", {})
return isinstance(repos, dict) and bool(repos)
```

## DATA

`bool`. Invalid TOML → `ValueError` from `load_config` (not caught here).

## TESTS

`tests/utils/test_repo_config.py`, new class `TestHasRepoSections`, using the existing
`_with_repos` helper and `monkeypatch.setattr(_LOAD_CONFIG, ...)`:
- no `[coordinator]` table → `False`
- empty `repos` table → `False`
- one entry without `repo_url` (e.g. `{"a": {"executor_job_path": "W/E"}}`) → `True`
- `repos` not a table (`_with_repos("oops")`) → `False`

Slow / integration tests: none.
