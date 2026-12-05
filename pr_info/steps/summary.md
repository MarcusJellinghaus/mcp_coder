# Summary — #1564: move vscodeclaude launch and status orchestration into `workflows/vscodeclaude`

Part of epic #1561 (step G2). Read the issue (#1564) for the full requirement list; this plan implements it in 11 steps, one commit each.

## Goal

`cli/commands/coordinator/commands_vscodeclaude.py` today strings the vscodeclaude pipeline together: issue-cache building, the cleanup → restart → apply → launch cycle, the status data gathering and `--intervene`. The hub cannot import `cli`. After this PR:

- the orchestration lives in `workflows/vscodeclaude/cycle.py` and `intervention.py`;
- the CLI handlers are thin (implement pattern, D-24): resolve args/config → one workflow call → exit code;
- the hub gets the parameters it needs (`cached_issues_by_repo`, `enabled_repos`, `log_level`, `outcomes`), unknown issue facts, a strict sessions loader and `status_rows`.

**No CLI behaviour change**: same sessions launched/restarted/cleaned, same output lines in the same order, same exit codes, rate-limit paths included. Every new parameter defaults to today's behaviour.

## Architectural / design changes

| Change | Design |
|---|---|
| Orchestration out of `cli` | `run_launch_cycle`, `collect_status`, `build_cached_issues_by_repo`, `rate_limit_or_raise` in `workflows/vscodeclaude/cycle.py` (mirrors G1's `workflows/coordinator/cycle.py`); `run_intervention` in `intervention.py`. No `argparse` anywhere under `workflows/` (D-25). |
| Thin CLI | `execute_coordinator_vscodeclaude` / `_status` keep only arg/config resolution, the `--issue` / `--repo` checks, one inner `try` per workflow call (logs the rate-limit stop line once, returns 0), exit-code mapping, and `render_explain` / `display_status_table` on `collect_status`'s result. |
| Rate limits | The workflows **raise** the converted `GitHubRateLimitError` (`raise rate_limit from exc`) at today's stop-line points (after the disk-only phases; after `_log_started_sessions` in the launch phase). They never log the stop line; the CLI does, once. |
| Result types | `LaunchCycleResult` (NamedTuple, data only, `types.py`); `StatusData` (NamedTuple, `cycle.py`); `StatusRow` (NamedTuple, `types.py`); `LaunchOutcome` (NamedTuple, `types.py`) with kind as a `Literal`, as G1's `DispatchRecord.kind`. |
| URL helper | `_get_repo_full_name_from_url` → public `repo_full_name_from_url` in `config.py`, logic unchanged. |
| Status row rules | Pure `status_rows(...)` in `status.py`; `display_status_table` only renders its rows (output unchanged). |
| Unknown issue facts | `unknown: bool = False` on `IssueFacts` / `IssueState`; `build_assessments(..., fetch_missing=False)` gives unknown facts for an issue missing from the cache (no fetch, no `IssueManager`); `decide` turns DELETE / RESTART / HOLD on unknown facts into SKIP "issue facts unknown". `decision_log_level` sets the level of the decision and flip lines. |
| Strict loader | `load_sessions_strict()` raises on OS / JSON errors; shares the field defaults with `load_sessions` through one private helper. |
| Hub parameters on `run_launch_cycle` | `cached_issues_by_repo` (no cache build, shallow copy, `fetch_missing=False`), `enabled_repos` (config section names, translated once to full names; disabled repos excluded from cleanup, restart and launch but still assessed, applied and counted), `log_level` (one resolved level for the decision and summary lines plus the two per-session lines), `outcomes` sink. |
| Outcomes | Caller-owned `list[LaunchOutcome]` sink threaded through `cleanup_stale_sessions`, `restart_closed_sessions`, `process_eligible_issues` (return values unchanged); one `record_outcome` helper stamps `at` and no-ops on `None`. Exactly one emitter per action. |

KISS choices: one `exclude_repos` keyword on cleanup (covers stale pass and retry); restart filtered by passing a filtered assessment map (no new parameter); launch filtered by passing a filtered name list; one `log_level: int | None = None` keyword on cleanup and `process_eligible_issues`; build-assessment keyword arguments assembled once in the cycle so the CLI call stays `build_assessments(sessions, cache)`.

## Files

### Created

- `src/mcp_coder/workflows/vscodeclaude/cycle.py` — launch cycle, status collection, cache builder, rate-limit helper.
- `src/mcp_coder/workflows/vscodeclaude/intervention.py` — `run_intervention`.
- `tests/workflows/vscodeclaude/test_cycle.py` — moved cache-builder tests, cycle result / rate-limit tests, `force_refresh`.
- `tests/workflows/vscodeclaude/test_cycle_hub.py` — `cached_issues_by_repo`, `enabled_repos`, `log_level`.
- `tests/workflows/vscodeclaude/test_cycle_outcomes.py` — outcomes sink wiring in the cycle (step 11).
- `tests/workflows/vscodeclaude/test_cleanup_outcomes.py` — cleanup outcome emitters, retry dedupe, REMOVE_MISSING once across cleanup + restart (step 10).
- `tests/workflows/vscodeclaude/test_intervention.py` — moved intervention test, rate-limit raise.
- `tests/workflows/vscodeclaude/test_status_rows.py` — `status_rows`.
- `tests/workflows/vscodeclaude/test_assessment_unknown.py` — unknown facts, `fetch_missing`, `decision_log_level`.

### Modified

- `src/mcp_coder/cli/commands/coordinator/commands_vscodeclaude.py` — thin wrappers.
- `src/mcp_coder/workflows/vscodeclaude/__init__.py` — exports.
- `src/mcp_coder/workflows/vscodeclaude/config.py` — `repo_full_name_from_url`.
- `src/mcp_coder/workflows/vscodeclaude/types.py` — `LaunchCycleResult`, `StatusRow`, `IssueState.unknown`, `_flatten`, `LaunchOutcome`, `record_outcome`.
- `src/mcp_coder/workflows/vscodeclaude/status.py` — `status_rows`, `display_status_table` renders rows.
- `src/mcp_coder/workflows/vscodeclaude/assessment.py` — unknown facts, `fetch_missing`, `decision_log_level`.
- `src/mcp_coder/workflows/vscodeclaude/sessions.py` — `load_sessions_strict`.
- `src/mcp_coder/workflows/vscodeclaude/cleanup.py` — `exclude_repos`, `log_level`, `outcomes`.
- `src/mcp_coder/workflows/vscodeclaude/session_restart.py` — `outcomes`.
- `src/mcp_coder/workflows/vscodeclaude/session_launch.py` — `log_level`, `outcomes` on `process_eligible_issues`.
- `tests/cli/commands/coordinator/conftest.py` — `_no_untrusted_launch_keys` target only.
- `tests/cli/commands/coordinator/test_vscodeclaude_cli.py`, `test_vscodeclaude_rate_limit.py`, `test_vscodeclaude_trust.py` — retargeted patches, moved tests removed.
- `tests/workflows/vscodeclaude/test_active_set_invariant.py`, `test_explain.py` — retargeted patches.
- `tests/workflows/vscodeclaude/test_sessions.py`, `test_cleanup.py` (or `test_cleanup_retry.py`), `test_session_restart_closed_sessions.py`, `test_session_launch_process_issues.py` — new tests for the added keywords.
- `docs/hub/data-model.md` (§4.8), `docs/hub/data-inventory/session.md` — outcomes sink and kinds.

Not touched: `cli/commands/coordinator/__init__.py`, `.importlinter`, `tach.toml`, `vulture_whitelist.py`.

## Steps

1. Pure move into `cycle.py` / `intervention.py` (argparse-free signatures, no behaviour change).
2. `status_rows` / `StatusRow` extraction.
3. Unknown issue facts, `fetch_missing`, `decision_log_level` in `build_assessments` / `decide`.
4. `load_sessions_strict`.
5. `build_cached_issues_by_repo(..., force_refresh=False)`.
6. `run_launch_cycle(cached_issues_by_repo=...)`.
7. `run_launch_cycle(enabled_repos=...)` + `cleanup_stale_sessions(exclude_repos=...)`.
8. `run_launch_cycle(log_level=...)`.
9. `LaunchOutcome` / `record_outcome` + launch and restart emitters.
10. Cleanup emitters + retry dedupe (`_retry_to_be_deleted` returns the deleted folders).
11. `run_launch_cycle(outcomes=...)` wiring, HOLD outcomes + hub docs.

## Checks for every step

Run `mcp__mcp-tools-py__run_format_code`, then pylint, mypy, pytest (fast unit tests with `-n auto` and the marker exclusion list from CLAUDE.md), ruff, vulture, lint-imports, tach and `check_file_size` (limit 750). All must pass before the commit.
