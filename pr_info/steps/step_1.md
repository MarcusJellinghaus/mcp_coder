# Step 1: `IgnoreLabel`, accessors, `epic` validation, `Epic` label (TDD)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> Write the tests first (they fail), then the implementation (they pass).
> Do not touch `define_labels.py` logic, `get_ignore_label_names()` or the numbered "Checks:" list in `validate_labels_config()`' docstring.
> Run `run_format_code`, pylint, mypy, the fast pytest set (`-n auto`, CLAUDE.md markers), lint-imports (`run_lint_imports_check`), tach (`run_tach_check`) and vulture (`run_vulture_check`); all must pass. One commit.

## Precondition

`src/mcp_coder/config/labels.json` `ignore_labels` contains `Overview`, `blocked`, `wait` and no `Epic`, and `label_config.py` has no `IgnoreLabel`. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/config/label_config.py`
- `src/mcp_coder/config/labels.json`
- `tests/config/test_label_config.py`
- `tests/workflow_utils/test_issue_helpers.py`
- `tests/cli/commands/test_define_labels_execute.py`

## WHAT

```python
@dataclass(frozen=True)
class IgnoreLabel:
    """One ignore_labels entry from labels.json."""
    name: str
    color: str
    description: str
    epic: bool = False

def get_ignore_label_specs(labels_config: dict[str, Any]) -> list[IgnoreLabel]: ...
def ignore_labels_by_name(labels_config: dict[str, Any]) -> dict[str, IgnoreLabel]: ...
def get_epic_label_names(labels_config: dict[str, Any]) -> list[str]: ...
```

`_validate_ignore_labels()`: new check, after the missing-fields check:

```python
if not isinstance(label.get("epic", False), bool):
    raise ValueError(f"Ignore label {ref} epic must be true or false")
```

Docstring of `_validate_ignore_labels()` gains: "`epic`, when present, must be a bool."

## HOW

- `from dataclasses import dataclass` in `label_config.py`. Place `IgnoreLabel` after `LabelLookups`, the accessors right after `get_ignore_label_names()`.
- Do not name anything `get_ignore_labels` (exists in `workflows/vscodeclaude/issues.py`).
- No new imports elsewhere in `src/`.

## ALGORITHM

```
get_ignore_label_specs:
    return [IgnoreLabel(l["name"], l["color"], l["description"], l.get("epic", False))
            for l in labels_config.get("ignore_labels", [])]
ignore_labels_by_name:
    return {spec.name.lower(): spec for spec in get_ignore_label_specs(cfg)}
get_epic_label_names:
    return [spec.name for spec in get_ignore_label_specs(cfg) if spec.epic]
```

## DATA

`labels.json` `ignore_labels` becomes (order `[Overview, Epic, blocked, wait]`; `Overview` description unchanged):

```json
{"name": "Overview", "color": "d4c5f9", "description": "Groups other issues; cannot be implemented by itself. Not processed by mcp-coder.", "epic": true},
{"name": "Epic", "color": "d4c5f9", "description": "Parent of sub-issues; cannot be implemented by itself. Not processed by mcp-coder.", "epic": true},
{"name": "blocked", ...unchanged, no epic key},
{"name": "wait", ...unchanged, no epic key}
```

Keep the file's existing multi-line formatting (one key per line).

## Tests (write first)

`tests/config/test_label_config.py` (import the new names from `mcp_coder.config.label_config`):

- `TestValidateLabelsConfig.test_invalid_ignore_labels_raise`: add row
  `[{"name": "wait", "color": "fbca04", "description": "d", "epic": "yes"}]` → match `r"Ignore label 'wait' epic must be true or false"`.
- `TestValidateLabelsConfig.test_ignore_label_epic_false_passes`: one ignore label with `"epic": False` validates.
- `TestBundledIgnoreLabels.test_names`: expects `["Overview", "Epic", "blocked", "wait"]` (update docstring).
- `TestBundledIgnoreLabels.test_epic_label_names`: `get_epic_label_names(bundled) == ["Overview", "Epic"]`.
- New class `TestIgnoreLabelSpecs` on an inline config
  (`Overview` with `"epic": True`, `blocked` without `epic`):
  - `get_ignore_label_specs()` returns `[IgnoreLabel("Overview", "d4c5f9", "d", True), IgnoreLabel("blocked", "d93f0b", "d")]`; `blocked.epic is False`.
  - Frozen and hashable: `setattr(spec, "name", "x")` inside `pytest.raises(dataclasses.FrozenInstanceError)` (use `setattr`, not `spec.name = "x"`, which mypy rejects as a read-only property); `hash(spec)` works.
  - `ignore_labels_by_name()` keys are `{"overview", "blocked"}` and values are the specs.
  - Parametrized over the three accessors: a config without `ignore_labels` returns an empty result (`not accessor({"workflow_labels": []})`).

`tests/workflow_utils/test_issue_helpers.py`:

- `test_bundled_epic_label_holds_issue`: load the bundled config (`load_labels_config(get_labels_config_path())`), assert
  `ignore_reason(make_issue_data(labels=["Epic"]), get_ignore_label_names(config)) == "Epic"`.

`tests/cli/commands/test_define_labels_execute.py`, in `TestExecuteDefineLabelsIgnoreLabels`:

- `test_bundled_config_creates_missing_epic(mock_resolve_dir, mock_manager_class, tmp_path, capsys)`:
  - Patch only `mcp_coder.cli.commands.define_labels.LabelsManager` and `...resolve_project_dir` (real `get_labels_config_path`, `load_labels_config`, `validate_labels_config`).
  - Load the bundled config in the test; `mock_manager.get_labels.return_value` = every workflow label and every ignore label except `Epic`, each as `{"name", "color", "description"}` copied from the config.
  - `result = execute_define_labels(_make_namespace(project_dir=str(tmp_path)))`.
  - Assert `result == 0`; `mock_manager.create_label.assert_called_once_with("Epic", "d4c5f9", <Epic description from config>)`; `mock_manager.update_label.assert_not_called()`; `mock_manager.delete_label.assert_not_called()`; `"Ignore labels: Created=1, Unchanged=3, Differs=0" in capsys.readouterr().out`.
