# Step 2 — Hub naming: Pinned (📌) and Starred (★)

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`)
only. Write the tests first, then the change. Change UI-visible strings and
selector values only; constant, function, action-id and module names stay.
Do not touch the filter logic or the toolbar (steps 3 and 4). One commit.

## WHERE

- `src/mcp_coder/hub/core/rows/favourites.py` — selector values, docstrings
- `src/mcp_coder/hub/core/columns/basic.py` — markers, tooltip lines, `_title_text`
- `src/mcp_coder/hub/core/groups.py` — `FAVOURITES_LABEL`, docstrings naming the group
- `src/mcp_coder/hub/core/actions/favourites.py` — labels, `_applies_add`, docstrings
- `src/mcp_coder/hub/core/ui_registry.py` — `MenuEntry` label of `add_favourite`
- `src/mcp_coder/hub/ui/favourite_dialog.py` — `_TITLE`, module docstring

## WHAT

`rows/favourites.py`:

```python
FAVOURITES = "pinned"          # selector of the pinned label
LOCAL_FAVOURITES = "starred"   # selector of the issues/PRs starred on this machine
```

`columns/basic.py`:

```python
PINNED_MARKER = "📌 "                         # new; title prefix of a pinned row
LOCAL_FAVOURITE_MARKER = "★ "                 # unchanged value; docstring: starred row
LOCAL_FAVOURITE_TIP = "starred on this machine"
LABEL_FAVOURITE_TIP = "pinned by GitHub label"

def _title_text(row: RowView) -> str: ...     # 📌 then ★ then title
```

`groups.py`: `FAVOURITES_LABEL = "Pinned & starred"`.

`actions/favourites.py`:

- `ADD_FAVOURITE.label = "Star"`, `REMOVE_FAVOURITE.label = "Unstar"`,
  `ADD_FAVOURITE_DIALOG.label = "Star an issue…"`.
- `_applies_add(row, repo, snapshot) -> bool`: not starred yet (pinned rows included).

`ui_registry.py`: `MenuEntry("View", "add_favourite", "Star an issue…", 40, "add_favourite_dialog", shortcut="Ctrl+Shift+F")`.

`favourite_dialog.py`: `_TITLE = "Star an issue"`; module docstring says View → Star an issue….

Update docstrings in these files that name "favourite(s)" as UI text
(e.g. "Add favourite…", "Favourites group") to the new names.

## ALGORITHM

```
_title_text:
    pinned = PINNED_MARKER if FAVOURITES in row.selected_by else ""
    starred = LOCAL_FAVOURITE_MARKER if is_local_favourite(row) else ""
    return f"{pinned}{starred}{row.title}"
_applies_add:
    row None → False; PR row → not is_local_favourite(row)
    issue row → cached issue open and not is_local_favourite(row)
```

## DATA

- Title text: `"Fix"`, `"📌 Fix"`, `"★ Fix"`, `"📌 ★ Fix"`; sort key stays `title.casefold()`.
- Next Action tooltip line: `listed because: active, pinned, starred`.

## Tests first

- `tests/hub/core/rows/test_favourites.py`: `FAVOURITES == "pinned"`, `LOCAL_FAVOURITES == "starred"`.
- `tests/hub/core/columns/test_basic.py`: parametrized title test — label-only → `"📌 Fix Login"`, both → `"📌 ★ Fix Login"`; constants test asserts `PINNED_MARKER == "📌 "` and the new tip texts.
- `tests/hub/core/actions/test_favourites.py`: `(FAVOURITES,)` open → add True; PR row pinned but not starred → add True; labels `"Star"`, `"Unstar"`, `"Star an issue…"`; row-menu test adds `(FAVOURITES,)` → `"add_favourite"`.
- `tests/hub/core/actions/test_refresh_issue.py` (~line 262): expected row-menu labels
  `["Open issue", "Refresh issue", "Star", "History"]` (was `"Add to favourites"`).
- `tests/hub/core/test_groups.py`: group label is `"Pinned & starred"`; selector literals `"favourites"` → `"pinned"`.
- `tests/hub/core/test_ui_registry.py`: menu entry label `"Star an issue…"`.
- `tests/hub/ui/test_window_chrome.py` (~line 297) and `tests/hub/ui/test_favourite_dialog.py` (~line 387): find the View action by `"Star an issue…"`; assert the dialog title `"Star an issue"`.
- Selector literals elsewhere: `"favourites"` → `"pinned"`, `"local_favourites"` → `"starred"` in
  `tests/hub/core/test_filters.py`, `tests/hub/core/test_column_filters.py` (~177),
  `tests/hub/core/test_publish.py` (~331),
  `tests/hub/core/sources/test_pr_health_open_prs.py` (~524).
  Leave `{"favourites": {"local": ...}}` settings literals unchanged.
