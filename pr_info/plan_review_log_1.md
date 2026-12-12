# review-plan review log 1

## Round 1 — 2026-12-12

**Findings**:

NO FINDINGS

I checked the plan (`summary.md` and `step_1.md`) against the issue and the current code:

- **Imports in `cycle.py`:** the imports the plan removes are used only by the moved function. The ones it keeps (`Collection`, `Any`, `load_repo_config`, `repo_full_name_from_url`, `as_rate_limit`) are still used.
- **Imports in the new `issue_cache.py`:** the planned list covers everything the moved function uses.
- **Patch strings:** the `{_CYCLE}.IssueManager`, `get_all_cached_issues` and `get_cache_refresh_minutes` patches in other files all target `coordinator.cycle`, so the move doesn't affect them. The other `vscodeclaude.cycle.load_repo_config` patches serve `_launch_for_repos`, which stays in `cycle.py`.
- **Test counts:** `test_cycle.py` holds 14 tests today, 6 that stay and 8 that move, which matches the 6 + 8 the plan expects.
- **Duplicate test file name:** both `tests/workflows/vscodeclaude/` and `tests/hub/core/sources/` are packages (each has an `__init__.py`), so two files called `test_issue_cache.py` won't clash.
- **Shared test helpers:** importing `_rest_rate_limit` and `_session` from `test_cycle.py` follows a pattern already used elsewhere (e.g. `test_prompt_claude_cwd.py`).
- **Logger name:** `test_warn_once.py:75-89` is the only place that depends on the old logger name, and the plan updates its `CYCLE_LOGGER` constant.

**Decisions**:

dismiss

**Changes**:

dismiss
