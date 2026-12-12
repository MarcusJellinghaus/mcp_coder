# Step 3 — Split `tests/config/test_label_config.py` (76 tests)

## LLM prompt
> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`).
> Do a pure move of whole top-level statements by hand, following the "Method used in every
> step" in the summary. Change nothing inside a moved statement. Do not touch any other step's
> files. Finish with all project checks passing, as one commit.

## Precondition
Collect-only on `tests/config/test_label_config.py` must report 76 tests before you edit
anything. If it reports a different number, write one line to `pr_info/.blocked.txt` and
stop.

## WHERE
- Modify `tests/config/test_label_config.py`.
- Create `tests/config/test_label_config_bundled.py`.
- Create `tests/config/test_label_config_ignore.py`.

## WHAT
**To `test_label_config_bundled.py`**, in original order: tests of the bundled `labels.json`
content, with their constants.
- `VALID_CATEGORIES`, `DEPRECATED_FIELDS`, `REQUIRED_LABEL_KEYS`, `REQUIRED_VSCODECLAUDE_KEYS`
- `test_bundled_labels_schema_validation`
- `test_pr_review_comments_label_definition`
- `test_pr_review_comments_description_mentions_alerts`
- `test_analysed_awaiting_blocker_label_definition`
- `ERROR_STATUS_IDS`, `test_error_statuses_have_vscodeclaude_commands`
- `test_pr_created_has_no_commands`
- `REVIEW_LABELS`, `REVIEW_FAILURE_IDS`
- `test_review_labels_present`
- `test_review_labels_mapped_by_lookups`
- `test_review_bot_busy_labels_have_stale_timeout`
- `test_review_failure_labels_shape`
- `test_open_tasks_label_recovery_command`
- `test_review_labels_config_validates`
- `test_only_pr_created_has_bots_follow_up`

**To `test_label_config_ignore.py`**, in original order:
- `class TestGetIgnoreLabelNames`
- `class TestBundledIgnoreLabels`
- `_SPEC_CONFIG: dict[str, Any]`
- `class TestIgnoreLabelSpecs`

**Stays in `test_label_config.py`:** the load and validate tests, the path test and the
module-level `# ruff: noqa: S324`.
- `test_load_bundled_labels_config` (a load test, despite its name)
- `test_load_labels_config_valid`
- `test_load_labels_config_missing_file`
- `test_load_labels_config_invalid_json`
- `test_load_labels_config_missing_workflow_labels_key` (it sits between the bundled tests;
  leave it where it is)
- `class TestValidateLabelsConfig`
- `_minimal_workflow_label() -> dict[str, Any]`
- `test_get_labels_config_path_takes_no_parameters`

## HOW
- New module docstrings:
  - `test_label_config_bundled.py`: `"""Tests for the content of the bundled labels.json."""`
  - `test_label_config_ignore.py`: `"""Tests for the ignore-label accessors of config/label_config.py."""`
- The docstring of `test_label_config.py` stays as it is.
- Do **not** copy `# ruff: noqa: S324` into the new files: it suppresses nothing.
- Imports: copy the full import block into both new files. Then run
  `run_ruff_fix(select=["F401"], target_directories=["tests/config"])` and the formatter.
- Under `tests/`, only the three files of this step may change (`pr_info/` is ignored). If any
  other file under `tests/` changed, write one line to
  `pr_info/.blocked.txt` and stop.

## ALGORITHM
```
create the two new files: docstring + copied import block
cut each listed statement from test_label_config.py, paste it into its destination in order
ruff F401 fix + format
collect-only over the 3 files == 76, else write one line to pr_info/.blocked.txt and stop
run the project's checks on the changed test files
```

## DATA
- Test count after the step: `test_label_config.py` + `test_label_config_bundled.py` +
  `test_label_config_ignore.py` = 76.
- Expected sizes: about 290, 305 and 115 lines.
