# Summary — #1567 jenkins_operations: move pure watch logic down; executor/queue summary, builds overview, build-name parser, console-log cache

Part of epic #1561 (step G5). Merges after #1562 (G0), which added the
`argparse_free_logic` import contract.

## Goal

The hub (F2, F10) needs Jenkins data as plain library calls. It may import
`jenkins_operations` (infrastructure) but no `jenkins_tools` module that
reaches `argparse`. After this PR:

- the pure helpers of Jenkins watch (log-label parser, build-name patterns,
  `changed_builds`, `build_end`, `IssueRead`, `current_status`) live in
  `jenkins_operations`;
- `jenkins_operations` also offers an executor/queue summary, a "running and
  recent builds" query with each build's `LABEL` parameter, one build-name
  parser and a console-log cache;
- Jenkins watch uses the cache, and its output stays the same.

## Architectural / design changes

| Change | Before | After |
|---|---|---|
| Log-label parser (`LABEL_CHANGE`, `LOG_PATTERNS`, `scan_log`, `command_section`, `label_change`, `new_label`, `log_label`, `watch_log_filename`) | `jenkins_tools/watch_labels.py`, `watch_since._log_label`; `LABEL_CHANGE` in `workflow_utils/label_transitions.py` | `jenkins_operations/console_log.py` (one module, label/status part included) |
| `IssueRead`, `status_labels`, `current_status` | `jenkins_tools/watch_labels.py` | `jenkins_operations/console_log.py` |
| `GROUP_NAME`, `BUILD_NAME`, `_SEP`, `issue_pattern` | `watch_since.py`, `watch_labels.py`, `watch_issues.py` (`_SEP` twice) | `jenkins_operations/executor.py` (`_SEP` once) |
| `changed_builds`, `build_end` | `watch_issues.py`, `watch_labels.py` | `jenkins_operations/builds.py` |
| Import contract | `argparse_free_logic` checks `workflows`, `hub` | also checks `jenkins_operations` |
| Queue model | `QueueSummary(running, queued)`, never used | replaced by `ExecutorSummary(busy, total, queued, queued_labels)` |
| Build listing | `get_recent_builds` only; its `limit` applies before the status filter | adds `get_builds_overview(paths, recent_limit)`: all running builds (up to `BUILDS_CAP` per job) plus the newest N finished, per path |
| `BuildInfo` | no parameters | optional `label` (the `LABEL` build parameter), filled only by the overview query |
| Build names | two regexes, each needing the ` - #<build>` suffix | adds `parse_build_name()`: works on a `LABEL` (no suffix) and on a display name |
| Console logs | fetched again on every use | `LogCache` under `~/.mcp_coder/jenkins_logs`: a finished build's log is fetched once; running builds are never cached |
| Watch | fetches logs with `client.get_console_output` | `watch(..., log_cache=None)`: a `download` closure goes through the cache; `inspect_log(..., fetch=None)` |
| `current_status` | read vs. log label by `updated_at` | adds optional `read_at`: a read taken after the build end also wins |

Design rules (KISS):

- Moved code is unchanged; `jenkins_tools` imports it from the new home. No
  copies, no compatibility re-exports (`.claude/knowledge_base/refactoring_principles.md`).
- New client methods are thin. A private `JenkinsClient._get_json(item, query,
  context, parse, job_path=None)` holds the request and error wrapping for the
  three new requests. All JSON parsing and the new query strings are in
  `builds.py`. `get_recent_builds` stays untouched. `client.py` (661 of 750
  lines) stays at ≤ 726 lines after step 4 (budget in `step_4.md`).
- `get_builds_overview` and `get_executor_summary` have no `@log_function_call`.
  They raise `JenkinsError`, and the caller logs. The hub polls them every
  10 s, so a decorator would flood `hub.log` during a Jenkins outage.
- The cache is one small class: `LogCache(root).get(job_path, number, finished, fetch)`.
  - Writes are atomic: `save_log` to a temp file, then `os.replace`. A
    `PermissionError` from `os.replace` counts as success.
  - Reads are byte-exact (`newline=""`). Any `OSError` on read is a miss.
  - Files older than 14 days are deleted when the cache opens; files that
    can't be deleted are skipped.
  - A failed write never fails the read.
- File key: `quote(job_path, safe="") + f"_{number}.txt"`, so `A/B`
  (`A%2FB`) and `A_B` don't collide.
- The watch learns whether a build finished from the latest listing, which
  `list_builds()` stores; no `look_back()` signature change. `--inspect`
  uses no cache.
- `current_status(log_label, log_end, read, read_at=None)`: with
  `read_at=None`, behaviour is exactly as before. With `read_at`, the read
  also wins when `read_at > log_end`.

## Files

Created:

- `src/mcp_coder/jenkins_operations/console_log.py` (step 1)
- `src/mcp_coder/jenkins_operations/log_cache.py` (step 5)
- `tests/jenkins_operations/test_console_log.py` (step 1)
- `tests/jenkins_operations/build_helpers.py` (step 1; shared `BuildInfo`
  helper `watch_build`, so `tests/jenkins_operations/` imports no
  `tests.jenkins_tools` module)
- `tests/jenkins_operations/test_client_overview.py` (step 3)
- `tests/jenkins_operations/test_client_executors.py` (step 4)
- `tests/jenkins_operations/test_log_cache.py` (step 5)
- `tests/jenkins_tools/test_watch_log_cache.py` (step 6, new tests only)

Modified:

- `src/mcp_coder/jenkins_operations/executor.py` (steps 1, 2)
- `src/mcp_coder/jenkins_operations/builds.py` (steps 1, 3, 4)
- `src/mcp_coder/jenkins_operations/models.py` (steps 3, 4)
- `src/mcp_coder/jenkins_operations/client.py` (steps 3, 4)
- `src/mcp_coder/jenkins_operations/__init__.py` (step 4)
- `src/mcp_coder/jenkins_tools/watch.py` (steps 1, 6)
- `src/mcp_coder/jenkins_tools/watch_cli.py` (steps 1, 6)
- `src/mcp_coder/jenkins_tools/watch_labels.py` (steps 1, 6)
- `src/mcp_coder/jenkins_tools/watch_since.py`, `watch_issues.py`, `watch_prs.py` (step 1)
- `src/mcp_coder/workflow_utils/label_transitions.py`, `src/mcp_coder/cli/commands/set_status.py` (step 1, pointer comments / `__all__`)
- `.importlinter` (step 1)
- `tach.toml` (step 5): the `mcp_coder.jenkins_operations` module comment
  also names `utils.user_app_data` (used by `log_cache`); no `depends_on` change
- `tests/jenkins_operations/test_executor.py`, `test_builds.py`, `test_models.py`
- `tests/jenkins_tools/conftest.py`, `test_watch_labels.py`, `test_watch_labels_github.py`, `test_watch_issues.py`, `test_watch_since.py`, `test_watch_github.py`, `test_watch_list.py`, `test_watch_prs.py`, `test_watch_cli.py`
- `tests/workflow_utils/test_label_transitions.py`

## Deviation from the acceptance criteria

The issue says `tests/jenkins_tools/` changes only by the test moves /
repoints, the autouse cache fixture in `conftest.py` and the `fake_watch`
signature edits. This plan also adds one new file there,
`tests/jenkins_tools/test_watch_log_cache.py` (step 6).

Why: the criterion exists to show that Jenkins watch behaves as before,
so no existing watch test may be edited. That still holds: no existing test
body changes. The new file only adds tests of new behaviour: the watch reads
a finished log once through the cache, never caches a running build, and
gives identical output with and without a cache. These tests drive
`jenkins_tools.watch.watch()` and `watch_cli.main()`, so by the
test-layout rule they belong under `tests/jenkins_tools/`, not under
`tests/jenkins_operations/`. Keeping them in a separate file leaves every
existing `tests/jenkins_tools/` file within the allowed edits.

## Steps (one commit each)

1. Pure move to `jenkins_operations` (plus the allowed edits).
2. Build-name parser.
3. Builds overview query with `BuildInfo.label`.
4. Executor / queue summary (`ExecutorSummary` replaces `QueueSummary`).
5. Console-log cache module.
6. Jenkins watch uses the cache.
7. `current_status` with an optional read time.

## Checks (every step)

- `mcp__mcp-tools-py__run_format_code`, `run_pylint_check`, `run_mypy_check`, `run_ruff_check`
- `run_pytest_check` with `extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"]`
- `run_lint_imports_check`, `run_tach_check`, `run_vulture_check`
- `mcp__mcp-workspace__check_file_size` (limit 750)
