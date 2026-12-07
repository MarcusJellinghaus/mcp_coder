# Step 1 — Label catalogue: `failure`, `session_eligible`, `ignore_specs`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`), then issue #1576 (Scope → Priority, Holds).
> First run the precondition check below. Then implement this step test-first: write the tests, see them fail, implement, and run format, pylint, mypy and the fast unit tests.
> Commit once (tests + code) with message `feat(hub): status failure/session-eligible flags and ignore-label specs on the catalogue`.

## Precondition (first implement check)

- `mcp_coder.mcp_workspace_github.IssueData` must declare `sub_issues`, `blocked_by` and `parent`. Check with `get_library_source("mcp_workspace.github_operations.issues.types.IssueData")`.
- `run_pytest_check(markers=["hub_ui_integration"], extra_args=["-n", "auto", "tests/hub/ui/test_qt_smoke.py"])` must pass.
- If either fails: write one line to `pr_info/.blocked.txt` naming the failed check, and stop.

## WHERE

- `src/mcp_coder/hub/core/labels.py`
- `tests/hub/core/test_labels.py`
- `tests/hub/conftest.py` (`CATALOGUE_CONFIG`)

## WHAT

```python
@dataclass(frozen=True)
class StatusInfo:
    ...                                  # existing fields unchanged
    attention: AttentionLevel | None = None
    failure: bool = False                # labels.json "failure": true
    session_eligible: bool = False       # non-empty vscodeclaude.commands

@dataclass(frozen=True)
class LabelCatalogue:
    statuses: Mapping[str, StatusInfo]
    default_status: str | None
    ignore_labels: tuple[str, ...] = ()
    ignore_specs: Mapping[str, IgnoreLabel] = field(default_factory=dict)
    # keys lower-cased; look up with label.lower()
```

## HOW

- `_status_info`:
  - `failure=bool(entry.get("failure", False))`
  - `session_eligible=bool((entry.get("vscodeclaude") or {}).get("commands"))`
- `catalogue_from_config`: `ignore_specs=ignore_labels_by_name(dict(config))`.
- Import `IgnoreLabel` and `ignore_labels_by_name` from `mcp_coder.config.label_config`. The module stays a leaf: nothing from `hub.core`.
- `tests/hub/conftest.py` `CATALOGUE_CONFIG`:
  - Give `status-01:created` and `status-04:plan-review` a `"vscodeclaude": {"commands": ["/x"]}`.
  - Add one failure status, e.g. `status-06f:implementation-failed` (`internal_id` `implementation_failed`, `category` `human_action`, `"failure": true`, `vscodeclaude.commands` set).
  - `ignore_labels`: `Epic` (epic true), `Overview` (epic true), `wait` (epic false). Each needs `name`, `color`, `description`.
  - Keep `make_catalogue()`'s docstring accurate.
- Check that existing tests counting statuses (e.g. `test_scale.STATUS_NAMES`, `test_fixtures.test_catalogue_fixture`) still pass. Adjust a pin only where it counts the fixture labels.

## DATA

- `catalogue.status("status-06f:…").failure is True`.
- `catalogue.status("status-01:created").session_eligible is True`.
- `catalogue.ignore_specs["epic"].epic is True`.

## Tests (`tests/hub/core/test_labels.py`)

- Parametrised over entries:
  - `failure` absent → False, true → True;
  - `vscodeclaude` absent / `commands: []` / `commands: ["/a"]` → False / False / True.
- `ignore_specs`:
  - keyed lower-case and carrying `color`, `description`, `epic`;
  - empty when the config has no `ignore_labels`.
- `load_label_catalogue()`:
  - the bundled `Epic` and `Overview` specs have `epic=True`;
  - `status-99:merged` (no commands) is not session-eligible.
