# Step 1 — Pure move of the watch helpers to `jenkins_operations`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> This step is a pure move under `.claude/knowledge_base/refactoring_principles.md`:
> move whole top-level statements unchanged. Change only imports, the
> `_log_label` → `log_label` rename, test references to moved symbols, stale
> names in docstrings, the build-helper swap in the moved tests (see Tests),
> and the extra edits listed below. Don't change logic or test bodies beyond that. Run all checks, then make exactly one commit.

## Precondition

`.importlinter` contains `[importlinter:contract:argparse_free_logic]`. If it
doesn't, write one line to `pr_info/.blocked.txt` and stop.

## TDD note

There is no new behaviour, so no new tests. The moved tests are the safety
net. The test count must be the same before and after (compare
`run_pytest_check` counts).

## WHERE / WHAT — source moves

`src/mcp_coder/jenkins_operations/executor.py` (add `import re`), below `LABEL_SEPARATOR`:

- `_SEP = LABEL_SEPARATOR`, with its comment from `watch_labels.py`. Define it once here.
- `GROUP_NAME` from `jenkins_tools/watch_since.py`.
- `BUILD_NAME` from `jenkins_tools/watch_labels.py`.
- `def issue_pattern(issue: int, repo: str | None) -> re.Pattern[str]` from `jenkins_tools/watch_issues.py`.

`src/mcp_coder/jenkins_operations/builds.py` (add `timedelta` to the datetime import):

- `def changed_builds(previous: list[BuildInfo], current: list[BuildInfo]) -> list[BuildInfo]` from `watch_issues.py`.
- `def build_end(build: BuildInfo) -> datetime | None` from `watch_labels.py`.

`src/mcp_coder/jenkins_operations/console_log.py` (new). Module docstring:
the label-from-log parser and the status merge of Jenkins watch. Order in
the file:

1. `LABEL_CHANGE`, with its comment, from `workflow_utils/label_transitions.py`.
   It must come before `LOG_PATTERNS`, which uses `LABEL_CHANGE.pattern` at
   import time.
2. From `watch_labels.py`: `_TS`, `IGNORED`, `SECTION_START`, `SECTION_END`,
   `LOG_PATTERNS`, `LogMatch`, `watch_log_filename`, `command_section`,
   `scan_log`, `label_change`, `new_label`.
3. `def log_label(text: str) -> str | None`: `watch_since._log_label` moved
   and renamed (private → public).
4. From `watch_labels.py`: `IssueRead`, `status_labels`, `current_status`.

Imports for `console_log.py`: `re`, `dataclass`, `datetime`, and
`from .executor import BUILD_NAME, SECTION_END_MARKER, SECTION_START_MARKER`.
Nothing from `config`, `workflow_utils`, `mcp_workspace_*` or `argparse`.

Stays in `jenkins_tools`: `inspect_log`, `MAX_*`, `KEEP_WATCHING`, `Labels`,
`load_labels`, `decide`, `next_commands`, `timeout_result`,
`CACHE_FRESH_MINUTES`, `GitHubReadError`, `ignored_names`, `_parse_time`,
`read_issues`, `GitHubCheck`, `github_setup`, `list_line`, `describe`,
`entry_of`.

## HOW — callers to repoint (no re-exports)

- `jenkins_tools/watch_labels.py`: import `LOG_PATTERNS`, `IssueRead`,
  `command_section`, `label_change`, `new_label`, `scan_log`,
  `watch_log_filename` from `mcp_coder.jenkins_operations.console_log`. Drop
  the `LABEL_CHANGE`, `LABEL_SEPARATOR`, `SECTION_*_MARKER` and `BuildInfo`
  imports and `import re` if they become unused. In the module docstring,
  replace only the stale names.
- `jenkins_tools/watch_since.py`: `build_end` from `jenkins_operations.builds`,
  `log_label` from `jenkins_operations.console_log`, `GROUP_NAME` from
  `jenkins_operations.executor` (`look_back` still uses it). Remove the
  `_SEP` and `GROUP_NAME` definitions and the `LABEL_SEPARATOR` import. The call `_log_label(log)`
  becomes `log_label(log)`. Keep `Labels` from `.watch_labels`.
- `jenkins_tools/watch_issues.py`: `GROUP_NAME` from `jenkins_operations.executor`,
  `IssueRead` from `jenkins_operations.console_log`. Remove `issue_pattern`
  and `changed_builds`. In the module docstring, replace only the stale
  names ("Also holds the build helpers …").
- `jenkins_tools/watch_prs.py`: `IssueRead`, `status_labels` from `jenkins_operations.console_log`.
- `jenkins_tools/watch.py`: `changed_builds`, `build_end` from
  `jenkins_operations.builds`; `current_status` from
  `jenkins_operations.console_log`. Also replace the module-docstring
  mention "see mcp_coder.jenkins_tools.watch_labels" with the new home of
  the scan.
- `jenkins_tools/watch_cli.py`: `issue_pattern` from `jenkins_operations.executor`.

## Extra edits allowed in this commit (issue #1567)

- `workflow_utils/label_transitions.py`: remove `LABEL_CHANGE` and its
  comment, drop `"LABEL_CHANGE"` from `__all__`, drop `import re`. Above the
  `"Successfully updated issue #%s label: %s → %s"` log call, add
  `# Parsed by jenkins_operations.console_log.LABEL_CHANGE: change both together.`
- `cli/commands/set_status.py`: the same pointer comment above the
  `"Updated issue #%s to %s"` log call.
- `.importlinter`: add `    mcp_coder.jenkins_operations` to `source_modules`
  of `argparse_free_logic`.

## Tests — moves and repoints

New `tests/jenkins_operations/test_console_log.py`. Import
`from mcp_coder.jenkins_operations import console_log as labels`, so the
moved bodies keep `labels.X`.

- From `tests/jenkins_tools/test_watch_labels.py`, move:
  - tests: `test_scan_log_finds_errors_warnings_and_deciding_lines`,
    `test_scan_log_ignores_ordinary_lines`,
    `test_scan_log_ignores_jenkins_text_finder_lines`,
    `test_command_section_uses_the_run_time_markers`,
    `test_command_section_runs_to_the_end_without_an_end_marker`,
    `test_command_section_is_none_without_a_start_marker`,
    `test_scan_log_limits_to_a_line_range`, `test_log_filename`,
    `test_section_markers_match_marker_lines`,
    `test_section_markers_skip_the_echoed_script_source`,
    `test_handoff_lines_are_decisions_not_warnings`,
    `test_label_change_is_the_last_one_in_the_log`,
    `test_scan_log_classifies_both_label_emitters_as_decisions`,
    `test_new_label_is_the_label_the_change_ends_on`,
    `test_scan_log_reads_output_and_info_lines`,
    `test_scan_log_ignores_plain_output_lines`,
    `test_scan_log_ignores_text_finder_lines_with_a_timestamp`,
    `test_command_section_finds_timestamped_markers`,
    `test_status_labels_keeps_only_status_labels`;
  - constants: `EXECUTOR_LOG`, `SAVED_AT`, `TIMESTAMPS`, `INFO_LINE`.
- From `tests/jenkins_tools/test_watch_labels_github.py`: `test_current_status`
  with its helpers `_read`, `LOG`, `READ`.
  - `_read` builds `IssueRead` (import it directly).
  - The parametrize entry `labels.build_end(_build(None))` becomes
    `build_end(watch_build(1, duration_ms=None))`; `build_end` from
    `mcp_coder.jenkins_operations.builds`, `NOW` and `watch_build` from
    `tests.jenkins_operations.build_helpers` (below). No copy of `_build`.
- From `tests/workflow_utils/test_label_transitions.py`: class
  `TestLabelChangePattern` and `LOG_PREFIXES`. Remove `LABEL_CHANGE` from
  that file's import; `test_console_log.py` imports it from
  `mcp_coder.jenkins_operations.console_log`.

New test helper module `tests/jenkins_operations/build_helpers.py` (a plain
module like `integration_fixtures.py`, no tests). It holds the one
`BuildInfo` helper the moved tests share, so no test under
`tests/jenkins_operations/` imports a `tests.jenkins_tools` module:

```python
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
JOB = "Windows-Agents/Executor"

def watch_build(
    number: int, status: str = "success", name: str | None = None,
    duration_ms: int | None = None,
) -> BuildInfo:
    """A BuildInfo of JOB started at NOW; name defaults to "repo - #43 - implement - #<number>"."""
```

Append to the existing `tests/jenkins_operations/test_builds.py` (no new
test file; its `_build` raw-dict helper stays as it is, the moved tests use
`watch_build`), importing `build_end`, `changed_builds` from
`mcp_coder.jenkins_operations.builds` and `NOW`, `watch_build` from
`tests.jenkins_operations.build_helpers`:

- `test_build_end` from `test_watch_labels_github.py`:
  `_build(90_000)` / `_build(None)` → `watch_build(1, duration_ms=90_000)` /
  `watch_build(1)`.
- `test_changed_builds_reports_new_builds_and_status_changes` and
  `test_renamed_build_is_not_a_change` from `test_watch_issues.py`:
  `build(...)` → `watch_build(...)` (same arguments).
- References `labels.build_end` and `watch_issues.changed_builds` become
  `build_end` and `changed_builds`.
- These helper swaps are the only edits to the moved test bodies; the
  assertions stay unchanged.

Append to `tests/jenkins_operations/test_executor.py`, importing
`from mcp_coder.jenkins_operations import executor`:

- `test_build_name_pattern_is_unchanged` (`test_watch_labels.py`).
- `test_group_name_pattern_is_unchanged` (`test_watch_since.py`).
- `test_issue_pattern_text_is_unchanged` (`test_watch_issues.py`).
- References become `executor.BUILD_NAME`, `executor.GROUP_NAME`,
  `executor.issue_pattern`.

Repoints in the files that stay:

- `test_watch_labels.py`: import `EXECUTOR_LOG` and `SAVED_AT` from
  `tests.jenkins_operations.test_console_log`. `labels.IssueRead` →
  `IssueRead` from `mcp_coder.jenkins_operations.console_log`.
- `test_watch_labels_github.py`: `labels.IssueRead` → `IssueRead` (same import).
  Remove helpers that are no longer used.
- `test_watch_github.py`, `test_watch_list.py`, `test_watch_prs.py`:
  `IssueRead = watch_labels.IssueRead` →
  `from mcp_coder.jenkins_operations.console_log import IssueRead`. Drop the
  `watch_labels` import if it becomes unused.
- `test_watch_cli.py`: `EXECUTOR_LOG` from `tests.jenkins_operations.test_console_log`.
- Use `mcp__mcp-workspace__search_files` for `watch_labels\.|watch_since\.GROUP_NAME|watch_issues\.(issue_pattern|changed_builds)`
  to find any reference left.

## Verify

- Compact diff (`mcp__mcp-workspace__git` diff): only moves, imports and the
  allowed edits.
- Same test count as before the step.
- `run_lint_imports_check` passes, including `argparse_free_logic` and
  `jenkins_independence`. `run_tach_check`, `run_vulture_check`, pylint,
  mypy and pytest (fast set) pass.

## Commit

`refactor(jenkins): move pure watch helpers to jenkins_operations`
