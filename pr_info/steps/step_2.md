# Step 2 — Status column sorts in workflow order

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> Step 1 is done (`flow` exists in `labels.json`). TDD: tests first, then code.
> Run the checks listed below; all must pass. Produce one commit.

## Precondition

Every entry in `src/mcp_coder/config/labels.json` `workflow_labels` has `flow`. If not,
write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/labels.py` — `StatusInfo.flow`, `_status_info`
- `src/mcp_coder/hub/core/columns/basic.py` — `_status_sort`
- `tests/hub/core/test_labels.py`, `tests/hub/core/columns/test_basic.py`
- `docs/hub/data-model.md` — §4.3 "Fields the hub reads"

## Tests first

`tests/hub/core/test_labels.py`:
- `catalogue_from_config` with one entry carrying `"flow": 50` → `info.flow == 50`;
  an entry without `flow` (e.g. `CONFIG`) → `info.flow is None`.

`tests/hub/core/columns/test_basic.py`:
- Update `test_status_column` expected sort keys (the fixture catalogue has no `flow`):
  `KNOWN` → `(2, 0, "03")`, `NO_STATUS` / `TWO_LABELS` → `(0, 0, "")`, `BUSY` / `CONTEXT` → `(2, 0, "01")`.
- `test_status_sort_keeps_label_order` stays as is (must still pass).
- New `test_status_sort_follows_the_workflow_descending`: one `make_row(status=info)` per
  status of `load_label_catalogue()`, sorted by `STATUS_COLUMN.sort_key` with
  `reverse=True`; assert `[row.status.short for row in ordered]` equals:

```python
[
    "99f", "99", "91", "84", "83", "82", "81", "74", "73", "72", "71", "10",
    "09f-timeout", "09f-mcp", "09f", "09", "08",
    "17f-timeout", "17f-tasks", "17f-mcp", "17f-ci-unknown", "17f-ci", "17f", "17i", "17", "07",
    "06f-timeout", "06f-prep", "06f-nochange", "06f-mcp", "06f-ci", "06f-blocked", "06f", "06", "05",
    "14f-timeout", "14f-mcp", "14f", "14i", "14", "04",
    "03f-timeout", "03f-prereq", "03f-mcp", "03f", "03", "02", "01b", "01",
]
```

- New `test_status_without_flow_sorts_after_flow`: a catalogue from a config with
  `status-99:a` (`"flow": 5`) and `status-01:b` (no `flow`, `default: true`); ascending over
  `[row 01, row 99, row without status]` gives texts `["", "99:a", "01:b"]`.

## WHAT

```python
# hub/core/labels.py
@dataclass(frozen=True)
class StatusInfo:
    ...
    # labels.json "flow": workflow position; None when the label has none
    flow: int | None = None

# hub/core/columns/basic.py
def _status_sort(row: RowView) -> tuple[int, int, str]:
    """Return the workflow-order key: no status first, then ``flow``, then labels without it."""
```

## HOW

- `_status_info`: add `flow=entry.get("flow"),` — no type guard (bundled file, validated in step 1).
- `STATUS_COLUMN.sort_key=_status_sort` unchanged.

## ALGORITHM

```
status = row.status
if status is None: return (0, 0, "")
if status.flow is None: return (2, 0, status.short)
return (1, status.flow, status.short)
```

## DATA

Sort key `tuple[int, int, str]` for every row; ascending: no status, labels by `flow`
then `short`, labels without `flow` by `short`.

## Docs

`docs/hub/data-model.md` §4.3 table, after `attention`:
`| \`flow\` | \`int\`, optional | \`StatusInfo.flow\`; Status column sort: by \`flow\`, then prefix; without \`flow\` after all others |`

## Checks

- `run_pytest_check` with the unit filter and
  `extra_args=["tests/hub/core/test_labels.py", "tests/hub/core/columns"]`.
- `run_mypy_check`, `run_ruff_check`; `run_format_code`; `git_commit(paths=[...])`.

Commit message: `feat(hub): sort the Status column in workflow order`
