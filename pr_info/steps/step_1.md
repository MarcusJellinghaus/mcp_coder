# Step 1 — `flow` in `labels.json` and its validation

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> TDD: write the tests first, then the code. Do not touch hub code in this step.
> Run the checks listed below; all must pass. Produce one commit.

## WHERE

- `tests/config/test_label_config_flow.py` — **new**
- `src/mcp_coder/config/label_config.py` — add `_validate_flow`, call it from `validate_labels_config`
- `src/mcp_coder/config/labels.json` — add `"flow": <int>` to every `workflow_labels` entry
- `src/mcp_coder/config/labels_schema.md` — `flow` row in "Per-label Fields"
- `docs/hub/data-inventory/status-label.md` — `flow` row in the field table

## Tests first (`tests/config/test_label_config_flow.py`)

Model on `tests/config/test_label_config_attention.py` (reuse its `_minimal_workflow_label`
shape locally; labels need distinct `internal_id` / `name`, exactly one with `default: true`).

- `bool` value (`True`) → `ValueError` naming the label id and "flow".
- `str` value (`"10"`) → `ValueError`.
- Two labels without `failure` sharing a value → `ValueError` naming both ids.
- One failure label and one non-failure label sharing a value → `ValueError`.
- Two labels with `failure: true` sharing a value → passes.
- Distinct values, and labels with no `flow` at all → passes.
- Bundled file: every `workflow_labels` entry has `flow` (list the `internal_id`s missing it, assert empty).
- Bundled file passes `validate_labels_config(load_labels_config(get_labels_config_path()))`.

## WHAT

```python
def _validate_flow(labels: list[dict[str, Any]]) -> None:
    """Check ``flow``: an int (not bool); a value is shared only by failure labels.

    Raises:
        ValueError: naming the label id(s) and the value.
    """
```

## HOW

- Call `_validate_flow(labels)` in `validate_labels_config` right after `_validate_attention(labels)`.
- Add check `13. "flow", when present, is an int; labels sharing a value all have "failure": true`
  to the `validate_labels_config` docstring.

## ALGORITHM

```
by_value = {}
for label in labels with "flow":
    value = label["flow"]
    if isinstance(value, bool) or not isinstance(value, int): raise ValueError(f"Label '{id}': flow {value!r} must be an int")
    by_value.setdefault(value, []).append(label)
for value, group in by_value.items():
    if len(group) > 1 and not all(l.get("failure") for l in group): raise ValueError(f"Labels {ids} share flow {value}; only failure labels may share a value")
```

## DATA — `flow` values for `labels.json`

Add `"flow"` after `"category"` in each entry (keep all other keys and the entry order):

| `flow` | labels (by prefix of `name`) |
|---|---|
| 10, 20, 30, 40 | `status-01`, `status-01b`, `status-02`, `status-03` |
| 50 | every `status-03f*` (4 labels) |
| 60, 70, 80 | `status-04`, `status-14`, `status-14i` |
| 90 | every `status-14f*` (3) |
| 100, 110 | `status-05`, `status-06` |
| 120 | every `status-06f*` (7) |
| 130, 140, 150 | `status-07`, `status-17`, `status-17i` |
| 160 | every `status-17f*` (6) |
| 170, 180 | `status-08`, `status-09` |
| 190 | every `status-09f*` (3) |
| 200 | `status-10` |
| 210, 220, 230, 240 | `status-71`, `-72`, `-73`, `-74` |
| 250, 260, 270, 280 | `status-81`, `-82`, `-83`, `-84` |
| 290, 300, 310 | `status-91`, `status-99`, `status-99f` |

Every shared value (50, 90, 120, 160, 190) is shared only by `failure: true` labels.

## Docs

- `labels_schema.md`, after the `attention` row:
  `| \`flow\` | int | no | Position in the workflow; the hub's Status column sorts by it, ties by the name prefix. Only \`failure\` labels may share a value (one value per failure family, after its step). Labels without it sort after all labels with one. Not sent to GitHub. |`
- `status-label.md`: add a `flow` row after `attention`, filling the table's 14 columns in the
  style of the `attention` row (type `int`, optional; origin `labels.json`; validation
  `_validate_flow`; hub use: Status column sort order (R-14); status: exists).

## Checks

- `mcp__mcp-tools-py__run_pytest_check` with the unit filter from `.claude/CLAUDE.md` and
  `extra_args=["tests/config"]`.
- `run_mypy_check`, `run_ruff_check`; then `run_format_code`; commit with `git_commit(paths=[...])`.

Commit message: `feat(labels): add workflow position "flow" to labels.json`
