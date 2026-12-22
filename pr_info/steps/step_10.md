# Step 10 — `define-labels` on the model

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_10.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

`gh-tool define-labels` (create, init, validate, GitHub Actions) uses the model like every
other reader. Validation happens in the builder; the command keeps its two separate
messages for a missing file and for invalid JSON.

## WHERE

- `config/label_config.py` — `HubLabel`; `LabelCatalogue.hub_labels`; `favourite_labels` becomes a
  property derived from `hub_labels`; `StatusInfo.stale_timeout_minutes`.
- `cli/commands/define_labels.py` — `execute_define_labels` (lines ~161-249).
- `cli/commands/define_labels_actions.py` — delete `build_promotions`; `write_github_actions`.
- `cli/commands/define_labels_validation.py` — `validate_issues`.
- `config/label_config.py` — delete `get_promotions`, `get_ignore_status_label_names`,
  `get_ignore_label_specs` and `get_favourite_label_names` (last src users gone; the builder no longer
  calls `get_favourite_label_names` once `favourite_labels` is derived from `hub_labels`).

## WHAT

```python
@dataclass(frozen=True)
class HubLabel:
    """One hub_labels entry: a display marker, created by define-labels when missing."""
    name: str
    color: str
    description: str
    pinned: bool = False

class LabelCatalogue:
    hub_labels: tuple[HubLabel, ...] = ()       # file order, configured spelling
    @property
    def favourite_labels(self) -> frozenset[str]: ...   # casefolded names of pinned hub labels

class StatusInfo:
    stale_timeout_minutes: int | None = None

# cli/commands/define_labels_actions.py
def write_github_actions(project_dir: Path, labels: LabelCatalogue, dry_run: bool = False,
                         issue_conversation: bool = False) -> list[str]: ...
# cli/commands/define_labels_validation.py
def validate_issues(issues: list[IssueData], labels: LabelCatalogue, issue_manager: IssueManager,
                    dry_run: bool = False) -> ValidationResults: ...
```

## HOW

- `execute_define_labels`:
  ```python
  try:
      labels = load_label_catalogue()
  except FileNotFoundError as exc:
      raise ValueError(f"Configuration file not found: {exc}") from exc
  except json.JSONDecodeError as e:
      raise ValueError(f"Invalid JSON in configuration file: {e}") from e
  ```
  A rule break raises `ValueError` from the builder (as `validate_labels_config` did); remove the explicit
  `validate_labels_config(...)` call and the "No label with 'default: true'" branch (the builder guarantees it).
- Workflow labels: `[(s.name, s.color, s.description) for s in labels.statuses.values()]`;
  create-only: `[(x.name, x.color, x.description) for x in (*labels.ignore_labels, *labels.hub_labels)]`;
  default: `labels.default_status`; names: `set(labels.statuses)`.
- `write_github_actions`: `default_label = labels.default_status`; `promotions = list(labels.promotions())`;
  `ignore_status = [s.name for s in labels.ignore_labels if s.ignore_status]` bound once and passed to both
  generators; `labels.by_id(i).name` for `COMMAND_SOURCE_LABEL_IDS` / `COMMAND_TARGET_LABEL_IDS`.
- `validate_issues`: `info = labels.status(label_name)`; `info.category == "bot_busy"`, `info.stale_timeout_minutes`.
- Builder: `_status_info` reads `stale_timeout_minutes`; `_validate_shape` requires it to be an int (not bool) when present;
  hub labels are built as `HubLabel` (validation already covers them); `favourite_labels` property =
  `frozenset(h.name.casefold() for h in self.hub_labels if h.pinned)`.

## ALGORITHM

none beyond the lookups above.

## DATA

The `(name, color, description)` tuples passed to `apply_labels` are unchanged in content and order.

## TESTS

- `tests/config/test_label_catalogue.py`: `hub_labels` with configured spelling, colour, description and
  unpinned entries; `favourite_labels` still casefolded; `stale_timeout_minutes` read; non-int rejected.
  The step 6 test that compares `promotions()` with `get_promotions` asserts the expected tuples of the
  shipped file instead (`get_promotions` is deleted here).
- `tests/hub/core/rows/test_favourites.py:52`: `dataclasses.replace(make_catalogue(), favourite_labels=...)`
  fails once `favourite_labels` is a property; build the catalogue from config data with a pinned hub label
  (`hub_labels`) instead.
- `tests/config/test_hub_labels.py`: `get_favourite_label_names(config)` assertions become
  `catalogue_from_config(config).favourite_labels` (casefolded) or `hub_labels` names (configured spelling, file order).
- `tests/config/test_label_config_promotions.py`: `get_promotions` assertions move to `promotions()`.
- `tests/config/test_label_config_ignore.py`: its remaining `get_ignore_label_specs` /
  `get_ignore_status_label_names` assertions move to `ignore_labels` (the other helpers moved in step 4).
- `tests/cli/commands/test_define_labels.py`, `test_define_labels_actions.py`,
  `test_define_labels_analyse_auto.py`, `test_define_labels_config.py`, `test_define_labels_execute.py`,
  `test_define_labels_flag.py`, `test_define_labels_summary.py`, `test_define_labels_sync.py`,
  `test_define_labels_validation.py`, `tests/cli/commands/conftest.py`: pass catalogues built with
  `catalogue_from_config(...)`; patches of `load_labels_config` / `get_labels_config_path` become
  `define_labels.load_label_catalogue`. Keep the two error-message tests: the patched accessor raises
  `FileNotFoundError` / `json.JSONDecodeError` and the messages stay as today.
- `tests/config/test_issue_approve_skill_table.py`: `get_promotions(...)` → `load_label_catalogue().promotions()`;
  `get_ignore_status_label_names(...)` → `[s.name for s in labels.ignore_labels if s.ignore_status]`;
  `load_labels_config(get_labels_config_path())` → `load_label_catalogue()`. The raw loads only feed the two
  helpers deleted here, so all three change in this step; update the module docstring that names the helpers.
- Slow / integration tests: none (GitHub calls stay mocked).
