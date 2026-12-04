# Step 3 — `utils/repo_config.py`: repo config load/validate and the executor-job reader

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`)
only. TDD: tests first, then code. Run the summary's checks, then commit.

## WHERE

- Modified: `src/mcp_coder/utils/repo_config.py`,
  `src/mcp_coder/cli/commands/coordinator/core.py`, `commands.py`,
  `commands_vscodeclaude.py`, `__init__.py`,
  `tools/jenkins_builds.py`, `tools/jenkins_watch_since.py`, `tools/jenkins_watch_labels.py`
- Tests: `tests/utils/test_repo_config.py` (extend), delete
  `tests/cli/commands/coordinator/test_core.py` after moving its remaining tests,
  `tests/tools/conftest.py`, `tests/tools/test_jenkins_builds.py`

## WHAT

```python
# repo_config.py
def load_repo_config(repo_name: str) -> dict[str, str | bool | int | list[str] | None]: ...
def validate_repo_config(repo_name: str, config: dict[str, str | bool | int | list[str] | None]) -> None: ...
def configured_executor_jobs() -> list[str]: ...
```

## HOW

- Move `load_repo_config` and `validate_repo_config` verbatim from coordinator `core.py`.
- Import by name: `from .user_config import find_repo_section_by_url, get_config_file_path, get_config_values, load_config`
  (tests patch `mcp_coder.utils.repo_config.load_config` / `.get_config_values`).
- Extend `__all__`; rewrite the module docstring: readers of `[coordinator.repos.*]`
  (per-repo section, validation, executor jobs, boolean flags); kept apart from
  `user_config` because `get_repo_flag` imports `mcp_workspace_git`.
- `core.py`: delete both functions and now-unused imports (`get_config_file_path`,
  `get_config_values`); update the module docstring.
- `commands.py`, `commands_vscodeclaude.py`: import `load_repo_config` /
  `validate_repo_config` from `....utils.repo_config`. Existing patches of
  `commands.load_repo_config` / `commands_vscodeclaude.load_repo_config` stay valid.
- Coordinator `__init__.py`: remove the `load_repo_config` / `validate_repo_config`
  re-exports and `__all__` entries.
- `tools/jenkins_builds.py`: delete `configured_executor_jobs` and its `load_config`
  import; `resolve_job` calls `configured_executor_jobs` from `mcp_coder.utils.repo_config`.
- `tools/jenkins_watch_since.py`: `configured_executor_job()` keeps its name and returns
  `jobs[0] if len(jobs) == 1 else None` using the new reader; drop its `load_config` import.
  Give it a `Returns:` docstring section.
- `tools/jenkins_watch_labels.py`: import `load_repo_config` from `mcp_coder.utils.repo_config`.

## ALGORITHM

```
configured_executor_jobs:
    repos = load_config().get("coordinator", {}).get("repos", {})
    if not isinstance(repos, dict): return []
    paths = {r.get("executor_job_path") for r in repos.values() if isinstance(r, dict)}
    return sorted(p for p in paths if isinstance(p, str) and p.strip())
```

## DATA

Sorted distinct non-blank job paths, e.g. `["T/Other", "W/Executor"]`; `[]` when none.

## Tests (first)

- `tests/utils/test_repo_config.py`: move `TestLoadRepoConfig` and `TestValidateRepoConfig`
  from `test_core.py`; repoint the 7 `core.get_config_values` patches to
  `mcp_coder.utils.repo_config.get_config_values`. Add `configured_executor_jobs` tests
  (patch `mcp_coder.utils.repo_config.load_config`): duplicates collapse, blanks and
  non-dict sections skipped, sorted, no `coordinator` table → `[]`.
- Delete `tests/cli/commands/coordinator/test_core.py` (empty after the moves).
- `tests/tools/conftest.py`: `monkeypatch.setattr("mcp_coder.utils.repo_config.load_config", dict)`
  replaces the `jenkins_builds.load_config` patch.
- `tests/tools/test_jenkins_builds.py`: the 3 `jenkins_builds.load_config` patches target
  `mcp_coder.utils.repo_config.load_config`.

## Commit

`refactor(utils): move repo config readers to repo_config`
