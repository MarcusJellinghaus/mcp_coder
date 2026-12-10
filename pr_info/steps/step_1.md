# Step 1 — Local favourites storage, selector and Title marker (core, pure)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 1** as described in
> `pr_info/steps/step_1.md`. Write the tests first, then the code. Run mypy, ruff and the
> tests of the changed modules (unit filter from the summary). One commit.

## Goal

`hub.json` gets the key `favourites.local`. A new `local_favourites` row selector picks the
listed open issues whatever their status. `is_favourite` covers both kinds. The Title column
shows `★ ` for a local favourite and a tooltip line per kind. No engine, filter or UI change
yet: the Favourites group already lifts any `is_favourite` row, so after this step a
hand-edited `hub.json` entry works end to end.

## WHERE

- `src/mcp_coder/hub/core/settings.py` — `DEFAULTS`
- `src/mcp_coder/hub/core/rows/favourites.py` — key helpers, selector, `is_favourite`
- `src/mcp_coder/hub/core/rows/__init__.py` — register the selector
- `src/mcp_coder/hub/core/columns/basic.py` — `TITLE_COLUMN` text and tooltip
- Tests: `tests/hub/core/rows/test_favourites.py`, `tests/hub/core/columns/test_basic.py`,
  `tests/hub/core/rows/test_basic.py` (`test_selector_specs` pins `ROW_SELECTORS`)

## WHAT

`settings.py`: add `"favourites": {"local": []}` to `DEFAULTS`.

`rows/favourites.py` (keep the existing `FAVOURITES`, `select_favourites`, `FAVOURITES_SELECTOR`):

```python
LOCAL_FAVOURITES = "local_favourites"
LOCAL_FAVOURITES_KEY = "favourites.local"
FAVOURITE_SELECTORS: frozenset[str] = frozenset({FAVOURITES, LOCAL_FAVOURITES})

def is_favourite(row: RowView) -> bool            # any FAVOURITE_SELECTORS in row.selected_by
def is_local_favourite(row: RowView) -> bool      # LOCAL_FAVOURITES in row.selected_by
def format_key(key: IssueKey) -> str              # ("o/r", 5) -> "o/r#5"
def parse_stored(entry: str) -> IssueKey | None   # "o/r#5" -> ("o/r", 5); malformed -> None
def clean_local_favourites(raw: object) -> list[str]
def toggle_local_favourite(old: object, key: IssueKey, on: bool) -> list[str]
def select_local_favourites(issues, facts, selected, ctx) -> set[IssueKey]
LOCAL_FAVOURITES_SELECTOR = RowSelector(
    LOCAL_FAVOURITES, 310, frozenset({"active", "groups", "all"}), select_local_favourites
)
```

`rows/__init__.py`: append `LOCAL_FAVOURITES_SELECTOR` to `ROW_SELECTORS`.

`columns/basic.py`:

```python
LOCAL_FAVOURITE_MARKER = "★ "
LOCAL_FAVOURITE_TIP = "favourite on this machine"
LABEL_FAVOURITE_TIP = "favourite by GitHub label"

def _title_text(row: RowView) -> str   # "★ " + title for a local favourite, else title
def _title_tip(row: RowView) -> str    # title, then the favourite line(s)
```

`TITLE_COLUMN` uses `text=_title_text`, `tooltip=_title_tip`; `sort_key` unchanged.

## HOW

- `is_favourite` keeps its name and signature; `filters.py` and `groups.py` already call it, so
  local favourites get the Show exemption and the Favourites group without changes there.
- The selector reads `ctx.settings.get(LOCAL_FAVOURITES_KEY, [])` and maps entries through
  `ctx.repos.canonical_key` (casefolded `owner/repo` → the registry's spelling).
- `run_selectors` already drops keys without cached `IssueData`; no extra error handling.
- `toggle_local_favourite` is the one write rule; the engine (step 2) and the test
  `FakeEngine` both call it inside `store.update`.
- Docstrings: update the module docstring of `rows/favourites.py` (both selectors).

## ALGORITHM

```text
parse_stored(entry): repo, sep, num = entry.rpartition("#")
    valid iff sep and repo has exactly one "/" with non-empty parts and num.isdigit() and int(num) > 0
clean_local_favourites(raw): not list/tuple -> []; keep str entries that parse, drop casefold duplicates, keep order
toggle_local_favourite(old, key, on): entries = clean(old) without casefold(format_key(key))
    return [*entries, format_key(key)] if on else entries
select_local_favourites: for entry in clean(ctx.settings.get(KEY, [])): parsed = parse_stored(entry)
    key = ctx.repos.canonical_key(*parsed); pick key if key in issues and issues[key]["state"] == "open"
```

## DATA

- Stored value: `list[str]` of `"owner/repo#123"`, registry spelling of `owner/repo`.
- Selector returns `set[IssueKey]`; the row's `selected_by` contains `"local_favourites"`.
- `_title_tip` lines: title; `favourite on this machine` if local; `favourite by GitHub label`
  if `FAVOURITES in row.selected_by`; a row that is both shows both lines.

## Tests (write first)

`tests/hub/core/rows/test_favourites.py`:
- `parse_stored`: valid, missing `#`, no `/`, two `/`, non-digit, `0`, empty parts.
- `clean_local_favourites`: non-list → `[]`; drops non-strings, malformed, casefold duplicates; keeps order.
- `toggle_local_favourite`: add appends once (no duplicate, case-insensitive); remove drops it; works on garbage `old`.
- selector: open picked at a default status and not assigned; closed not picked; key not in issues not picked; casefolded repo mapped to the registry spelling; no setting → empty.
- `is_favourite`: label only, local only, both, neither; `is_local_favourite`.
- `ROW_SELECTORS` contains `LOCAL_FAVOURITES_SELECTOR`, scopes active/groups/all.
- `run_selectors` in scope `active`: a local favourite at the default status is picked.

`tests/hub/core/rows/test_basic.py`:
- `test_selector_specs`: update the pin to `ROW_SELECTORS == [ACTIVE_SELECTOR, GROUP_MEMBERS_SELECTOR,
  ALL_OPEN_SELECTOR, FAVOURITES_SELECTOR, LOCAL_FAVOURITES_SELECTOR]`; import
  `LOCAL_FAVOURITES_SELECTOR` from `mcp_coder.hub.core.rows.favourites` if the file doesn't yet.

`tests/hub/core/columns/test_basic.py`:
- Title text with/without `★ `; sort key unchanged; tooltip lines for local, label and both.
