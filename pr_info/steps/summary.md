# Summary — #1516 define-labels: create ignore labels and match them case-insensitively

## Goal

1. `gh-tool define-labels` creates the ignore labels (`Overview`, `blocked`, `wait`)
   that are missing on GitHub. It never updates or deletes an existing one.
2. Every reader of the ignore list compares label names ignoring case, so an issue
   labelled `Blocked` is skipped everywhere (coordinator, issue-stats, PR-health,
   vscodeclaude new sessions, restart and assessment).

## Architectural / design changes

- **Schema:** `ignore_labels` in the bundled `labels.json` changes from a list of
  strings to a list of `{name, color, description}` objects (colors without `#`,
  like `workflow_labels`). `labels.json` is bundled only, so the string form gets no
  backward compatibility.
- **One accessor:** `get_ignore_label_names(config) -> list[str]` in
  `config/label_config.py` is the only way code reads ignore-label names. It
  tolerates a missing `ignore_labels` key and returns names in configured case.
- **Case-insensitive readers:** every reader builds `{n.lower() for n in names}`
  and checks `label.lower()` of each issue label against it. No new shared matcher;
  vscodeclaude reuses its existing `get_matching_ignore_label`.
- **Validation:** `validate_labels_config` also checks ignore labels (required
  fields, GitHub length limits, names unique ignoring case). Missing key stays valid.
- **Sync inside `apply_labels`:** a new keyword-only parameter
  `ignore_labels: list[tuple[str, str, str]] | None = None`. A new pure function
  `calculate_ignore_label_changes()` diffs them against the single `get_labels()`
  result. Its result keys (`ignore_created`, `ignore_unchanged`, `ignore_differs`)
  are merged into `apply_labels`' returned `dict[str, list[str]]`, only when the
  parameter is not `None`. Creates run after the workflow-label
  create/update/delete. A `{}` result from `create_label` is an error (exit 1).
- **Summary:** `format_validation_summary` prints
  `  Ignore labels: Created=N, Unchanged=N, Differs=N` directly after
  `Labels synced:` when `ignore_created` is in the dict.
- **Unchanged on purpose:** `calculate_label_changes` (exact-case, deletes only
  `status-*`), the workflow-label create loop's `{}` gap (out of scope),
  `filter_ignored_issues(issues, list[str])` signature, `get_ignore_labels()` as a
  test seam, `command_catalog.py` wording (optional in the issue; skipped).

## Files

### Modified — source
- `src/mcp_coder/config/labels.json` — `ignore_labels` object form
- `src/mcp_coder/config/label_config.py` — `get_ignore_label_names`, ignore-label validation
- `src/mcp_coder/cli/commands/coordinator/core.py` — both eligibility functions
- `src/mcp_coder/cli/commands/coordinator/issue_stats.py` — config read, `filter_ignored_issues`
- `src/mcp_coder/workflows/pr_health/checks.py` — `check_pr_health`
- `src/mcp_coder/workflows/vscodeclaude/issues.py` — `get_ignore_labels`, `_is_issue_eligible`, `_filter_eligible_vscodeclaude_issues`
- `src/mcp_coder/cli/commands/define_labels.py` — `calculate_ignore_label_changes`, `apply_labels`, `_log_dry_run_changes`, `format_validation_summary`, `execute_define_labels`
- `src/mcp_coder/cli/gh_parsers.py` — define-labels argparse description

### Modified — tests
- `tests/config/test_label_config.py`
- `tests/cli/commands/conftest.py` (unused `mock_labels_config` → object form)
- `tests/cli/commands/coordinator/test_core_eligibility.py`
- `tests/cli/commands/coordinator/test_issue_stats.py`
- `tests/cli/commands/coordinator/test_issue_stats_cli.py`
- `tests/workflows/pr_health/test_checks_selection.py`
- `tests/workflows/vscodeclaude/test_issues.py`
- `tests/workflows/vscodeclaude/test_issues_eligibility.py`
- `tests/cli/commands/test_define_labels_format.py`
- `tests/cli/commands/test_define_labels_execute.py`

### Created — tests
- `tests/cli/commands/test_define_labels_ignore.py`

### Modified — docs
- `src/mcp_coder/config/labels_schema.md`
- `docs/getting-started/label-setup.md`
- `docs/cli-reference.md`
- `docs/repository-setup/github.md`

## Steps

1. `step_1.md` — schema, accessor, validation, all readers case-insensitive (one commit: readers must switch together)
2. `step_2.md` — ignore-label sync in `define-labels` + summary line
3. `step_3.md` — docs and argparse description
