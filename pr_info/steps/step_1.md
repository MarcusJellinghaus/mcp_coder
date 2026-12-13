# Step 1 — Setting `view.extra_labels` + `extra_labels` row selector

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Write the tests first, then the code. One commit: tests + implementation, checks passing.

## WHERE
- Create `src/mcp_coder/hub/core/rows/extra_labels.py`
- Modify `src/mcp_coder/hub/core/settings.py` (`DEFAULTS`)
- Modify `src/mcp_coder/hub/core/rows/__init__.py` (`ROW_SELECTORS`)
- Create `tests/hub/core/rows/test_extra_labels.py`
- Modify `tests/hub/core/rows/test_basic.py` (`test_selector_specs` pins `ROW_SELECTORS`)
- Modify `tests/hub/core/test_settings.py`: add a test asserting `DEFAULTS["view"] == {"extra_labels": []}`
  (modelled on the `DEFAULTS["favourites"]` check in `tests/hub/core/test_favourite_entries.py:27`)

## WHAT
`rows/extra_labels.py` (model it on `rows/favourites.py`):

```python
EXTRA_LABELS = "extra_labels"
"""Selector name; a row picked by it alone has ``selected_by == (EXTRA_LABELS,)``."""

EXTRA_LABELS_KEY = "view.extra_labels"
"""Settings path of the chosen labels."""

def clean_extra_labels(raw: object) -> list[str]: ...

def select_extra_labels(
    issues: Mapping[IssueKey, IssueData],
    facts: Mapping[IssueKey, RowFacts],
    selected: Mapping[str, frozenset[IssueKey]],
    ctx: AssessContext,
) -> set[IssueKey]: ...

EXTRA_LABELS_SELECTOR = RowSelector(
    EXTRA_LABELS, 320, frozenset({"active", "groups", "all"}), select_extra_labels
)
```

`settings.py`: add `"view": {"extra_labels": []}` to `DEFAULTS`.

## HOW
- Append `EXTRA_LABELS_SELECTOR` to `ROW_SELECTORS` (after `LOCAL_FAVOURITES_SELECTOR`).
- The selector reads `ctx.settings.get(EXTRA_LABELS_KEY, [])` through `clean_extra_labels`.

## ALGORITHM
```
clean_extra_labels(raw):
    if raw is not list/tuple: return []
    keep each str entry whose casefold was not seen yet, in order
select_extra_labels(...):
    wanted = {l.casefold() for l in clean_extra_labels(ctx.settings.get(EXTRA_LABELS_KEY, []))}
    if not wanted: return set()
    return {key for key, issue in issues.items()
            if issue["state"] == "open" and any(l.casefold() in wanted for l in issue["labels"])}
```

## DATA
- `clean_extra_labels` → `list[str]`, first spelling of each label kept.
- `select_extra_labels` → `set[IssueKey]`; ignores `facts` / `selected` (`del`).

## Tests (`tests/hub/core/rows/test_extra_labels.py`)
- `clean_extra_labels`: non-list → `[]`; non-strings dropped; casefolded duplicates dropped, first spelling and order kept.
- Selector: nothing chosen → empty; picks open issues with a chosen label (case-insensitive); skips closed issues; status and assignment do not matter.
- `run_selectors(ROW_SELECTORS, scope, ...)` for each of `active` / `groups` / `all`: an issue that is active and `bug` gets `("active", "extra_labels")`; a plain `bug` issue gets `("extra_labels",)` in `active`, and `("all_open", "extra_labels")` in `all`.
- Spec: name, order 320, all three scopes.
- `tests/hub/core/test_settings.py`: `DEFAULTS["view"] == {"extra_labels": []}`.
- Update `test_selector_specs` in `rows/test_basic.py` to include `EXTRA_LABELS_SELECTOR` last.
