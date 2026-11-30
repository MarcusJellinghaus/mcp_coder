# Step 1 — Ignore-label schema, accessor, validation, case-insensitive readers

One commit. Schema and all readers change together: a reader still doing
`set(labels_config["ignore_labels"])` over the new dicts raises (`unhashable type`).

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement Step 1
> only, test first: write the tests listed below, see them fail, then change the
> code. Keep changes minimal (KISS). Run pylint, mypy and the fast pytest suite
> (`-n auto`, integration markers excluded) until all pass, run the formatter, and make
> exactly one commit.

## WHERE

- `src/mcp_coder/config/labels.json`
- `src/mcp_coder/config/label_config.py`
- `src/mcp_coder/cli/commands/coordinator/core.py`
- `src/mcp_coder/cli/commands/coordinator/issue_stats.py`
- `src/mcp_coder/workflows/pr_health/checks.py`
- `src/mcp_coder/workflows/vscodeclaude/issues.py`
- Tests: see "Tests (write first)"

## WHAT

### `labels.json`

```json
"ignore_labels": [
  {"name": "Overview", "color": "d4c5f9", "description": "Groups other issues; cannot be implemented by itself. Not processed by mcp-coder."},
  {"name": "blocked", "color": "d93f0b", "description": "Blocked, e.g. by another issue. Not processed by mcp-coder."},
  {"name": "wait", "color": "fbca04", "description": "Parked on purpose; not processed by mcp-coder until removed."}
]
```

### `label_config.py`

```python
def get_ignore_label_names(labels_config: dict[str, Any]) -> list[str]:
    """Return ignore-label names in configured case; [] when the key is absent."""
    return [label["name"] for label in labels_config.get("ignore_labels", [])]
```

`validate_labels_config(labels_config)` — same signature; append ignore-label
checks after the workflow-label checks and list them in the docstring.

ALGORITHM (ignore-label part):
```
seen = set()
for index, label in enumerate(labels_config.get("ignore_labels", [])):
    ref = f"'{label['name']}'" if "name" in label else f"at index {index}"
    missing = [k for k in ("name", "color", "description") if k not in label]
    if missing: raise ValueError(f"Ignore label {ref} is missing: {', '.join(missing)}")
    name length > 50 / description length > 100 -> ValueError naming 'name' + length + GitHub limit
    if name.lower() in seen: raise ValueError(f"Duplicate ignore label name '{name}' (case-insensitive)"); seen.add(name.lower())
```

### Readers — same pattern everywhere

```python
ignore = {name.lower() for name in get_ignore_label_names(labels_config)}
...
if any(label.lower() in ignore for label in issue["labels"]):  # skip issue
```

- `coordinator/core.py`: `_filter_eligible_issues` and `get_eligible_issues` replace
  `ignore_labels_set = set(labels_config.get("ignore_labels", []))` and
  `issue_labels & ignore_labels_set` with the pattern above. Import
  `get_ignore_label_names` from `....config.label_config`.
- `coordinator/issue_stats.py`:
  - `filter_ignored_issues(issues, ignore_labels: list[str])` — signature unchanged;
    `ignore_set = {label.lower() for label in ignore_labels}` and compare
    `label.lower()`. Docstring: "compared ignoring case".
  - `execute_coordinator_issue_stats` (around line 315):
    `ignore_labels = get_ignore_label_names(labels_config)` — the existing log line
    then prints names.
- `pr_health/checks.py` `check_pr_health`: `ignore` becomes the lowercase set;
  condition `not any(label.lower() in ignore for label in issue["labels"])`.
- `vscodeclaude/issues.py`:
  - `get_ignore_labels()` stays (test seam):
    `return {name.lower() for name in get_ignore_label_names(_load_labels_config())}`.
  - `_filter_eligible_vscodeclaude_issues`: build `ignore_labels_set` as the
    lowercase set from the already loaded `labels_config`.
  - `_is_issue_eligible`: replace `issue_labels & ignore_labels_set` with
    `get_matching_ignore_label(issue["labels"], ignore_labels_set)`; docstring:
    "Set of lowercase ignore label names".

## DATA

- `get_ignore_label_names` → `list[str]`, e.g. `["Overview", "blocked", "wait"]`.
- `get_ignore_labels()` → `set[str]` of lowercase names (unchanged contract).
- `validate_labels_config` → `None` or `ValueError`.

## Tests (write first)

Reader fixtures only need `{"name": ...}` per ignore label (readers read only the
name); use full objects where validation runs.

- `tests/config/test_label_config.py`
  - `get_ignore_label_names`: returns configured case; missing key → `[]`.
  - Bundled config: ignore names are `["Overview", "blocked", "wait"]`; each has
    `name`, `color`, `description`; color is 6 hex chars without `#`
    (`len == 6`, `int(color, 16)`); `validate_labels_config` passes.
  - `TestValidateLabelsConfig`, one parametrised test on a minimal valid
    workflow config plus a bad `ignore_labels`, asserting the message:
    missing `description` (named by `'wait'`), missing `name` (named by
    `index 0`), name 51 chars, description 101 chars, duplicates
    `blocked` / `Blocked`.
  - Config without `ignore_labels` and with `[]` passes; name 50 / description
    100 passes.
- `tests/cli/commands/coordinator/test_core_eligibility.py`: line-78 fixture →
  `[{"name": "Overview"}]`; add one test per function (`_filter_eligible_issues`,
  `get_eligible_issues`) where an issue labelled `Blocked` with a bot_pickup label
  is excluded while config has `{"name": "blocked"}`.
- `tests/cli/commands/coordinator/test_issue_stats.py`: `filter_ignored_issues`
  with `["blocked"]` drops an issue labelled `Blocked`.
- `tests/cli/commands/coordinator/test_issue_stats_cli.py`: fixture at line 135 →
  object form; existing assertions keep passing.
- `tests/workflows/pr_health/test_checks_selection.py`: add
  `test_issue_with_ignore_label_in_other_case_is_not_checked` (labels
  `["status-10:pr-created", "Blocked"]`), uses the bundled config like its
  neighbours. Existing positive tests (`test_unassigned_issue_is_checked`) must
  keep passing — they catch a missed reader.
- `tests/workflows/vscodeclaude/test_issues.py`: `TestGetIgnoreLabels` fixtures →
  object form (`[{"name": "Overview"}, {"name": "BLOCKED"}, ...]`).
- `tests/workflows/vscodeclaude/test_issues_eligibility.py`: string-list fixtures
  (lines 26, 143, 198) → object form; add a `_filter_eligible_vscodeclaude_issues`
  test where an assigned human_action issue labelled `Blocked` is excluded.
- `tests/cli/commands/conftest.py`: unused `mock_labels_config` →
  `"ignore_labels": [{"name": "Overview", "color": "d4c5f9", "description": "..."}]`.

## Done when

- `search_files` for `get("ignore_labels"` in `src/` finds only
  `label_config.py`.
- pylint, mypy and the fast pytest suite pass.
