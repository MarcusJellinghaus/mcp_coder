# Step 3 — Favourites selector + Show-filter exemption

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`).
Implement step 3 only: write the tests first, then the code, then run the checks
listed in the summary (incl. `run_lint_imports_check`, `run_tach_check`) until all
pass. This step is exactly one commit.

## WHERE
- New `src/mcp_coder/hub/core/rows/favourites.py`
- `src/mcp_coder/hub/core/rows/__init__.py`
- `src/mcp_coder/hub/core/filters.py`
- Tests: new `tests/hub/core/rows/test_favourites.py`;
  `tests/hub/core/rows/test_basic.py` (ROW_SELECTORS pin);
  `tests/hub/core/test_filters.py`; `tests/hub/core/test_publish.py`

## WHAT
`rows/favourites.py`:
```python
FAVOURITES = "favourites"
"""Selector name; a row is a favourite when it is in ``row.selected_by``."""

def is_favourite(row: RowView) -> bool: ...

def select_favourites(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]: ...

FAVOURITES_SELECTOR = RowSelector(
    FAVOURITES, 300, frozenset({"active", "groups", "all"}), select_favourites
)
```
`rows/__init__.py`:
`ROW_SELECTORS = [ACTIVE_SELECTOR, ALL_OPEN_SELECTOR, FAVOURITES_SELECTOR]`.

`filters._passes`: first line
`if is_favourite(row): return True` (import from `.rows.favourites`);
docstring: favourites pass every Show toggle.

## HOW
- Labels already in `IssueData["labels"]`; compare casefolded against
  `ctx.labels.favourite_labels`. Only issues in the open-issue cache; nothing is fetched.
- No change to `assess_row`: a row picked only by `favourites` gets
  `context=True` (no next action, no launch) through the existing rule.

## ALGORITHM
```
select_favourites:
    wanted = ctx.labels.favourite_labels
    if not wanted: return set()
    return {key for key, issue in issues.items()
            if issue["state"] == "open"
            and any(label.casefold() in wanted for label in issue["labels"])}
```

## DATA
`run_selectors(...)` → e.g. `{key: ("active", "favourites")}` for an active
favourite, `{key: ("favourites",)}` for a status-01 / unassigned favourite.

## Tests (write first)
Build the catalogue with
`dataclasses.replace(make_catalogue(), favourite_labels=frozenset({"favourite"}))`
(do not grow `tests/hub/conftest.py`).
- `test_favourites.py`: picks an open issue labelled `Favourite` (case differs);
  skips a closed one and an unlabelled one; picks a status-01 unassigned issue
  and an issue with an ignore label (`wait`); runs in every scope
  (`run_selectors(ROW_SELECTORS, scope, …)` for `active`, `groups`, `all`);
  empty `favourite_labels` → nothing picked; `is_favourite` true/false.
- `test_basic.py`: update the `ROW_SELECTORS` pin.
- `test_filters.py`: a `bot_pickup` favourite passes with `show_bot=False`; a
  `human_action` favourite passes with `show_human=False`; an unassigned past-01
  favourite passes with `show_unassigned=False`; the same rows without
  `"favourites"` in `selected_by` are still dropped.
- `test_publish.py` (label never triggers a session or bot run): `build_snapshot`
  over an open status-01, unassigned issue labelled `favourite` (bundled
  `labels.json` entry from step 1; registries with `ROW_SELECTORS` and the
  registered contributors) → its row has `selected_by == ("favourites",)`,
  `context is True`, `next_action == ""` (a context row gets no next action;
  `RowView.next_action` is a `str`, never `None`) and `inline_action is None`.
