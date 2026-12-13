# Step 2 — Hub status switch: catalogue lookup, `StatusContributor`, Status column

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`: add
`LabelCatalogue.ignore_status_label`, make `StatusContributor` leave the status empty
and set the `IGNORED_STATUS` cell for issues with an `ignore_status` label, and let the
Status column show that label. Update D-20. Tests first, then code. One commit.

## WHERE
- `src/mcp_coder/hub/core/labels.py`
- `src/mcp_coder/hub/core/assess/status.py`
- `src/mcp_coder/hub/core/columns/basic.py`
- `docs/hub/open-decisions.md` (D-20 row)
- `tests/hub/core/test_labels.py`, `tests/hub/core/assess/test_status.py`,
  `tests/hub/core/columns/test_basic.py`
- `tests/hub/core/assess/test_ignore_status.py` (new)

## WHAT
```python
# labels.py
class LabelCatalogue:
    def ignore_status_label(self, labels: Iterable[str]) -> IgnoreLabel | None:
        """Return the first ignore_status label (labels.json order) on the issue,
        ``name`` as written on the issue; ``None`` without one."""

# assess/status.py
IGNORED_STATUS: CellKey[IgnoreLabel] = CellKey("ignored_status")
"""The issue's ignore_status label; set instead of a status."""
```

## HOW
- `labels.py` stays a leaf: only `dataclasses.replace` and `IgnoreLabel` (already imported).
- `StatusContributor.contribute`: right after `issue is None` return, call
  `ctx.labels.ignore_status_label(issue["labels"])`. On a match: `draft.set_cell(IGNORED_STATUS, spec)`
  and skip the status-label block (no pending label, no attention). Assignment and
  `ASSIGNEES` are set in both cases.
- `columns/basic.py` — import `IGNORED_STATUS` from `..assess.status`:
  - `_status_text`: after the `row.status` branch, return `ignored.name` when the cell is set.
  - `_status_chip`: `#{ignored.color}` when the cell is set.
  - `_status_tip`: `ignored.description` when the cell is set.
  - `_status_sort` unchanged (status `None` → no-status bucket); `filter_values` follows `_status_text`.
- D-20: add that `Epic` and `Overview` also carry `"ignore_status": true`; their
  `status-*` label is kept but ignored; the Status cell shows the label name.

## ALGORITHM
```
on_issue = {label.lower(): label for label in labels}
for key, spec in self.ignore_specs.items():        # file order
    if spec.ignore_status and key in on_issue:
        return replace(spec, name=on_issue[key])
return None
```

## DATA
- `IGNORED_STATUS` cell value: `IgnoreLabel(name=<as on issue>, color, description, epic, ignore_status=True)`.
- Row: `status=None`, `category=None`; `draft.status_labels == ()`.

## Tests (write first)
- `test_labels.py`: first match in file order when an issue has `Epic` and `Overview`
  (config with both flagged); case kept as written (`epic` → `"epic"`); `None` for `wait` only.
- `test_status.py`: `Epic` + `status-10`-like label → status/category `None`,
  `status_labels == ()`, cell set, no attention; `Epic` + two status labels → no dark red;
  pending label ignored; assignment still `me`.
- `test_basic.py`: Status text / filter value `Epic`, chip `#d4c5f9`, tooltip = description, sort key `(0, 0, "", …)`.
- `test_ignore_status.py` (new; real `CONTRIBUTORS`, `load_label_catalogue()`, helpers
  like `tests/hub/core/assess/next_action_rows.py`):
  - `Epic` at `status-10` → empty status/category, Status sort in no-status bucket,
    filter value `Epic`, `apply_filters([row], Filters(show_bot=False, show_human=False, show_unassigned=False))` keeps it.
  - `Epic` with two `status-*` labels → no dark red, Next Action not `fix status labels`.
  - Issue with `Overview` and `Epic` → Status `Overview` (first in `labels.json`).
